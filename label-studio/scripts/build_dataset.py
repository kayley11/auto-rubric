"""Create blind, versioned Label Studio tasks; never mutate source records."""
from __future__ import annotations

import csv
import base64
import gzip
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = ROOT.parent
ARENA = REPOSITORY / 'arena'
RUBRIC = ROOT / 'config/Full_Rubric_Frozen.json'
COHORTS = ['full-rubric-review', 'complex-cases', 'bmj-week-results']


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def frozen_files():
    files = [RUBRIC]
    for directory in COHORTS:
        files += sorted((ARENA / 'public' / directory).glob('*.json'))
    for p in [ARENA / 'public/cases/index.json']:
        files.append(p)
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def note_text(value):
    if not value:
        return ''
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return '\n'.join(note_text(v) for v in value)
    # Public assessment notes only; no judge explanations or model identifiers.
    return '\n'.join(f'{k.replace("_", " ").capitalize()}: {note_text(v)}' for k, v in value.items())


def interview_text(turns, closing=None):
    if not turns:
        return 'No interactive requests or returned replies are recorded for this saved answer.'
    sections = []
    for t in turns:
        n = t.get('number', len(sections) + 1)
        parts = [f'Request {n}']
        assessment = t.get('assessment_before_request', t.get('assessment'))
        if assessment:
            parts += ['Public assessment before this request', note_text(assessment)]
        parts += ['Actual request', t.get('actual_request', t.get('question', ''))]
        returned = t.get('returned_information', t.get('returned', []))
        parts.append('Information actually returned')
        if not returned:
            parts.append('No returned information is recorded for this request.')
        for r in returned:
            parts.append(r.get('patient_text') or r.get('text', ''))
            if r.get('context'):
                parts.append('Recorded context: ' + r['context'])
            if r.get('period'):
                parts.append('Recorded period: ' + r['period'])
        feedback = t.get('actual_environment_feedback', t.get('feedback', ''))
        if feedback:
            parts += ['Environment feedback actually returned', feedback]
        sections.append('\n\n'.join(str(p) for p in parts if p))
    if closing:
        sections.append('Public closing note\n\n' + note_text(closing))
    return '\n\n────────────────────\n\n'.join(sections)


def make_config(rubric, displayed_guides):
    q = quoteattr
    colors = ['#dbeafe', '#dcfce7', '#fef3c7', '#e9d5ff', '#ffe4e6', '#cffafe', '#e2e8f0']
    labels = ''.join(f'<Label value={q(c["id"])} background={q(colors[int(c["id"][1])-1])}/>' for c in rubric['criteria'])
    cards = []
    for c in rubric['criteria']:
        cid = c['id']
        options = ''.join(f'<Choice value={q(str(v))}/>' for v in c['allowed_scores'])
        options += '<Choice value="N/A"/><Choice value="Indeterminate"/>'
        guide = base64.b64encode(displayed_guides[cid].encode('utf-8')).decode('ascii')
        cards.append(f'''<View className="ar-criterion">
          <Header value={q(cid + ' · ' + c['name'])} size="4"/>
          <Collapse><Panel value="Definition, evidence boundary and score anchors">
            <Text name="guide_{cid}" value={q(guide)} encoding="base64unicode" selectionEnabled="false"/>
          </Panel></Collapse>
          <Choices name="grade_{cid}" toName="answer" choice="single" showInline="true" required="true" requiredMessage={q('Choose a grade, N/A or Indeterminate for ' + cid)}>
            {options}
          </Choices>
          <TextArea name="reason_{cid}" toName="answer" rows="3" maxSubmissions="1" editable="true" required="true" showSubmitButton="false" placeholder="Give your reason. Identify the supporting passage or omission and the relevant anchor. For N/A or Indeterminate, explain why."/>
          <Choices name="clarification_{cid}" toName="answer" choice="multiple" showInline="true">
            <Choice value="Rule or essential requirement needs confirmation"/>
          </Choices>
        </View>''')
    return f'''<View>
    <Style>
      .ar-intro {{ padding:12px 18px; background:#eff6ff; border:1px solid #bfdbfe; border-radius:12px; margin-bottom:12px; }}
      .ar-intro .htx-text {{ font-size:13px; line-height:1.45; }}
      .ar-grid {{ display:grid; grid-template-columns:minmax(0,1.1fr) minmax(360px,1fr); gap:24px; align-items:start; }}
      .ar-material {{ position:sticky; top:12px; max-height:calc(100vh - 155px); overflow:auto; padding:20px; border:1px solid #dbe2ea; border-radius:12px; background:white; }}
      .ar-criterion {{ padding:18px; margin-bottom:14px; border:1px solid #dbe2ea; border-radius:12px; background:white; }}
      .ar-material .htx-text {{ white-space:pre-wrap; line-height:1.7; }}
      .ar-criterion .htx-text {{ white-space:pre-wrap; line-height:1.6; }}
      .ar-answer {{ margin:14px 0; padding:18px; background:#f8fafc; border-radius:10px; }}
      .ar-toolbar {{ padding:12px; background:#f1f5f9; border-radius:10px; margin-bottom:14px; }}
      @media(max-width:1000px) {{ .ar-grid {{grid-template-columns:1fr;}} .ar-material {{position:static; max-height:none;}} }}
    </Style>
    <View className="ar-intro">
      <Header value="Independent clinical review · 22 items" size="4"/>
      <Text name="review_context" value="$review_summary" selectionEnabled="false"/>
      <Collapse><Panel value="How to review · grades, N/A, Indeterminate and evidence">
        <Text name="review_instructions" value="Read the original task, supplied information and saved answer. Complete each item with your grade and reason. N/A means outside this task's scope. Indeterminate means necessary assessment evidence or an essential scoring requirement cannot be established. Use the clarification checkbox for unresolved rules. To highlight evidence, choose an item label, then select the exact passage. Clinical references and case-specific requirements remain awaiting confirmation." selectionEnabled="false"/>
      </Panel></Collapse>
    </View>
    <View className="ar-grid">
      <View className="ar-material">
        <Header value="Original task" size="3"/>
        <Text name="task_prompt" value="$task_prompt" selectionEnabled="false"/>
        <Header value="Information actually supplied" size="3"/>
        <Text name="case_facts" value="$case_text" selectionEnabled="false"/>
        <Header value="Recorded decision point" size="4"/>
        <Text name="decision_point" value="$decision_point" selectionEnabled="false"/>
        <Collapse><Panel value="Actual requests, returned information and public notes">
          <View className="ar-toolbar"><Header value="Optional dialogue evidence: choose an item, then select a passage" size="5"/>
            <Labels name="dialogue_evidence" toName="dialogue" showInline="true">{labels}</Labels>
          </View>
          <Text name="dialogue" value="$dialogue_text" granularity="word"/>
        </Panel></Collapse>
        <Header value="Saved answer to evaluate" size="3"/>
        <View className="ar-toolbar">
          <Header value="Evidence highlights: choose an item, then select the exact answer passage" size="5"/>
          <Labels name="answer_evidence" toName="answer" showInline="true">{labels}</Labels>
          <Text name="highlight_help" value="A highlight records evidence only. Add a reason and grade separately. An omission can be explained without selecting a passage." selectionEnabled="false"/>
        </View>
        <View className="ar-answer"><Text name="answer" value="$answer_text" granularity="word"/></View>
      </View>
      <View>
        {''.join(cards)}
        <View className="ar-criterion">
          <Header value="Prior exposure and assistance" size="4"/>
          <Choices name="prior_exposure" toName="answer" choice="single" showInline="true" required="true">
            <Choice value="No prior exposure to scores or model identity"/>
            <Choice value="Previously saw scores or model identity"/>
            <Choice value="Unsure about prior exposure"/>
          </Choices>
          <Choices name="assistance" toName="answer" choice="single" showInline="true" required="true">
            <Choice value="Unaided clinical review"/>
            <Choice value="Used external references"/>
            <Choice value="Used AI assistance; describe in overall notes"/>
          </Choices>
          <Header value="Overall notes and rule questions" size="4"/>
          <TextArea name="overall_notes" toName="answer" rows="4" maxSubmissions="1" editable="true" showSubmitButton="false" placeholder="Record essential requirements, acceptable alternatives, linked issues or AI assistance that need clarification."/>
        </View>
      </View>
    </View>
    </View>'''


def main():
    for n in ['data', 'researcher_only', 'config', 'validation', '.runtime']:
        (ROOT / n).mkdir(exist_ok=True)
    before = frozen_files()
    rubric = read(RUBRIC)
    assert len(rubric['criteria']) == 22
    # The checked rubric snapshot ships with this workspace. Setup does not
    # require a private Overleaf session or files outside the repository.
    rule_projection_input=[]
    for c in rubric['criteria']:
        rule='\n\n'.join(v for v in [c.get('definition',''),c.get('context','')] if v)
        anchors='\n\n'.join(f'{s}: {c["anchors"][str(s)]}' for s in c['allowed_scores'])
        rule_projection_input.append({'key':c['id'],'fields':{'guide':rule+'\n\nSCORE ANCHORS\n\n'+anchors}})
    dump(ROOT/'researcher_only/rubric_projection_input.json',rule_projection_input)
    subprocess.run([shutil.which('node') or 'node',str(ROOT/'scripts/reading_projection.mjs'),str(ROOT/'researcher_only/rubric_projection_input.json'),str(ROOT/'researcher_only/rubric_projection_output.json')],check=True)
    rule_projection=read(ROOT/'researcher_only/rubric_projection_output.json')
    displayed_guides={r['key']:r['fields']['guide']['text'] for r in rule_projection}
    (ROOT / 'config/independent_review.xml').write_text(make_config(rubric,displayed_guides),encoding='utf-8')
    saltfile = ROOT / 'researcher_only/blind_namespace.txt'
    if not saltfile.exists():
        saltfile.write_text(uuid.uuid4().hex)
        saltfile.chmod(0o600)
    salt = saltfile.read_text().strip()
    records, missing, catalog = [], [], read(ARENA / 'public/cases/index.json')
    case_groups = {c['id']: c['group'] for c in catalog['cases']}
    for directory in COHORTS:
        for path in sorted((ARENA / 'public' / directory).glob('*.json')):
            if not re.fullmatch(r'[A-Z]+[0-9]+', path.stem):
                continue
            packet = read(path)
            assert len(packet['criteria']) == 22
            for m in packet['models']:
                key = directory + '/' + packet['id'] + '/' + m['id']
                if not m.get('answer'):
                    missing.append({'case_id': packet['id'], 'source_key': key,
                                    'answer_status': m.get('answer_status'), 'reason': m.get('failure_reason') or m.get('availability') or 'No complete saved answer; no clinical score assigned.'})
                    continue
                status = m.get('answer_status', 'unknown')
                facts = '\n\n'.join(t for t in [packet.get('initial_facts', ''), packet.get('opening', '')] if t)
                records.append({
                    'source_key': key, 'case_id': packet['id'],
                    'project': 'all_complete' if status == 'complete' else 'incomplete_outputs',
                    'source_answer_id': m.get('answer_id', ''),
                    'answer_model': m.get('model_id', m['id']), 'service_configuration': m['id'],
                    'mode': packet.get('mode', ''),
                    'raw_fields': {'task_prompt': packet['task'], 'case_text': facts,
                                   'dialogue_text': interview_text(m.get('turns', []), m.get('closing_note')),
                                   'answer_text': m['answer']},
                    'decision_point': packet.get('decision_point') or 'The decision point stated in the original task.',
                    'source_path': str(path), 'source_record': {'packet': {k:v for k,v in packet.items() if k != 'models'}, 'model': m},
                    'group': case_groups[packet['id']], 'response_status': status,
                    'original_scoring_rubric_version': m.get('rule_version', packet.get('rule_version')),
                })
    projection_input = ROOT / 'researcher_only/projection_input.json'
    projection_output = ROOT / 'researcher_only/projection_output.json'
    previous_projection_hash=hashlib.sha256(projection_input.read_bytes()).hexdigest() if projection_input.exists() else None
    dump(projection_input, [{'key': r['source_key'], 'fields': r['raw_fields']} for r in records])
    if not projection_output.exists() or hashlib.sha256(projection_input.read_bytes()).hexdigest()!=previous_projection_hash:
        subprocess.run([shutil.which('node') or 'node', str(ROOT / 'scripts/reading_projection.mjs'), str(projection_input), str(projection_output)], check=True)
    projections = {r['key']: r['fields'] for r in read(projection_output)}
    tasks = {'all_complete': [], 'incomplete_outputs': []}
    private = {}
    previous=read(ROOT/'researcher_only/answer_registry.json') if (ROOT/'researcher_only/answer_registry.json').exists() else {}
    # Archived answers keep their evidence mappings when a recovered response
    # becomes the active source record for the same case/provider.
    private = dict(previous)
    previous_by_source={r['source_key']:r for r in previous.values()}
    record_directory=ROOT/'researcher_only/records';record_directory.mkdir(exist_ok=True)
    for r in records:
        raw_hashes={k:sha(v) for k,v in r['raw_fields'].items()}
        previous_row=previous_by_source.get(r['source_key'])
        rubric_hash=hashlib.sha256(RUBRIC.read_bytes()).hexdigest()
        if previous_row and previous_row.get('raw_field_sha256')==raw_hashes and previous_row.get('rubric_sha256')==rubric_hash:
            identifier=previous_row['blind_id']
        else:
            identifier = 'AR-' + sha(salt + '/' + r['source_key'] + '/' + json.dumps(raw_hashes,sort_keys=True) + '/' + rubric_hash)[:12].upper()
        fields = projections[r['source_key']]
        d = {name: row['text'] for name, row in fields.items()}
        d.update({'review_id': identifier, 'case_id': r['case_id'], 'source_group': r['group'],
                  'response_status': r['response_status'], 'decision_point': r['decision_point'],
                  'rubric_version': rubric['version'], 'clinical_reference_status': 'awaiting confirmation',
                  'requirements_status': 'awaiting confirmation',
                  'review_summary': f"Case {r['case_id']} · Review {identifier}\n{r['mode']} · {r['response_status']} saved response\nFull rubric verified against the current Overleaf PDF on 27 November 2026. Clinical references and case-specific requirements: awaiting confirmation."})
        if r['response_status'] != 'complete':
            d['review_summary'] += '\nINCOMPLETE OUTPUT: assess only the saved fragment and explain the limitation. This is excluded from the complete-answer review batch.'
        tasks[r['project']].append({'data': d})
        r['blind_id'] = identifier
        r['source_sha256'] = before[r['source_path']]
        r['rubric_sha256'] = hashlib.sha256(RUBRIC.read_bytes()).hexdigest()
        r['display_projection'] = fields
        r['raw_field_sha256'] = raw_hashes
        # The complete source outputs stay in their original immutable files.
        # Compressed per-answer records avoid loading hundreds of MB per export.
        record={k:v for k,v in r.items() if k!='source_record'}
        record_path=record_directory/(identifier+'.json.gz')
        if not record_path.exists():
            with gzip.open(record_path,'wt',encoding='utf-8',compresslevel=5) as f:
                json.dump(record,f,ensure_ascii=False,separators=(',',':'))
            record_path.chmod(0o600)
        else:
            with gzip.open(record_path,'rt',encoding='utf-8') as f:
                old_record=json.load(f)
            assert old_record['raw_field_sha256']==raw_hashes and old_record['rubric_sha256']==rubric_hash
        private[identifier]={k:v for k,v in r.items() if k not in {'source_record','raw_fields','display_projection'}}
        private[identifier]['record_file']='records/'+record_path.name
    tasks['all_complete'].sort(key=lambda row:(row['data']['case_id'],row['data']['review_id']))
    for project, data in tasks.items():
        dump(ROOT / 'data' / (project + '.json'), data)
    dump(ROOT / 'researcher_only/answer_registry.json', private)
    dump(ROOT / 'researcher_only/unavailable_answers.json', missing)
    # No model names, existing item scores, rationales, reference answers, source URLs or hidden results enter task data.
    blocked_keys = {'model', 'answer_model', 'model_id', 'backend_model', 'judge', 'scores', 'grades', 'reason', 'reference', 'requirements', 'source_record', 'source_path', 'predictions', 'annotations'}
    for project, rows in tasks.items():
        for row in rows:
            assert not (set(row['data']) & blocked_keys)
            assert row['data']['answer_text']
    leakage = []
    for rows in tasks.values():
        for row in rows:
            for field in ['task_prompt', 'case_text', 'dialogue_text', 'answer_text']:
                for m in re.finditer(r'\b(?:Qwen|GLM|Gemma|Nemotron|arc:apex|arc:lite|arc:chat|ChatGPT)\b', row['data'][field], flags=re.I):
                    leakage.append({'review_id':row['data']['review_id'], 'field':field, 'excerpt':row['data'][field][max(0,m.start()-30):m.end()+30]})
    assert not leakage, f'Identity wording inside original clinical materials requires review: {leakage[:3]}'
    after = frozen_files()
    assert before == after
    covered = {r['case_id'] for r in records if r['project'] == 'all_complete'}
    all_cases = {r['id'] for r in catalog['cases']}
    assert covered == all_cases
    report = {
        'created_at': datetime.now(timezone.utc).isoformat(), 'source_cases':len(all_cases),
        'case_groups':catalog['groups'], 'rubric_items':len(rubric['criteria']),
        'rubric_version':rubric['version'], 'rubric_source_sha256':hashlib.sha256(RUBRIC.read_bytes()).hexdigest(),
        'rubric_source_check':'Recorded Overleaf PDF comparison on 27 November 2026; no live verification during setup.',
        'projects':{k:len(v) for k,v in tasks.items()}, 'unavailable_answer_slots':len(missing),
        'all_cases_have_complete_answers':True, 'all_imported_ratings_blank':True,
        'identity_matches_in_visible_text':leakage,
        'old_source_files_unchanged':True, 'source_file_hashes':before,
        'clinical_reference_status':'awaiting confirmation',
        'boundary_note':'Only the original supplied facts, tasks, actual returned dialogue/public notes and fixed responses are imported. No hidden source outcomes or candidate reference answers are imported.',
        'display_note':'Reading projection reuses the existing UTF-16 mapping; exact original strings and mappings are retained outside Label Studio.'}
    dump(ROOT / 'validation/DATASET_CHECK.json', report)
    with (ROOT/'data/case_inventory.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=['case_id','source_group','complete_saved_answers','incomplete_saved_outputs','unavailable_answers','clinical_reference_status'])
        w.writeheader()
        for case_id in sorted(all_cases):
            w.writerow({'case_id':case_id,'source_group':case_groups[case_id],
                        'complete_saved_answers':sum(r['case_id']==case_id and r['project']=='all_complete' for r in records),
                        'incomplete_saved_outputs':sum(r['case_id']==case_id and r['project']=='incomplete_outputs' for r in records),
                        'unavailable_answers':sum(r['case_id']==case_id for r in missing),
                        'clinical_reference_status':'awaiting confirmation'})
    for p in (ROOT/'researcher_only').glob('*'):
        if p.is_file():p.chmod(0o600)
    print(json.dumps({k:report[k] for k in ['source_cases','rubric_items','projects','unavailable_answer_slots','old_source_files_unchanged']},indent=2))


if __name__ == '__main__':
    main()
