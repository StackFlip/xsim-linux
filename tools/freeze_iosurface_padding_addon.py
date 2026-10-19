"""Freeze the measured IOSurface allocator together with the accepted SFB mode addon."""
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.run_simulator_bootstrap import sha256, verify_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('build', 'mode-addon', 'evidence', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    mode = args.mode_addon.resolve()
    verify_snapshot(mode)
    lineage = json.loads((mode / 'addon.json').read_text())
    base = Path(lineage['base_bridge_snapshot'])
    kernel = Path(lineage['accepted_kernel_snapshot'])
    verify_snapshot(base)
    verify_snapshot(kernel)
    if sha256(base / 'snapshot.json') != lineage['base_bridge_snapshot_sha256'] or \
            sha256(kernel / 'snapshot.json') != lineage['accepted_kernel_snapshot_sha256']:
        raise ValueError('base bridge or accepted kernel reference changed')
    evidence = json.loads((args.evidence / 'verification.json').read_text())
    if not all(evidence.get(key) is True for key in
               ('original_ca_geometry_verified', 'mixed_allocator_imports_verified',
                'repository_tests_passed', 'installed_provider_hashes_unchanged',
                'host_library_path_verified')):
        raise ValueError('component qualification is incomplete')
    for name in ('XsimIOSurface.dylib', 'iosurface-remote-server'):
        if sha256(args.build / name) != evidence['production_sha256'][name]:
            raise ValueError('production bytes differ from measured evidence')
    output = args.output.resolve()
    if output.parent != Path('/mnt/DATA/xsim-linux-cache') or not output.name.startswith('display-'):
        raise ValueError('output must be a new display-owned large-cache directory')
    output.mkdir()
    copies = [(args.build / n, n) for n in ('XsimIOSurface.dylib', 'iosurface-remote-server')]
    copies += [(mode / n, n) for n in ('sfb-listener', 'host-mode-configuration.json')]
    copies += [(args.build / 'XsimIOSurface.dylib', n) for n in
               ('IOSurface.framework/IOSurface', 'IOSurface.framework/Versions/A/IOSurface')]
    for source, name in copies:
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for name in ('verification.json', 'commands.json', 'full-suite.json', 'provenance.json'):
        target = output / 'evidence' / name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(args.evidence / name, target)
    sources = ('native/display/iosurface_cpu.m', 'native/display/iosurface_remote_server.c',
               'native/display/iosurface_allocation_probe.c', 'native/display/iosurface_interop_probe.c',
               'native/display/iosurface_cpu.h', 'native/display/bootstrap_legacy.h',
               'native/display/protocol.h', 'tools/freeze_iosurface_padding_addon.py')
    for name in sources:
        target = output / 'source' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    addon = dict(lineage, scope='IOSurface padded allocation and accepted SFB mode component addon',
                 mode_addon_snapshot=str(mode), mode_addon_snapshot_sha256=sha256(mode / 'snapshot.json'),
                 production_sha256={name: sha256(output / name) for _, name in copies},
                 install_files=[name for _, name in copies],
                 host_environment={'iosurface-remote-server': {
                     'DYLD_LIBRARY_PATH': '<installed-bridge>'}},
                 accepted_component=True, original_managed_geometry_verified=False,
                 source_sha256={name: sha256(ROOT / name) for name in sources},
                 component_evidence=str(args.evidence.resolve()),
                 mixed_client_limitation='Old importers report the pixel span through AllocSize; '
                                          'the complete backing remains mapped and padding is preserved.')
    (output / 'addon.json').write_text(json.dumps(addon, indent=2) + '\n')
    (output / 'README.md').write_text(
        'Replace every install_files entry in addon.json in the owner-staged bridge.\n'
        'All three IOSurface library paths must receive the identical corrected bytes.\n'
        'The base bridge contains regular framework copies, not symlinks.\n'
        'Use the accepted listener_arguments and host-mode-configuration.json.\n'
        'Set the IOSurface host environment from addon.json host_environment.\n'
        'DYLD_LIBRARY_PATH must name the actual owner-installed bridge directory.\n'
        'Retain all other bridge files, environments and the accepted kernel reference.\n'
        'This snapshot contains no kernel/server provider executable or Apple image.\n'
        'The owner creates a new prefix when its installed provider set changes.\n'
        'Old importers preserve pixels and padding but report the original pixel extent.\n'
        'Original local CA geometry is a component result. SpringBoard, frame, input\n'
        'and full Simulator acceptance require an independent managed replay.\n')
    files = {}
    for file in sorted(output.rglob('*')):
        if file.is_file():
            file.chmod(0o555 if file.name in ('sfb-listener', 'iosurface-remote-server') else 0o444)
            files[str(file.relative_to(output))] = sha256(file)
    snapshot = dict(owner='display', frozen=True, runtime_apple_files_modified=False,
                    accepted_component=True, simulator_acceptance=False, files=files,
                    scope=addon['scope'])
    (output / 'snapshot.json').write_text(json.dumps(snapshot, indent=2) + '\n')
    (output / 'snapshot.json').chmod(0o444)
    for directory in sorted((p for p in output.rglob('*') if p.is_dir()), reverse=True):
        directory.chmod(0o555)
    output.chmod(0o555)
    verify_snapshot(output)
    print(json.dumps(dict(snapshot=str(output), sha256=sha256(output / 'snapshot.json'), files=len(files))))


if __name__ == '__main__':
    main()
