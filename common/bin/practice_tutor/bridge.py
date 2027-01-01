"""Practice 30/02 tutor bridge; credentials and identity never come from the browser."""
import json
import logging
import uuid
from pathlib import Path
import secrets
import subprocess
import sys
import time
import requests
from flask import abort, jsonify, request, Response

CONFIG = Path('/challenge/.config/level.json')
SECRET = Path('/opt/practice_tutor.json')


def enabled():
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location('aita_scope', Path(__file__).with_name('eligibility.py'))
        scope = importlib.util.module_from_spec(spec); spec.loader.exec_module(scope)
        config = json.loads(CONFIG.read_text())
        return scope.enabled(config)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def target():
    try:
        config = json.loads(CONFIG.read_text())
        return dict(module=config['module'], challenge=config['challenge'], variant='a')
    except OSError:
        return dict(module='02-proj-mud', challenge='p02-level-01', variant='a')


def register_routes(app, identity, authenticated):
    tokens = set()

    @app.get('/exam_api/tutor/')
    def chat_page():
        check()
        return Response(Path(__file__).with_name('practice_tutor.html').read_text(), mimetype='text/html', headers={'Cache-Control': 'no-store'})

    @app.get('/exam_api/tutor/widget.js')
    def widget():
        if not enabled():
            return Response('', mimetype='text/javascript', headers={'Cache-Control':'no-store'})
        return Response(Path(__file__).with_name('practice_tutor.js').read_text(), mimetype='text/javascript', headers={'Cache-Control':'no-store'})

    def check():
        if not enabled():
            abort(404)
        if not authenticated():
            abort(403)
        # JSON-only + per-process token blocks
        # ordinary cross-site form submissions. Never enable CORS here.
        if request.method == 'POST' and request.headers.get('X-Tutor-Token') not in tokens:
            abort(403)

    @app.get('/exam_api/tutor/session')
    def session():
        check()
        # The button is available while provisioning retries, but no browser
        # session is issued until a scoped server credential is available.
        try:
            settings()
        except Exception:
            return jsonify(error='Aita is temporarily unavailable. Please try again shortly.'), 503
        token = secrets.token_urlsafe(32)
        if len(tokens) >= 100:
            tokens.clear()
        tokens.add(token)
        if target()['module'] not in ('pex20', 'pex23', 'pex30') and not str(target()['module']).startswith('mastery-prac-'):
            return jsonify(token=token), 200, {'Cache-Control': 'no-store'}
        try:
            selected = collect(request.args.get('attempt'))
        except Exception:
            return jsonify(error='This attempt cannot be identified. Return to practice choices and select a recorded attempt.'), 409
        return jsonify(token=token, selection=selected['selection']), 200, {'Cache-Control': 'no-store'}

    def settings():
        try:
            result = json.loads(SECRET.read_text())
        except (OSError, ValueError):
            result = {}
        config = json.loads(CONFIG.read_text())
        if (result.get('module') != config['module'] or result.get('challenge') != config['challenge']
                or result.get('expires_at', 0) < time.time() + 60):
            env = {'PATH': '/usr/bin:/bin'}
            certs = Path('/run/workspace/profile/etc/ssl/workspace-certs')
            if certs.is_dir():
                env['SSL_CERT_DIR'] = str(certs)
            subprocess.run([sys.executable, '/opt/practice-tutor/install.py', '--credentials'],
                cwd='/', env=env, capture_output=True, timeout=12, check=True)
            result = json.loads(SECRET.read_text())
        if result.get('module') != config['module'] or result.get('challenge') != config['challenge']:
            raise ValueError('Tutor credential scope mismatch')
        return result

    def service_identity(credentials):
        actor = credentials.get('actor_id')
        if actor is None:
            return identity()
        if not isinstance(actor, str) or not actor.isdecimal() or not 0 < int(actor) < 2**63:
            raise ValueError('Invalid tutor actor identity')
        return actor

    def collect(attempt=None, requested=None):
        # The web service runs as root. Student-controlled paths and SQLite databases
        # must be read by hacker, never by root. Do not inherit service credentials.
        options = {}
        command = [sys.executable, str(Path(__file__).with_name('tutor_context.py'))]
        if target()['module'] in ('pex20', 'pex23', 'pex30') or str(target()['module']).startswith('mastery-prac-'):
            from tutor_selection import resolve
            options = dict(input=json.dumps(resolve(attempt)), text=True)
            command.append('--practice')
        if requested is not None:
            command.extend(['--source-request', json.dumps(requested)])
        result = subprocess.run(command, **options,
            user='hacker', group='hacker', extra_groups=[], cwd='/',
            env={'PATH': '/usr/bin:/bin', 'HOME': '/home/hacker'},
            capture_output=True, timeout=8, check=True)
        return json.loads(result.stdout)

    def selected_variant(data):
        module = str(target()['module'])
        if module not in ('pex20', 'pex23', 'pex30') and not module.startswith('mastery-prac-'):
            return 'a'
        selected = collect(data.get('attempt'))
        variant = selected['selection']['key']
        if data.get('context_key') != variant:
            raise ValueError('The selected attempt changed')
        return variant

    @app.get('/exam_api/tutor/history')
    def history():
        check()
        before = request.args.get('before')
        if before and len(before) > 200:
            abort(400)
        try:
            credentials = settings()
            selected = collect(request.args.get('attempt'))
            payload = dict(pwn_college_id=service_identity(credentials), **target())
            if 'selection' in selected:
                payload['variant'] = selected['selection']['key']
            if before:
                payload['before'] = before
            reply = requests.post('https://api.cse545.com/api/chatbot/history', json=payload,
                headers={'Authorization':'Bearer ' + credentials['endpoint_key']}, timeout=(5,15))
            return jsonify(reply.json()), reply.status_code, {'Cache-Control':'no-store'}
        except Exception:
            return jsonify(error='Aita history is unavailable; please try again'), 503

    @app.post('/exam_api/tutor/context')
    def context():
        check()
        return jsonify(collect(request.args.get('attempt'))), 200, {'Cache-Control': 'no-store'}

    @app.post('/exam_api/tutor/progress')
    def progress():
        check()
        if not request.is_json or not request.content_length or request.content_length > 1000:
            abort(400)
        data = request.get_json(silent=True)
        try:
            rid = str(uuid.UUID(data['request_id']))
            variant = selected_variant(data)
        except (ValueError, KeyError, TypeError, AttributeError):
            abort(400)
        try:
            credentials = settings()
            reply = requests.post('https://api.cse545.com/api/chatbot/progress',
                json=dict(pwn_college_id=service_identity(credentials), **{**target(), 'variant':variant}, request_id=rid),
                headers={'Authorization': 'Bearer ' + credentials['endpoint_key']}, timeout=(5,15))
            result=reply.json()
            source_request=result.get('source_request') if isinstance(result,dict) else None
            if source_request:
                tool_result=dict(collect(data.get('attempt'), source_request['files']),id=source_request['id'])
                uploaded=requests.post('https://api.cse545.com/api/chatbot/source',
                    json=dict(pwn_college_id=service_identity(credentials),**{**target(), 'variant':variant},request_id=rid,result=tool_result),
                    headers={'Authorization':'Bearer '+credentials['endpoint_key']},timeout=(5,15))
                logging.getLogger(__name__).info('aita_source_bridge request=%s tool=%s status=%s',rid,source_request['id'],uploaded.status_code)
                result.pop('source_request',None)
            return jsonify(result), reply.status_code, {'Cache-Control':'no-store'}
        except Exception as error:
            logging.getLogger(__name__).warning('aita_progress_bridge_failed error_type=%s',type(error).__name__)
            return jsonify(error='Aita progress is temporarily unavailable.'), 503

    @app.post('/exam_api/tutor/messages')
    def message():
        check()
        if not request.is_json or (request.content_length or 0) > 5000:
            abort(400)
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get('message'), str) or not 1 <= len(data['message'].strip()) <= 2000:
            abort(400)
        try:
            credentials = settings()
            selected = collect(data.get('attempt'))
            if 'selection' in selected and selected['selection']['key'] != data.get('context_key'):
                return jsonify(error='The selected attempt changed. Reload Aita before sending.'), 409
            payload = dict(pwn_college_id=service_identity(credentials), **target(),
                           message=data['message'], context=selected,
                           conversation_id=data.get('conversation_id'), **{'async': True})
            if 'selection' in selected:
                payload['variant'] = selected['selection']['key']
            if data.get('request_id'):
                payload['request_id']=str(uuid.UUID(data['request_id']))
            reply = requests.post('https://api.cse545.com/api/chatbot/messages', json=payload,
                                  headers={'Authorization': 'Bearer ' + credentials['endpoint_key']}, timeout=(5, 60))
            headers = {'Cache-Control':'no-store'}
            if reply.headers.get('Retry-After'):
                headers['Retry-After'] = reply.headers['Retry-After']
            return jsonify(reply.json()), reply.status_code, headers
        except Exception:
            return jsonify(error='Tutor unavailable; please try again shortly'), 503

    @app.post('/exam_api/tutor/events')
    def learning_event():
        return learning_proxy('events')

    @app.post('/exam_api/tutor/requirement-conflicts')
    def requirement_conflict():
        return learning_proxy('requirement-conflicts')

    def learning_proxy(action):
        check()
        if not request.is_json or not request.content_length or request.content_length>1800:abort(400)
        data=request.get_json(silent=True)
        try:
            rid=str(uuid.UUID(data['request_id']))
            credentials=settings()
            payload=dict(pwn_college_id=service_identity(credentials),**target(),request_id=rid,
                         variant=selected_variant(data))
            if action=='events':payload.update(event=data.get('event'),details=data.get('details',{}))
            reply=requests.post('https://api.cse545.com/api/chatbot/'+action,json=payload,
                headers={'Authorization':'Bearer '+credentials['endpoint_key']},timeout=(5,15))
            return jsonify(reply.json()),reply.status_code,{'Cache-Control':'no-store'}
        except (ValueError,KeyError,TypeError,AttributeError):abort(400)
        except Exception:return jsonify(error='Learning tools temporarily unavailable'),503

    @app.post('/exam_api/tutor/source-status')
    def source_status():
        check()
        if not request.is_json or not request.content_length or request.content_length>1000:abort(400)
        data=request.get_json(silent=True)
        try:
            requested=[dict(file=data['file'],start_line=data['line'],end_line=data['line'])]
            selected_variant(data)
            item=collect(data.get('attempt'),requested)['files'][0]
            return jsonify(sha256=item.get('sha256'),error=item.get('error')),200,{'Cache-Control':'no-store'}
        except (ValueError,KeyError,TypeError):abort(400)

    @app.post('/exam_api/tutor/editor-location')
    def editor_location():
        check()
        if not request.is_json or not request.content_length or request.content_length>1400:abort(400)
        data=request.get_json(silent=True)
        try:
            line=data['line']
            if type(line) is not int or not 1<=line<=100000:raise ValueError()
            selected_variant(data)
            item=collect(data.get('attempt'),[dict(file=data['file'],start_line=line,end_line=line)])['files'][0]
            if item.get('error') or item.get('sha256')!=data.get('source_hash'):
                return jsonify(error='Your code changed. Refresh the trace before highlighting it.'),409
            import os,stat,tempfile
            directory=Path('/run/aita-navigation')
            directory.mkdir(mode=0o755,exist_ok=True)
            info=directory.lstat()
            if info.st_uid!=0 or not stat.S_ISDIR(info.st_mode) or info.st_mode&0o022:raise ValueError()
            config=json.loads(CONFIG.read_text())
            module = str(target()['module'])
            if module in ('pex20', 'pex23', 'pex30') or module.startswith('mastery-prac-'):
                from tutor_selection import resolve
                work = resolve(data.get('attempt'))['workdir']
            else:
                work = str(Path(config['hwdir'])/str(config['level']))
            location=dict(id=str(uuid.uuid4()),file=data['file'],line=line,source_hash=data['source_hash'],
                work=work,created_at=time.time())
            fd,name=tempfile.mkstemp(dir=directory,prefix='.location-')
            try:
                with os.fdopen(fd,'w') as stream:json.dump(location,stream)
                os.chmod(name,0o644);os.replace(name,directory/'location.json')
            finally:
                if os.path.exists(name):os.unlink(name)
            return jsonify(status='requested'),200
        except (ValueError,KeyError,TypeError):abort(400)
