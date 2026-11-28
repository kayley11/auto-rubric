"""Start, inspect or restart only this loopback-only Label Studio instance."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PORT=int(os.environ.get('AUTORUBRIC_REVIEW_PORT','8088'))
URL=f'http://127.0.0.1:{PORT}/autorubric/'
instance=hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]

def status():
    try:
        with urllib.request.urlopen(URL+'health',timeout=2) as response:
            value=json.load(response)
        return value if value.get('app')=='autorubric_labelstudio_local' and value.get('instance')==instance else None
    except Exception:
        return None

command=sys.argv[1] if len(sys.argv)>1 else 'start'
state=status()
if command=='status':
    print(json.dumps({'online':bool(state),'url':URL,'pid':state['pid'] if state else None}));sys.exit(0 if state else 1)
if command in {'stop','restart'} and state:
    os.kill(state['pid'],signal.SIGTERM)
    for _ in range(40):
        if not status():break
        time.sleep(.2)
    state=None
if command=='stop':
    print('Stopped this local review instance; its database is retained.');sys.exit(0)
if state:
    print(URL);sys.exit(0)
with (ROOT/'.runtime/server.log').open('ab') as log:
    process=subprocess.Popen([str(ROOT/'.venv/bin/python'),'-u',str(ROOT/'scripts/serve.py')],cwd=ROOT,
                             stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
for _ in range(60):
    if status():
        print(URL);sys.exit(0)
    if process.poll() is not None:
        raise SystemExit('The local review server did not start. Read .runtime/server.log.')
    time.sleep(.3)
raise SystemExit('The review server has not answered its health check yet. Read .runtime/server.log.')
