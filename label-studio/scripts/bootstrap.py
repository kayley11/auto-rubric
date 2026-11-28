"""Idempotently create local projects without overwriting tasks or human reviews."""
import hashlib
import json
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from runtime import ROOT, setup
setup()

from django.core.management import call_command
from django.db import transaction
from django.contrib.auth import get_user_model
from organizations.models import Organization
from projects.models import Project
from tasks.models import Task, Annotation

call_command('migrate',verbosity=0,interactive=False)

credentials_path=ROOT/'.runtime/local_accounts.json'
if credentials_path.exists():
    credentials=json.loads(credentials_path.read_text())
else:
    credentials={role:{'email':email,'password':secrets.token_urlsafe(28)} for role,email in [('researcher','researcher@autorubric.local'),('clinician','clinician@autorubric.local')]}
    credentials_path.write_text(json.dumps(credentials,indent=2)+'\n')
    credentials_path.chmod(0o600)
User=get_user_model()
users={}
for role,record in credentials.items():
    user=User.objects.filter(email=record['email']).first()
    if not user:
        user=User.objects.create_user(email=record['email'],password=record['password'],is_staff=role=='researcher',is_superuser=role=='researcher',first_name='Researcher' if role=='researcher' else 'Local clinician')
    users[role]=user
organization=Organization.objects.filter(created_by=users['researcher']).first()
if not organization:
    organization=Organization.create_organization(created_by=users['researcher'],title='AutoRubric · Local independent review')
for user in users.values():
    organization.add_user(user)
    if user.active_organization_id!=organization.id:
        user.active_organization=organization;user.save(update_fields=['active_organization'])

config=(ROOT/'config/independent_review.xml').read_text()
Project.validate_label_config(config)
definitions=[
    ('all_complete','AutoRubric · All cases','Complete library','All saved cases and complete answers, organised into batches of ten cases.'),
]
previous_file=ROOT/'validation/PROJECTS.json'
previous=json.loads(previous_file.read_text()) if previous_file.exists() else {'projects':[]}

manifest=[]
for key,title,purpose,description in definitions:
    data=json.loads((ROOT/'data'/f'{key}.json').read_text())
    prior=next((p for p in previous['projects'] if p['key']==key), None)
    project=Project.all_objects.filter(organization=organization,pk=prior['id']).first() if prior else Project.objects.filter(organization=organization,title=title).first()
    if project:
        if project.label_config!=config:
            def signature(value):
                tree=ET.fromstring(value)
                return sorted((n.tag,tuple(sorted(n.attrib.items())),tuple(x.attrib.get('value','') for x in n)) for n in tree.iter() if n.tag in {'Choices','TextArea','Labels'})
            if signature(project.label_config)!=signature(config):
                raise RuntimeError('Scoring controls changed. Preserve the project and create a newly versioned project.')
            if project.annotations.exists() or project.tasks.filter(drafts__isnull=False).exists():
                raise RuntimeError('Preserve existing reviews before changing the interface layout.')
            history=ROOT/'researcher_only/interface_history';history.mkdir(exist_ok=True)
            (history/f'project_{project.id}_before_reading_layout.xml').write_text(project.label_config)
            project.label_config=config;project.save(update_fields=['label_config'])
    else:
        project=Project.objects.create(title=title,description=description,label_config=config,organization=organization,created_by=users['researcher'],
            show_instruction=True,expert_instruction='<p>Independent clinical review. Complete all 22 item judgements and reasons. Clinical references and case requirements remain <strong>awaiting confirmation</strong>. The displayed answer and original task are frozen.</p>',
            show_collab_predictions=False,show_annotation_history=False,show_ground_truth_first=False,evaluate_predictions_automatically=False,enable_empty_annotation=False,show_skip_button=True)
    existing={t.data.get('review_id'):t for t in project.tasks.all()}
    pending=[]
    for row in data:
        identifier=row['data']['review_id']
        if identifier in existing:
            assert existing[identifier].data==row['data'],'An existing frozen task changed; create a new version instead.'
        else:
            pending.append(Task(project=project,data=row['data']))
    if pending:
        Task.objects.bulk_create(pending,batch_size=100)
    if not project.summary.all_data_columns:
        project.summary.update_data_columns(project.tasks.all())
    elif pending:
        project.summary.update_data_columns(pending)
    first=project.tasks.order_by('id').first()
    manifest.append({'key':key,'id':project.id,'title':title,'purpose':purpose,'description':description,'task_count':project.tasks.count(),'first_task_id':first.id if first else None})
manifest += [p for p in previous['projects'] if p.get('archived') and p['key']!='all_complete']
record={'created_at':datetime.now(timezone.utc).isoformat(),'projects':manifest,'review_account_id':users['clinician'].id,'researcher_account_id':users['researcher'].id,'clinical_reference_status':'awaiting confirmation','paid_services_opened':False}
(ROOT/'validation/PROJECTS.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps({'projects':[{'id':p['id'],'tasks':p['task_count']} for p in manifest],'existing_reviews_preserved':True,'new_credentials_saved_privately':str(credentials_path)},indent=2))


from configure_batches import configure
configure()
