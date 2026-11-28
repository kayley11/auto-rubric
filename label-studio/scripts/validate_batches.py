"""Verify case grouping and preservation without writing clinical ratings."""
import csv
import hashlib
import io
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from runtime import ROOT, setup

setup()
from django.test import Client
from data_manager.models import View
from projects.models import Project
from tasks.models import Task

checks = {}


def check(name, value):
    checks[name] = bool(value)
    if not value:
        raise AssertionError(name)


record = json.loads((ROOT / 'config/case_batches.json').read_text())
expected_answers = len(json.loads((ROOT / 'data/all_complete.json').read_text()))
pid = record['project_id']
check('one_visible_project', list(Project.objects.values_list('id', flat=True)) == [pid])
projects=json.loads((ROOT/'validation/PROJECTS.json').read_text())['projects']
archived={p['id'] for p in projects if p.get('archived')}
check('optional_projects_soft_archived', set(Project.all_objects.filter(deleted_at__isnull=False).values_list('id', flat=True)) == archived)
check('sixteen_batches', len(record['batches']) == 16)
check('ten_cases_per_batch_last_eight', [b['case_count'] for b in record['batches']] == [10] * 15 + [8])
cases = [cid for b in record['batches'] for cid in b['case_ids']]
check('every_case_once', len(cases) == len(set(cases)) == 158)
check('all_complete_answers_covered', sum(b['answer_count'] for b in record['batches']) == Task.objects.filter(project_id=pid).count() == expected_answers)

credentials = json.loads((ROOT / '.runtime/local_accounts.json').read_text())['clinician']
client = Client()
login = client.post('/user/login/?next=/autorubric/', {
    'email': credentials['email'], 'password': credentials['password'], 'persist_session': 'on'})
check('native_login', login.status_code == 302)
home = client.get('/autorubric/')
html = home.content.decode()
check('home_16_cards', home.status_code == 200 and html.count('data-batch=') == 16)
check('old_optional_cards_removed', 'Five fixed answers' not in html and 'Incomplete saved output' not in html)

for batch in record['batches']:
    key = batch['id']
    view = View.objects.get(pk=batch['view_id'])
    native_tasks = list(Task.prepared.only_filtered(prepare_params=view.get_prepare_tasks_params()))
    expected = set(Task.objects.filter(project_id=pid, data__case_id__in=batch['case_ids']).values_list('id', flat=True))
    check('native_group_membership_' + key, {t.id for t in native_tasks} == expected)
    page = client.get('/autorubric/cases/', {'batch': key})
    check('browser_group_size_' + key, page.status_code == 200 and page.content.count(b'data-case-id=') == batch['case_count'])
    api = client.get('/api/tasks/', {'project': pid, 'view': view.id, 'page_size': 100})
    check('native_api_group_' + key, api.status_code == 200 and api.json()['total'] == batch['answer_count'])
    exported = client.get('/autorubric/export.csv', {'batch': key})
    rows = list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
    check('csv_group_' + key, exported.status_code == 200 and len(rows) == len(expected) * 22
          and {r['case_id'] for r in rows} == set(batch['case_ids']) and {r['batch_id'] for r in rows} == {key})
    check('case_answers_together_' + key, all({t.id for t in native_tasks if t.data['case_id'] == cid}
          == set(Task.objects.filter(project_id=pid, data__case_id=cid).values_list('id', flat=True)) for cid in batch['case_ids']))

all_json = client.get('/autorubric/export.json').json()
check('default_export_only_all_cases', len(all_json['tasks']) == expected_answers and {t['project'] for t in all_json['tasks']} == {pid})
check('json_group_last_eight', len({t['data']['case_id'] for t in client.get('/autorubric/export.json?batch=16').json()['tasks']}) == 8)
check('invalid_batch_rejected', client.get('/autorubric/cases/?batch=99').status_code == 404)
for archived_id in archived:
    check('archived_export_rejected_'+str(archived_id), client.get('/autorubric/export.json', {'project':archived_id}).status_code==404)
    check('old_project_link_redirects_'+str(archived_id), client.get(f'/projects/{archived_id}/data').status_code==302)

with sqlite3.connect(ROOT / '.runtime/label_studio/label_studio.sqlite3') as connection:
    rows=connection.execute('select id,project_id,data from task order by id').fetchall()
    imported={r['data']['review_id']:r['data'] for r in json.loads((ROOT/'data/all_complete.json').read_text())}
    check('frozen_imported_tasks_match', all(json.loads(row[2])==imported[json.loads(row[2])['review_id']] for row in rows if row[1]==pid))
    check('no_clinical_reviews_created',connection.execute('select count(*) from task_completion').fetchone()[0]==0)
    check('no_clinical_drafts_created',connection.execute('select count(*) from tasks_annotationdraft').fetchone()[0]==0)
source = json.loads((ROOT / 'validation/DATASET_CHECK.json').read_text())
check('original_source_files_unchanged', all(hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
      for path, digest in source['source_file_hashes'].items()))
report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'passed': all(checks.values()),
          'total_checks': len(checks), 'checks': checks, 'project_id': pid,
          'cases': 158, 'complete_answers': expected_answers, 'batch_sizes': [10] * 15 + [8],
          'clinical_reference_status': 'awaiting confirmation'}
(ROOT / 'validation/TEN_CASE_GROUPS_CHECK.json').write_text(json.dumps(report, indent=2))
print(json.dumps({'passed': report['passed'], 'checks': len(checks), 'batch_sizes': report['batch_sizes']}))
