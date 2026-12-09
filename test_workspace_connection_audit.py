import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

spec = importlib.util.spec_from_file_location('connection_audit', Path(__file__).parent / 'common/bin/workspace_connection_audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_non_exam_never_reads_identity_or_sends(monkeypatch):
    for module in ('pex30', 'sandbox', 'classlab03'):
        read = Mock(return_value=json.dumps({'module': module}))
        monkeypatch.setattr(audit.Path, 'read_text', read)
        collector = audit.ConnectionAudit()
        assert collector.sample() is None
        assert read.call_count == 1


def test_upload_retries_same_event_and_never_includes_token_in_body(monkeypatch):
    import requests
    collector = audit.ConnectionAudit()
    collector.sample = Mock(return_value=dict(event_id='event', nginx=[], editors=[], processes=[]))
    monkeypatch.setattr(audit.Path, 'read_text', Mock(return_value='token'))
    post = Mock(side_effect=[requests.ConnectionError(), SimpleNamespace(status_code=201, raise_for_status=lambda: None)])
    monkeypatch.setattr(requests, 'post', post)
    try:
        collector.report()
    except requests.ConnectionError:
        pass
    collector.report()
    assert collector.sample.call_count == 1
    assert post.call_args_list[0].kwargs['json'] is post.call_args_list[1].kwargs['json']
    assert 'token' not in json.dumps(post.call_args.kwargs['json'])
    assert collector.pending is None
