from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

spec = spec_from_file_location('ssh_audit', Path(__file__).parent / 'common/bin/ssh_command_audit.py')
audit = module_from_spec(spec)
spec.loader.exec_module(audit)


def test_request_is_exact_and_does_not_claim_nested_execution(tmp_path):
    metadata = tmp_path / 'level.json'
    metadata.write_text(json.dumps(dict(module='23-proj-pointers', challenge='p23-level-01', level='01', pwn_college_id='97169')))
    command = "bash script.sh; printf 'one\\ntwo'\nfalse"
    row = audit.record_request(['-c', command], metadata, tmp_path / 'history')
    saved = json.loads((tmp_path / 'history/terminal-commands.jsonl').read_text())
    assert saved['command'] == command
    assert saved['requestArgv'] == ['-c', command]
    assert saved['event'] == 'command_request'
    assert saved['captureScope'] == 'entrypoint-request-only'
    assert saved['completionObserved'] is False
    assert saved['pwn_college_id'] == '97169'
    assert saved['executionId'] == row['executionId']


def test_login_missing_metadata_and_symlink_refusal(tmp_path):
    import pytest
    row = audit.record_request([], tmp_path / 'missing', tmp_path / 'history')
    assert row['event'] == 'session_request'
    assert row['command'] is None
    assert row['levelMetadataAvailable'] is False
    log = tmp_path / 'history/terminal-commands.jsonl'
    log.unlink()
    target = tmp_path / 'target'
    target.write_text('untouched')
    log.symlink_to(target)
    with pytest.raises(OSError):
        audit.record_request(['-c', 'true'], tmp_path / 'missing', tmp_path / 'history')
    assert target.read_text() == 'untouched'


def test_init_preserves_exec_handoff():
    init = (Path(__file__).parent / 'common/.init').read_text()
    hook = init.split("<<'SSH_AUDIT_EOF'", 1)[1].split('\nSSH_AUDIT_EOF', 1)[0]
    assert 'ssh_command_audit.py "$@"' in hook
    assert hook.rstrip().endswith('exec "$original_entrypoint" "$@"')
