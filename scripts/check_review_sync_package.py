"""Check the staged review sync for private state and known credentials.

Optional secret sources are read locally and never printed or copied.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--secrets-env', type=Path, action='append', default=[])
parser.add_argument('--accounts', type=Path, action='append', default=[])
parser.add_argument('--report', type=Path)
args = parser.parse_args()
root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
paths = subprocess.check_output(['git', 'diff', '--cached', '--name-only', '-z'], cwd=root).decode().split('\0')
paths = [p for p in paths if p]
secrets = set()
for source in args.secrets_env:
    for line in source.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        value = value.strip().strip('"\'')
        if len(value) >= 8 and any(marker in key.upper() for marker in ['KEY', 'PASSWORD', 'SECRET', 'TOKEN']):
            secrets.add(value.encode())
for source in args.accounts:
    for account in json.loads(source.read_text()).values():
        if isinstance(account, dict) and account.get('password'):
            secrets.add(account['password'].encode())
issues = []
largest = 0
for name in paths:
    path = Path(name)
    forbidden = {'node_modules', '.runtime', '.venv', 'researcher_only', '__pycache__'}
    if forbidden & set(path.parts) or path.name.startswith('.env') or path.name == 'local_accounts.json' or re.search(r'\.(?:sqlite3?|db)(?:-|$)', path.name):
        issues.append({'path': name, 'type': 'private_or_generated_file'})
    if name.startswith(('label-studio/data/', 'label-studio/exports/')):
        issues.append({'path': name, 'type': 'private_review_material'})
    blob = subprocess.check_output(['git', 'show', ':' + name], cwd=root)
    largest = max(largest, len(blob))
    if blob.startswith(b'SQLite format 3\0'):
        issues.append({'path': name, 'type': 'sqlite_database'})
    if any(value in blob for value in secrets):
        issues.append({'path': name, 'type': 'known_credential_value'})
    if re.search(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----', blob):
        issues.append({'path': name, 'type': 'private_key'})
    if len(blob) >= 100 * 1024 * 1024:
        issues.append({'path': name, 'type': 'oversize_blob'})
report = {'passed': not issues, 'staged_files_checked': len(paths),
          'known_secret_values_checked_without_disclosure': len(secrets),
          'largest_staged_file_bytes': largest, 'issues': issues,
          'local_account_database_included': False if not issues else 'see issues',
          'clinical_reference_status': 'awaiting confirmation'}
if args.report:
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
raise SystemExit(0 if report['passed'] else 1)
