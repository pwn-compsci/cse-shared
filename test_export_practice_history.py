import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('export_practice_history', Path(__file__).parent / 'common/bin/export_practice_history.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def setup_export(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    source = home / 'cse240/.vscode/horse.json'
    source.parent.mkdir(parents=True)
    source.write_bytes(b'{"practice": {"current": "a"}}\n')
    source.chmod(0o600)
    mounts = tmp_path / 'mounts'
    mounts.write_text('/dev/sde /home/hacker btrfs rw,subvol=/homes/203410/overlays/253207-overlay 0 0\n')
    destination = tmp_path / 'export'
    real_open = module.os.open
    monkeypatch.setattr(module.os, 'open', lambda path, *args, **kwargs: real_open(home if path == '/home/hacker' else path, *args, **kwargs))
    real_lstat = Path.lstat
    def lstat(path, *args, **kwargs):
        info = real_lstat(path, *args, **kwargs)
        if path == destination or destination in path.parents:
            return SimpleNamespace(st_mode=info.st_mode, st_uid=0)
        return info
    monkeypatch.setattr(Path, 'lstat', lstat)
    return source, mounts, destination


def test_export_exact_bytes_without_changing_source(tmp_path, monkeypatch):
    source, mounts, destination = setup_export(tmp_path, monkeypatch)
    assert module.export('/home/hacker/cse240', destination, mounts)
    assert (destination / '203410/horse.json').read_bytes() == source.read_bytes()
    assert source.stat().st_mode & 0o777 == 0o600
    assert (destination / '203410/horse.json').stat().st_mode & 0o777 == 0o644


def test_student_workspace_without_overlay_rejected(tmp_path, monkeypatch):
    source, mounts, destination = setup_export(tmp_path, monkeypatch)
    mounts.write_text('/dev/sde /home/hacker btrfs rw,subvol=/homes/203410 0 0\n')
    with pytest.raises(ValueError, match='overlay mount'):
        module.export('/home/hacker/cse240', destination, mounts)
    assert not destination.exists()


def test_symlink_source_rejected(tmp_path, monkeypatch):
    source, mounts, destination = setup_export(tmp_path, monkeypatch)
    other = source.with_name('other')
    source.rename(other)
    source.symlink_to(other)
    with pytest.raises(OSError):
        module.export('/home/hacker/cse240', destination, mounts)
    assert not destination.exists()
