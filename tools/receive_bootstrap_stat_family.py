"""Receive the frozen stat family via the established bootstrap R12 lifecycle."""
import json
from pathlib import Path
import subprocess
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_cfprefsd as measurement
r = measurement.prior.receiver
c = r.c
ROOT = c.LARGE / 'bootstrap-stat-family-receiving-20261102-r2'
SENDER = c.LARGE / 'native-stat-family-device-v1/snapshot'
PIN = '66527e47a87c62b2dd9e9225daa41e5db7330862d6fb072a135c413aa220d9af'
SELF = '/workspace/tools/receive_bootstrap_stat_family.py'


def verify(path, pin):
    assert c.sha(path / 'snapshot.json') == pin
    manifest = json.loads((path / 'snapshot.json').read_text())
    assert {str(p.relative_to(path)) for p in path.rglob('*') if p.is_file()} == set(manifest['files']) | {'snapshot.json'}
    for p in [path, *path.rglob('*')]:
        assert not p.is_symlink() and not p.stat().st_mode & 0o222, str(p)
    for name, digest in manifest['files'].items():
        assert c.sha(path / name) == digest, name
    return manifest


def mode(pin=None):
    manifest = verify(SENDER, PIN)
    assert pin is None or pin == PIN
    r.DESCRIPTOR_ROOT = ROOT
    r.DESCRIPTOR_HANDOFF = SENDER
    r.PREPARED = ROOT / 'prepared'
    r.OUT = ROOT / 'artifacts'
    r.PREFIX = c.LARGE / 'bsfr2p'
    receipt = None if pin else json.loads((r.PREPARED / 'receiving.json').read_text())
    r.PROVIDER = PIN if receipt is None else receipt['provider']
    r.ADAPTERS = {n: manifest['files'][n] for n in ('libxsim_kernel.dylib', 'libxsim_kernel_sim.dylib', 'darlingserver', 'libsystem_sim_kernel.dylib')}
    return manifest


def record(label, command):
    ROOT.mkdir(exist_ok=True)
    started = time.time()
    with (ROOT / (label + '.stdout')).open('w') as out, (ROOT / (label + '.stderr')).open('w') as err:
        result = subprocess.run(command, stdout=out, stderr=err)
    c.save(ROOT / (label + '.json'), dict(command=command, exit_code=result.returncode, started_unix=started, elapsed_seconds=time.time()-started))
    return result.returncode


def main():
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        return record(sys.argv[i+1], sys.argv[i+2:])
    measurement.OUT = ROOT
    measurement.SELF = SELF
    r.descriptor_mode = mode
    oldrun = c.run
    def routed(label, command, *args, **kwargs):
        command = [str(c.ROOT / 'tools/receive_bootstrap_stat_family.py') if str(v) == str(c.ROOT / 'tools/measure_bootstrap_mapdb.py') else v for v in command]
        return oldrun(label, command, *args, **kwargs)
    c.run = routed
    # R12 preparation is reused unchanged, including owned prefix cloning,
    # canonical root preservation, frozen provider composition and rollback.
    measurement.main()

if __name__ == '__main__':
    sys.exit(main())
