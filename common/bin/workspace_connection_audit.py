#!/usr/bin/env python3
"""Best-effort exam process snapshots and sanitized, completed nginx requests."""
import json
import os
from pathlib import Path
import re
import stat
from datetime import datetime, timezone
import uuid

NGINX_FIELDS = {'time', 'completed_at', 'connection', 'connection_requests', 'method',
                'status', 'request_time', 'upgrade', 'port', 'client_ip', 'forwarded_for', 'user_agent'}


class ConnectionAudit:
    def __init__(self):
        self.offset = 0
        self.inode = None
        self.pending = None

    def sample(self):
        metadata = json.loads(Path('/challenge/.config/level.json').read_text())
        if not re.fullmatch(r'exam\d+', str(metadata.get('module', ''))):
            return None
        import psutil
        user_info = Path('/.user_info').read_text()
        match = re.search(r"pwn_college_id=['\"]?((?:[0-9]{1,32}|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}))(?=['\"\s]|$)", user_info)
        if not match:
            return None
        hosts = []
        for proc in psutil.process_iter(['pid', 'ppid', 'cmdline', 'create_time']):
            try:
                cmd = ' '.join(proc.info['cmdline'] or [])
                if ('code-server' in cmd and '--type=extensionHost' in cmd):
                    hosts.append(dict(pid=proc.info['pid'], ppid=proc.info['ppid'],
                                      created_at=proc.info['create_time']))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        rows = []
        try:
            fd = os.open('/var/log/nginx/exam-timing.log', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise OSError('Not a regular file')
                if self.inode != info.st_ino or info.st_size < self.offset:
                    self.offset = 0
                    self.inode = info.st_ino
                if info.st_size - self.offset > 65536:
                    stream.seek(info.st_size - 65536)
                    stream.readline()
                else:
                    stream.seek(self.offset)
                for _ in range(64):
                    line = stream.readline(16384)
                    if not line or not line.endswith(b'\n'):
                        break
                    self.offset = stream.tell()
                    try:
                        row = json.loads(line)
                        rows.append({k: str(v)[:1024] for k, v in row.items() if k in NGINX_FIELDS})
                    except (ValueError, AttributeError):
                        continue
        except OSError:
            pass
        editors = {}
        try:
            fd = os.open('/home/hacker/.local/share/ultima/exam-editor-sessions.jsonl',
                         os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise OSError('Not a regular file')
                if info.st_size > 65536:
                    stream.seek(info.st_size - 65536)
                    stream.readline()
                startup = Path('/opt/exam_attempt_startup_id').read_text().strip()
                for line in stream.read(65536).splitlines():
                    try:
                        row = json.loads(line)
                        age = (datetime.now(timezone.utc) - datetime.fromisoformat(row['time'].replace('Z', '+00:00'))).total_seconds()
                        if (row.get('startup_id') == startup and -5 <= age <= 60
                                and row.get('pid') in {p['pid'] for p in hosts}
                                and re.fullmatch(r'[a-f0-9-]{36}', row.get('session', ''))):
                            editors[row['session']] = {k: row[k] for k in
                                ('session', 'pid', 'time', 'event', 'focused', 'sequence')}
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
        except OSError:
            pass
        editors = [row for row in editors.values() if row['event'] != 'deactivate'][:64]
        return dict(pwn_college_id=match.group(1), module=str(metadata['module']),
                    challenge=str(metadata.get('challenge') or metadata.get('level')),
                    startup_id=Path('/opt/exam_attempt_startup_id').read_text().strip(),
                    event_id=str(uuid.uuid4()), observed_at=datetime.now(timezone.utc).isoformat(),
                    processes=hosts[:64], nginx=rows, editors=editors)

    def report(self):
        import requests
        # Keep the same event ID across retries so a lost response cannot duplicate an alert.
        if self.pending is None:
            self.pending = self.sample()
        if self.pending is None:
            return
        token = Path('/opt/.ring').read_text().strip()
        while len(json.dumps(self.pending).encode()) > 60000 and self.pending['nginx']:
            self.pending['nginx'].pop(0)
        response = requests.post('https://api.cse545.com/workspace-connection-evidence',
                                 headers={'X-API-Token': token}, json=self.pending, timeout=3)
        if 400 <= response.status_code < 500:
            self.pending = None
        response.raise_for_status()
        self.pending = None
