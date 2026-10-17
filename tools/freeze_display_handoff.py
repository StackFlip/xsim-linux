#!/usr/bin/env python3
"""Package the accepted display composition without building any provider."""
import argparse
import ast
import json
from pathlib import Path
import shutil

from run_simulator_bootstrap import sha256, verify_snapshot

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    source, destination = args.source.resolve(), args.destination.resolve()
    original = verify_snapshot(source)
    if destination.parent != Path('/mnt/DATA/xsim-linux-cache') or not destination.name.startswith('display-'):
        raise ValueError('snapshot must be in the display-owned large cache')
    destination.mkdir()
    for name in original['files']:
        if name.startswith(('bridge/', 'provider/')) or name == 'composition.json':
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / name, target)
    shutil.copy2(source / 'snapshot.json', destination / 'v41-source-snapshot.json')
    # Freeze the complete transitive local import closure of replay tooling.
    pending = ['replay_display_handoff', 'install_display_handoff', 'verify_snapshot',
               'start_display_native', 'prepare_display_native', 'verify_ui_bridge_handoff']
    copied = set()
    while pending:
        name = pending.pop()
        if name in copied:
            continue
        file = ROOT / 'tools' / (name + '.py')
        copied.add(name)
        target = destination / 'tools' / file.name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(file, target)
        for node in ast.walk(ast.parse(file.read_text())):
            modules = [node.module] if isinstance(node, ast.ImportFrom) else [item.name for item in node.names] if isinstance(node, ast.Import) else []
            for module in modules:
                if module and (ROOT / 'tools' / (module + '.py')).is_file():
                    pending.append(module)
    if sha256(destination / 'tools/verify_ui_bridge_handoff.py') != original['files']['verify_ui_bridge_handoff.py']:
        raise ValueError('verifier differs from frozen v41')
    # This existing frozen callback probe is only a post-run server control.
    control = ROOT / '.cache/large/display-host-provider-v2a'
    manifest = verify_snapshot(control)
    shutil.copy2(control / 'dispatch-mach-source-probe', destination / 'dispatch-mach-source-probe')
    (destination / 'lineage.json').write_text(json.dumps({
        'v41_snapshot_sha256': sha256(source / 'snapshot.json'),
        'control_snapshot_sha256': sha256(control / 'snapshot.json'),
        'control_sha256': manifest['files']['dispatch-mach-source-probe'],
        'model': 'OpenAI gpt-6.1-sol', 'runtime_apple_files_modified': False}, indent=2) + '\n')
    shutil.copy2(ROOT / 'docs/display-bridge-handoff.md', destination / 'README.md')
    # The Linux viewer and host executables need execute bits; no file may be writable.
    executables = {'xsim-display', 'iosurface-remote-server', 'sfb-listener', 'indigo-input-bridge',
                   'indigo-host-probe', 'bootstrap-context-exec', 'launchctl-context', 'ui-bridge-probe-sim',
                   'dispatch-mach-source-probe', 'darlingserver', 'dyld', 'mldr', 'host-launchd'}
    files = {}
    for file in sorted(destination.rglob('*')):
        if file.is_file():
            file.chmod(0o555 if file.name in executables or file.stat().st_mode & 0o111 else 0o444)
            files[str(file.relative_to(destination))] = sha256(file)
    manifest = {'owner': 'display', 'frozen': True, 'runtime_apple_files_modified': False,
                'scope': 'Installable unchanged v41 host bridge; provider included for display-owned replay only.',
                'files': files}
    (destination / 'snapshot.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (destination / 'snapshot.json').chmod(0o444)
    for directory in sorted((item for item in destination.rglob('*') if item.is_dir()), reverse=True):
        directory.chmod(0o555)
    destination.chmod(0o555)
    verify_snapshot(destination)
    print(json.dumps({'snapshot': str(destination), 'sha256': sha256(destination / 'snapshot.json'), 'payloads': len(files)}))


if __name__ == '__main__':
    main()
