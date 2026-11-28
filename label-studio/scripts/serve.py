"""Run the real Label Studio server on loopback, with the local integration."""
from runtime import ROOT, setup
setup()
import os
import atexit
import fcntl
from pathlib import Path
from django.core.management import call_command

port=int(os.environ.get('AUTORUBRIC_REVIEW_PORT','8088'))
lockfile=(Path(os.environ['LABEL_STUDIO_BASE_DATA_DIR'])/'server.lock').open('a')
fcntl.flock(lockfile,fcntl.LOCK_EX|fcntl.LOCK_NB)
pidfile=Path(os.environ['LABEL_STUDIO_BASE_DATA_DIR'])/'server.pid'
pidfile.write_text(str(os.getpid()))
def clear_pid():
    if pidfile.exists() and pidfile.read_text()==str(os.getpid()):
        pidfile.unlink()
atexit.register(clear_pid)
print(f'AutoRubric local clinician review: http://127.0.0.1:{port}/autorubric/',flush=True)
call_command('runserver',f'127.0.0.1:{port}','--noreload')
