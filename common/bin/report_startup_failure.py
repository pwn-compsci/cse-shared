#!/usr/bin/env python3
"""Send small, redacted service log tails without using workspace nginx."""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import urllib.request


LOGS = {
    'init': '/run/dojo/var/root/init.log',
    'nginx_start': '/challenge/web/nginx.log',
    'nginx_error': '/var/log/nginx/error.log',
    'flask': '/var/log/nginx/flask.log',
    'editor': '/challenge/vscode.log',
}
SENSITIVE = re.compile(
    r'api[_-]?token|auth[_-]?token|authorization|cookie|password|shapass|'
    r'access[_-]?code|secret|/flag\b|pwn\.college\{', re.I
)


def log_tail(path, token):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return '[not a regular log file]'
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - 8192))
            value = stream.read(8192).decode('utf-8', errors='replace').replace(token, '[redacted]')
        return '\n'.join('[sensitive line omitted]' if SENSITIVE.search(line) else line
                         for line in value.splitlines())[-8192:]
    except OSError:
        return '[log unavailable]'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', required=True)
    parser.add_argument('--reason', required=True)
    args = parser.parse_args()
    try:
        token = Path('/opt/.ring').read_text().strip()
        if not token:
            raise ValueError('missing token')
        payload = {key: os.environ.get(key.upper(), '')[:256]
                   for key in ('pwn_college_id', 'module', 'challenge', 'startup_id')}
        payload.update(stage=args.stage, reason=args.reason,
                       logs={name: log_tail(path, token) for name, path in LOGS.items()})
        encoded = json.dumps(payload).encode()
        while len(encoded) > 60000:
            payload['logs'] = {name: value[len(value) // 2:] for name, value in payload['logs'].items()}
            encoded = json.dumps(payload).encode()
        request = urllib.request.Request(
            'https://api.cse545.com/workspace-startup-failure',
            data=encoded,
            headers={'Content-Type': 'application/json', 'X-API-Token': token},
            method='POST',
        )
        with urllib.request.urlopen(request, timeout=2) as response:
            result = json.loads(response.read(1024))
        print('[startup] Diagnostic report recorded: ' + str(result.get('report_id', 'unknown')))
    except Exception as error:
        print('[startup] Diagnostic upload unavailable (' + type(error).__name__ + '); local logs retained')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
