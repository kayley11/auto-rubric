"""Validate complete independent reviews and isolate reviewer annotations."""
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.db.models.signals import post_save, pre_delete
from rest_framework.exceptions import PermissionDenied, ValidationError


def utf16_slice(text, start, end):
    return text.encode('utf-16-le')[start * 2:end * 2].decode('utf-16-le')


def validate_review_results(results, task=None):
    rubric = json.loads((settings.AUTORUBRIC_REVIEW_ROOT / 'config/Full_Rubric_Frozen.json').read_text())
    by_name = {}
    for row in results:
        by_name.setdefault(row.get('from_name'), []).append(row)
    errors = []
    for c in rubric['criteria']:
        cid = c['id']
        grades = by_name.get('grade_' + cid, [])
        values = grades[0].get('value', {}).get('choices', []) if len(grades) == 1 else []
        legal = [str(v) for v in c['allowed_scores']] + ['N/A', 'Indeterminate']
        if len(values) != 1 or values[0] not in legal:
            errors.append(f'{cid}: choose one of {", ".join(legal)}.')
        reasons = by_name.get('reason_' + cid, [])
        text = ' '.join(v for r in reasons for v in r.get('value', {}).get('text', []) if isinstance(v, str)).strip()
        if not text:
            errors.append(f'{cid}: give a reason, including the evidence or omission.')
    for name in ['prior_exposure', 'assistance']:
        if not by_name.get(name) or len(by_name[name][0].get('value', {}).get('choices', [])) != 1:
            errors.append(f'Complete {name.replace("_", " ")}.')
    if task:
        for field, source in [('answer_evidence', 'answer_text'), ('dialogue_evidence', 'dialogue_text')]:
            text = task.data[source]
            for r in by_name.get(field, []):
                v = r.get('value', {})
                start, end = v.get('start'), v.get('end')
                try:
                    valid = type(start) is int and type(end) is int and 0 <= start < end <= len(text.encode('utf-16-le')) // 2 and utf16_slice(text, start, end) == v.get('text')
                except (UnicodeError, TypeError):
                    valid = False
                if not valid:
                    errors.append('An evidence highlight does not match the frozen displayed text.')
    if errors:
        raise ValidationError({'independent_review': errors})


def install():
    from core.current_request import CurrentContext
    from tasks.models import Annotation, AnnotationManager, Task
    from tasks.serializers import AnnotationSerializer
    from tasks.api import AnnotationAPI
    if getattr(AnnotationSerializer, '_autorubric_installed', False):
        return
    original_validate = AnnotationSerializer.validate

    def validate(serializer, attrs):
        attrs = original_validate(serializer, attrs)
        request = serializer.context.get('request')
        user = getattr(request, 'user', None)
        instance = serializer.instance
        if instance and user and not user.is_staff and instance.completed_by_id != user.id:
            raise PermissionDenied('Each independent review belongs to its signed-in reviewer.')
        task = instance.task if instance else None
        view = serializer.context.get('view')
        if task is None and view:
            task = getattr(view, 'parent_object', None)
            if not isinstance(task, Task):
                task = Task.objects.filter(pk=getattr(view, 'kwargs', {}).get('pk')).first()
        if isinstance(task, Task) and task.data.get('review_id', '').startswith('AR-'):
            if attrs.get('was_cancelled') or (request and str(request.GET.get('was_cancelled', '')).lower() == 'true'):
                return attrs
            results = attrs.get('result', getattr(instance, 'result', []))
            validate_review_results(results or [], task)
            if user and user.is_authenticated:
                attrs['completed_by'] = user
        return attrs

    AnnotationSerializer.validate = validate
    AnnotationSerializer._autorubric_installed = True
    original_queryset = AnnotationManager.get_queryset

    def own_queryset(manager):
        qs = original_queryset(manager)
        user = CurrentContext.get_user()
        if getattr(user, 'is_authenticated', False) and not user.is_staff:
            qs = qs.filter(completed_by_id=user.id)
        return qs

    AnnotationManager.get_queryset = own_queryset
    original_get_queryset = AnnotationAPI.get_queryset

    def own_api_queryset(view):
        qs = original_get_queryset(view)
        if not view.request.user.is_staff:
            qs = qs.filter(completed_by_id=view.request.user.id)
        return qs

    AnnotationAPI.get_queryset = own_api_queryset

    def audit(sender, instance, created=False, **kwargs):
        if not instance.task_id or not instance.task.data.get('review_id', '').startswith('AR-'):
            return
        directory = Path(settings.BASE_DATA_DIR) / 'review_history'
        directory.mkdir(exist_ok=True)
        payload = {'event': 'created' if created else 'updated', 'saved_at': datetime.now(timezone.utc).isoformat(),
                   'annotation_id':instance.id, 'task_id':instance.task_id, 'review_id':instance.task.data['review_id'],
                   'reviewer_id':instance.completed_by_id, 'result':instance.result,
                   'was_cancelled':instance.was_cancelled, 'clinical_reference_status':'awaiting confirmation'}
        p = directory / (uuid.uuid4().hex + '.json')
        with p.open('x', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        p.chmod(0o600)

    post_save.connect(audit, sender=Annotation, weak=False, dispatch_uid='autorubric-review-audit')
