"""Archive optional review projects and create ten-case native saved views."""
import json
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from runtime import ROOT, setup


def configure():
    setup()
    from django.db import transaction
    from django.utils import timezone as django_timezone
    from projects.models import Project
    from tasks.models import Task
    from data_manager.models import View, Filter, FilterGroup

    project_file = ROOT / 'validation/PROJECTS.json'
    previous = json.loads(project_file.read_text())
    active = next(p for p in previous['projects'] if p['key'] == 'all_complete')
    project = Project.all_objects.get(pk=active['id'])
    archive_dir = ROOT / 'researcher_only/project_history'
    archive_dir.mkdir(exist_ok=True)
    snapshot = archive_dir / 'before_ten_case_groups.json'
    if not snapshot.exists():
        snapshot.write_text(json.dumps(previous, indent=2))
    tasks = list(Task.objects.filter(project=project).order_by('id'))
    by_case = defaultdict(list)
    for task in tasks:
        by_case[task.data['case_id']].append(task)

    def natural_key(value):
        return tuple((1, int(part)) if part.isdigit() else (0, part.casefold())
                     for part in re.split(r'(\d+)', value) if part)

    ordered_cases = sorted(by_case, key=natural_key)
    seed = json.loads((ROOT / 'config/case_batch_membership.json').read_text())
    assert [cid for b in seed['batches'] for cid in b['case_ids']] == ordered_cases, 'The repository batch seed and case library differ.'
    config_file = ROOT / 'config/case_batches.json'
    old = json.loads(config_file.read_text()) if config_file.exists() else None
    if old:
        assert old['project_id'] == project.id
        assert [cid for b in old['batches'] for cid in b['case_ids']] == ordered_cases, \
            'The frozen batch membership changed. Create a new batch version.'
    batches = []
    archived = []
    with transaction.atomic():
        project.title = 'AutoRubric · All cases'
        project.description = 'All saved cases and complete answers, organised into batches of ten cases. Clinical references and essential requirements: awaiting confirmation.'
        project.deleted_at = None
        project.save(update_fields=['title', 'description', 'deleted_at'])
        for item in previous['projects']:
            if item['key'] == 'all_complete':
                continue
            other = Project.all_objects.get(pk=item['id'])
            if other.deleted_at is None:
                Project.all_objects.filter(pk=other.id).update(deleted_at=django_timezone.now())
            archived.append({**item, 'archived': True})
        for index, start in enumerate(range(0, len(ordered_cases), 10), 1):
            case_ids = ordered_cases[start:start + 10]
            batch_tasks = [task for cid in case_ids for task in by_case[cid]]
            key = f'{index:02d}'
            marker = 'autorubric-ten-cases-v1-' + key
            view = View.objects.filter(project=project, data__autorubric_batch=marker).first()
            if view is None:
                filters = FilterGroup.objects.create(conjunction='or')
                for position, case_id in enumerate(case_ids):
                    filters.filters.add(Filter.objects.create(column='filter:tasks:data.case_id',
                        type='String', operator='equal', value=case_id, index=position))
                view = View.objects.create(project=project, user=project.created_by, order=index,
                    filter_group=filters, ordering=['tasks:id'],
                    data={'title': f'Batch {key} · {case_ids[0]}–{case_ids[-1]}',
                          'type': 'list', 'target': 'tasks', 'autorubric_batch': marker,
                          'hiddenColumns': {'explore': [], 'labeling': [
                              'tasks:data.task_prompt', 'tasks:data.case_text',
                              'tasks:data.answer_text', 'tasks:data.dialogue_text',
                              'tasks:data.decision_point', 'tasks:data.review_summary']}})
            else:
                existing_cases = list(view.filter_group.filters.order_by('index').values_list('value', flat=True))
                assert existing_cases == case_ids, 'A managed native batch filter changed.'
                if 'explore' not in view.data.get('hiddenColumns', {}):
                    view.data.setdefault('hiddenColumns', {})['explore'] = []
                    view.save(update_fields=['data'])
            batches.append({'id': key, 'label': f'Batch {key}', 'case_ids': case_ids,
                            'case_count': len(case_ids), 'answer_count': len(batch_tasks),
                            'view_id': view.id, 'first_task_id': batch_tasks[0].id})
    record = {'version': 'ten-cases-v1', 'created_at': old['created_at'] if old else datetime.now(timezone.utc).isoformat(),
              'project_id': project.id, 'case_count': len(ordered_cases), 'answer_count': len(tasks),
              'batch_size': 10, 'order': 'Natural case-code order; membership frozen in this manifest.',
              'clinical_reference_status': 'awaiting confirmation', 'batches': batches}
    config_file.write_text(json.dumps(record, indent=2) + '\n')
    active.update(title=project.title, purpose='Complete library', description=project.description,
                  archived=False, task_count=len(tasks), first_task_id=tasks[0].id)
    previous['projects'] = [active] + archived
    previous['active_project_ids'] = [project.id]
    previous['batch_manifest'] = 'config/case_batches.json'
    project_file.write_text(json.dumps(previous, indent=2) + '\n')
    print(json.dumps({'active_project_id': project.id, 'cases': len(ordered_cases),
                      'answers': len(tasks), 'batch_sizes': [b['case_count'] for b in batches],
                      'archived_projects': [p['id'] for p in archived], 'task_ids_preserved': True}))
    return record


if __name__ == '__main__':
    configure()
