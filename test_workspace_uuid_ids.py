import io
import json
from pathlib import Path
import subprocess
from unittest.mock import Mock, patch

from test_session_monitor_state import load_session_monitor


def test_exam_admin_request_keeps_full_uuid():
    module = load_session_monitor()
    identity = '123e4567-e89b-42d3-a456-426614174000'
    def open_file(path, *_args, **_kwargs):
        if path == '/.user_info':
            return io.StringIO(f"pwn_college_id='{identity}'\n")
        if path == '/challenge/.config/level.json':
            return io.StringIO(json.dumps({'module': 'exam30', 'challenge': 'exam-30-01'}))
        raise FileNotFoundError(path)
    response = Mock(status_code=200)
    response.json.return_value = {'exam_administration_type': 'test'}
    with patch('builtins.open', side_effect=open_file), \
         patch.object(module.requests, 'post', return_value=response) as post:
        assert module.get_exam_admin_type() == 'test'
    assert post.call_args.kwargs['json']['pwn_college_id'] == identity


def test_startup_uuid_fallback_does_not_attribute_an_overlay(tmp_path):
    identity = '123e4567-e89b-42d3-a456-426614174000'
    source = (Path(__file__).parent / 'common/.init').read_text()
    block = source.split('pwn_college_name=""\n', 1)[1].split('\nadmin_access=false', 1)[0]
    identity_file = tmp_path / 'identity'
    identity_file.write_text(identity)
    overlay = tmp_path / 'overlay'
    block = block.replace('/run/cse-pwn-user-uuid', str(identity_file)).replace('/home/me', str(overlay))
    prefix = 'read_dojo_identity() { return 1; }; read_mount_pwn_college_id() { :; }; STARTUP_LOG=/dev/null\n'
    command = prefix + block + '\nprintf "RESULT=%s\\n" "$active_pwn_college_id"'
    result = subprocess.run(['bash', '-c', command], check=True, capture_output=True, text=True)
    assert f'RESULT={identity}' in result.stdout
    overlay.mkdir()
    result = subprocess.run(['bash', '-c', command], check=True, capture_output=True, text=True)
    assert 'RESULT=\n' in result.stdout
