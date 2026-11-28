"""Focused clinician UI backed by native Label Studio drafts and annotations."""
import hashlib
import json
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from rest_framework.exceptions import ValidationError

from .batches import manifest
from .policy import utf16_slice, validate_review_results


def rubric():
    return json.loads((settings.AUTORUBRIC_REVIEW_ROOT / 'config/Full_Rubric_Frozen.json').read_text())


def semantic_result(result):
    """Ignore region IDs, not clinical text, when checking for duplicate submissions."""
    rows = [{k: v for k, v in row.items() if k not in {'id', 'origin'}} for row in result or []]
    return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def own_state(user, task):
    from tasks.models import Annotation, AnnotationDraft
    annotation = Annotation.objects.filter(task=task, completed_by=user, was_cancelled=False).order_by('-updated_at', '-id').first()
    draft = AnnotationDraft.objects.filter(Q(task=task) | Q(annotation__task=task), user=user).order_by('-updated_at', '-id').first()
    use_draft = draft and (not annotation or draft.updated_at > annotation.updated_at)
    selected = draft if use_draft else annotation
    revision = digest({
        'draft': [draft.id, draft.updated_at.isoformat(), digest(draft.result)] if draft else None,
        'annotation': [annotation.id, annotation.updated_at.isoformat(), digest(annotation.result)] if annotation else None,
    })
    return {
        'revision': revision, 'result': selected.result if selected else [],
        'saved_at': selected.updated_at.isoformat() if selected else None,
        'source': 'draft' if use_draft else 'submitted' if annotation else 'blank',
        'annotation_id': annotation.id if annotation else None,
        'draft_id': draft.id if use_draft else None,
    }


def task_for(user, task_id):
    from tasks.models import Task
    record = manifest()
    task = Task.objects.select_related('project').filter(pk=task_id, project_id=record['project_id'], project__deleted_at__isnull=True).first()
    if not task or not task.project.has_permission(user):
        raise Http404('This saved answer is unavailable in your review workspace.')
    if not task.data.get('review_id', '').startswith('AR-'):
        raise Http404('This is not an imported independent review task.')
    return task


def ordered_tasks(batch_id=None):
    from tasks.models import Task
    record = manifest()
    batches = record['batches']
    if batch_id:
        batches = [b for b in batches if b['id'] == batch_id]
        if not batches:
            raise Http404('Unknown case batch.')
    order = {cid: i for i, cid in enumerate(cid for b in batches for cid in b['case_ids'])}
    tasks = Task.objects.filter(project_id=record['project_id'], data__case_id__in=list(order)).only('id', 'data')
    return sorted(tasks, key=lambda t: (order[t.data['case_id']], t.data['review_id']))


def batch_for(task):
    return next(b for b in manifest()['batches'] if task.data['case_id'] in b['case_ids'])


def review_url(task):
    return f'/autorubric/review/{task.id}/?batch={batch_for(task)["id"]}'


def next_unreviewed(user, current):
    from .library import own_completed
    tasks = ordered_tasks(batch_for(current)['id'])
    completed = own_completed(user, current.project_id)
    position = next(i for i, t in enumerate(tasks) if t.id == current.id)
    remaining = tasks[position + 1:] + tasks[:position]
    return next((review_url(t) for t in remaining if t.id not in completed), None)


def draft_task_ids(user, project_id):
    from tasks.models import Annotation, AnnotationDraft
    completed = dict(Annotation.objects.filter(completed_by=user, project_id=project_id, was_cancelled=False)
                     .order_by('updated_at').values_list('task_id', 'updated_at'))
    ids = set()
    for draft in AnnotationDraft.objects.filter(user=user, task__project_id=project_id).only('task_id', 'updated_at'):
        if draft.task_id not in completed or draft.updated_at > completed[draft.task_id]:
            ids.add(draft.task_id)
    return ids


def resume_task(user, project_id):
    from tasks.models import AnnotationDraft
    drafts = draft_task_ids(user, project_id)
    return AnnotationDraft.objects.filter(user=user, task_id__in=drafts).select_related('task').order_by('-updated_at').first()


def progress(result):
    grouped = {row.get('from_name'): row.get('value', {}) for row in result or []}
    return sum(bool(grouped.get('grade_' + c['id'], {}).get('choices')) and
               bool(' '.join(grouped.get('reason_' + c['id'], {}).get('text', [])).strip())
               for c in rubric()['criteria'])


def validate_partial(result, task):
    """Allow incomplete work, but never illegal grades or invented quote offsets."""
    if not isinstance(result, list) or len(result) > 500:
        raise ValueError('Draft must contain a list of at most 500 fields and evidence passages.')
    criteria = {c['id']: c for c in rubric()['criteria']}
    seen = set()
    for row in result:
        if not isinstance(row, dict) or not isinstance(row.get('value'), dict):
            raise ValueError('Invalid review field.')
        name, value = row.get('from_name', ''), row['value']
        if name.startswith(('grade_', 'reason_', 'clarification_')):
            kind, cid = name.split('_', 1)
            if cid not in criteria or name in seen:
                raise ValueError('Unknown or duplicate rubric field.')
            seen.add(name)
            if kind == 'grade' and (row.get('type') != 'choices' or value.get('choices') not in [[str(v)] for v in criteria[cid]['allowed_scores']] + [['N/A'], ['Indeterminate']]):
                raise ValueError(f'{cid}: choose a legal grade, N/A or Indeterminate.')
            if kind == 'reason' and (row.get('type') != 'textarea' or not isinstance(value.get('text'), list) or len(value['text']) != 1 or not isinstance(value['text'][0], str) or len(value['text'][0]) > 30000):
                raise ValueError(f'{cid}: invalid reason text.')
            if kind == 'clarification' and (row.get('type') != 'choices' or value.get('choices') != ['Rule or essential requirement needs confirmation']):
                raise ValueError('Invalid clarification status.')
        elif name in {'answer_evidence', 'dialogue_evidence'}:
            source = task.data['answer_text' if name == 'answer_evidence' else 'dialogue_text']
            a, b = value.get('start'), value.get('end')
            labels = value.get('labels')
            if row.get('type') != 'labels' or not isinstance(labels, list) or not labels or any(x not in criteria for x in labels):
                raise ValueError('Choose a rubric item for each evidence passage.')
            try:
                valid = type(a) is int and type(b) is int and 0 <= a < b <= len(source.encode('utf-16-le')) // 2 and utf16_slice(source, a, b) == value.get('text')
            except UnicodeError:
                valid = False
            if not valid:
                raise ValueError('Evidence does not match the saved answer or interview.')
        elif name in {'prior_exposure', 'assistance'}:
            legal = ['No prior exposure to scores or model identity', 'Previously saw scores or model identity', 'Unsure about prior exposure'] if name == 'prior_exposure' else ['Unaided clinical review', 'Used external references', 'Used AI assistance; describe in overall notes']
            if name in seen or row.get('type') != 'choices' or value.get('choices') not in [[v] for v in legal]:
                raise ValueError('Choose one valid review declaration.')
            seen.add(name)
        elif name == 'overall_notes':
            if name in seen or row.get('type') != 'textarea' or not isinstance(value.get('text'), list) or len(value['text']) != 1 or not isinstance(value['text'][0], str) or len(value['text'][0]) > 30000:
                raise ValueError('Invalid overall notes.')
            seen.add(name)
        else:
            raise ValueError('Unsupported review field. Your earlier submitted review remains unchanged.')
        expected_target = 'dialogue' if name == 'dialogue_evidence' else 'answer'
        if row.get('to_name') != expected_target:
            raise ValueError('Review field is linked to the wrong saved material.')


def asset(request, name):
    if name not in {'clinician-review.js', 'clinician-review.css'}:
        raise Http404()
    p = settings.AUTORUBRIC_REVIEW_ROOT / 'static/review' / name
    r = FileResponse(p.open('rb'), content_type='application/javascript' if name.endswith('.js') else 'text/css')
    r['Cache-Control'] = 'no-cache'
    return r


@login_required
def page(request, task_id):
    task = task_for(request.user, task_id)
    batch = batch_for(task)
    state = own_state(request.user, task)
    public_fields = ['review_id', 'case_id', 'task_prompt', 'case_text', 'dialogue_text', 'answer_text',
                     'decision_point', 'review_summary', 'response_status', 'rubric_version']
    boot = {
        'task_id': task.id, 'user_id': request.user.id, 'data': {key: task.data.get(key, '') for key in public_fields},
        'rubric': rubric(), 'state': state, 'batch': batch['id'], 'csrf': get_token(request),
        'snapshot': digest({key: task.data.get(key, '') for key in public_fields}),
        'batch_url': f'/autorubric/cases/?batch={batch["id"]}',
        'native_url': f'/projects/{task.project_id}/data?view={batch["view_id"]}&task={task.id}',
        'clinical_reference_status': 'awaiting confirmation',
    }
    asset_root = settings.AUTORUBRIC_REVIEW_ROOT / 'static/review'
    version = hashlib.sha256(b''.join((asset_root / n).read_bytes() for n in ['clinician-review.js', 'clinician-review.css'])).hexdigest()[:12]
    response = render(request, 'clinician_review.html', {'boot': boot, 'asset_version': version, 'case_id': task.data['case_id']})
    response['Cache-Control'] = 'no-store'
    return response


@require_http_methods(['GET', 'POST'])
def api(request, task_id, operation):
    if not request.user.is_authenticated:
        return JsonResponse({'detail': 'Your session has expired. Sign in again; unsaved text remains in this tab.'}, status=401)
    task = task_for(request.user, task_id)
    if operation not in {'draft', 'submit'}:
        raise Http404()
    if request.method == 'GET':
        r = JsonResponse({**own_state(request.user, task), 'clinical_reference_status': 'awaiting confirmation'})
        r['Cache-Control'] = 'no-store'
        return r
    if len(request.body) > 2 * 1024 * 1024:
        return JsonResponse({'detail': 'This draft is too large to save.'}, status=400)
    try:
        body = json.loads(request.body)
        result = body['result']
        validate_partial(result, task)
        submission_id = str(uuid.UUID(body['submission_id'])) if operation == 'submit' else None
    except (ValueError, KeyError, TypeError) as e:
        return JsonResponse({'detail': str(e)}, status=400)
    from tasks.models import Annotation, AnnotationDraft
    # Serialize this reviewer's writes, not every clinician's work. There is no
    # account/password mutation. Native draft/annotation methods retain their locks.
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=request.user.id)
        state = own_state(request.user, task)
        if submission_id:
            existing = Annotation.objects.filter(unique_id=submission_id, task=task, completed_by=request.user).first()
            if existing:
                if semantic_result(existing.result) != semantic_result(result):
                    return JsonResponse({'detail': 'This submission ID was already used for different content.'}, status=409)
                return JsonResponse({**state, 'next_url': next_unreviewed(request.user, task), 'submitted': True})
        if body.get('revision') != state['revision']:
            return JsonResponse({'detail': 'This answer was saved in another tab. Your text is kept here. Reload the saved review before making further changes.', 'conflict': True}, status=409)
        if operation == 'draft':
            if semantic_result(state['result']) == semantic_result(result):
                return JsonResponse({**state, 'complete_count': progress(result)})
            draft = AnnotationDraft.objects.filter(pk=state['draft_id'], user=request.user).first() if state['draft_id'] else None
            if draft is None:
                draft = AnnotationDraft(task=task, user=request.user, annotation_id=state['annotation_id'])
            draft.result = result
            draft.save()
            after = own_state(request.user, task)
            return JsonResponse({**after, 'complete_count': progress(result), 'clinical_reference_status': 'awaiting confirmation'})
        try:
            validate_review_results(result, task)
        except ValidationError as e:
            return JsonResponse({'detail': e.detail}, status=400)
        latest = Annotation.objects.filter(pk=state['annotation_id'], completed_by=request.user).first() if state['annotation_id'] else None
        if latest is None or semantic_result(latest.result) != semantic_result(result):
            # Revisions append; earlier submitted grades and reasons are retained.
            Annotation.objects.create(task=task, project=task.project, completed_by=request.user,
                                      updated_by=request.user, parent_annotation=latest,
                                      unique_id=submission_id, result=result, ground_truth=False,
                                      draft_created_at=AnnotationDraft.objects.get(pk=state['draft_id']).created_at if state['draft_id'] else None)
        after = own_state(request.user, task)
        return JsonResponse({**after, 'submitted': True, 'next_url': next_unreviewed(request.user, task),
                             'clinical_reference_status': 'awaiting confirmation'})
