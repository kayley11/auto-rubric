"""Prepare a private local review workspace from repository source packets."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--prepare-only', action='store_true', help='Prepare cases and accounts without starting a server.')
args = parser.parse_args()
for script in ['build_dataset.py', 'bootstrap.py']:
    subprocess.run([sys.executable, str(ROOT / 'scripts' / script)], cwd=ROOT, check=True)
if not args.prepare_only:
    subprocess.run([sys.executable, str(ROOT / 'scripts/control.py'), 'start'], cwd=ROOT, check=True)
