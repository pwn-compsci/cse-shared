"""Container-local lab/project tutor, behind the workspace's authenticated code proxy."""
from pathlib import Path
import re
import logging
from flask import Flask
from practice_tutor import register_routes

app = Flask(__name__)


def identity():
    import os
    import stat
    import uuid
    try:
        fd = os.open('/run/cse-pwn-user-uuid', os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, 'r', encoding='ascii') as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077 or info.st_nlink != 1:
                raise ValueError('Untrusted workspace identity')
            return str(uuid.UUID(source.read(64).strip()))
    except FileNotFoundError:
        pass
    text = Path('/.user_info').read_text()
    match = re.search(r"^pwn_college_id='(\d+)'$", text, re.M)
    if not match:
        raise ValueError('Missing container identity')
    return match[1]


register_routes(app, identity, lambda: True)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    app.run(host='127.0.0.1', port=5001, threaded=True)
