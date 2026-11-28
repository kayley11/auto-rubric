"""All-cases review navigation and ten-case work batches."""
import json
from collections import defaultdict
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from .batches import selection


def own_completed(user, project_id):
    from tasks.models import Annotation
    return set(Annotation.objects.filter(project_id=project_id, completed_by=user,
               was_cancelled=False).values_list('task_id', flat=True))


@login_required
def home(request):
    record, _ = selection(request)
    from tasks.models import Task
    completed = own_completed(request.user, record['project_id'])
    from .clinician import resume_task, review_url, ordered_tasks
    saved = resume_task(request.user, record['project_id'])
    pending = next((t for t in ordered_tasks() if t.id not in completed), None)
    case_tasks = defaultdict(set)
    for task in Task.objects.filter(project_id=record['project_id']).only('id', 'data'):
        case_tasks[task.data['case_id']].add(task.id)
    batches = []
    for batch in record['batches']:
        ids = set().union(*(case_tasks[cid] for cid in batch['case_ids']))
        batches.append({**batch, 'reviewed': len(completed & ids)})
    return render(request, 'review_workspace.html', {'batches': batches, 'library': record,
                  'reviewed': len(completed), 'user': request.user,
                  'resume_url': review_url(saved.task) if saved else None,
                  'continue_url': review_url(pending) if pending else None})


@login_required
def case_library(request):
    from tasks.models import Task
    record, batch = selection(request)
    query = request.GET.get('q', '').strip().upper()
    group = request.GET.get('group', '')
    all_tasks = Task.objects.filter(project_id=record['project_id']).order_by('id')
    if batch:
        all_tasks = all_tasks.filter(data__case_id__in=batch['case_ids'])
    grouped = defaultdict(list)
    for task in all_tasks:
        if query and query not in task.data['case_id'].upper():
            continue
        if group and group != task.data['source_group']:
            continue
        grouped[task.data['case_id']].append(task)
    membership = {cid: b for b in record['batches'] for cid in b['case_ids']}
    order = [cid for b in record['batches'] for cid in b['case_ids']]
    complete = own_completed(request.user, record['project_id'])
    from .clinician import draft_task_ids, review_url
    drafts = draft_task_ids(request.user, record['project_id'])
    cases = []
    for cid in order:
        if cid not in grouped:
            continue
        answers = []
        own_batch = membership[cid]
        for index, task in enumerate(sorted(grouped[cid], key=lambda t: t.data['review_id']), 1):
            answers.append({'number': index, 'suffix': task.data['review_id'][-6:],
                            'reviewed': task.id in complete,
                            'draft': task.id in drafts,
                            'url': review_url(task)})
        first = grouped[cid][0]
        cases.append({'id': cid, 'group': first.data['source_group'],
                      'task': first.data['task_prompt'], 'answers': answers,
                      'batch': own_batch})
    source = json.loads((settings.AUTORUBRIC_REVIEW_ROOT / 'validation/DATASET_CHECK.json').read_text())
    return render(request, 'review_cases.html', {'library': record, 'batch': batch,
                  'cases': cases, 'query': query, 'selected_group': group,
                  'groups': source['case_groups']})
