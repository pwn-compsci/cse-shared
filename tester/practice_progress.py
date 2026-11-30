"""Opt-in dev practice telemetry; legacy tester logs and exam behavior unchanged."""
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from urllib.request import Request,urlopen
from uuid import uuid4

BASE='https://api.cse545.com/practice-progress'
RUNTIME=Path('/opt/practice_variant_attempt.json')


def enabled(config):
    settings=config.get('practice_progress') or {}
    if not isinstance(settings,dict):return False
    return (bool(config.get('is_practice_exam') or config.get('practice_exam'))
        and settings.get('course_id')==1500000000 and settings.get('dojo')=='cse240-dev~5f62d0b8')


def identity(config,user_info=Path('/.user_info')):
    match=re.search(r"^pwn_college_id='([0-9]+)'",user_info.read_text(),re.MULTILINE)
    if not match:raise ValueError('Practice identity is unavailable')
    return dict(course_id=1500000000,dojo='cse240-dev~5f62d0b8',pwn_college_id=match[1],module=config['module'],challenge=config['challenge'])


def post(action,payload):
    token=Path('/opt/.ring').read_text().strip()
    request=Request(BASE+'/'+action,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','X-API-Token':token},method='POST')
    with urlopen(request,timeout=5) as response:answer=json.load(response)
    if answer.get('status')!='success':raise ValueError('Practice progress was not acknowledged')
    return answer


def remote_start(config,variants,attempt_id,entry,override='',sender=post):
    if not enabled(config):return None
    try:
        answer=sender('start',dict(identity(config),attempt_id=attempt_id,available_variants=variants,
            encountered=entry.get('encountered',[]),last=entry.get('last'),admin_variant=override or None,
            local_variant=entry.get('pending',{}).get('variant') if entry.get('pending',{}).get('mode')=='retry' else None))
        if answer.get('variant') not in variants:raise ValueError('Unavailable selected practice variant')
        return answer['variant']
    except Exception:
        # Dev telemetry/selection outages never block practice or change real exams.
        return None


def open_spool(home):
    """Root-private persistent spool, opened through a pinned directory descriptor."""
    fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY)
    try:
        path=Path(home)/'.vscode'/'practice-progress'
        for part in path.absolute().parts[1:]:
            try:child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            except FileNotFoundError:
                os.mkdir(part,0o700,dir_fd=fd)
                child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=child
        info=os.fstat(fd)
        if info.st_uid!=0 or info.st_mode&0o022:raise ValueError('Untrusted practice progress directory')
        try:
            info=os.stat('results.sqlite3',dir_fd=fd,follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_nlink!=1:raise ValueError('Untrusted practice progress database')
        except FileNotFoundError:pass
        conn=sqlite3.connect(f'/proc/self/fd/{fd}/results.sqlite3')
        conn.execute('''CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY,payload TEXT NOT NULL,sent INTEGER NOT NULL DEFAULT 0)''')
        return conn,fd
    except Exception:os.close(fd);raise


def record_run(config,passed,failed,expected,canonical_suite,home='/home/hacker/cse240',runtime=RUNTIME,sender=post):
    if not enabled(config):return None
    conn=None;fd=None
    try:
        state=json.loads(Path(runtime).read_text())
        if not state.get('attempt_id') or not state.get('current'):return None
        payload=dict(identity(config),run_id=str(uuid4()),attempt_id=state['attempt_id'],variant=state['current'],
            passed=passed,failed=failed,expected=expected,canonical_suite=canonical_suite)
        conn,fd=open_spool(home)
        conn.execute('INSERT INTO runs(run_id,payload) VALUES(?,?)',(payload['run_id'],json.dumps(payload)));conn.commit()
        for run_id,body in conn.execute('SELECT run_id,payload FROM runs WHERE sent=0 ORDER BY rowid LIMIT 25').fetchall():
            try:sender('result',json.loads(body))
            except Exception:break
            conn.execute('UPDATE runs SET sent=1 WHERE run_id=?',(run_id,));conn.commit()
        return payload['run_id']
    except Exception:return None
    finally:
        if conn is not None:conn.close()
        if fd is not None:os.close(fd)
