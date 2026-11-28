"""Retry one incomplete Gemma response, with immutable original inputs."""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'bmj_bn58_bn80_all_models_20261122'
sys.path.insert(0, str(SOURCE))
import run_batch as runner
import httpx

runner.ROOT = ROOT
runner.core.ROOT = ROOT
runner.GOOGLE_STREAM = True


def read(path):
    return json.loads(Path(path).read_text())


def save(name, value):
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    if path.exists():
        assert path.read_text() == body, 'An immutable input changed: ' + name
    else:
        path.write_text(body)


def prepare():
    task = next(t for t in read(SOURCE / 'GENERATION_TASKS.json') if t['key'] == 'BN60__gemma4-google')
    inputs = ['SOURCE_RUBRIC.json', 'packets/BN60.json', task['request']]
    for name in inputs:
        destination = ROOT / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            assert destination.read_bytes() == (SOURCE / name).read_bytes()
        else:
            shutil.copy2(SOURCE / name, destination)
    save('CASES_RESEARCHER_ONLY.json', [c for c in read(SOURCE / 'CASES_RESEARCHER_ONLY.json') if c['id'] == 'BN60'])
    save('GENERATION_TASKS.json', [task])
    frozen = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
              for name in inputs + ['CASES_RESEARCHER_ONLY.json', 'GENERATION_TASKS.json']}
    save('FROZEN.json', frozen)
    save('RETRY_PROTOCOL.json', {
        'case_id': 'BN60', 'answering_model': 'gemma-4-31b-it',
        'generation_source': str(SOURCE / task['request']),
        'same_original_messages_and_settings': True,
        'max_output_tokens': 8192, 'temperature': 0, 'top_p': 1,
        'thinking_level': 'minimal', 'transport': 'Google native SSE',
        'bounded_generation_attempts': 2, 'judge': 'arc:apex',
        'reason': 'Recover a complete output after a recorded MAX_TOKENS/repetitive fragment.',
        'selection': 'First technically complete response; no selection by clinical grade.',
        'prior_fragment_and_grades_preserved': True, 'paid_fallback': False,
        'clinical_reference_status': 'awaiting confirmation',
        'requirements_status': 'awaiting confirmation'})
    return task


async def main():
    task = prepare()
    async with httpx.AsyncClient(timeout=httpx.Timeout(240, connect=15),
                                trust_env=False, follow_redirects=False) as client:
        complete = await runner.operation(client, task, 'gemma4-google', attempts=2)
        if not complete:
            print('No complete Gemma answer returned. Original records remain unchanged.', flush=True)
            return 1
        answer = read(ROOT / 'answers/BN60__gemma4-google.json')
        text = answer['final_answer']
        words = text.split()
        # A repeated word tail is a generation defect, not a clinical disagreement.
        repeated_tail = len(words) >= 60 and len(set(w.lower().strip('.,;:') for w in words[-60:])) < 6
        if repeated_tail:
            runner.save('GENERATION_REVIEW.json', {'status': 'repetitive_output',
                        'clinical_reference_status': 'awaiting confirmation'})
            print('Returned text has a repetitive tail; it has not been accepted for the library.', flush=True)
            return 1
        runner.core.prepare_grading()
        for grading in read(ROOT / 'GRADING_TASKS.json'):
            await runner.operation(client, grading, 'kcl-apex', attempts=2)
        complete_grades = all((ROOT / 'grades' / (t['key'] + '.json')).exists()
                              for t in read(ROOT / 'GRADING_TASKS.json'))
        result = {'finished_at': datetime.now(timezone.utc).isoformat(),
                  'generation_complete': True, 'grading_complete': complete_grades,
                  'word_count': answer['word_count'], 'answer_sha256': answer['answer_text_sha256'],
                  'clinical_reference_status': 'awaiting confirmation', 'paid_fallback': False}
        runner.save('RESULT.json', result)
        print(json.dumps(result), flush=True)
        return 0 if complete_grades else 2


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
