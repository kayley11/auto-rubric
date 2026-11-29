"""Create and verify a private, consistent SQLite migration snapshot.

Reads the running workspace without changing its users, tasks or reviews.
The snapshot contains private data and must never be committed to Git.
"""
import hashlib
import json
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def file_hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def table_inventory(connection):
    inventory = {}
    tables = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    for (name,) in tables:
        quoted = '"' + name.replace('"', '""') + '"'
        digest = hashlib.sha256()
        count = 0
        for row in connection.execute('SELECT * FROM ' + quoted + ' ORDER BY rowid'):
            values = [({'bytes_hex': value.hex()} if isinstance(value, bytes) else value)
                      for value in row]
            digest.update(json.dumps(values, ensure_ascii=False, separators=(',', ':')).encode())
            digest.update(b'\n')
            count += 1
        inventory[name] = {'rows': count, 'sha256': digest.hexdigest()}
    return inventory


def main():
    os.umask(0o077)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    destination = ROOT / '.runtime' / ('migration_snapshot_' + stamp)
    destination.mkdir(mode=0o700)
    source_db = ROOT / '.runtime/label_studio/label_studio.sqlite3'
    copied_db = destination / '.runtime/label_studio/label_studio.sqlite3'
    copied_db.parent.mkdir(parents=True, mode=0o700)

    with sqlite3.connect(source_db.as_uri() + '?mode=ro', uri=True) as source:
        source.execute('BEGIN')
        before = table_inventory(source)
        with sqlite3.connect(copied_db) as target:
            source.backup(target)
        source.rollback()

    excluded = {source_db, Path(str(source_db) + '-wal'), Path(str(source_db) + '-shm'),
                ROOT / '.runtime/label_studio/server.pid',
                ROOT / '.runtime/label_studio/server.lock'}
    includes = ['.runtime/label_studio', '.runtime/local_accounts.json', 'data',
                'researcher_only', 'config', 'scripts', 'review_bridge',
                'templates', 'static', 'review_settings.py', 'review_urls.py',
                'requirements.txt', 'requirements.lock.txt', 'README.md',
                'validation/DATASET_CHECK.json']
    for name in includes:
        source = ROOT / name
        if not source.exists():
            continue
        paths = source.rglob('*') if source.is_dir() else [source]
        for path in paths:
            if not path.is_file() or path in excluded or '__pycache__' in path.parts:
                continue
            if path.is_symlink():
                raise RuntimeError('Snapshot requires a regular file: ' + str(path))
            target = destination / path.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copy2(path, target)
            target.chmod(0o600)

    with sqlite3.connect(copied_db.as_uri() + '?mode=ro', uri=True) as connection:
        after = table_inventory(connection)
        integrity = [row[0] for row in connection.execute('PRAGMA integrity_check')]
        foreign_key_errors = connection.execute('PRAGMA foreign_key_check').fetchall()
        manifest = json.loads((destination / 'config/case_batches.json').read_text())
        project_id = manifest['project_id']
        active = connection.execute('SELECT data FROM task WHERE project_id=?', (project_id,)).fetchall()
        case_ids = {json.loads(row[0])['case_id'] for row in active}

    files = {str(path.relative_to(destination)): {'bytes': path.stat().st_size, 'sha256': file_hash(path)}
             for path in sorted(destination.rglob('*')) if path.is_file()}
    verified_files = all(file_hash(destination / name) == info['sha256'] for name, info in files.items())
    result = {
        'created_at': stamp, 'private_snapshot': True, 'destination': str(destination),
        'database_tables': before, 'files': files,
        'checks': {'sqlite_integrity_ok': integrity == ['ok'],
                   'foreign_keys_ok': not foreign_key_errors,
                   'all_table_rows_and_hashes_match': before == after,
                   'all_snapshot_files_hash_verified': verified_files},
        'counts': {'accounts': before['htx_user']['rows'],
                   'projects_including_archived': before['project']['rows'],
                   'native_tasks_including_archived': before['task']['rows'],
                   'active_cases': len(case_ids), 'active_fixed_answers': len(active),
                   'submitted_annotations': before['task_completion']['rows'],
                   'drafts': before['tasks_annotationdraft']['rows']},
        'clinical_reference_status': 'awaiting confirmation',
        'source_database_opened_read_only': True,
        'live_accounts_tasks_reviews_modified': False,
    }
    result['passed'] = all(result['checks'].values())
    (destination / 'PRIVATE_SNAPSHOT_MANIFEST.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    evidence = ROOT / 'validation' / 'POSTGRES_MIGRATION_PREP_20261128'
    evidence.mkdir(parents=True, exist_ok=True)
    public = {key: result[key] for key in ['created_at', 'checks', 'counts', 'passed',
                                          'clinical_reference_status', 'live_accounts_tasks_reviews_modified']}
    public.update({'snapshot_sha256': file_hash(copied_db),
                   'snapshot_files': len(files),
                   'snapshot_file_bytes': sum(info['bytes'] for info in files.values()),
                   'private_snapshot_directory': str(destination),
                   'step_1': 'complete',
                   'step_2': 'PostgreSQL rehearsal not run yet',
                   'step_3': 'always-on host and HTTPS not configured',
                   'step_4': 'ten-user PostgreSQL validation not run yet',
                   'step_5': 'no production cutover performed'})
    (evidence / 'BACKUP_VERIFICATION.json').write_text(json.dumps(public, ensure_ascii=False, indent=2))
    print(json.dumps(public, ensure_ascii=False, indent=2))
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
