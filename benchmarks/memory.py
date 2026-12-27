# benchmarks/memory.py
# Copyright (c) 2026 Louie Bloomberg
# SPDX-License-Identifier: AGPL-3.0-only

"""Measures the running app's memory under Gunicorn: idle, then after real uploads. Linux only.

    python benchmarks/memory.py              # report
    python benchmarks/memory.py --limit 50   # exit 1 if the total ever goes over 50 MiB

PSS counts shared pages once, so worker + master is what the app really costs.
Runs against a throwaway copy, so your ats_database.db is never touched.
"""

import argparse
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

from run import make_docx, make_pdf

HERE = Path(__file__).resolve().parent
PORT = 5099


def pss(pid):
    with open(f'/proc/{pid}/smaps_rollup') as f:
        return next(int(line.split()[1]) for line in f if line.startswith('Pss:')) / 1024


def children(pid):
    with open(f'/proc/{pid}/task/{pid}/children') as f:
        return [int(p) for p in f.read().split()]


def upload(files, fields):
    boundary, body = uuid.uuid4().hex, io.BytesIO()
    for name, value in fields.items():
        body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for name, (filename, data) in files.items():
        body.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n\r\n'.encode())
        body.write(data + b'\r\n')
    body.write(f'--{boundary}--\r\n'.encode())
    request = urllib.request.Request(f'http://127.0.0.1:{PORT}/api/analyze', data=body.getvalue(),
                                     headers={'Content-Type': f'multipart/form-data; boundary={boundary}'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=60) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--limit', type=float)
    parser.add_argument('--scans', type=int, default=100)
    parser.add_argument('--docx', type=Path, help='upload this file instead of the built-in minimal .docx')
    parser.add_argument('--pdf', type=Path, help='upload this file instead of the built-in minimal .pdf')
    parser.add_argument('--first-start', action='store_true', help='measure the very first launch, before .pyc files exist')
    args = parser.parse_args()

    resume = (HERE / 'cases' / 'tune-data' / 'resume_strong.txt').read_text(encoding='utf-8')
    docx = args.docx.read_bytes() if args.docx else make_docx(resume)
    pdf = args.pdf.read_bytes() if args.pdf else make_pdf(resume)
    posting = (HERE / 'cases' / 'tune-data' / 'posting.txt').read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory() as tmp:
        app_dir = Path(tmp) / 'app'
        shutil.copytree(HERE.parent, app_dir, ignore=shutil.ignore_patterns('.git', '.venv', '*.db', '_site', 'node_modules'))
        env = {**os.environ, 'PYTHONPATH': '', 'PYTHONDONTWRITEBYTECODE': ''}
        if not args.first_start:
            # Compile the way a previous run would have, so this measures a normal restart
            subprocess.run([sys.executable, '-c', 'import app, scoring, pypdf'], cwd=app_dir, env=env, check=True)
        server = subprocess.Popen([sys.executable, '-m', 'gunicorn', '--workers', '1', '--bind', f'127.0.0.1:{PORT}', 'app:app'],
                                  cwd=app_dir, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        peak = 0.0
        try:
            time.sleep(4)

            def report(stage):
                nonlocal peak
                workers = sum(pss(p) for p in children(server.pid))
                total = workers + pss(server.pid)
                peak = max(peak, total)
                print(f'{stage:28}{workers:>8.1f}{total:>16.1f}')

            print(f"{'MiB (PSS)':28}{'worker':>8}{'worker + master':>16}")
            report('idle')
            fields = {'job_description': posting}
            letter = (HERE / 'cases' / 'tune-swe' / 'letter_strong.txt').read_bytes()
            upload({'resume': ('resume.txt', b'Python SQL Excel developer')}, fields)
            report('after 1 text scan')
            upload({'resume': ('resume.docx', docx)}, fields)
            report('after 1 DOCX scan')
            upload({'resume': ('resume.pdf', pdf)}, fields)
            report('after 1 PDF scan')
            for i in range(args.scans):
                name, data = (('resume.pdf', pdf), ('resume.docx', docx))[i % 2]
                upload({'resume': (name, data), 'cover_letter': ('letter.txt', letter)}, fields)
            report(f'after {args.scans} more scans')
        finally:
            server.send_signal(signal.SIGTERM)
            server.wait(timeout=10)
    if args.limit and peak > args.limit:
        sys.exit(f'Peak {peak:.1f} MiB is over the {args.limit:.0f} MiB limit')


if __name__ == '__main__':
    main()
