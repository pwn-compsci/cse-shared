#!/usr/bin/env python3
"""Record SSH entrypoint requests as hacker; never infer nested execution."""
import datetime
import json
import os
from pathlib import Path
import shlex
import sys
import uuid


def record_request(argv, metadata_path='/challenge/.config/level.json', history_dir=None):
    directory = Path(history_dir or '/home/hacker/.local/share/ultima')
    try:
        metadata = json.loads(Path(metadata_path).read_text())
        if not isinstance(metadata, dict):
            raise ValueError('Invalid level metadata')
        available = True
    except (OSError, ValueError):
        metadata, available = {}, False
    def scalar(key):
        value = metadata.get(key)
        return value if type(value) in (str, int, float) else None
    # sshd invokes the login shell with -c and the requested command. Preserve
    # exact argument boundaries separately, including embedded newlines.
    command = argv[1] if len(argv) == 2 and argv[0] == '-c' else shlex.join(argv) if argv else None
    identity = str(uuid.uuid4())
    row = dict(schemaVersion=1, source='ssh-entrypoint', event='command_request' if argv else 'session_request',
               session=identity, sequence=1, executionId=identity,
               time=datetime.datetime.now(datetime.timezone.utc).isoformat(),
               module=scalar('module'), challenge=scalar('challenge'), level=scalar('level'),
               pwn_college_id=scalar('pwn_college_id'), levelMetadataAvailable=available,
               command=command[:262144] if command is not None else None,
               commandOriginalLength=len(command) if command is not None else None,
               commandTruncated=command is not None and len(command) > 262144,
               commandLengthUnit='unicode-code-points',
               requestArgv=[arg[:262144] for arg in argv],
               cwd=Path.cwd().as_uri(), sshConnection=os.environ.get('SSH_CONNECTION'),
               sshTty=os.environ.get('SSH_TTY'), pid=os.getpid(), parentPid=os.getppid(),
               captureScope='entrypoint-request-only', completionObserved=False)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = (json.dumps(row, ensure_ascii=True) + '\n').encode()
    fd = os.open(directory / 'terminal-commands.jsonl',
                 os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    try:
        # One append keeps a request together across concurrent SSH connections.
        if os.write(fd, data) != len(data):
            raise OSError('Short telemetry write')
    finally:
        os.close(fd)
    return row


if __name__ == '__main__':
    try:
        record_request(sys.argv[1:])
    except Exception as error:
        # Telemetry failure must not stop the original SSH entrypoint.
        print(f'[ssh audit] request log unavailable: {type(error).__name__}', file=sys.stderr)
