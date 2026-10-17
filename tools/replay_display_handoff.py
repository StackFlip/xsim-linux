#!/usr/bin/env python3
"""Replay a frozen composition in xsim-display only; no mutable code or builds."""
import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('DPREFIX', type=Path)
    args = parser.parse_args()
    snapshot, prefix = args.snapshot.resolve(), args.DPREFIX.resolve()
    large = Path('/mnt/DATA/xsim-linux-cache')
    if prefix.parent != large or not prefix.name.startswith('display-') or prefix.exists():
        raise ValueError('replay requires a fresh display-owned prefix')
    from run_simulator_bootstrap import verify_snapshot, sha256
    verify_snapshot(snapshot)
    # These are original mounted data paths and socket locations, not code or
    # provider inputs. All Python imports below come from the frozen tools.
    import build_apple_surface_probe as apple
    apple.ROOT = Path('/home/sal/dev/xsim-linux')
    apple.RUNTIME = apple.ROOT / '.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
    import verify_native_display as display
    display.ROOT = apple.ROOT
    display.APPLE = apple.ROOT / '.cache/large/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Frameworks/SimFramebuffer.framework/Versions/A/SimFramebuffer'
    from verify_ui_bridge_handoff import Runner
    evidence = large / (prefix.name + '-evidence')
    evidence.mkdir()
    # Expose the large evidence directory through the required repository path.
    link = apple.ROOT / '.cache/evidence' / prefix.name
    link.symlink_to(evidence, target_is_directory=True)
    runner = Runner(evidence)
    provider = large / (prefix.name + '-provider')
    overlay = large / (prefix.name + '-overlay')
    device = large / (prefix.name + '-device')
    tools = snapshot / 'tools'
    def run(phase, argv, bound):
        result = runner.run(phase, argv, bound)
        print(json.dumps(result), flush=True)
        if result['exit_code'] != 0:
            raise RuntimeError(phase + ' failed')
    # Run preparation in-process so it uses the original data paths above.
    import prepare_display_native
    sys.argv = ['prepare_display_native.py', '--source-snapshot', str(snapshot / 'provider'),
                '--output', str(provider), '--overlay', str(overlay), '--prefix', str(prefix), '--install']
    import time, contextlib, io
    started = time.monotonic()
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        prepare_display_native.main()
    (evidence / 'install-provider.json').write_text(json.dumps({
        'command': [sys.executable, str(tools / 'replay_display_handoff.py'), str(snapshot), str(prefix)],
        'phase': 'prepare_display_native', 'arguments': sys.argv, 'exit_code': 0,
        'stdout': out.getvalue(), 'stderr': err.getvalue(), 'elapsed_seconds': time.monotonic() - started}, indent=2) + '\n')
    # Stage beside the prefix, leaving Darling to initialize its missing root.
    run('install-bridge', [sys.executable, '-B', str(tools / 'install_display_handoff.py'), str(snapshot), str(prefix)], 60)
    run('startup', [sys.executable, '-B', str(tools / 'start_display_native.py'), '--prefix', str(prefix),
        '--provider', str(provider / 'snapshot.json'), '--overlay', str(overlay), '--evidence', str(evidence / 'startup'),
        '--log', str(large / (prefix.name + '-logs/server.log'))], 90)
    server = json.loads((evidence / 'startup/verification.json').read_text())['server']
    bridge_evidence = evidence / 'bridge'
    bridge_evidence.mkdir()
    composition = json.loads((snapshot / 'composition.json').read_text())
    (bridge_evidence / 'runtime-image-sha256.txt').write_text(composition['original_runtime_dmg_sha256'] + '  /runtime-image.dmg\n')
    # Execute the byte-identical v41 verifier with only its import-time original
    # data locations supplied above. No verifier logic is replaced.
    sys.argv = [str(tools / 'verify_ui_bridge_handoff.py'), '--qt-input', '--xvfb',
                '--handoff', str(prefix.with_name(prefix.name + '-bridge')), '--prefix', str(prefix),
                '--overlay', str(overlay), '--device', str(device), '--provider', str(provider / 'snapshot.json'),
                '--evidence', str(bridge_evidence), '--run-id', 'FrozenInstallV41',
                '--next-mach-probe', str(snapshot / 'dispatch-mach-source-probe'),
                '--server-pid', str(server['pid']), '--server-starttime', str(server['starttime'])]
    started = time.monotonic()
    import verify_ui_bridge_handoff
    out, err = io.StringIO(), io.StringIO()
    code = 0
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            verify_ui_bridge_handoff.main()
    except SystemExit as result:
        code = result.code
    record = {'command': sys.argv, 'exit_code': code, 'stdout': out.getvalue(), 'stderr': err.getvalue(),
              'elapsed_seconds': time.monotonic() - started, 'snapshot_sha256': sha256(snapshot / 'snapshot.json'),
              'original_runtime_dmg_sha256': composition['original_runtime_dmg_sha256'],
              'dmg_digest_inherited_from_v41': True}
    (evidence / 'verifier.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record), flush=True)
    raise SystemExit(code)


if __name__ == '__main__':
    main()
