"""Fail before side effects when an operator points at a stale runtime."""
import pytest
from scripts.workspace_runtime import runtime_root


def test_explicit_bundle_root_handles_spaces(tmp_path,monkeypatch):
    root=tmp_path/'Bundled runtime'
    for name in ('node/bin/node.exe','node/node_modules/playwright/package.json'):
        file=root/name;file.parent.mkdir(parents=True,exist_ok=True);file.touch()
    monkeypatch.setenv('GS_RUNTIME_ROOT',str(root))
    assert runtime_root()==root


@pytest.mark.parametrize('missing',['node/bin/node.exe','node/node_modules/playwright/package.json'])
def test_incomplete_explicit_bundle_has_no_silent_fallback(tmp_path,monkeypatch,missing):
    for name in ('node/bin/node.exe','node/node_modules/playwright/package.json'):
        if name==missing: continue
        file=tmp_path/name;file.parent.mkdir(parents=True,exist_ok=True);file.touch()
    monkeypatch.setenv('GS_RUNTIME_ROOT',str(tmp_path))
    with pytest.raises(SystemExit,match='GS_RUNTIME_ROOT'): runtime_root()
