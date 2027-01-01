import ast
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest


@pytest.mark.parametrize('script', ['common/sudo', 'common/bin/sudo'])
def test_sudo_accepts_only_a_root_owned_root_owned_regular_identity(script, tmp_path):
    source = Path(script).read_text()
    module = ast.parse(source)
    function = next(node for node in module.body if isinstance(node, ast.FunctionDef)
                    and node.name == 'trusted_workspace_uuid')
    namespace = {'os': os}
    exec(compile(ast.Module(body=[function], type_ignores=[]), script, 'exec'), namespace)
    identity = tmp_path / 'identity'
    identity.write_text('523bcc84-41de-4413-9beb-7bde128a580e\n')
    real_open = os.open
    real_fstat = os.fstat

    def open_identity(path, flags):
        return real_open(identity, flags)

    def metadata(uid=0, mode=0o100600, links=1):
        return SimpleNamespace(st_uid=uid, st_mode=mode, st_nlink=links)

    with mock.patch.object(os, 'open', side_effect=open_identity):
        for info, expected in [(metadata(), '523bcc84-41de-4413-9beb-7bde128a580e'),
                               (metadata(uid=1000), None), (metadata(mode=0o100666), None),
                               (metadata(links=2), None), (metadata(mode=0o040700), None)]:
            with mock.patch.object(os, 'fstat', return_value=info):
                assert namespace['trusted_workspace_uuid']() == expected
        identity.write_text('\n')
        with mock.patch.object(os, 'fstat', return_value=metadata()):
            assert namespace['trusted_workspace_uuid']() is None
    assert real_fstat
