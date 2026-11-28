"""Check recovery provenance, blinding and preservation without API calls."""
from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'bmj_bn58_bn80_all_models_20261122'
BASE = ROOT.parents[2]
LS = BASE / 'LabelStudio_Clinician_Review'
sys.path.insert(0, str(SOURCE))
import google_gemma
from dotenv import dotenv_values


def read(path):
    return json.loads(Path(path).read_text())


checks = {}


def check(name, value):
    checks[name] = bool(value)
    assert value, name


original_request = read(SOURCE / 'requests/generation/BN60__gemma4-google.json')
request = read(ROOT / 'requests/generation/BN60__gemma4-google.json')
check('original_generation_request_exact', request == original_request)
answer = read(ROOT / 'answers/BN60__gemma4-google.json')
call = read(ROOT / answer['call_file'])
check('actual_native_payload_exact', call['request'] == google_gemma.make_request(request['messages'], 8192))
check('requested_model_returned', answer['provider_model'] == 'gemma-4-31b-it')
check('provider_finished_stop', call['response']['candidates'][0]['finishReason'] == 'STOP')
check('answer_text_exact', google_gemma.final_text(call['response']) == answer['final_answer'])
check('word_limit_met', answer['word_count']['words'] == 465 and answer['word_count']['within_range'])
check('five_sections_present', all(label in answer['final_answer'] for label in [
    'Problem Representation', 'Prioritised Explanations', 'Timeline and Evidence Limits',
    'Information to Obtain', 'Priorities and Next Decisions']))

packet = read(ROOT / 'BN60_CURRENT_PACKET.json')
old = read(ROOT / 'before/arena/bmj-week-results/BN60.json')
model = next(m for m in packet['models'] if m['id'] == 'gemma4-google')
check('new_model_text_exact', model['answer'] == answer['final_answer'])
check('case_and_task_unchanged', all(packet[k] == old[k] for k in ['initial_facts', 'task', 'decision_point']))
check('other_five_model_outputs_unchanged', [m for m in packet['models'] if m['id'] != model['id']]
      == [m for m in old['models'] if m['id'] != model['id']])
check('twenty_two_new_item_records', len(model['scores']) == len({s['item'] for s in model['scores']}) == 22)
for phase in ['main', 'd5c']:
    grade_request = read(ROOT / f'requests/grading/BN60__gemma4-google__{phase}.json')
    body = json.loads(grade_request['messages'][1]['content'])
    check('judge_target_exact_' + phase, body['TARGET_RECORD']['final_answer_unchanged'] == answer['final_answer'])
    check('judge_identity_withheld_' + phase, not (set(body) & {'answer_model', 'source', 'previous_scores', 'cohort'}))
check('pending_clinical_status_retained', packet['clinical_status'] == packet['requirements_status'] == 'awaiting confirmation')

for label, public in [('arena', BASE / 'auto rubric/arena/public'), ('public-site', BASE / 'auto-rubric-public/public')]:
    check('active_packet_' + label, read(public / 'bmj-week-results/BN60.json') == packet)
    check('old_packet_preserved_' + label,
          read(public / 'bmj-week-results/history/BN60-before-gemma-retry-20261128.json') == old)
    before_index = read(ROOT / 'before' / label / 'cases/index.json')
    after_index = read(public / 'cases/index.json')
    check('other_case_index_entries_unchanged_' + label,
          [c for c in before_index['cases'] if c['id'] != 'BN60'] == [c for c in after_index['cases'] if c['id'] != 'BN60'])
    check('bn60_complete_' + label, next(c for c in after_index['cases'] if c['id'] == 'BN60')['evaluation_status'] == 'complete')

integration = read(ROOT / 'INTEGRATION_RESULT.json')
review_id = integration['labelstudio']['review_id']
with sqlite3.connect(ROOT / 'before/labelstudio/database.sqlite3') as before, \
     sqlite3.connect(LS / '.runtime/label_studio/label_studio.sqlite3') as after:
    old_tasks = before.execute('select id,project_id,data from task order by id').fetchall()
    new_tasks = after.execute('select id,project_id,data from task order by id').fetchall()
    check('all_previous_tasks_exact', new_tasks[:len(old_tasks)] == old_tasks)
    check('one_new_task_appended', len(new_tasks) == len(old_tasks) + 1)
    added = new_tasks[-1]
    data = json.loads(added[2])
    check('new_task_in_active_project', added[1] == 2 and data['review_id'] == review_id)
    check('new_review_has_no_scores_or_identity', not (set(data) & {'scores', 'judge', 'model', 'model_id', 'reference', 'requirements'}))
    check('human_annotations_unchanged', before.execute('select * from task_completion').fetchall()
          == after.execute('select * from task_completion').fetchall())
    check('human_drafts_unchanged', before.execute('select * from tasks_annotationdraft').fetchall()
          == after.execute('select * from tasks_annotationdraft').fetchall())
    check('account_passwords_unchanged', before.execute('select id,email,password from htx_user order by id').fetchall()
          == after.execute('select id,email,password from htx_user order by id').fetchall())
batch = read(LS / 'config/case_batches.json')
check('case_batches_preserved', [b['case_count'] for b in batch['batches']] == [10] * 15 + [8])
check('batch09_now_sixty_answers', next(b for b in batch['batches'] if b['id'] == '09')['answer_count'] == 60)
check('923_complete_answers', batch['answer_count'] == 923)
registry = read(LS / 'researcher_only/answer_registry.json')
check('old_fragment_mapping_retained', '[LOCAL_REVIEW_ID]' in registry and review_id in registry)
check('all_group_checks_passed', read(LS / 'validation/TEN_CASE_GROUPS_CHECK.json')['passed'])

environment = dotenv_values(BASE / 'auto rubric/.env')
secrets = [v for k, v in environment.items() if v and len(v) > 12 and any(marker in k for marker in ['KEY', 'TOKEN', 'PASSWORD', 'SECRET'])]
files = [p for p in ROOT.rglob('*') if p.is_file() and p.suffix in ['.json', '.md', '.csv', '.log', '.py']]
leaks = [str(p.relative_to(ROOT)) for p in files if any(secret in p.read_text(errors='ignore') for secret in secrets)]
check('no_provider_credentials_in_saved_text', not leaks)
status_counts = dict(Counter(s['status'] for s in model['scores']))
report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'passed': all(checks.values()),
          'checks': checks, 'total_checks': len(checks), 'new_answer_words': 465,
          'item_status_counts': status_counts, 'labelstudio': integration['labelstudio'],
          'known_output_issue': 'Duplicated opening passage preserved exactly.',
          'known_judge_issue': 'D1 supplied quote matches the case input rather than the candidate answer; original grade retained with its source flag.',
          'clinical_reference_status': 'awaiting confirmation', 'paid_fallback': False}
(ROOT / 'VALIDATION.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({k: report[k] for k in ['passed', 'total_checks', 'new_answer_words', 'item_status_counts', 'labelstudio']}))
