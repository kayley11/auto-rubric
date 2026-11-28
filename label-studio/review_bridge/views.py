import csv
import io
import json
import secrets
import time
import os
import hashlib
import gzip
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from users.functions.common import login
from django.http import FileResponse, HttpResponse, JsonResponse, HttpResponseRedirect
from django.middleware.csrf import get_token
from django.utils.html import escape
from .library import home, case_library
from .batches import selection


def load(name):
    return json.loads((settings.AUTORUBRIC_REVIEW_ROOT / name).read_text())


def local_health(request):
    return JsonResponse({'app':'autorubric_labelstudio_local','pid':os.getpid(),
                         'instance':hashlib.sha256(str(settings.AUTORUBRIC_REVIEW_ROOT).encode()).hexdigest()[:16],
                         'case_count':158,'rubric_items':22})




def local_open(request, token):
    """One-use, ten-minute launch link for the dedicated local clinician account."""
    p=settings.AUTORUBRIC_REVIEW_ROOT/'.runtime/preview_link.json'
    if request.META.get('REMOTE_ADDR') not in {'127.0.0.1','::1'} or not p.exists():
        return HttpResponse('This local preview link is unavailable.',status=403)
    value=json.loads(p.read_text())
    if value.get('used') or time.time()>value['expires_at'] or not secrets.compare_digest(token,value['token']):
        return HttpResponse('This preview link has expired. Sign in with your local account.',status=403)
    user=get_user_model().objects.get(email='clinician@autorubric.local')
    value['used']=True;p.write_text(json.dumps(value))
    login(request,user,backend='django.contrib.auth.backends.ModelBackend')
    return HttpResponseRedirect('/autorubric/')


def csrf_script(request):
    token=json.dumps(get_token(request))
    script=r'''(()=>{
      const token=TOKEN;
      const safe=m=>/^(GET|HEAD|OPTIONS|TRACE)$/i.test(m||'GET');
      const same=u=>{try{return new URL(u,location.href).origin===location.origin}catch{return false}};
      const originalFetch=window.fetch;
      window.fetch=function(input,init){
        init=init?{...init}:{};
        const url=typeof input==='string'?input:input.url;
        const method=init.method||(input&&input.method)||'GET';
        if(same(url)&&!safe(method)){
          const headers=new Headers(init.headers||(input&&input.headers)||{});
          headers.set('X-CSRFToken',token);init.headers=headers;
        }
        return originalFetch.call(this,input,init);
      };
      const open=XMLHttpRequest.prototype.open,send=XMLHttpRequest.prototype.send,set=XMLHttpRequest.prototype.setRequestHeader;
      XMLHttpRequest.prototype.open=function(method,url,...rest){this._arCsrf=same(url)&&!safe(method);this._arCsrfSet=false;return open.call(this,method,url,...rest)};
      XMLHttpRequest.prototype.setRequestHeader=function(name,value){if(this._arCsrf&&name.toLowerCase()==='x-csrftoken'){value=token;this._arCsrfSet=true}return set.call(this,name,value)};
      XMLHttpRequest.prototype.send=function(...args){if(this._arCsrf&&!this._arCsrfSet)set.call(this,'X-CSRFToken',token);return send.apply(this,args)};
    })();'''.replace('TOKEN',token,1)
    response=HttpResponse(script,content_type='application/javascript')
    response['Cache-Control']='no-store'
    return response


def raw_span(record, source, start, end):
    if 'display_projection' not in record:
        with gzip.open(settings.AUTORUBRIC_REVIEW_ROOT/'researcher_only'/record['record_file'],'rt',encoding='utf-8') as f:
            record=json.load(f)
    projection = record['display_projection'][source]
    positions = projection['positions'][start:end]
    positions = [p for p in positions if p['end'] > p['start']]
    if not positions:
        return {'raw_start':None,'raw_end':None,'raw_quote':''}
    a,b = positions[0]['start'],positions[-1]['end']
    raw = record['raw_fields'][source].encode('utf-16-le')[a*2:b*2].decode('utf-16-le')
    return {'raw_start':a,'raw_end':b,'raw_quote':raw}


def reviews(request):
    from tasks.models import Task
    record, batch = selection(request)
    qs = Task.objects.filter(project_id=record['project_id']).select_related('project')
    if batch:
        qs = qs.filter(data__case_id__in=batch['case_ids'])
    out=[]
    for task in qs.order_by('project_id','id'):
        annotations=task.annotations.filter(completed_by=request.user,was_cancelled=False).order_by('updated_at','id')
        out.append({'id':task.id,'project':task.project_id,'data':task.data,
                    'annotations':[{'id':a.id,'completed_by':a.completed_by_id,'created_at':a.created_at.isoformat(),'updated_at':a.updated_at.isoformat(),'result':a.result,'ground_truth':False} for a in annotations]})
    return out




@login_required
def export_json(request):
    record, batch = selection(request)
    body={'format':'autorubric-labelstudio-independent-review-v1',
          'batch': batch['id'] if batch else None,
          'clinical_reference_status':'awaiting confirmation','tasks':reviews(request)}
    r=JsonResponse(body,json_dumps_params={'ensure_ascii':False,'indent':2})
    r['Content-Disposition']='attachment; filename="my_independent_reviews.json"'
    return r


@login_required
def export_csv(request):
    rubric=load('config/Full_Rubric_Frozen.json')
    registry=load('researcher_only/answer_registry.json')
    record, selected_batch = selection(request)
    batch_ids = {cid: b['id'] for b in record['batches'] for cid in b['case_ids']}
    fields=['case_id','review_id','project_id','batch_id','task_id','annotation_id','reviewer_id','rubric_version','item_id','item_name','score','assessment_status','reason','rule_clarification','prior_exposure','assistance','evidence_json','clinical_reference_status','saved_at']
    stream=io.StringIO();stream.write('\ufeff')
    writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
    for task in reviews(request):
        annotations=task['annotations'] or [None]
        for a in annotations:
            grouped=defaultdict(list)
            for result in a['result'] if a else []:
                grouped[result.get('from_name')].append(result)
            choices=lambda key:[v for row in grouped[key] for v in row.get('value',{}).get('choices',[])]
            for item in rubric['criteria']:
                cid=item['id'];grade=(choices('grade_'+cid) or [''])[0]
                reason='\n'.join(v for r in grouped['reason_'+cid] for v in r.get('value',{}).get('text',[]))
                evidence=[]
                for name,source in [('answer_evidence','answer_text'),('dialogue_evidence','dialogue_text')]:
                    for row in grouped[name]:
                        v=row.get('value',{})
                        if cid in v.get('labels',[]):
                            evidence.append({'source':source,'display_start':v['start'],'display_end':v['end'],'display_quote':v['text'],**raw_span(registry[task['data']['review_id']],source,v['start'],v['end'])})
                writer.writerow({'case_id':task['data']['case_id'],'review_id':task['data']['review_id'],'project_id':task['project'],'batch_id':batch_ids[task['data']['case_id']],'task_id':task['id'],'annotation_id':a['id'] if a else '',
                    'reviewer_id':request.user.id,'rubric_version':rubric['version'],'item_id':cid,'item_name':item['name'],'score':grade if grade.isdigit() else '',
                    'assessment_status':{'N/A':'not_applicable','Indeterminate':'indeterminate','':'awaiting_review'}.get(grade,'scored'),
                    'reason':reason,'rule_clarification':bool(choices('clarification_'+cid)),'prior_exposure':'; '.join(choices('prior_exposure')),'assistance':'; '.join(choices('assistance')),
                    'evidence_json':json.dumps(evidence,ensure_ascii=False),'clinical_reference_status':'awaiting confirmation','saved_at':a['updated_at'] if a else ''})
    r=HttpResponse(stream.getvalue(),content_type='text/csv; charset=utf-8')
    r['Content-Disposition']='attachment; filename="my_independent_reviews.csv"'
    return r


@login_required
def rubric_pdf(request):
    return FileResponse((settings.AUTORUBRIC_REVIEW_ROOT/'config/Full_Rubric_Overleaf_checked_20261127.pdf').open('rb'),content_type='application/pdf')
