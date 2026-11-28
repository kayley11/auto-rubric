import json
import secrets
import time
import sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
record={'token':secrets.token_urlsafe(36),'expires_at':time.time()+600,'used':False}
path=root/'.runtime/preview_link.json'
path.write_text(json.dumps(record));path.chmod(0o600)
port=int(sys.argv[1]) if len(sys.argv)>1 else 8088
print(f'http://127.0.0.1:{port}/autorubric/local-open/'+record['token'])
