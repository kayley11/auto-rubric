/* Native Label Studio results, with durable text drafts and a focused review UI. */
(() => {
  'use strict';
  const boot = JSON.parse(document.getElementById('review-boot').textContent);
  const criteria = boot.rubric.criteria;
  const hasInterview = /^Request \d+\s*$/m.test(boot.data.dialogue_text || '');
  const byId = Object.fromEntries(criteria.map(c => [c.id, c]));
  const $ = id => document.getElementById(id);
  const el = (tag, props = {}, ...children) => {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === 'className') node.className = value;
      else if (key === 'text') node.textContent = value;
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value);
    }
    for (const child of children.flat()) if (child != null) node.append(typeof child === 'string' ? document.createTextNode(child) : child);
    return node;
  };
  const clone = value => JSON.parse(JSON.stringify(value));
  const fields = {};
  const ids = {};
  let evidence = [], prior = '', assistance = '', notes = '';
  let active = criteria[0].id, tab = 'case', pendingPassage = null;
  let revision = boot.state.revision, sequence = 0, savedSequence = 0;
  let savePromise = null, timer = null, retryTimer = null, retries = 0;
  let conflict = false, submitting = false, submissionId = null;
  let lastSource = boot.state.source;
  const cacheKey = `autorubric.review.pending.v1:${boot.user_id}:${boot.task_id}:${boot.snapshot}`;
  const viewKey = cacheKey + ':view';
  const domainNames = {D1: 'Factual accuracy', D2: 'Reasoning', D3: 'Clinical reasoning', D4: 'Time', D5: 'Uncertainty and information', D6: 'Safety', D7: 'Communication'};
  const newId = () => crypto.randomUUID().replaceAll('-', '').slice(0, 12);
  function adopt(result) {
    for (const c of criteria) fields[c.id] = {grade: '', reason: '', clarification: false};
    evidence = []; prior = ''; assistance = ''; notes = '';
    for (const row of result || []) {
      const name = row.from_name || '', v = row.value || {};
      ids[name] = row.id || ids[name] || newId();
      const cid = name.split('_').slice(1).join('_');
      if (name.startsWith('grade_') && fields[cid]) fields[cid].grade = (v.choices || [])[0] || '';
      else if (name.startsWith('reason_') && fields[cid]) fields[cid].reason = (v.text || []).join('\n');
      else if (name.startsWith('clarification_') && fields[cid]) fields[cid].clarification = !!v.choices?.length;
      else if (name === 'prior_exposure') prior = (v.choices || [])[0] || '';
      else if (name === 'assistance') assistance = (v.choices || [])[0] || '';
      else if (name === 'overall_notes') notes = (v.text || []).join('\n');
      else if (['answer_evidence', 'dialogue_evidence'].includes(name)) evidence.push(clone(row));
    }
  }
  function row(name, type, value, target = 'answer') {
    ids[name] ||= newId();
    return {id: ids[name], from_name: name, to_name: target, type, value};
  }
  function results() {
    const out = [];
    for (const c of criteria) {
      const f = fields[c.id];
      if (f.grade) out.push(row(`grade_${c.id}`, 'choices', {choices: [f.grade]}));
      // Preserve whitespace while typing; completion validation checks nonblank text.
      if (f.reason !== '') out.push(row(`reason_${c.id}`, 'textarea', {text: [f.reason]}));
      if (f.clarification) out.push(row(`clarification_${c.id}`, 'choices', {choices: ['Rule or essential requirement needs confirmation']}));
    }
    if (prior) out.push(row('prior_exposure', 'choices', {choices: [prior]}));
    if (assistance) out.push(row('assistance', 'choices', {choices: [assistance]}));
    if (notes !== '') out.push(row('overall_notes', 'textarea', {text: [notes]}));
    return out.concat(clone(evidence));
  }
  function stable(value) {
    if (Array.isArray(value)) return value.map(stable);
    if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(k => [k, stable(value[k])]));
    return value;
  }
  function contentKey(rows) {
    return JSON.stringify(rows.map(r => stable({from_name:r.from_name,to_name:r.to_name,type:r.type,value:r.value})).sort((a,b) => JSON.stringify(a).localeCompare(JSON.stringify(b))));
  }
  function cache() {
    try { sessionStorage.setItem(cacheKey, JSON.stringify({revision, result:results(), active, tab, submissionId})); }
    catch (_) { /* The live text and server drafts still work when browser storage is disabled. */ }
  }
  function clearCache() { try {sessionStorage.removeItem(cacheKey);} catch (_) {} }
  function rememberView() { try {sessionStorage.setItem(viewKey, JSON.stringify({active,tab}));} catch (_) {} }
  function status(text, state = '') { $('save-status').textContent = text; $('save-status').dataset.state = state; }
  function timeText(iso) { return new Date(iso).toLocaleTimeString('en-GB', {hour:'2-digit',minute:'2-digit',second:'2-digit'}); }
  function showSaved(iso) { status(`${lastSource === 'submitted' ? 'Submitted' : 'Draft saved'}${iso ? ' · ' + timeText(iso) : ''}`, 'saved'); }
  function changed() {
    sequence++; submissionId = null; retries = 0;
    renderProgress(); cache();
    if (!$('validation-errors').hidden) showMissing(missingFields(), false);
    status('Unsaved changes', '');
    if (!conflict) {clearTimeout(timer);timer = setTimeout(() => saveNow(), 650);}
  }
  function complete(cid) { return !!fields[cid].grade && !!fields[cid].reason.trim(); }
  function renderProgress() {
    const count = criteria.filter(c => complete(c.id)).length;
    $('completion-label').textContent = `${count} / ${criteria.length} items complete`;
    $('review-progress').value = count;
    for (const c of criteria) {
      const button = $(`jump-${c.id}`);
      if (!button) continue;
      button.dataset.complete = String(complete(c.id));
      if (complete(c.id)) delete button.dataset.missing;
      button.setAttribute('aria-label', `${c.id} · ${c.name} · ${complete(c.id) ? 'complete' : 'incomplete'}`);
      button.title = `${c.id} · ${c.name} · ${complete(c.id) ? 'complete' : 'incomplete'}`;
      if (c.id === active) button.setAttribute('aria-current', 'step');
      else button.removeAttribute('aria-current');
    }
    $('declaration-count').textContent = `${Number(!!prior) + Number(!!assistance)} / 2 complete`;
  }
  function jump(cid, focus = true) {
    active = cid; pendingPassage = null;
    renderCriterion(); renderProgress(); renderSource('answer_text'); renderSource('dialogue_text');
    $('scoring-scroll').scrollTop = 0;
    if (focus) $('criterion-panel').focus({preventScroll:true});
    if (sequence !== savedSequence) cache();
    rememberView();
  }
  function switchTab(name, focus = false) {
    if (!['case','dialogue','answer'].includes(name)) name = 'case';
    if (name === 'dialogue' && !hasInterview) name = 'answer';
    tab = name;
    for (const key of ['case','dialogue','answer']) {
      $(`tab-${key}`).setAttribute('aria-selected', String(key === name));
      $(`tab-${key}`).tabIndex = key === name ? 0 : -1;
      $(`material-${key}`).hidden = key !== name;
    }
    if (focus) $(`tab-${name}`).focus();
    rememberView();
  }
  function renderSource(source) {
    const node = $(source === 'answer_text' ? 'answer-text' : 'dialogue-text');
    const text = boot.data[source] || '';
    const spans = evidence.filter(r => r.from_name === (source === 'answer_text' ? 'answer_evidence' : 'dialogue_evidence'));
    const boundaries = [...new Set([0,text.length,...spans.flatMap(r => [r.value.start,r.value.end])])].sort((a,b) => a-b);
    const frag = document.createDocumentFragment();
    for (let i=0;i<boundaries.length-1;i++) {
      const a=boundaries[i], b=boundaries[i+1];
      const matched=spans.filter(r=>r.value.start<=a&&r.value.end>=b);
      if (matched.length) {
        const labels=[...new Set(matched.flatMap(r=>r.value.labels))];
        frag.append(el('mark', {'data-evidence-ids':matched.map(r=>r.id).join(' '),'data-current':String(labels.includes(active)),title:labels.map(id=>`${id} · ${byId[id].name}`).join('; ')}, text.slice(a,b)));
      } else frag.append(document.createTextNode(text.slice(a,b)));
    }
    node.replaceChildren(frag);
  }
  function evidenceView(c) {
    const box=el('div',{className:'evidence-box'},el('h3',{},`Evidence for ${c.id}`));
    const pending=el('div',{className:'selected-passage',id:'selected-passage'});
    pending.hidden=!pendingPassage;
    if (pendingPassage) {
      pending.append(el('p',{},pendingPassage.text),el('button',{type:'button',onclick:()=>{
        const source=pendingPassage.source;
        evidence.push({id:newId(),from_name:source==='answer_text'?'answer_evidence':'dialogue_evidence',to_name:source==='answer_text'?'answer':'dialogue',type:'labels',value:{start:pendingPassage.start,end:pendingPassage.end,text:pendingPassage.text,labels:[active]}});
        pendingPassage=null; window.getSelection()?.removeAllRanges(); changed(); renderCriterion(); renderSource(source);
      }},`Link selected passage to ${c.id}`));
    }
    box.append(pending);
    const matches=evidence.filter(r=>r.value.labels.includes(c.id));
    if (!matches.length) box.append(el('p',{className:'muted'},'Optional: select a passage in Answer or Interview. Explain omissions in your reason.'));
    for (const r of matches) {
      const source=r.from_name==='answer_evidence'?'answer_text':'dialogue_text';
      box.append(el('div',{className:'evidence-card'},el('small',{},source==='answer_text'?'Answer passage':'Interview passage'),el('blockquote',{},r.value.text),
        el('div',{className:'evidence-actions'},el('button',{type:'button',className:'secondary',onclick:()=>{
          switchTab(source==='answer_text'?'answer':'dialogue');
          const mark=Array.from($(source==='answer_text'?'answer-text':'dialogue-text').querySelectorAll('mark')).find(n=>n.dataset.evidenceIds.split(' ').includes(r.id));
          mark?.scrollIntoView({block:'center'});
        }},'Show passage'),el('button',{type:'button',className:'secondary',onclick:()=>{
          r.value.labels=r.value.labels.filter(id=>id!==c.id);evidence=evidence.filter(row=>row.value.labels.length);changed();renderCriterion();renderSource(source);
        }},`Unlink from ${c.id}`))));
    }
    return box;
  }
  function renderCriterion() {
    const c=byId[active], f=fields[active], index=criteria.findIndex(x=>x.id===active);
    const root=$('criterion-panel');
    const grades=el('fieldset',{className:'grade-field'},el('legend',{},`Grade for ${c.id}`));
    const options=el('div',{className:'grade-options'});
    for (const score of [...c.allowed_scores.map(String),'N/A','Indeterminate']) {
      const input=el('input',{type:'radio',name:`grade-${c.id}`,value:score,id:`grade-${c.id}-${score.replaceAll('/','')}`,onchange:()=>{f.grade=score;changed();}});
      input.checked=f.grade===score;
      const label=el('label',{},input,score);
      label.title=c.anchors[score] || (score==='N/A'?'Outside this task’s scope':'Necessary evidence or scoring requirement is unresolved');
      options.append(label);
    }
    grades.append(options,el('p',{className:'status-explainer'},'N/A: outside the task. Indeterminate: evidence or an essential scoring rule is unresolved.'));
    const reason=el('textarea',{id:`reason-${c.id}`,rows:'4',maxlength:'30000',placeholder:'Give your reason, supporting passage or omission, and the relevant anchor.',oninput:e=>{f.reason=e.target.value;changed();},onblur:()=>saveNow()});
    reason.value=f.reason;
    const rule=el('input',{type:'checkbox',id:`clarification-${c.id}`,onchange:e=>{f.clarification=e.target.checked;changed();}});rule.checked=f.clarification;
    const anchorList=el('dl',{className:'anchor-list'});
    for (const score of c.allowed_scores) anchorList.append(el('div',{},el('dt',{},String(score)),el('dd',{},c.anchors[String(score)])));
    const details=el('details',{},el('summary',{},'Definition and score anchors'),anchorList,el('h3',{},'Full definition'),el('div',{className:'definition'},c.definition));
    root.replaceChildren(el('div',{className:'domain-label'},`${c.domain} · ${domainNames[c.domain] || c.domain}`),
      el('h2',{id:'criterion-title'},`${c.id} · ${c.name}`),grades,
      el('label',{className:'reason-label',for:`reason-${c.id}`},`Reason for ${c.id} · ${c.name}`),reason,
      el('p',{className:'autosave-hint'},'Saves automatically while you type. No Add button or keyboard shortcut is required.'),
      el('label',{className:'rule-check'},rule,'Rule or essential requirement needs confirmation'),details,evidenceView(c));
    $('item-position').textContent=`Item ${index+1} of ${criteria.length}`;
    $('previous-item').disabled=index===0;
    $('next-item').disabled=index===criteria.length-1;
  }
  function declarations() {
    for (const [id,name,values] of [
      ['prior-exposure-options','prior_exposure',['No prior exposure to scores or model identity','Previously saw scores or model identity','Unsure about prior exposure']],
      ['assistance-options','assistance',['Unaided clinical review','Used external references','Used AI assistance; describe in overall notes']]]) {
      const nodes=values.map(value=>{
        const input=el('input',{type:'radio',name,value,onchange:()=>{if(name==='prior_exposure')prior=value;else assistance=value;changed();}});
        input.checked=(name==='prior_exposure'?prior:assistance)===value;
        return el('label',{},input,value);
      });
      $(id).replaceChildren(...nodes);
    }
    $('overall-notes').value=notes;
  }
  function captureSelection(node) {
    const selection=window.getSelection();
    if (!selection || selection.isCollapsed || !selection.rangeCount) return;
    const range=selection.getRangeAt(0);
    if (!node.contains(range.startContainer)||!node.contains(range.endContainer)) return;
    const before=range.cloneRange();before.selectNodeContents(node);before.setEnd(range.startContainer,range.startOffset);
    const start=before.toString().length, text=range.toString(), source=node.dataset.source;
    if (!text.trim() || boot.data[source].slice(start,start+text.length)!==text) return;
    pendingPassage={source,start,end:start+text.length,text};
    const old=$('selected-passage'), replacement=evidenceView(byId[active]);
    old.closest('.evidence-box').replaceWith(replacement);
  }
  async function post(operation,payload,keepalive=false) {
    const response=await fetch(`/autorubric/api/review/${boot.task_id}/${operation}/`,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':boot.csrf},body:JSON.stringify(payload),keepalive});
    let value;
    try {value=await response.json();} catch (_) {throw Object.assign(new Error('Your session or connection changed. Sign in again if needed.'),{status:response.status});}
    if (!response.ok) throw Object.assign(new Error(typeof value.detail==='string'?value.detail:JSON.stringify(value.detail)),{status:response.status,conflict:value.conflict});
    return value;
  }
  function showError(error) {
    status(error.conflict?'Save conflict · text kept in this tab':'Not saved · text kept in this tab','error');
    $('save-error').hidden=false;$('save-error-text').textContent=error.status || error.conflict ? error.message : 'The connection was lost. Your text is kept in this tab. Reconnect and retry saving.';
    if (error.conflict) {conflict=true;$('retry-save').hidden=true;$('reload-saved-review').hidden=false;}
    if (error.status===401) {$('sign-in-again').hidden=false;$('sign-in-again').href='/user/login/?next='+encodeURIComponent(location.pathname+location.search);}
  }
  function saveNow() {
    clearTimeout(timer);
    if (conflict || submitting) return Promise.resolve(false);
    if (savePromise) return savePromise;
    if (sequence===savedSequence) return Promise.resolve(true);
    savePromise=(async()=>{
      try {
        while (savedSequence<sequence) {
          const captured=sequence, result=results(); status('Saving draft…');
          const value=await post('draft',{revision,result});
          revision=value.revision;savedSequence=captured;lastSource=value.source;retries=0;
          $('save-error').hidden=true;$('sign-in-again').hidden=true;
          if (savedSequence===sequence) {clearCache();showSaved(value.saved_at);}
          else cache();
        }
        return true;
      } catch (error) {
        cache();showError(error);
        if (!conflict && error.status!==401 && ++retries<=3) {clearTimeout(retryTimer);retryTimer=setTimeout(()=>saveNow(),4000);}
        return false;
      }
    })().finally(()=>{savePromise=null;});
    return savePromise;
  }
  function missingFields() {
    const missing=[];
    for (const c of criteria) {
      const needsGrade=!fields[c.id].grade, needsReason=!fields[c.id].reason.trim();
      if(needsGrade || needsReason) missing.push({cid:c.id,text:`${c.id} · ${needsGrade && needsReason ? 'choose a grade and give a reason' : needsGrade ? 'choose a grade, N/A or Indeterminate' : 'give a reason'}`});
    }
    if (!prior) missing.push({declaration:true,text:'Prior exposure · choose one option'});
    if (!assistance) missing.push({declaration:true,text:'Assistance · choose one option'});
    return missing;
  }
  function showMissing(missing, focus = true) {
    $('validation-errors').hidden=!missing.length;
    $('validation-list').replaceChildren(...missing.map(m=>el('li',{},el('button',{type:'button',onclick:()=>{
      if(m.cid)jump(m.cid);else{$('declarations-panel').open=true;$('declarations-panel').scrollIntoView({block:'center'});}
    }},m.text))));
    for (const c of criteria) $(`jump-${c.id}`).dataset.missing=String(missing.some(m=>m.cid===c.id));
    if (missing.length) {
      if(focus && missing[0].cid)jump(missing[0].cid);
      $('submission-note').textContent=`${missing.length} required field${missing.length===1?'':'s'} remain. Check the save status before leaving.`;
      if(focus)$('validation-errors').scrollIntoView({block:'nearest'});
    } else {
      $('submission-note').textContent='All 22 items and review declarations are complete. Submit when ready.';
    }
  }
  async function submit(next) {
    if (submitting || conflict) return;
    const missing=missingFields();showMissing(missing);
    if(missing.length) {await saveNow();return;}
    if (!await saveNow()) return;
    submitting=true;clearTimeout(retryTimer);status('Submitting review…');
    const controls=Array.from(document.querySelectorAll('button,input,textarea'));
    const disabled=controls.map(n=>n.disabled);controls.forEach(n=>n.disabled=true);
    let target=null;
    try {
      submissionId ||= crypto.randomUUID();cache();
      const value=await post('submit',{revision,result:results(),submission_id:submissionId});
      revision=value.revision;lastSource='submitted';savedSequence=sequence;clearCache();showSaved(value.saved_at);
      $('draft-banner').hidden=false;$('draft-banner').textContent='Review submitted. Earlier submitted versions remain preserved.';
      $('submission-note').textContent='Your independent review has been submitted. You can return to it or continue.';
      if(next)target=value.next_url || boot.batch_url+'&batch_complete=1';
    } catch(error) {cache();showError(error);}
    finally {submitting=false;controls.forEach((n,i)=>n.disabled=disabled[i]);}
    if(target)location.assign(target);
  }
  // Initialize only from this signed-in reviewer's native saved state.
  adopt(boot.state.result);
  try {
    const view=JSON.parse(sessionStorage.getItem(viewKey)||'null');
    if(view) {if(byId[view.active])active=view.active;if(['case','dialogue','answer'].includes(view.tab))tab=view.tab;}
  } catch(_) {}
  let recovered=false;
  try {
    const pending=JSON.parse(sessionStorage.getItem(cacheKey)||'null');
    if(pending && contentKey(pending.result)!==contentKey(boot.state.result)) {
      adopt(pending.result);active=byId[pending.active]?pending.active:active;tab=pending.tab||tab;submissionId=pending.submissionId;
      sequence=1;recovered=true;
      if(pending.revision!==revision)conflict=true;
    } else if(pending)clearCache();
  } catch(_) {}
  const answerWords = (boot.data.answer_text || '').trim().split(/\s+/).filter(Boolean).length;
  $('answer-identity').textContent=`Answer ${boot.data.review_id.slice(-6)} · Batch ${boot.batch} · ${hasInterview ? 'Interview' : 'Written response'} · ${answerWords} words`;
  $('task-text').textContent=boot.data.task_prompt;
  $('case-text').textContent=boot.data.case_text;
  $('decision-text').textContent=boot.data.decision_point || 'Use only information supplied in the saved task and answer.';
  if(!hasInterview)$('tab-dialogue').hidden=true;
  else {
    const turns=(boot.data.dialogue_text.match(/^Request \d+\s*$/gm)||[]).length;
    $('tab-dialogue').textContent=`Interview${turns?' · '+turns+' turns':''}`;
  }
  $('item-navigation').replaceChildren(...criteria.map(c=>el('button',{id:`jump-${c.id}`,type:'button',onclick:()=>jump(c.id)},c.id)));
  declarations();jump(active,false);switchTab(tab);
  if(boot.state.source==='draft'||recovered) {
    $('draft-banner').hidden=false;$('draft-banner').textContent=recovered?'Unsaved text from this tab has been restored. Reconnecting to save it.':`Your draft was restored${boot.state.saved_at?' · '+timeText(boot.state.saved_at):''}. Continue where you left off.`;
  } else if(boot.state.source==='submitted') {
    $('draft-banner').hidden=false;$('draft-banner').textContent='Your submitted review was restored. Changes save as a draft; submitting adds a preserved revision.';
  }
  if(recovered) {
    status('Restored text · not yet saved');
    if(conflict)showError({conflict:true,message:'Saved work changed in another tab. Your unsaved text has been kept here; download it before reloading the saved review.'});
    else timer=setTimeout(()=>saveNow(),500);
  } else if(boot.state.saved_at)showSaved(boot.state.saved_at);
  else status('Ready · changes save automatically');
  $('save-draft').addEventListener('click',()=>saveNow());
  $('retry-save').addEventListener('click',()=>{retries=0;saveNow();});
  $('reload-saved-review').addEventListener('click',()=>{if(confirm('Reload the saved review? Unsaved text in this tab will be discarded. Download unsaved notes first if you need to keep them.')){clearCache();location.reload();}});
  $('download-unsaved').addEventListener('click',()=>{
    const blob=new Blob([JSON.stringify({format:'autorubric-unsaved-draft',case_id:boot.data.case_id,review_id:boot.data.review_id,result:results(),clinical_reference_status:'awaiting confirmation'},null,2)],{type:'application/json'});
    const a=el('a',{href:URL.createObjectURL(blob),download:`${boot.data.case_id}-unsaved-review.json`});document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  });
  $('previous-item').addEventListener('click',()=>jump(criteria[Math.max(0,criteria.findIndex(c=>c.id===active)-1)].id));
  $('next-item').addEventListener('click',()=>jump(criteria[Math.min(criteria.length-1,criteria.findIndex(c=>c.id===active)+1)].id));
  $('show-incomplete').addEventListener('click',()=>{
    const i=criteria.findIndex(c=>c.id===active),order=criteria.slice(i+1).concat(criteria.slice(0,i+1));
    const c=order.find(c=>!complete(c.id));
    if(c)jump(c.id);else{$('declarations-panel').open=true;$('declarations-panel').scrollIntoView({block:'center'});}
  });
  $('overall-notes').addEventListener('input',e=>{notes=e.target.value;changed();});
  $('overall-notes').addEventListener('blur',()=>saveNow());
  $('submit-review').addEventListener('click',()=>submit(false));
  $('submit-next').addEventListener('click',()=>submit(true));
  for(const name of ['case','dialogue','answer']) {
    $(`tab-${name}`).addEventListener('click',()=>switchTab(name));
    $(`tab-${name}`).addEventListener('keydown',event=>{
      if(!['ArrowRight','ArrowLeft'].includes(event.key))return;
      event.preventDefault();const tabs=['case',...(hasInterview?['dialogue']:[]),'answer'];
      const n=tabs.indexOf(tab);switchTab(tabs[(n+(event.key==='ArrowRight'?1:tabs.length-1))%tabs.length],true);
    });
  }
  for(const id of ['answer-text','dialogue-text'])for(const event of ['mouseup','keyup'])$(id).addEventListener(event,()=>captureSelection($(id)));
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')saveNow();});
  window.addEventListener('online',()=>{retries=0;saveNow();});
  window.addEventListener('beforeunload',event=>{if(sequence!==savedSequence||submitting){cache();event.preventDefault();event.returnValue='';}});
})();
