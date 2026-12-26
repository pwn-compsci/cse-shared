"""Read-only Aita source tool and bridge regressions."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from flask import Flask

ROOT=Path(__file__).parent/'common/bin/practice_tutor'
def module(name):
    spec=importlib.util.spec_from_file_location('test_aita_'+name,ROOT/(name+'.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
collector=module('context');bridge=module('bridge')


def test_omitted_file_remains_retrievable_and_versioned(tmp_path,monkeypatch):
    work=tmp_path/'05';work.mkdir();(work/'team.cpp').write_text('first\nsecond\nthird\n')
    config=tmp_path/'level.json';config.write_text(json.dumps(dict(hwdir=str(tmp_path),level='05')))
    monkeypatch.setattr(collector,'CONFIG',config)
    request=[dict(file='team.cpp',start_line=2,end_line=3)]
    result=collector.collect_source(request)['files'][0]
    assert result['content']=='second\nthird'
    assert len(result['sha256'])==64
    (work/'team.cpp').write_text('changed\nsecond\nthird\n')
    assert collector.collect_source(request)['files'][0]['sha256']!=result['sha256']


def test_source_request_uses_the_selected_saved_attempt(tmp_path, monkeypatch):
    current=tmp_path/'05';current.mkdir()
    saved=tmp_path/'saved';saved.mkdir()
    (current/'team.cpp').write_text('current source\n')
    (saved/'team.cpp').write_text('selected saved source\n')
    config=tmp_path/'level.json';config.write_text(json.dumps(dict(hwdir=str(tmp_path),level='05')))
    monkeypatch.setattr(collector,'CONFIG',config)
    request=[dict(file='team.cpp',start_line=1,end_line=1)]
    result=collector.collect_source(request,dict(workdir=str(saved)))['files'][0]
    assert result['content']=='selected saved source'
    assert result['sha256']!=collector.collect_source(request)['files'][0]['sha256']


@pytest.mark.parametrize('name',['../outside.cpp','/etc/passwd','link.cpp','sub/source.cpp','secret.json'])
def test_source_tool_does_not_follow_symlinks_or_leave_workspace(tmp_path,monkeypatch,name):
    work=tmp_path/'05';work.mkdir()
    outside=tmp_path/'outside.cpp';outside.write_text('PRIVATE_OUTSIDE_SOURCE')
    (work/'link.cpp').symlink_to(outside);(work/'sub').symlink_to(tmp_path,target_is_directory=True)
    config=tmp_path/'level.json';config.write_text(json.dumps(dict(hwdir=str(tmp_path),level='05')))
    monkeypatch.setattr(collector,'CONFIG',config)
    result=collector.collect_source([dict(file=name,start_line=1,end_line=1)])
    assert 'PRIVATE_OUTSIDE_SOURCE' not in str(result)
    assert result['files'][0]['error']


def test_progress_services_only_server_requested_source(tmp_path):
    config=tmp_path/'level.json'
    config.write_text(json.dumps(dict(module='32-proj-mudshop',challenge='p32-level-05')))
    settings=tmp_path/'settings.json'
    settings.write_text(json.dumps(dict(endpoint_key='private',expires_at=4102444800,
                                        module='32-proj-mudshop',challenge='p32-level-05')))
    app=Flask(__name__);bridge.register_routes(app,lambda:'123',lambda:True);browser=app.test_client()
    rid='bc776cd3-0029-44b6-9b23-bbf5729e84cf'
    with patch.object(bridge,'enabled',return_value=True),patch.object(bridge,'CONFIG',config),patch.object(bridge,'SECRET',settings),patch.object(bridge,'target',return_value=dict(module='32-proj-mudshop',challenge='p32-level-05',variant='a')),patch.object(bridge.subprocess,'run') as run,patch.object(bridge.requests,'post') as post:
        token=browser.get('/exam_api/tutor/session').json['token']
        run.return_value.stdout=b'{"files":[{"file":"team.cpp","start_line":50,"end_line":80,"content":"saved method","sha256":"abc"}]}'
        post.return_value.status_code=200
        post.return_value.json.side_effect=[dict(status='pending',source_request=dict(id='tool',files=[dict(file='team.cpp',start_line=50,end_line=80)])),dict(status='received')]
        result=browser.post('/exam_api/tutor/progress',json=dict(request_id=rid),headers={'X-Tutor-Token':token})
        assert result.status_code==200 and 'source_request' not in result.json
        assert post.call_args.kwargs['json']['result']['id']=='tool'
        assert run.call_args.kwargs['user']=='hacker'
        assert '--source-request' in run.call_args.args[0]
        assert 'private' not in result.get_data(as_text=True)


def test_browser_cannot_choose_email_recipient_or_context(tmp_path):
    app=Flask(__name__);bridge.register_routes(app,lambda:'123',lambda:True);browser=app.test_client()
    with patch.object(bridge,'enabled',return_value=True):
        assert browser.post('/exam_api/tutor/requirement-conflicts',json={}).status_code==403
