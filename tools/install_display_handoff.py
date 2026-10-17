#!/usr/bin/env python3
"""Install a frozen display bridge into DPREFIX without operating a container."""
import argparse
import json
from pathlib import Path
import shutil

from run_simulator_bootstrap import verify_snapshot, sha256

LARGE = Path('/mnt/DATA/xsim-linux-cache')
OLD = '/mnt/DATA/xsim-linux-cache/display-ui-bridge-handoff-v1'


def install(snapshot: Path, prefix: Path) -> dict:
    snapshot = snapshot.resolve()
    verify_snapshot(snapshot)
    bridge = snapshot / 'bridge'
    verify_snapshot(bridge)
    # The caller chooses its owned prefix. This installer never invokes Docker,
    # Darling, launchd, or a process in any owner's domain.
    if not prefix.is_absolute() or '..' in prefix.parts:
        raise ValueError('DPREFIX must be an absolute cache path')
    prefix = prefix.resolve()
    if prefix.parent != LARGE or not prefix.name.startswith(('display-', 'bootstrap-')):
        raise ValueError('DPREFIX must be a display- or bootstrap-owned prefix in the large cache')
    # Keep host-owned artifacts beside the prefix. Darling initializes only a
    # missing prefix, and a live genuine-root prefix is not host-writable.
    target = prefix.with_name(prefix.name + '-bridge')
    plan_path = prefix.with_name(prefix.name + '-display-launch-plan.json')
    if target.exists() or target.is_symlink() or plan_path.exists() or plan_path.is_symlink():
        raise ValueError('bridge installation destination already exists')
    shutil.copytree(bridge, target)
    verify_snapshot(target)
    guest = '/Volumes/SystemRoot' + str(target)

    def relocate(value):
        if isinstance(value, str):
            return value.replace('/Volumes/SystemRoot' + OLD, guest).replace(OLD, str(target))
        if isinstance(value, list):
            return [relocate(item) for item in value]
        if isinstance(value, dict):
            return {key: relocate(item) for key, item in value.items()}
        return value

    plan = relocate(json.loads((bridge / 'ui-bridge-manifest.json').read_text()))
    report = {'snapshot': str(snapshot), 'snapshot_sha256': sha256(snapshot / 'snapshot.json'),
              'bridge_snapshot_sha256': sha256(target / 'snapshot.json'),
              'prefix': str(prefix), 'bridge': str(target), 'launch_plan': plan,
              'runtime_apple_files_modified': False, 'child_domain_verified': False}
    plan_path.write_text(json.dumps(report, indent=2) + '\n')
    return {key: value for key, value in report.items() if key != 'launch_plan'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('DPREFIX', type=Path)
    args = parser.parse_args()
    print(json.dumps(install(args.snapshot, args.DPREFIX), indent=2))


if __name__ == '__main__':
    main()
