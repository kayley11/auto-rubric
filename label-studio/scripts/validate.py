"""Exercise native Label Studio APIs on a separate database, not clinician data."""
import csv
import gzip
import io
import json
import os
import shutil
import sqlite3
import sys
import uuid
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET

from runtime import ROOT
qa=ROOT/'.runtime/qa_validation'
qa.mkdir(parents=True,exist_ok=True)
source=ROOT/'.runtime/label_studio/label_studio.sqlite3'
target=qa/'label_studio.sqlite3'
with sqlite3.connect(source) as a,sqlite3.connect(target) as b:
    a.backup(b)
os.environ['LABEL_STUDIO_BASE_DATA_DIR']=str(qa)
os.environ['DATABASE_NAME']=str(target)
from runtime import setup
setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from core.current_request import CurrentContext
from tasks.models import Annotation,Task
from projects.models import Project
from organizations.models import Organization

checks={}
def check(name,value):
    checks[name]=bool(value)
    if not value:
        raise AssertionError(name)

credentials=json.loads((ROOT/'.runtime/local_accounts.json').read_text())
password=credentials['clinician']['password']
User=get_user_model()
first=User.objects.get(email='clinician@autorubric.local')
other=User.objects.filter(email='validation_second@autorubric.local').first()
if not other:
    other=User.objects.create_user(email='validation_second@autorubric.local',password=password)
    other.active_organization=first.active_organization;other.save(update_fields=['active_organization'])
    first.active_organization.add_user(other)

def client_for(user):
    c=Client()
    response=c.post('/user/login/?next=/autorubric/',{'email':user.email,'password':password,'persist_session':'on'})
    check('native_login_'+str(user.id),response.status_code==302 and c.get('/autorubric/').status_code==200)
    return c

a=client_for(first);b=client_for(other)
pid=json.loads((ROOT/'config/case_batches.json').read_text())['project_id']
tasks=list(Task.objects.filter(project_id=pid).order_by('id'))
tid=tasks[0].id
check('all_saved_answers',len(tasks)==923)
check('all_cases_covered',len({t.data['case_id'] for t in Task.objects.filter(project_id=pid)})==158)
check('all_complete_answers',Task.objects.filter(project_id=pid).count()==923)
check('only_all_cases_active',list(Project.objects.values_list('id',flat=True))==[pid])
check('no_prefilled_annotations',Annotation.objects.count()==0)
check('no_predictions',all(t.predictions.count()==0 for t in Task.objects.all()))
root=ET.fromstring(Project.objects.get(pk=pid).label_config)
grade_fields={n.attrib['name']:n for n in root.iter('Choices') if n.attrib.get('name','').startswith('grade_')}
reason_fields={n.attrib['name']:n for n in root.iter('TextArea') if n.attrib.get('name','').startswith('reason_')}
rubric=json.loads((ROOT/'config/Full_Rubric_Frozen.json').read_text())
check('all_22_grades_and_reasons',len(grade_fields)==len(reason_fields)==22)
for item in rubric['criteria']:
    cid=item['id']
    expected=[str(s) for s in item['allowed_scores']]+['N/A','Indeterminate']
    check('legal_anchors_'+cid,[x.attrib['value'] for x in grade_fields['grade_'+cid].findall('Choice')]==expected)
check('anonymous_cannot_read',Client().get(f'/api/tasks/{tid}/').status_code in [401,403])
payload=a.get(f'/api/tasks/{tid}/').json()
check('task_api_available','data' in payload)
check('blind_payload',not(set(payload['data'])&{'model','model_id','answer_model','scores','grades','reference','requirements','judge','source_record'}))
check('predictions_empty',not payload.get('predictions'))
partial=[{'id':'p1','from_name':'grade_D1','to_name':'answer','type':'choices','value':{'choices':['5']}}]
response=a.post(f'/api/tasks/{tid}/annotations/',{'result':partial},content_type='application/json')
check('partial_submission_rejected',response.status_code==400)
draft=a.post(f'/api/tasks/{tid}/drafts',{'result':partial,'lead_time':1},content_type='application/json')
check('partial_draft_saved',draft.status_code==201)
check('draft_restored',len(a.get(f'/api/tasks/{tid}/').json().get('drafts',[]))==1)
check('other_reviewer_cannot_read_draft',not b.get(f'/api/tasks/{tid}/').json().get('drafts'))

results=[]
for item in rubric['criteria']:
    cid=item['id'];grade=str(item['allowed_scores'][-1])
    if cid=='D5c':grade='Indeterminate'
    if cid=='D6c':grade='N/A'
    results += [
        {'id':uuid.uuid4().hex[:10],'from_name':'grade_'+cid,'to_name':'answer','type':'choices','value':{'choices':[grade]}},
        {'id':uuid.uuid4().hex[:10],'from_name':'reason_'+cid,'to_name':'answer','type':'textarea','value':{'text':['TECHNICAL VALIDATION ONLY. Synthetic entry testing persistence, reasons and legal labels; this is not a clinician judgement.']}}]
results += [
    {'id':'prior','from_name':'prior_exposure','to_name':'answer','type':'choices','value':{'choices':['No prior exposure to scores or model identity']}},
    {'id':'help','from_name':'assistance','to_name':'answer','type':'choices','value':{'choices':['Unaided clinical review']}},
    {'id':'rule','from_name':'clarification_D5c','to_name':'answer','type':'choices','value':{'choices':['Rule or essential requirement needs confirmation']}}]
text=tasks[0].data['answer_text']
end=min(45,len(text))
results.append({'id':'evidence_01','from_name':'answer_evidence','to_name':'answer','type':'labels','value':{'start':0,'end':end,'text':text[:end],'labels':['D1']}})
bad=deepcopy(results)
next(x for x in bad if x['from_name']=='grade_D4a')['value']['choices']=['4']
check('unanchored_grade_rejected',a.post(f'/api/tasks/{tid}/annotations/',{'result':bad},content_type='application/json').status_code==400)
bad=deepcopy(results)
bad=[x for x in bad if x['from_name']!='reason_D6c']
check('na_without_reason_rejected',a.post(f'/api/tasks/{tid}/annotations/',{'result':bad},content_type='application/json').status_code==400)
bad=deepcopy(results);bad[-1]['value']['text']='A fabricated evidence quote'
check('incorrect_evidence_quote_rejected',a.post(f'/api/tasks/{tid}/annotations/',{'result':bad},content_type='application/json').status_code==400)
response=a.post(f'/api/tasks/{tid}/annotations/',{'result':results},content_type='application/json')
if response.status_code!=201:print('SUBMIT_ERROR',response.status_code,response.content[:1500])
check('complete_review_submitted',response.status_code==201)
annotation=response.json();aid=annotation['id']
check('other_reviewer_annotation_list_empty',b.get(f'/api/tasks/{tid}/annotations/').json()==[])
check('other_reviewer_task_annotations_empty',not b.get(f'/api/tasks/{tid}/').json().get('annotations'))
dm=b.get(f'/api/tasks?project={pid}&page_size=30')
check('data_manager_does_not_expose_other_reasons',b'TECHNICAL VALIDATION ONLY' not in dm.content)
check('other_reviewer_cannot_get_annotation',b.get(f'/api/annotations/{aid}/').status_code in [403,404])
check('other_reviewer_cannot_edit_annotation',b.patch(f'/api/annotations/{aid}/',{'result':results},content_type='application/json').status_code in [403,404])
check('own_annotation_reopens',len(a.get(f'/api/tasks/{tid}/').json().get('annotations',[]))==1)
check('frozen_task_edit_rejected',a.patch(f'/api/tasks/{tid}/',{'data':{'answer_text':'changed'}},content_type='application/json').status_code==403)
check('reviewer_project_edit_rejected',a.patch(f'/api/projects/{pid}/',{'title':'changed'},content_type='application/json').status_code==403)
csv_response=a.get(f'/autorubric/export.csv?project={pid}')
rows=list(csv.DictReader(io.StringIO(csv_response.content.decode('utf-8-sig'))))
check('csv_has_all_item_positions',len(rows)==len(tasks)*22)
check('csv_has_22_scored_or_status_rows',sum(r['assessment_status']!='awaiting_review' for r in rows)==22)
check('unreviewed_scores_stay_blank',all(r['score']=='' for r in rows if r['assessment_status']=='awaiting_review'))
check('na_and_indeterminate_not_zero',all(r['score']=='' for r in rows if r['assessment_status'] in ['not_applicable','indeterminate']))
evidence=json.loads(next(r['evidence_json'] for r in rows if r['item_id']=='D1' and r['annotation_id']))
registry=json.loads((ROOT/'researcher_only/answer_registry.json').read_text())
source_record=registry[tasks[0].data['review_id']]
if 'raw_fields' not in source_record:
    with gzip.open(ROOT/'researcher_only'/source_record['record_file'],'rt',encoding='utf-8') as f:
        source_record=json.load(f)
span=evidence[0]
raw=source_record['raw_fields']['answer_text'].encode('utf-16-le')[span['raw_start']*2:span['raw_end']*2].decode('utf-16-le')
check('evidence_roundtrip_to_original',raw==span['raw_quote'] and span['display_quote']==text[:end])
check('all_statuses_awaiting_confirmation',all(r['clinical_reference_status']=='awaiting confirmation' for r in rows))
check('rule_clarification_exported',next(r for r in rows if r['item_id']=='D5c' and r['annotation_id'])['rule_clarification']=='True')
raw_export=a.get(f'/autorubric/export.json?project={pid}').json()
check('raw_json_contains_own_review',sum(len(t['annotations']) for t in raw_export['tasks'])==1)
check('other_user_export_has_no_own_review',not any(t['annotations'] for t in b.get(f'/autorubric/export.json?project={pid}').json()['tasks']))
current=next(t for t in tasks if t.data['case_id']=='N05' and all(f'Request {i}' in t.data['dialogue_text'] for i in range(1,6)))
check('n05_all_five_actual_requests',all(f'Request {i}' in current.data['dialogue_text'] for i in range(1,6)))
check('clinical_reference_not_promoted',not annotation.get('ground_truth'))
history=list((qa/'review_history').glob('*.json'))
check('append_only_review_history_written',len(history)>=1)
CurrentContext.set_user(None)
with sqlite3.connect(source) as db:
    count=db.execute('SELECT COUNT(*) FROM task_completion').fetchone()[0]
check('real_review_database_unchanged',count==0)
check('csrf_protection_enabled','core.middleware.DisableCSRF' not in settings.MIDDLEWARE)
result={'passed':all(checks.values()),'checks':checks,'total_checks':len(checks),'qa_database':str(target),'production_annotations':count,'technical_results_are_synthetic':True,'clinical_reference_status':'awaiting confirmation'}
(ROOT/'validation/API_VALIDATION.json').write_text(json.dumps(result,indent=2)+'\n')
(qa/'synthetic_export.csv').write_bytes(csv_response.content)
(qa/'synthetic_export.json').write_text(json.dumps(raw_export,indent=2)+'\n')
print(json.dumps({'passed':result['passed'],'checks':len(checks),'production_annotations':count},indent=2))
