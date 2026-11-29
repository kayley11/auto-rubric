"""Local-only PostgreSQL migration and ten-reviewer API rehearsal.

Creates a new private Docker database; never points Django at the live SQLite
database for writes. Synthetic reviews remain in the rehearsal database only.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'validation/POSTGRES_MIGRATION_PREP_20261128'


def json_value(value):
    # Match Django JSONField.from_db_value: legacy SQLite text that is not
    # JSON remains a string. PostgreSQL stores that value as a JSON string.
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def canonical(value, data_type, sqlite_source=False):
    if value is None:
        return None
    if data_type in {'json', 'jsonb'}:
        return json_value(value) if sqlite_source else value
    if data_type == 'boolean':
        return bool(value)
    if data_type == 'uuid':
        return str(uuid.UUID(str(value)))
    if data_type.startswith('timestamp'):
        value = datetime.fromisoformat(value) if isinstance(value, str) else value
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat(timespec='microseconds')
    if isinstance(value, Decimal):
        return str(value.normalize())
    if isinstance(value, (bytes, memoryview)):
        return {'bytes_hex': bytes(value).hex()}
    return value


def digest_rows(rows, types, sqlite_source=False):
    serialised = [json.dumps([canonical(v, kind, sqlite_source) for v, kind in zip(row, types)],
                            ensure_ascii=False, sort_keys=True, separators=(',', ':')) for row in rows]
    return hashlib.sha256('\n'.join(sorted(serialised)).encode()).hexdigest()


def configure_worker(private):
    connection = json.loads((private / 'CONNECTION_PRIVATE.json').read_text())
    if connection['host'] != '127.0.0.1' or not connection['dbname'].startswith('autorubric_rehearsal'):
        raise RuntimeError('Only an isolated loopback rehearsal database is allowed.')
    os.environ.update({
        'DJANGO_DB': 'postgresql', 'POSTGRE_NAME': connection['dbname'],
        'POSTGRE_USER': connection['user'], 'POSTGRE_PASSWORD': connection['password'],
        'POSTGRE_HOST': connection['host'], 'POSTGRE_PORT': str(connection['port']),
        'LABEL_STUDIO_BASE_DATA_DIR': str(private / 'label_studio_state'),
        'AUTORUBRIC_REVIEW_QA': '1',
    })
    from runtime import setup
    setup()
    from django.db import connection as django_connection
    if django_connection.vendor != 'postgresql':
        raise RuntimeError('Rehearsal must not write to SQLite.')
    return connection


def migrate_copy(private, snapshot, pg):
    import psycopg
    from psycopg import sql
    from psycopg.types.json import Jsonb
    from django.core.management import call_command
    call_command('migrate', interactive=False, verbosity=0)
    source = sqlite3.connect((snapshot / '.runtime/label_studio/label_studio.sqlite3').as_uri() + '?mode=ro', uri=True)
    table_names = {r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    checks = {}
    with psycopg.connect(**pg) as target:
        details = target.execute("SELECT table_name, column_name, data_type, is_generated FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name, ordinal_position").fetchall()
        columns = {}
        generated = {}
        for table, column, kind, is_generated in details:
            if is_generated != 'NEVER':
                generated.setdefault(table, []).append(column)
            else:
                columns.setdefault(table, []).append((column, kind))
        if set(columns) != table_names:
            raise RuntimeError('Source and destination table sets differ: ' + str(sorted(set(columns) ^ table_names)))
        target.execute('SET CONSTRAINTS ALL DEFERRED')
        target.execute(sql.SQL('TRUNCATE {} RESTART IDENTITY CASCADE').format(sql.SQL(',').join(map(sql.Identifier, sorted(columns)))))
        for table, fields in columns.items():
            names, types = zip(*fields)
            source_columns = [r[1] for r in source.execute('PRAGMA table_info("' + table + '")')]
            if set(source_columns) != set(names) | set(generated.get(table, [])):
                raise RuntimeError('Column mismatch in ' + table)
            select = sql.SQL('SELECT {} FROM {}').format(sql.SQL(',').join(map(sql.Identifier, names)), sql.Identifier(table))
            rows = source.execute(select.as_string()).fetchall()
            statement = sql.SQL('COPY {} ({}) FROM STDIN').format(sql.Identifier(table), sql.SQL(',').join(map(sql.Identifier, names)))
            with target.cursor().copy(statement) as copy:
                for row in rows:
                    values = []
                    for value, kind in zip(row, types):
                        if value is not None and kind in {'json', 'jsonb'}:
                            value = Jsonb(json_value(value))
                        elif value is not None and kind == 'boolean':
                            value = bool(value)
                        elif value is not None and kind == 'uuid':
                            value = uuid.UUID(str(value))
                        values.append(value)
                    copy.write_row(values)
            restored = target.execute(select).fetchall()
            checks[table] = {'rows': len(rows), 'count_match': len(rows) == len(restored),
                             'all_field_values_match': digest_rows(rows, types, sqlite_source=True) == digest_rows(restored, types)}
        sequences = dict(source.execute('SELECT name,seq FROM sqlite_sequence'))
        for table, fields in columns.items():
            for column, _ in fields:
                sequence = target.execute('SELECT pg_get_serial_sequence(%s,%s)', (table, column)).fetchone()[0]
                if sequence:
                    highest = target.execute(sql.SQL('SELECT MAX({}) FROM {}').format(sql.Identifier(column), sql.Identifier(table))).fetchone()[0]
                    value = max(highest or 0, sequences.get(table, 0))
                    target.execute('SELECT setval(%s,%s,%s)', (sequence, max(1, value), value > 0))
        target.execute('SET CONSTRAINTS ALL IMMEDIATE')
    source.close()
    result = {'passed': all(c['count_match'] and c['all_field_values_match'] for c in checks.values()),
              'tables_checked': len(checks), 'tables': checks,
              'derived_columns_rebuilt_by_postgresql': generated,
              'all_source_ids_relationships_and_password_hashes_preserved': all(c['all_field_values_match'] for c in checks.values()),
              'live_database_modified': False, 'clinical_reference_status': 'awaiting confirmation'}
    (EVIDENCE / 'POSTGRES_COPY_VERIFICATION.json').write_text(json.dumps(result, indent=2))
    if not result['passed']:
        raise RuntimeError('PostgreSQL row or field verification failed.')


def test_concurrency(private):
    from django.contrib.auth import get_user_model
    from django.db import close_old_connections, connections
    from django.test import Client
    from core.current_request import CurrentContext
    from tasks.models import Annotation, AnnotationDraft, Task
    from review_bridge.clinician import ordered_tasks, rubric
    User = get_user_model()
    original = User.objects.get(email='clinician@autorubric.local')
    task = ordered_tasks('01')[0]
    checks = {}
    password = secrets.token_urlsafe(30)
    users = []
    for index in range(10):
        user = User.objects.create(email=f'pg_rehearsal_{index:02d}@autorubric.invalid', active_organization=original.active_organization)
        user.set_password(password)
        user.save()
        original.active_organization.add_user(user)
        users.append(user)
    barrier = threading.Barrier(10)
    url = f'/autorubric/api/review/{task.id}/'

    def exercise(index):
        close_old_connections()
        client = Client()
        login = client.post('/user/login/?next=/autorubric/', {'email': users[index].email, 'password': password, 'persist_session': 'on'})
        assert login.status_code == 302
        state = client.get(url + 'draft/').json()
        assert state['result'] == []
        full = []
        for item in rubric()['criteria']:
            cid = item['id']
            grade = 'N/A' if cid == 'D6c' else 'Indeterminate' if cid == 'D5c' else '3'
            full.extend([
                {'id': 'g' + cid, 'from_name': 'grade_' + cid, 'to_name': 'answer', 'type': 'choices', 'value': {'choices': [grade]}},
                {'id': 'r' + cid, 'from_name': 'reason_' + cid, 'to_name': 'answer', 'type': 'textarea', 'value': {'text': [f'TECHNICAL POSTGRES REHEARSAL ONLY. Reviewer {index}. Not clinical judgement. μmol/L.']}},
            ])
        full.extend([
            {'id': 'prior', 'from_name': 'prior_exposure', 'to_name': 'answer', 'type': 'choices', 'value': {'choices': ['Previously saw scores or model identity']}},
            {'id': 'help', 'from_name': 'assistance', 'to_name': 'answer', 'type': 'choices', 'value': {'choices': ['Used AI assistance; describe in overall notes']}},
            {'id': 'notes', 'from_name': 'overall_notes', 'to_name': 'answer', 'type': 'textarea', 'value': {'text': ['TECHNICAL TEST. Exclude from clinical analysis.']}},
        ])
        quote = task.data['answer_text'][:55]
        full.append({'id': 'evidence', 'from_name': 'answer_evidence', 'to_name': 'answer', 'type': 'labels', 'value': {'start': 0, 'end': len(quote.encode('utf-16-le')) // 2, 'text': quote, 'labels': ['D1']}})
        barrier.wait(timeout=45)
        started = time.monotonic()
        for turn in range(3):
            full[-2]['value']['text'] = [f'TECHNICAL TEST ONLY. Reviewer {index}; saved version {turn}.']
            saved = client.post(url + 'draft/', {'result': full, 'revision': state['revision']}, content_type='application/json')
            assert saved.status_code == 200, ('draft', index, saved.status_code)
            state = saved.json()
            assert state['complete_count'] == 22
            assert client.get(url + 'draft/').json()['result'] == full
        stale = client.post(url + 'draft/', {'result': full, 'revision': 'stale-version'}, content_type='application/json')
        assert stale.status_code == 409
        submission_id = str(uuid.uuid4())
        submitted = client.post(url + 'submit/', {'result': full, 'revision': state['revision'], 'submission_id': submission_id}, content_type='application/json')
        assert submitted.status_code == 200, ('submit', index, submitted.status_code)
        duplicate = client.post(url + 'submit/', {'result': full, 'revision': state['revision'], 'submission_id': submission_id}, content_type='application/json')
        assert duplicate.status_code == 200
        resumed = client.get(url + 'draft/').json()
        assert resumed['result'] == full and resumed['source'] == 'submitted'
        exported = client.get('/autorubric/export.csv?batch=01')
        assert exported.status_code == 200
        rows = list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
        own = [r for r in rows if r['task_id'] == str(task.id) and r['assessment_status'] != 'awaiting_review']
        assert len(own) == 22 and all(r['reviewer_id'] == str(users[index].id) for r in own)
        evidence = json.loads(next(r for r in own if r['item_id'] == 'D1')['evidence_json'])[0]
        assert evidence['display_quote'] == quote and evidence['raw_quote']
        assert all(r['clinical_reference_status'] == 'awaiting confirmation' for r in own)
        assert next(r for r in own if r['item_id'] == 'D5c')['assessment_status'] == 'indeterminate'
        assert next(r for r in own if r['item_id'] == 'D6c')['assessment_status'] == 'not_applicable'
        elapsed = time.monotonic() - started
        connections.close_all()
        return {'synthetic_reviewer': index + 1, 'login': True, 'three_draft_saves': True,
                'restoration_and_stale_write_rejection': True, 'submit_and_idempotent_retry': True,
                'own_export_and_exact_source_projection': True, 'elapsed_seconds': round(elapsed, 3)}

    with ThreadPoolExecutor(max_workers=10) as pool:
        reviewer_results = list(pool.map(exercise, range(10)))
    CurrentContext.clear()
    checks['ten_independent_request_streams_completed'] = len(reviewer_results) == 10
    checks['ten_separate_submissions'] = Annotation.objects.filter(task=task, completed_by_id__in=[u.id for u in users]).count() == 10
    checks['ten_independent_drafts'] = AnnotationDraft.objects.filter(task=task, user_id__in=[u.id for u in users]).count() == 10

    # Two simultaneous writes from the same reviewer must accept one version only.
    conflict_task = ordered_tasks('01')[1]
    race_url = f'/autorubric/api/review/{conflict_task.id}/'
    race_user = users[0]
    first = Client()
    assert first.post('/user/login/?next=/autorubric/', {'email': race_user.email, 'password': password, 'persist_session': 'on'}).status_code == 302
    revision = first.get(race_url + 'draft/').json()['revision']
    race_barrier = threading.Barrier(2)
    def race(index):
        close_old_connections()
        client = Client()
        assert client.post('/user/login/?next=/autorubric/', {'email': race_user.email, 'password': password, 'persist_session': 'on'}).status_code == 302
        partial = [{'id': 'reason', 'from_name': 'reason_D1', 'to_name': 'answer', 'type': 'textarea', 'value': {'text': [f'TECHNICAL RACE TEST {index}']}}]
        race_barrier.wait(timeout=30)
        response = client.post(race_url + 'draft/', {'result': partial, 'revision': revision}, content_type='application/json')
        connections.close_all()
        return response.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(race, range(2)))
    checks['same_reviewer_simultaneous_stale_write_is_409'] = statuses == [200, 409]
    result = {'passed': all(checks.values()), 'checks': checks, 'reviewers': reviewer_results,
              'concurrency_level': 10, 'test_type': 'threaded Django API requests against local PostgreSQL',
              'not_tested': ['ten human browser sessions', 'public HTTPS', 'remote server access while Mac is off'],
              'synthetic_records_only_in_rehearsal_database': True,
              'clinical_reference_status': 'awaiting confirmation'}
    (EVIDENCE / 'TEN_REVIEWER_POSTGRES_API.json').write_text(json.dumps(result, indent=2))
    if not result['passed']:
        raise RuntimeError('Concurrent reviewer API validation failed.')


def orchestrate(snapshot, resume=None, persistence_only=False):
    import psycopg
    os.umask(0o077)
    private = resume.resolve() if resume else ROOT / '.runtime' / ('postgres_rehearsal_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    if not private.is_relative_to(ROOT / '.runtime'):
        raise RuntimeError('Private rehearsal state must remain under .runtime.')
    private.mkdir(mode=0o700, exist_ok=bool(resume))
    (private / 'label_studio_state').mkdir(mode=0o700, exist_ok=bool(resume))
    # Keep the copied runtime secret private, preserving the existing session signing configuration.
    shutil_source = snapshot / '.runtime/label_studio/.env'
    if shutil_source.exists():
        import shutil
        shutil.copy2(shutil_source, private / 'label_studio_state/.env')
    name = 'autorubric-pg-' + private.name.split('_')[-1].lower()
    volume = name + '-data'
    if resume:
        previous = json.loads((private / 'RUN_PRIVATE.json').read_text())
        if previous['snapshot'] != str(snapshot) or previous['container'] != name:
            raise RuntimeError('Rehearsal identity does not match.')
        pg = json.loads((private / 'CONNECTION_PRIVATE.json').read_text())
        credentials = {'POSTGRES_USER': pg['user'], 'POSTGRES_DB': pg['dbname'], 'POSTGRES_PASSWORD': pg['password']}
        subprocess.run(['docker', 'start', name], check=True, stdout=subprocess.DEVNULL)
    else:
        import socket
        with socket.socket() as available:
            available.bind(('127.0.0.1', 0))
            fixed_port = available.getsockname()[1]
        credentials = {'POSTGRES_USER': 'autorubric_migration', 'POSTGRES_DB': 'autorubric_rehearsal', 'POSTGRES_PASSWORD': secrets.token_urlsafe(36)}
        env_file = private / 'POSTGRES_PRIVATE.env'
        env_file.write_text('\n'.join(k + '=' + v for k, v in credentials.items()) + '\n')
        subprocess.run(['docker', 'volume', 'create', '--label', 'autorubric.purpose=migration-rehearsal', volume], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(['docker', 'run', '-d', '--name', name, '--label', 'autorubric.purpose=migration-rehearsal',
                        '--env-file', str(env_file), '--publish', f'127.0.0.1:{fixed_port}:5432', '--mount',
                        'type=volume,source=' + volume + ',target=/var/lib/postgresql/data', 'postgres:16-alpine'], check=True, stdout=subprocess.DEVNULL)
    address = subprocess.check_output(['docker', 'port', name, '5432/tcp'], text=True).strip()
    if not address.startswith('127.0.0.1:'):
        raise RuntimeError('Rehearsal database must be exposed on loopback only.')
    pg = {'host': '127.0.0.1', 'port': int(address.rsplit(':', 1)[1]), 'user': credentials['POSTGRES_USER'],
          'password': credentials['POSTGRES_PASSWORD'], 'dbname': credentials['POSTGRES_DB']}
    (private / 'CONNECTION_PRIVATE.json').write_text(json.dumps(pg))
    (private / 'RUN_PRIVATE.json').write_text(json.dumps({'container': name, 'volume': volume, 'snapshot': str(snapshot)}))
    for attempt in range(45):
        try:
            with psycopg.connect(**pg, connect_timeout=1):
                break
        except psycopg.OperationalError:
            if attempt == 44:
                raise
            time.sleep(1)
    try:
        if persistence_only:
            if not resume or not all(json.loads((EVIDENCE / filename).read_text())['passed'] for filename in
                                     ['POSTGRES_COPY_VERIFICATION.json', 'TEN_REVIEWER_POSTGRES_API.json']):
                raise RuntimeError('Completed migration and concurrency checks are required.')
        for phase in ([] if persistence_only else ['migrate', 'test']):
            previous_log = private / (phase + '.log')
            if previous_log.exists():
                archive = private / 'attempt_history'
                archive.mkdir(exist_ok=True, mode=0o700)
                previous_log.rename(archive / (phase + '_' + str(time.time_ns()) + '.log'))
            with (private / (phase + '.log')).open('w') as log:
                subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker', phase,
                                '--private', str(private), '--snapshot', str(snapshot)], check=True, stdout=log, stderr=subprocess.STDOUT)
            print(json.dumps({'phase': phase, 'passed': True}), flush=True)
        with (private / 'postgres_after_test.dump').open('wb') as dump:
            subprocess.run(['docker', 'exec', name, 'pg_dump', '-U', credentials['POSTGRES_USER'], '-d', credentials['POSTGRES_DB'], '-Fc'], check=True, stdout=dump)
        with psycopg.connect(**pg) as connection:
            before = connection.execute('SELECT COUNT(*) FROM task_completion').fetchone()[0]
        subprocess.run(['docker', 'restart', name], check=True, stdout=subprocess.DEVNULL)
        address = subprocess.check_output(['docker', 'port', name, '5432/tcp'], text=True).strip()
        if not address.startswith('127.0.0.1:'):
            raise RuntimeError('Rehearsal database must remain on loopback after restart.')
        pg['port'] = int(address.rsplit(':', 1)[1])
        (private / 'CONNECTION_PRIVATE.json').write_text(json.dumps(pg))
        for attempt in range(45):
            try:
                with psycopg.connect(**pg, connect_timeout=1) as connection:
                    after = connection.execute('SELECT COUNT(*) FROM task_completion').fetchone()[0]
                break
            except psycopg.OperationalError:
                time.sleep(1)
        else:
            raise RuntimeError('PostgreSQL did not return after restart.')
        persistence = {'passed': before == after == 10, 'annotations_before_restart': before,
                       'annotations_after_restart': after, 'private_pg_dump_bytes': (private / 'postgres_after_test.dump').stat().st_size,
                       'postgres_container_restarted': True, 'clinical_reference_status': 'awaiting confirmation'}
        (EVIDENCE / 'POSTGRES_RESTART_AND_DUMP.json').write_text(json.dumps(persistence, indent=2))
        if not persistence['passed']:
            raise RuntimeError('PostgreSQL persistence validation failed.')
        from psycopg import sql
        restored_pg = dict(pg, dbname=pg['dbname'] + '_restore')
        with psycopg.connect(**pg, autocommit=True) as connection:
            connection.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(restored_pg['dbname'])))
        with (private / 'postgres_after_test.dump').open('rb') as dump:
            subprocess.run(['docker', 'exec', '-i', name, 'pg_restore', '-U', credentials['POSTGRES_USER'],
                            '--exit-on-error', '-d', restored_pg['dbname']], check=True, stdin=dump)
        restore_checks = {}
        with psycopg.connect(**pg) as source, psycopg.connect(**restored_pg) as restored:
            metadata = source.execute("SELECT table_name, column_name, data_type FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name, ordinal_position").fetchall()
            tables = {}
            for table, column, kind in metadata:
                tables.setdefault(table, []).append((column, kind))
            for table, fields in tables.items():
                names, kinds = zip(*fields)
                query = sql.SQL('SELECT {} FROM {}').format(sql.SQL(',').join(map(sql.Identifier, names)), sql.Identifier(table))
                original_rows = source.execute(query).fetchall()
                restored_rows = restored.execute(query).fetchall()
                restore_checks[table] = len(original_rows) == len(restored_rows) and digest_rows(original_rows, kinds) == digest_rows(restored_rows, kinds)
        restore_result = {'passed': all(restore_checks.values()), 'tables_checked': len(restore_checks),
                          'all_tables_restored_exactly': restore_checks,
                          'restored_into_separate_database': True,
                          'clinical_reference_status': 'awaiting confirmation'}
        (EVIDENCE / 'POSTGRES_BACKUP_RESTORE.json').write_text(json.dumps(restore_result, indent=2))
        if not restore_result['passed']:
            raise RuntimeError('Backup restore field validation failed.')
        print(json.dumps({'passed': True, 'private_rehearsal_directory': str(private), 'local_port': pg['port'],
                          'production_cutover': False, 'paid_service_created': False}), flush=True)
    finally:
        subprocess.run(['docker', 'stop', name], stdout=subprocess.DEVNULL, check=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--private', type=Path)
    parser.add_argument('--worker', choices=['migrate', 'test'])
    parser.add_argument('--persistence-only', action='store_true')
    arguments = parser.parse_args()
    snapshot = arguments.snapshot.resolve()
    if not snapshot.is_relative_to(ROOT / '.runtime') or not (snapshot / 'PRIVATE_SNAPSHOT_MANIFEST.json').exists():
        raise SystemExit('A verified private migration snapshot is required.')
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    if arguments.worker:
        pg = configure_worker(arguments.private)
        migrate_copy(arguments.private, snapshot, pg) if arguments.worker == 'migrate' else test_concurrency(arguments.private)
    else:
        orchestrate(snapshot, arguments.private, arguments.persistence_only)
