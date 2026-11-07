"""Qualify a frozen provider using the existing kernel-owner component runners."""
from pathlib import Path

from tools import measure_listxattr_path as xattr
from tools import measure_setattrlist_metadata as setter
from tools.build_filesystem_identity import verify_snapshot, sha
from tools.build_semaphore_wait_gate_v91_server import smoke
from tools.observe_native_getcwd import record

CACHE = Path('/mnt/DATA/xsim-linux-cache')
WORK = CACHE / 'kernel-converged-provider-20261107-r1'
OVERLAY = CACHE / 'kernel-converged-20261107-overlay'
EVIDENCE = Path(__file__).resolve().parents[1] / '.cache/evidence/kernel-converged-provider-20261107-r1'


def configure(module, evidence, kind):
    module.WORK = WORK
    module.PREFIX = WORK / 'prefix'
    module.PROVIDER = WORK / 'provider'
    module.OVERLAY = OVERLAY
    module.EVIDENCE = evidence / kind
    module.EVIDENCE.mkdir(exist_ok=False)


def main(components_only=False):
    provider = WORK / 'provider'
    verify_snapshot(provider)
    docker = ['docker', 'exec', '--user', 'root', 'xsim-native']
    def run(name, argv):
        result = record(EVIDENCE, name, argv)
        result.check_returncode()
        return result
    census = run('preflight-census', docker + ['ps', '-eo', 'pid=,stat=,args='])
    if any('darlingserver ' in row and not row.split()[1].startswith('Z') for row in census.stdout.decode().splitlines()):
        raise RuntimeError('Owner server is already live')
    # Preserve the source overlay's directory depth: its runtime links are relative.
    overlay = OVERLAY
    if not overlay.exists():
        run('clone-overlay', docker + ['cp', '-a', '--reflink=auto', str(xattr.OVERLAY), str(overlay)])
    for source, target in [('libxsim_kernel_sim.dylib', 'libxsim_kernel.dylib'),
                           ('libxsim_kernel_base_sim.dylib', 'libxsim_kernel_base.dylib'),
                           ('libsystem_sim_kernel.dylib', 'libsystem_sim_kernel.dylib')]:
        destination = overlay / 'usr/lib/system' / target
        run('unlink-overlay-' + target, docker + ['rm', '-f', str(destination)])
        run('install-overlay-' + target, docker + ['install', '-m', '755', str(provider / source), str(destination)])
    prefix = WORK / 'prefix'
    if not prefix.exists():
        run('clone-prefix', docker + ['cp', '-a', '--reflink=auto', str(CACHE / 'nps89p'), str(prefix)])
    run('prepare-overlay-workdir', docker + ['mkdir', '-p', str(prefix) + '.workdir'])
    for name in ('.init.pid', '.darlingserver.sock'):
        if (prefix / name).exists():
            run('archive-' + name.lstrip('.'), docker + ['mv', str(prefix / name), str(EVIDENCE / ('prior-' + name.lstrip('.')))])
    backup = WORK / 'prior-darlingserver'
    run('backup-server', docker + ['cp', '/usr/bin/darlingserver', str(backup)])
    run('install-server', docker + ['install', '-m', '755', str(provider / 'darlingserver'), '/usr/bin/darlingserver'])
    try:
        if not components_only:
            smoke(provider, prefix, EVIDENCE / 'smoke')
        for module, kind in [(xattr, 'listxattr'), (setter, 'setattrlist')]:
            configure(module, EVIDENCE, kind)
            module.main(1)
    finally:
        census = run('final-census', docker + ['ps', '-eo', 'pid=,stat=,args='])
        if any('darlingserver ' in row and not row.split()[1].startswith('Z') for row in census.stdout.decode().splitlines()):
            raise RuntimeError('Live server remains; do not replace installed provider')
        run('restore-server', docker + ['install', '-m', '755', str(backup), '/usr/bin/darlingserver'])
        restored = run('restored-server-pin', docker + ['sha256sum', '/usr/bin/darlingserver'])
        if restored.stdout.decode().split()[0] != sha(backup):
            raise RuntimeError('Server restoration hash mismatch')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--attempt', type=int, choices=(1, 2, 3), default=1)
    parser.add_argument('--components-only', action='store_true')
    args = parser.parse_args()
    if args.components_only or args.attempt > 1:
        EVIDENCE = EVIDENCE / ('components' if args.components_only else 'attempt' + str(args.attempt))
        EVIDENCE.mkdir(exist_ok=False)
    main(args.components_only)
