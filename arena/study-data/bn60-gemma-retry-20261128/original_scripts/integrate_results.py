"""Publish one recovered answer locally and append one blind review task."""
from collections import Counter
from copy import deepcopy
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'bmj_bn58_bn80_all_models_20261122'
BASE = ROOT.parents[2]
ARENA = BASE / 'auto rubric/arena'
PUBLIC = BASE / 'auto-rubric-public/public'
LS = BASE / 'LabelStudio_Clinician_Review'
sys.path.insert(0, str(SOURCE))
import export_results as exporter


def read(path):
    return json.loads(Path(path).read_text())


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def archive(path, namespace, relative):
    destination = ROOT / 'before' / namespace / relative
    if path.exists() and not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(path.read_bytes())
    return destination


def update_csv(path, namespace, new_model):
    if not path.exists():
        return
    previous = archive(path, namespace, path.relative_to(path.parents[1]))
    with previous.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        names, rows = reader.fieldnames, list(reader)
    grades = {s['item']: s for s in new_model['scores']}
    for row in rows:
        if row.get('case_id') != 'BN60' or row.get('configuration') != 'gemma4-google':
            continue
        if 'item' in row:
            score = grades[row['item']]
            row.update(response_status='complete', scoring_condition=new_model['scoring_condition'],
                       status=score['status'], score=score['score'], reason=score['reason'],
                       evidence_quote=score['evidence_quote'], quote_provenance=score['quote_provenance'],
                       review_flags=json.dumps(score['review_flags'], ensure_ascii=False))
        else:
            row.update(answer_status='complete', word_count=new_model['word_count']['words'],
                       within_word_range=new_model['word_count']['within_range'], items_assessed=22)
    with path.open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=names)
        writer.writeheader()
        writer.writerows(rows)


def append_labelstudio(packet, model):
    previous_registry = archive(LS / 'researcher_only/answer_registry.json', 'labelstudio', 'answer_registry.json')
    registry = read(previous_registry)
    raw = {
        'task_prompt': packet['task'],
        'case_text': '\n\n'.join(v for v in [packet.get('initial_facts'), packet.get('opening')] if v),
        'dialogue_text': 'No interactive requests or returned replies are recorded for this saved answer.',
        'answer_text': model['answer']}
    source_key = 'bmj-week-results/BN60/gemma4-google'
    raw_hashes = {k: text_hash(v) for k, v in raw.items()}
    rubric_hash = digest(LS / 'config/Full_Rubric_Frozen.json')
    assert rubric_hash == digest(ROOT / 'SOURCE_RUBRIC.json')
    salt = (LS / 'researcher_only/blind_namespace.txt').read_text().strip()
    blind = 'AR-' + text_hash(salt + '/' + source_key + '/' + json.dumps(raw_hashes, sort_keys=True) + '/' + rubric_hash)[:12].upper()
    projection_in = ROOT / 'labelstudio/projection_input.json'
    projection_out = ROOT / 'labelstudio/projection_output.json'
    dump(projection_in, [{'key': source_key, 'fields': raw}])
    subprocess.run(['/opt/homebrew/bin/node', str(LS / 'scripts/reading_projection.mjs'),
                    str(projection_in), str(projection_out)], check=True)
    projected = read(projection_out)[0]['fields']
    data = {name: value['text'] for name, value in projected.items()}
    version = packet['rule_version']
    data.update(review_id=blind, case_id='BN60', source_group='bmj-week-20261117',
                response_status='complete', decision_point=packet['decision_point'],
                rubric_version=version, clinical_reference_status='awaiting confirmation',
                requirements_status='awaiting confirmation',
                review_summary=f'Case BN60 · Review {blind}\nwritten-record · complete saved response\nFull rubric verified against the current Overleaf PDF on 27 November 2026. Clinical references and case-specific requirements: awaiting confirmation.')
    assert not any(name.lower() in ' '.join(data.values()).lower() for name in ['gemma', 'arc:apex', 'qwen', 'glm-5.3'])
    assert not (set(data) & {'model', 'model_id', 'scores', 'judge', 'reference', 'requirements'})
    record = dict(source_key=source_key, case_id='BN60', project='all_complete',
        source_answer_id=ROOT.name + '/BN60__gemma4-google', answer_model=model['model_id'],
        service_configuration='gemma4-google', mode='written-record', raw_fields=raw,
        decision_point=packet['decision_point'], source_path=str(ROOT / 'BN60_CURRENT_PACKET.json'),
        group='bmj-week-20261117', response_status='complete', original_scoring_rubric_version=version,
        blind_id=blind, source_sha256=digest(ROOT / 'BN60_CURRENT_PACKET.json'),
        rubric_sha256=rubric_hash, display_projection=projected, raw_field_sha256=raw_hashes,
        recovery_run=ROOT.name)
    record_path = LS / 'researcher_only/records' / (blind + '.json.gz')
    if not record_path.exists():
        with gzip.open(record_path, 'wt', encoding='utf-8') as handle:
            json.dump(record, handle, ensure_ascii=False, separators=(',', ':'))
        record_path.chmod(0o600)
    registry[blind] = {k: v for k, v in record.items() if k not in {'raw_fields', 'display_projection'}}
    registry[blind]['record_file'] = 'records/' + record_path.name
    dump(LS / 'researcher_only/answer_registry.json', registry)
    (LS / 'researcher_only/answer_registry.json').chmod(0o600)
    source = archive(LS / 'data/all_complete.json', 'labelstudio', 'all_complete.json')
    tasks = read(source)
    assert not any(row['data']['review_id'] == blind for row in tasks)
    tasks.append({'data': data})
    tasks.sort(key=lambda row: (row['data']['case_id'], row['data']['review_id']))
    dump(LS / 'data/all_complete.json', tasks)
    baseline = archive(LS / 'validation/DATASET_CHECK.json', 'labelstudio', 'DATASET_CHECK.json')
    report = read(baseline)
    changes = []
    for path, original_hash in list(report['source_file_hashes'].items()):
        current_hash = digest(path)
        if current_hash != original_hash:
            assert path in [str(ARENA / 'public/bmj-week-results/BN60.json'),
                            str(ARENA / 'public/bmj-week-results/index.json'),
                            str(ARENA / 'public/cases/index.json')]
            changes.append({'path': path, 'before_sha256': original_hash, 'after_sha256': current_hash})
            report['source_file_hashes'][path] = current_hash
    report['projects']['all_complete'] = len(tasks)
    report['old_source_files_unchanged'] = False
    report['authorised_recovery'] = {'run': str(ROOT), 'new_review_id': blind,
        'old_fragment_retained': True, 'source_updates': changes,
        'other_source_files_unchanged': True, 'case_inputs_and_tasks_unchanged': True}
    dump(LS / 'validation/DATASET_CHECK.json', report)
    inventory = archive(LS / 'data/case_inventory.csv', 'labelstudio', 'case_inventory.csv')
    with inventory.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        names, rows = reader.fieldnames, list(reader)
    for row in rows:
        if row['case_id'] == 'BN60':
            row['complete_saved_answers'] = int(row['complete_saved_answers']) + 1
    with (LS / 'data/case_inventory.csv').open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=names)
        writer.writeheader(); writer.writerows(rows)
    database = LS / '.runtime/label_studio/label_studio.sqlite3'
    db_backup = ROOT / 'before/labelstudio/database.sqlite3'
    if not db_backup.exists():
        with sqlite3.connect(database) as source_db, sqlite3.connect(db_backup) as target_db:
            source_db.backup(target_db)
    subprocess.run([str(LS / '.venv/bin/python'), str(LS / 'scripts/bootstrap.py')], cwd=LS, check=True)
    with sqlite3.connect(database) as connection:
        found = [(row[0], json.loads(row[1])) for row in connection.execute('select id,data from task where project_id=2')
                 if json.loads(row[1]).get('review_id') == blind]
    assert len(found) == 1 and found[0][1] == data
    return {'review_id': blind, 'task_id': found[0][0], 'batch_id': '09', 'complete_answers': len(tasks)}


def main():
    if (ROOT / 'INTEGRATION_RESULT.json').exists():
        print(json.dumps(read(ROOT / 'INTEGRATION_RESULT.json')))
        return
    result = read(ROOT / 'RESULT.json')
    assert result['generation_complete'] and result['grading_complete']
    source_file = ARENA / 'public/bmj-week-results/BN60.json'
    previous = archive(source_file, 'arena', 'bmj-week-results/BN60.json')
    original = read(previous)
    packet = deepcopy(original)
    old_model = next(m for m in original['models'] if m['id'] == 'gemma4-google')
    assert old_model['answer_status'] == 'truncated'
    answer = read(ROOT / 'answers/BN60__gemma4-google.json')
    grades = {phase: read(ROOT / f'grades/BN60__gemma4-google__{phase}.json') for phase in ['main', 'd5c']}
    scores = exporter.scores(answer, grades, packet['criteria'], '')
    assert len(scores) == 22 and all(s['status'] in ['complete', 'not_applicable', 'indeterminate'] for s in scores)
    note = 'Complete recovery on 28 November 2026 using the original case, task, model, temperature 0, top-p 1, minimal thinking and 8,192-token limit. First technically complete retry accepted. The earlier truncated output and its separate scores are retained in history. Answer text is unchanged, including its duplicated opening passage.'
    model = {**old_model, 'answer': answer['final_answer'], 'answer_status': 'complete',
        'answer_id': ROOT.name + '/BN60__gemma4-google', 'word_count': answer['word_count'],
        'scores': scores, 'ratings_complete': sum(s['status'] == 'complete' for s in scores),
        'not_applicable_count': sum(s['status'] == 'not_applicable' for s in scores),
        'indeterminate_count': sum(s['status'] == 'indeterminate' for s in scores),
        'judge_outputs': {phase: grade['evaluation'] for phase, grade in grades.items()},
        'updated_at': max(grade['finished_at'] for grade in grades.values()),
        'study_id': ROOT.name, 'configuration_note': note, 'comparison_note': note,
        'scoring_condition': 'full-rubric-frozen-written-case', 'response_completeness': 'complete',
        'provider_finish_reason': 'STOP', 'failure_reason': '', 'provider_transports': [answer['transport']],
        'previous_outputs': [{'answer_status': 'truncated', 'provider_finish_reason': 'MAX_TOKENS',
                              'history_url': '/bmj-week-results/history/BN60-before-gemma-retry-20261128.json'}]}
    packet['models'] = [model if m['id'] == 'gemma4-google' else m for m in packet['models']]
    packet['updated_at'] = model['updated_at']
    packet['additional_model_notice'] = 'The recovered Gemma response is saved in full. Its prior truncated response and separate assessment are retained in history.'
    assert packet['initial_facts'] == original['initial_facts'] and packet['task'] == original['task']
    assert [m for m in packet['models'] if m['id'] != 'gemma4-google'] == [m for m in original['models'] if m['id'] != 'gemma4-google']
    dump(ROOT / 'BN60_CURRENT_PACKET.json', packet)
    for namespace, public in [('arena', ARENA / 'public'), ('public-site', PUBLIC)]:
        for relative in ['bmj-week-results/BN60.json', 'bmj-week-results/BN60.md',
                         'bmj-week-results/index.json', 'cases/BN60.json', 'cases/index.json']:
            archive(public / relative, namespace, relative)
        history = public / 'bmj-week-results/history'
        history.mkdir(exist_ok=True)
        history_name = 'BN60-before-gemma-retry-20261128'
        dump(history / (history_name + '.json'), original)
        (history / (history_name + '.md')).write_text(exporter.plain(original))
        dump(public / 'bmj-week-results/BN60.json', packet)
        (public / 'bmj-week-results/BN60.md').write_text(exporter.plain(packet))
        summary = read(ROOT / 'before' / namespace / 'bmj-week-results/index.json')
        case = next(c for c in summary['cases'] if c['id'] == 'BN60')
        case.update(answers_complete=6, evaluations_complete=6, supplemental_fragments=0)
        next(m for m in case['models'] if m['id'] == 'gemma4-google').update(answer_status='complete', items_assessed=22)
        summary.update(answers_complete=sum(c['answers_complete'] for c in summary['cases']),
                       evaluations_complete=sum(c['evaluations_complete'] for c in summary['cases']),
                       supplemental_fragment_assessments=sum(c['supplemental_fragments'] for c in summary['cases']))
        dump(public / 'bmj-week-results/index.json', summary)
        index = read(ROOT / 'before' / namespace / 'cases/index.json')
        entry = next(c for c in index['cases'] if c['id'] == 'BN60')
        entry['evaluation_status'] = 'complete'
        entry['evidence'].append({'label': 'Prior Gemma truncated response and assessment',
            'url': '/bmj-week-results/history/' + history_name + '.md', 'download': True})
        index['updated_on'] = '2026-11-28'
        dump(public / 'cases/index.json', index)
        single = read(ROOT / 'before' / namespace / 'cases/BN60.json')
        single.update(evaluation_status='complete', evidence=entry['evidence'])
        dump(public / 'cases/BN60.json', single)
        for name in ['ITEM_RESULTS.csv', 'ANSWER_INDEX.csv']:
            update_csv(public / 'bmj-week-results' / name, namespace, model)
    imported = append_labelstudio(packet, model)
    dump(ROOT / 'INTEGRATION_RESULT.json', {'generation_and_grading_complete': True,
        'same_original_input_and_settings': True, 'old_output_and_grades_preserved': True,
        'other_five_models_unchanged': True, 'labelstudio': imported,
        'local_website_packets_updated': True, 'hosted_site_redeployed': False,
        'clinical_reference_status': 'awaiting confirmation', 'requirements_status': 'awaiting confirmation'})
    print(json.dumps(read(ROOT / 'INTEGRATION_RESULT.json')))


if __name__ == '__main__':
    main()
