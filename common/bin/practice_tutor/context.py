"""Bounded, read-only context collector. Always launched with the student's UID."""
import json
import hashlib
import argparse
from itertools import chain, islice
import os
from pathlib import Path
import sqlite3
import stat


CONFIG=Path('/challenge/.config/level.json')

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


SOURCE_SUFFIXES = {'.c','.cpp','.h','.hpp','.cc','.cxx','.hh','.rkt','.scm','.pl','.sh','.py','.txt'}


def source_read(work, name):
    """Open each component relative to work without following symlinks."""
    parts = Path(name).parts
    if (Path(name).is_absolute() or not 1 <= len(parts) <= 2 or
            any(p.startswith('.') or p in ('..','') for p in parts) or
            (Path(name).suffix not in SOURCE_SUFFIXES and parts[-1] != 'Makefile')):
        raise ValueError('Source outside active workspace')
    descriptor = os.open(work, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            child = os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=descriptor)
            os.close(descriptor);descriptor=child
        fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=descriptor)
        with os.fdopen(fd,'rb') as stream:
            info=os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size>262144:
                raise ValueError('Source file is not a bounded regular file')
            raw=stream.read(262145)
        if len(raw)>262144:raise ValueError('Source changed while reading')
        return raw.decode('utf-8','replace'),hashlib.sha256(raw).hexdigest()
    finally:
        os.close(descriptor)


def collect_source(requested, selected=None):
    config=json.loads(CONFIG.read_text())
    work=Path(selected['workdir']) if selected is not None else Path(config['hwdir'])/str(config['level'])
    if not isinstance(requested,list) or len(requested)>3:raise ValueError('Too many source reads')
    results=[]
    for item in requested:
        name=item['file'];start=item['start_line'];end=item['end_line']
        if type(start) is not int or type(end) is not int or not 1<=start<=end<=start+159:
            raise ValueError('Invalid source range')
        result=dict(file=name,start_line=start,end_line=end)
        try:
            text,digest=source_read(work,name)
            content='\n'.join(text.splitlines()[start-1:end])
            if len(content)>18000:raise ValueError('Source excerpt too large')
            result.update(content=content,sha256=digest)
        except (OSError,ValueError):
            result.update(content='',sha256='',error='Requested saved source is unavailable.')
        results.append(result)
    return dict(files=results)


def collect(selected=None):
    if selected is not None:
        from tutor_practice_context import collect as collect_practice
        return collect_practice(selected)
    config = json.loads(CONFIG.read_text())
    work = Path(config['hwdir']) / str(config['level'])
    files, budget, manifest = {}, 80000, {}
    # Depth and count limits prevent scanning archived attempts and editor histories.
    candidates = list(islice(chain(work.glob('*'), work.glob('*/*')), 200))
    for path in sorted(candidates)[:200]:
        if path.suffix in ('.c', '.cpp', '.h', '.hpp', '.cc', '.cxx', '.hh', '.rkt', '.scm', '.pl', '.sh', '.py', '.txt') or path.name == 'Makefile':
            name=str(path.relative_to(work))
            try:
                full,digest=source_read(work,name)
            except (OSError,ValueError):
                continue
            manifest[name]=dict(sha256=digest,lines=len(full.splitlines()),characters=len(full))
            if budget>0:
                text=full[:min(budget,16000)]
                files[name]=text
                budget-=len(text)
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
    return dict(files=files, learning_ui_version=1, source_manifest=manifest, recent_logs=logs, recent_tests=tests,
                rendered_basecode=rendered, note='Unsaved editor buffers are not included.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--practice', action='store_true')
    parser.add_argument('--source-request')
    args=parser.parse_args()
    import sys
    selected = json.load(sys.stdin) if args.practice else None
    print(json.dumps(collect_source(json.loads(args.source_request), selected) if args.source_request else collect(selected)))
