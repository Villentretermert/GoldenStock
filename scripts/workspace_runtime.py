"""Resolve the operator-supplied bundled runtime before creating QA accounts."""
import os
from pathlib import Path


def runtime_root():
    configured=os.environ.get('GS_RUNTIME_ROOT')
    root=Path(configured) if configured else Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
    required=('node/bin/node.exe','node/node_modules/playwright/package.json')
    if any(not (root/name).is_file() for name in required):
        raise SystemExit('Set GS_RUNTIME_ROOT to the bundled dependencies directory returned by load_workspace_dependencies.')
    return root
