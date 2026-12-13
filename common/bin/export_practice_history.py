"""Export private practice metadata for an instructor's loaded-student collection.

Called as root by .init only after its admin check. Never changes source access.
"""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import tempfile


def export(course_home, destination=Path('/opt/student-collection'), mounts=Path('/proc/self/mounts')):
    matches = []
    for line in mounts.read_text().splitlines():
        fields = line.split()
        if len(fields) > 3 and fields[1] == '/home/hacker':
            match = re.search(r'subvol=/homes/(\d+)/overlays/(\d+)-overlay(?:,|$)', fields[3])
            if match:
                matches.append(match.groups())
    if len(matches) != 1:
        raise ValueError('Expected one loaded-student overlay mount')
    student, account = matches[0]
    course_home = Path(course_home)
    if course_home.parent != Path('/home/hacker'):
        raise ValueError('Expected a direct course directory in the loaded home')
    fd = os.open('/home/hacker', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in (course_home.name, '.vscode'):
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        try:
            source = os.open('horse.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        except FileNotFoundError:
            return False
        with os.fdopen(source, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('Expected ordinary practice history')
            data = stream.read(4 * 1024 * 1024 + 1)
            if len(data) > 4 * 1024 * 1024 or not isinstance(json.loads(data), dict):
                raise ValueError('Invalid practice history')
    finally:
        os.close(fd)
    # Destination is container-local root-owned state, never inside student home.
    Path(destination).mkdir(mode=0o755, exist_ok=True)
    target = Path(destination) / student
    target.mkdir(mode=0o755, exist_ok=True)
    for path in (Path(destination), target):
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('Unsafe collection export directory')
    temp_fd, temporary = tempfile.mkstemp(dir=target, prefix='.horse-')
    try:
        with os.fdopen(temp_fd, 'wb') as output:
            output.write(data)
            os.fchmod(output.fileno(), 0o644)
        os.replace(temporary, target / 'horse.json')
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print(f'Exported practice history for student {student}, overlay account {account}')
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('course_home')
    args = parser.parse_args()
    export(args.course_home)
