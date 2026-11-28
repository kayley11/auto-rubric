"""Stable case-level batches; every answer keeps its original task ID."""
import json
from django.conf import settings
from django.http import Http404


def manifest():
    return json.loads((settings.AUTORUBRIC_REVIEW_ROOT / 'config/case_batches.json').read_text())


def selection(request):
    record = manifest()
    project = request.GET.get('project')
    if project and project != str(record['project_id']):
        raise Http404('This project has been archived. Use All cases.')
    raw = request.GET.get('batch', '').strip()
    if not raw:
        return record, None
    key = f'{int(raw):02d}' if raw.isdigit() else raw
    batch = next((b for b in record['batches'] if b['id'] == key), None)
    if batch is None:
        raise Http404('Unknown case batch.')
    return record, batch
