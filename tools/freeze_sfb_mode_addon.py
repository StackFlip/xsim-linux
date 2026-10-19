"""Freeze a listener-only display addon, retaining the accepted kernel provider."""
import argparse
import json
from pathlib import Path
import plistlib
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.run_simulator_bootstrap import sha256, verify_snapshot


def checked_configuration(path):
    configuration = json.loads(path.read_text())
    profile = Path(configuration['device_profile'])
    if sha256(profile) != configuration['device_profile_sha256']:
        raise ValueError('original selected device profile hash differs')
    original = plistlib.loads(profile.read_bytes())
    expected = {'width': original['mainScreenWidth'], 'height': original['mainScreenHeight'],
                'preferred_ui_scale': original['mainScreenScale']}
    if any(configuration[key] != value for key, value in expected.items()):
        raise ValueError('display geometry/scale differ from selected original profile')
    scale = configuration['preferred_ui_scale']
    if not isinstance(scale, int) or not 1 <= scale <= 8:
        raise ValueError('selected profile scale cannot be represented by this SFB backend')
    if configuration.get('pixel_format') != 'BGRA' or configuration.get('colorspace') != 1 or configuration.get('hdr') != 0:
        raise ValueError('configuration differs from the actual CPU pixel backend')
    if not configuration['refresh_available'] or configuration['refresh_source'] != 'QScreen::refreshRate':
        raise ValueError('actual Qt display refresh is unavailable')
    refresh = configuration['refresh_centihz']
    if not isinstance(refresh, int) or not 3000 <= refresh <= 100000:
        raise ValueError('display refresh is outside the supported original mode range')
    if abs(configuration['refresh_hz'] * 100 - refresh) > .5:
        raise ValueError('display refresh does not match measured Qt output')
    configuration['model_identifier'] = original['modelIdentifier']
    return configuration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('listener', 'metadata-tool', 'configuration', 'base-snapshot', 'accepted-provider', 'evidence', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    configuration = checked_configuration(args.configuration)
    verify_snapshot(args.base_snapshot)
    verify_snapshot(args.accepted_provider)
    evidence = json.loads((args.evidence / 'verification.json').read_text())
    if evidence.get('original_sfb_mode_verified') is not True or evidence.get('listener_sha256') != sha256(args.listener):
        raise ValueError('listener lacks matching original SFB mode-consumer evidence')
    output = args.output.resolve()
    if output.parent != Path('/mnt/DATA/xsim-linux-cache') or not output.name.startswith('display-'):
        raise ValueError('addon must be in the display-owned large cache')
    output.mkdir()
    for source, name in ((args.listener, 'sfb-listener'), (args.metadata_tool, 'xsim-display-metadata'),
                         (args.base_snapshot / 'snapshot.json', 'base-bridge-snapshot.json'),
                         (args.accepted_provider / 'snapshot.json', 'accepted-kernel-snapshot-reference.json'),
                         (args.evidence / 'verification.json', 'component-verification.json')):
        shutil.copy2(source, output / name)
    (output / 'host-mode-configuration.json').write_text(json.dumps(configuration, indent=2) + '\n')
    source_dir = output / 'source'
    source_dir.mkdir()
    names = ('native/display/sfb_listener.c', 'native/display/display_mode_metadata.cpp',
             'native/display/ca_display_geometry_probe.c', 'native/display/apple_image.h',
             'native/display/bootstrap_legacy.h', 'native/display/protocol.h',
             'tools/freeze_sfb_mode_addon.py')
    sources = {}
    for name in names:
        shutil.copy2(ROOT / name, source_dir / Path(name).name)
        sources[name] = sha256(ROOT / name)
    # Preserve the existing Apple SFB host library and the accepted bridge's
    # environment. Only this executable and the explicit mode arguments change.
    arguments = ['<installed-listener>', 'com.apple.CoreSimulator.SimFramebufferServer',
                 '<darwin-frame-socket>', '--runtime', '--width', str(configuration['width']),
                 '--height', str(configuration['height']), '--apple-library', '<unchanged-original-host-SFB>',
                 '--trace-origin', '1', '--scale', str(configuration['preferred_ui_scale']),
                 '--refresh-centihz', str(configuration['refresh_centihz'])]
    lineage = dict(base_bridge_snapshot=str(args.base_snapshot.resolve()),
                   base_bridge_snapshot_sha256=sha256(args.base_snapshot / 'snapshot.json'),
                   accepted_kernel_snapshot=str(args.accepted_provider.resolve()),
                   accepted_kernel_snapshot_sha256=sha256(args.accepted_provider / 'snapshot.json'),
                   kernel_or_server_payloads_included=False, listener_arguments=arguments,
                   source_sha256=sources, component_evidence=str(args.evidence.resolve()),
                   runtime_apple_files_modified=False, simulator_acceptance=False,
                   model='OpenAI gpt-6.1-sol')
    (output / 'addon.json').write_text(json.dumps(lineage, indent=2) + '\n')
    (output / 'README.md').write_text(
        'Replace only the SFB host listener with sfb-listener from this addon.\n'
        'Use addon.json listener_arguments and preserve the existing host environment.\n'
        'The owner stages a new prefix when its installed provider set changes.\n'
        'Retain the accepted kernel/server snapshot named in addon.json.\n'
        'No kernel/server bytes are included. Original Apple files remain unchanged.\n'
        'host-mode-configuration.json records the actual selected Apple device profile\n'
        'and measured Qt output refresh. Re-measure refresh if the display backend changes.\n'
        'The existing CPU backend accepts packed BGRA, supported color-space 1 and SDR.\n'
        'Component proof does not establish SpringBoard geometry or a Simulator screen.\n')
    files = {}
    for file in sorted(output.rglob('*')):
        if file.is_file():
            file.chmod(0o555 if file.name in ('sfb-listener', 'xsim-display-metadata') else 0o444)
            files[str(file.relative_to(output))] = sha256(file)
    manifest = dict(owner='display', frozen=True, runtime_apple_files_modified=False,
                    scope='SFB host display-mode addon only; retain accepted kernel/server', files=files)
    (output / 'snapshot.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (output / 'snapshot.json').chmod(0o444)
    source_dir.chmod(0o555)
    output.chmod(0o555)
    verify_snapshot(output)
    print(json.dumps(dict(snapshot=str(output), sha256=sha256(output / 'snapshot.json'), files=len(files))))


if __name__ == '__main__':
    main()
