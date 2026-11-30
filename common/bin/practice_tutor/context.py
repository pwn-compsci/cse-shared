"""Bounded, read-only context collector. Always launched with the student's UID."""
import json
from itertools import chain, islice
import os
from pathlib import Path
import re
import sqlite3
import stat


def read(path, limit=16000, tail=False):
    # Avoid devices, FIFOs and symlinks. Parent paths are confined to student UID.
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                return None
            if tail:
                source.seek(max(0, os.fstat(source.fileno()).st_size - limit))
            return source.read(limit).decode('utf-8', 'replace')
    except OSError:
        return None


def collect_mastery(config_path=Path('/challenge/.config/level.json'),
                    runtime=Path('/opt/practice-tutor')):
    config = json.loads(config_path.read_text())
    scope = json.loads((runtime / 'mastery.json').read_text())
    variant = scope['variant']
    if (config.get('module') != 'mastery-practice' or scope['challenge'] != config['challenge']
            or re.fullmatch(r'[a-j]', variant) is None):
        raise ValueError('No scope for the active Mastery Practice variant')
    work = Path(config['hwdir']) / str(config['level'])
    files, budget = {}, 64000
    for path in sorted(islice(work.iterdir(), 200)):
        if path.suffix.lower() not in ('.c', '.cpp', '.h', '.hpp', '.rkt', '.scm',
                                          '.pl', '.sh', '.txt', '.log', '.md'):
            continue
        try:
            if path.lstat().st_mtime < scope['started_at']:
                continue
        except OSError:
            continue
        content = read(path, min(budget, 10000))
        if content is not None:
            files[path.name] = re.sub(r'pwn\.college\{[^}]*\}', '[flag removed]', content)
            budget -= len(content.encode())
        if budget <= 0:
            break
    starter = json.loads(read(runtime / 'rendered.json', 65000) or '{}')
    return dict(files=files, rendered_basecode=starter,
                selection=dict(variant=variant, key=f"{variant}:{int(scope['started_at'])}",
                               label=f"Current practice · Variant {variant.upper()}"),
                note='Only the assigned starter and files saved during this launch are included.')


def collect(selected=None):
    if selected is not None:
        from tutor_practice_context import collect as collect_practice
        return collect_practice(selected)
    config = json.loads(Path('/challenge/.config/level.json').read_text())
    work = Path(config['hwdir']) / str(config['level'])
    files, budget = {}, 80000
    # Depth and count limits prevent scanning archived attempts and editor histories.
    candidates = list(islice(chain(work.glob('*'), work.glob('*/*')), 200))
    for path in sorted(candidates)[:200]:
        if path.suffix in ('.c', '.cpp', '.h', '.hpp', '.cc', '.cxx', '.hh', '.rkt', '.scm', '.pl', '.sh', '.py', '.txt') or path.name == 'Makefile':
            text = read(path, min(budget, 16000))
            if text is not None:
                files[str(path.relative_to(work))] = text
                budget -= len(text.encode())
            if budget <= 0:
                break
    logs = {}
    for name in ('tester.log', 'compile.log', 'compiler.log', 'build.log'):
        text = read(work / name, 10000, tail=True)
        if text is not None:
            logs[name] = text
    try:
        rendered = json.loads(read('/opt/practice-tutor/rendered.json', 65000) or '{}')
    except ValueError:
        rendered = {}
    tests = []
    database = Path('/home/hacker/cse240/.vscode/trdb.db')
    try:
        if database.is_symlink():
            raise OSError('symlink database')
        conn = sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=1)
        conn.set_progress_handler(lambda: 1, 100000)
        try:
            cursor = conn.execute('''SELECT timestamp,passed,failed,substr(error_message,1,2000) FROM tests
                WHERE module=? AND (level=? OR level=?) ORDER BY id DESC LIMIT 5''',
                (config['module'], str(config['level']), str(int(config['level'])) if str(config['level']).isdigit() else str(config['level'])))
            tests = [dict(zip(('timestamp','passed','failed','error'), row)) for row in cursor]
        finally:
            conn.close()
    except (OSError, sqlite3.Error):
        pass
    return dict(files=files, recent_logs=logs, recent_tests=tests,
                rendered_basecode=rendered, note='Unsaved editor buffers are not included.')


if __name__ == '__main__':
    import sys
    selected = json.load(sys.stdin) if len(sys.argv) > 1 and sys.argv[1] == '--practice' else None
    context = collect_mastery() if '--mastery' in sys.argv[1:] else collect(selected)
    print(json.dumps(context))
