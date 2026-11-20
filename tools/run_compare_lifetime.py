"""Round-three comparison lifetime (2026-11-20): one plain lifetime of build A, B or C.

Holds the shared live lock for the whole lifetime, runs the v1 base lifetime
(disk floor, fresh container, prepare, sampler, controller) on the owned
container, with the controller overlay that holds home for XSIM_HOME_DWELL
seconds before the Settings tap. No debugger or observer is attached. The
per-lifetime reduction runs afterwards (tools/reduce_compare_lifetime.py).
"""
import fcntl
import json
import subprocess
import sys
import time

from tools import build_compare_bundles as bundles, run_v1_base as base

CONTAINER = 'xsim-clean-token-compare-claude'
SAMPLER = 'xsim-token-cpu-compare-claude'
LOCK = '/mnt/DATA/xsim-linux-cache/.token-race-live.lock'
OVERLAY = bundles.ROOT / 'controller-dwell'
DWELL = 190  # seconds: the +180 s home frame plus one 10 s frame interval
BUILDS = ('A', 'B', 'C')
WAIT_LIMIT = 1800


def other_live(names=None):
    """Other xsim containers whose processes include a server or launchd."""
    names = names if names is not None else subprocess.check_output(['docker', 'ps', '--format', '{{.Names}}'], text=True).splitlines()
    found = []
    for name in names:
        if name.startswith('xsim-') and name != CONTAINER:
            text = subprocess.check_output(['docker', 'top', name, '-eo', 'pid,comm'], text=True)
            if any(line.split() and line.split()[-1] in ('darlingserver', 'launchd', 'launchd_sim') for line in text.splitlines()):
                found.append(name)
    return found


def environment(stock):
    def env(root):
        result = stock(root)
        result['PYTHONPATH'] = str(OVERLAY)
        result['XSIM_HOME_DWELL'] = str(DWELL)
        return result
    return env


def run(name, build):
    if build not in BUILDS or not name.startswith('r') or not name[1:].isdigit():
        raise ValueError('rN A|B|C')
    bundles.route()
    bundles.verify(bundles.ROOT / ('b-' + build))
    base.EVIDENCE = bundles.EVIDENCE
    base.common.EVIDENCE = bundles.EVIDENCE
    base.BASE = bundles.ROOT
    base.BUILD = bundles.ROOT / ('b-' + build)
    base.CONTAINER = CONTAINER
    base.environment = environment(base.environment)
    sampler = base.helper(SAMPLER)
    sampler[-1:-1] = ['-v', str(base.REPO) + ':' + str(base.REPO)]
    base.sampler_command = lambda: list(sampler)
    original = base.common.command

    def command(label, args, **kwargs):
        if label == name + '-launch':
            started = time.time()
            while True:
                names = other_live()
                if not names:
                    break
                if time.time() - started > WAIT_LIMIT:
                    raise RuntimeError('other owners still live: ' + repr(names))
                bundles.note(name + ' waiting for other owners ' + repr(names))
                time.sleep(20)
            original(name + '-other-containers', ['docker', 'ps'])
            kwargs['cwd'] = OVERLAY
        return original(label, args, **kwargs)

    base.common.command = command
    with open(LOCK, 'a') as lock:
        waited = time.time()
        bundles.note(f'{name} build {build}: waiting for live lock')
        fcntl.flock(lock, fcntl.LOCK_EX)
        bundles.note(f'{name} build {build}: lock acquired after {time.time() - waited:.1f}s')
        try:
            record = base.run(name)
        finally:
            bundles.note(f'{name} build {build}: lock released')
    (bundles.EVIDENCE / (name + '-build.json')).write_text(json.dumps(dict(
        name=name, build=build, bundle=str(base.BUILD),
        snapshot_sha256=bundles.sha(base.BUILD / 'provider/snapshot.json'),
        controller_overlay_sha256=bundles.sha(OVERLAY / 'snapshot.json'), dwell=DWELL), indent=2))
    return record


def pairs(args):
    """'r2:B r3:C' -> [('r2', 'B'), ('r3', 'C')], validated before any start."""
    result = [tuple(a.split(':')) for a in args]
    for item in result:
        if len(item) != 2 or item[1] not in BUILDS or not item[0].startswith('r') or not item[0][1:].isdigit():
            raise ValueError('rN:A|B|C ' + repr(item))
    return result


def sequence(args):
    """Lifetimes in order, each reduced before the next; stop on a runner error."""
    from tools import icon_slots, reduce_compare_lifetime as reduce
    for name, build in pairs(args):
        run(name, build)
        try:
            reduce.reduce(bundles.ROOT / name, name, bundles.EVIDENCE)
            frames = sorted((bundles.EVIDENCE / (name + '-frames')).glob('home+*.png'))
            (bundles.EVIDENCE / (name + '-icon-slots.json')).write_text(json.dumps([icon_slots.compare(p) for p in frames], indent=2))
            bundles.note(f'{name} build {build}: reduced')
        except Exception as error:  # a tree without home still lets the next lifetime run
            bundles.note(f'{name} build {build}: reduction failed: {error!r}')


if __name__ == '__main__':
    if sys.argv[1] == 'sequence':
        sequence(sys.argv[2:])
    else:
        run(sys.argv[1], sys.argv[2])
