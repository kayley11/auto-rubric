"""Integration checks on a separate native Label Studio database."""
import csv
import io
import json
import os
import re
import sqlite3
import uuid
from copy import deepcopy
from pathlib import Path

from runtime import ROOT

qa = ROOT / '.runtime/clinician_ux_validation'
qa.mkdir(parents=True, exist_ok=True)
source = ROOT / '.runtime/label_studio/label_studio.sqlite3'
target = qa / 'label_studio.sqlite3'
with sqlite3.connect(source) as a, sqlite3.connect(target) as b:
    a.backup(b)
os.environ.update(LABEL_STUDIO_BASE_DATA_DIR=str(qa), DATABASE_NAME=str(target), AUTORUBRIC_REVIEW_QA='1')
from runtime import setup
setup()
from django.contrib.auth import get_user_model
from django.test import Client
from core.current_request import CurrentContext
from tasks.models import Annotation, AnnotationDraft, Task
from review_bridge.clinician import ordered_tasks, rubric

checks = {}
def check(name, value):
    checks[name] = bool(value)
    if not value:
        raise AssertionError(name)

credentials = json.loads((ROOT / '.runtime/local_accounts.json').read_text())
password = credentials['clinician']['password']
User = get_user_model()
first = User.objects.get(email='clinician@autorubric.local')
other, created = User.objects.get_or_create(email='ux_other@autorubric.local', defaults={'active_organization': first.active_organization})
if created:
    other.set_password(password); other.save(); first.active_organization.add_user(other)
def client_for(user):
    c = Client()
    login = c.post('/user/login/?next=/autorubric/', {'email': user.email, 'password': password, 'persist_session': 'on'})
    check('login_' + str(user.id), login.status_code == 302)
    return c
a = client_for(first); b = client_for(other)
task = ordered_tasks('01')[0]
url = f'/autorubric/api/review/{task.id}/'
def state(c=a): return c.get(url + 'draft/').json()
def send(operation, result, revision, **extra):
    return a.post(url + operation + '/', {'result': result, 'revision': revision, **extra}, content_type='application/json')

check('anonymous_draft_api_401', Client().get(url + 'draft/').status_code == 401)
check('anonymous_page_requires_sign_in', Client().get(f'/autorubric/review/{task.id}/').status_code == 302)
page = a.get(f'/autorubric/review/{task.id}/?batch=01')
check('focused_page_available', page.status_code == 200)
boot = json.loads(re.search(r'<script id="review-boot" type="application/json">(.*?)</script>', page.content.decode(), re.S)[1])
check('all_22_frozen_items', len(boot['rubric']['criteria']) == 22)
check('blind_material_fields', not set(boot['data']) & {'model', 'model_id', 'scores', 'grades', 'reference', 'requirements', 'judge', 'source_record'})
check('confirmation_status_retained', boot['clinical_reference_status'] == 'awaiting confirmation')
check('no_native_admin_panels', b'Compare All' not in page.content and b'Prediction score' not in page.content)
check('explicit_autosave_and_next_controls', all(x in page.content for x in [b'save-status', b'22 rubric items', b'Submit &amp; next answer']))
check('asset_js_available', a.get('/autorubric/assets/clinician-review.js').status_code == 200)
check('asset_css_available', a.get('/autorubric/assets/clinician-review.css').status_code == 200)
check('unknown_asset_rejected', a.get('/autorubric/assets/local_accounts.json').status_code == 404)
before_tasks = dict(Task.objects.values_list('id', 'data'))
initial = state()
partial = [
    {'id':'g1', 'from_name':'grade_D1','to_name':'answer','type':'choices','value':{'choices':['5']}},
    {'id':'r1', 'from_name':'reason_D1','to_name':'answer','type':'textarea','value':{'text':['TECHNICAL UX VALIDATION ONLY. Typed reason\nUnicode: μmol/L; not a clinician judgement.']}}]
saved = send('draft', partial, initial['revision'])
check('partial_draft_saved', saved.status_code == 200)
saved = saved.json()
check('one_completed_item', saved['complete_count'] == 1)
restored = state()
check('reason_restores_exactly', restored['result'] == partial)
check('draft_status_restored', restored['source'] == 'draft')
check('own_draft_only', state(b)['result'] == [] and state(b)['source'] == 'blank')
home = a.get('/autorubric/')
check('resume_draft_entry', b'Resume my draft' in home.content)
library = a.get('/autorubric/cases/?batch=01')
check('draft_badge', b'\xc2\xb7 Draft' in library.content)
stale = send('draft', partial, initial['revision'])
check('stale_write_conflict', stale.status_code == 409 and stale.json().get('conflict'))
check('stale_write_keeps_reason', state()['result'] == partial)
invalid = deepcopy(partial);invalid[0]['value']['choices']=['6']
check('illegal_grade_rejected', send('draft', invalid, restored['revision']).status_code == 400)
invalid = deepcopy(partial);invalid.append(invalid[0])
check('duplicate_grade_rejected', send('draft', invalid, restored['revision']).status_code == 400)
invalid = deepcopy(partial);invalid[0]['to_name']='dialogue'
check('wrong_target_rejected', send('draft', invalid, restored['revision']).status_code == 400)
check('partial_cannot_submit', send('submit', partial, restored['revision'], submission_id=str(uuid.uuid4())).status_code == 400)
check('partial_not_a_submitted_review', not Annotation.objects.filter(task=task,completed_by=first).exists())
guard = Client(enforce_csrf_checks=True); guard.cookies = a.cookies
check('csrf_required', guard.post(url+'draft/', {'result':partial,'revision':restored['revision']},content_type='application/json').status_code == 403)
check('csrf_token_works', guard.post(url+'draft/', {'result':partial,'revision':restored['revision']},content_type='application/json', HTTP_X_CSRFTOKEN=boot['csrf']).status_code == 200)

full = []
for c in rubric()['criteria']:
    cid=c['id']; grade='N/A' if cid=='D6c' else 'Indeterminate' if cid=='D5c' else '3'
    full += [
        {'id':'g'+cid,'from_name':'grade_'+cid,'to_name':'answer','type':'choices','value':{'choices':[grade]}},
        {'id':'r'+cid,'from_name':'reason_'+cid,'to_name':'answer','type':'textarea','value':{'text':['TECHNICAL UX VALIDATION ONLY. Synthetic reason; exclude from clinician analysis.']}}]
full += [
    {'id':'prior','from_name':'prior_exposure','to_name':'answer','type':'choices','value':{'choices':['Previously saw scores or model identity']}},
    {'id':'help','from_name':'assistance','to_name':'answer','type':'choices','value':{'choices':['Used AI assistance; describe in overall notes']}},
    {'id':'note','from_name':'overall_notes','to_name':'answer','type':'textarea','value':{'text':['TECHNICAL UX VALIDATION ONLY. Automated API and UI integration checks.']}},
    {'id':'rule','from_name':'clarification_D5c','to_name':'answer','type':'choices','value':{'choices':['Rule or essential requirement needs confirmation']}}]
quote=task.data['answer_text'][:55];end=len(quote.encode('utf-16-le'))//2
full += [{'id':'evidence','from_name':'answer_evidence','to_name':'answer','type':'labels','value':{'start':0,'end':end,'text':quote,'labels':['D1']}}]
bad=deepcopy(full);bad[-1]['value']['text']='A fabricated quote'
check('inexact_quote_rejected', send('draft', bad, state()['revision']).status_code == 400)
bad=deepcopy(full);next(r for r in bad if r['from_name']=='grade_D4a')['value']['choices']=['4']
check('restricted_anchors_retained', send('draft', bad, state()['revision']).status_code == 400)
saved=send('draft',full,state()['revision']).json()
check('all_22_complete', saved['complete_count']==22)
submission_id=str(uuid.uuid4())
submit=send('submit',full,saved['revision'],submission_id=submission_id)
check('full_review_submits',submit.status_code==200)
submitted=submit.json()
check('submitted_status',submitted['source']=='submitted')
check('next_answer_is_same_batch',submitted['next_url'] and submitted['next_url'].startswith('/autorubric/review/') and submitted['next_url'].endswith('?batch=01'))
check('draft_no_longer_resume_after_submit',b'Resume my draft' not in a.get('/autorubric/').content)
check('reviewed_badge',b'\xc2\xb7 Reviewed' in a.get('/autorubric/cases/?batch=01').content)
check('other_reviewer_cannot_see_submitted_result',state(b)['result']==[])
annotation=Annotation.objects.get(unique_id=submission_id)
original_result=deepcopy(annotation.result)
check('not_promoted_to_gold',not annotation.ground_truth)
retry=send('submit',full,saved['revision'],submission_id=submission_id)
check('submit_retry_idempotent',retry.status_code==200 and Annotation.objects.filter(task=task,completed_by=first).count()==1)

revised=deepcopy(full);next(r for r in revised if r['from_name']=='grade_D1')['value']['choices']=['4']
edit=send('draft',revised,state()['revision'])
check('edit_becomes_draft',edit.status_code==200 and edit.json()['source']=='draft')
resubmit=send('submit',revised,edit.json()['revision'],submission_id=str(uuid.uuid4()))
check('revision_submits',resubmit.status_code==200)
annotation.refresh_from_db()
check('old_submitted_scores_unchanged',annotation.result==original_result)
check('revision_appended',Annotation.objects.filter(task=task,completed_by=first).count()==2)
check('revision_linked_to_old',Annotation.objects.filter(task=task,parent_annotation=annotation,completed_by=first).exists())
check('task_materials_unchanged',dict(Task.objects.values_list('id','data'))==before_tasks)
rows=list(csv.DictReader(io.StringIO(a.get('/autorubric/export.csv?batch=01').content.decode('utf-8-sig'))))
scored=[r for r in rows if r['annotation_id']]
check('both_versions_export',len(scored)==44)
check('reasons_export',all('TECHNICAL UX VALIDATION ONLY' in r['reason'] for r in scored))
check('evidence_export',any(json.loads(r['evidence_json']) for r in scored if r['item_id']=='D1'))
check('na_and_indeterminate_not_zero',all(r['score']=='' for r in scored if r['assessment_status'] in ['not_applicable','indeterminate']))
check('all_export_pending_confirmation',all(r['clinical_reference_status']=='awaiting confirmation' for r in rows))
with sqlite3.connect(source) as db:
    real_annotations=db.execute('select count(*) from task_completion').fetchone()[0]
check('original_database_unchanged',real_annotations==0)
CurrentContext.set_user(None)
report={'passed':all(checks.values()),'checks':checks,'total_checks':len(checks),
        'source_annotations':real_annotations,'technical_ratings_are_synthetic':True,
        'clinical_reference_status':'awaiting confirmation'}
out=ROOT/'validation/clinician-ux-20261128';out.mkdir(parents=True,exist_ok=True)
(out/'API_CHECKS.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'passed':report['passed'],'checks':len(checks),'source_annotations':real_annotations},indent=2))
