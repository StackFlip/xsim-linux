"""Opt-in, qualified handoff from the second-boot timer observer to bootstrap.

Set XSIM_FRONTBOARD_BOOTSTRAP_RECEIPT to a successful suite-v1 receipt before
launching run_display_home_input.py. Runs inside xsim-display; never launches a
runtime itself. The input controller waits for ARMED before its first tap.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import observe_frontboard_bootstrap as observer
from tools.launch_qualified_observer import validate, completed, digest, integer

ROOT = Path(__file__).resolve().parents[1]


def inputs():
    return dict(observers=[str(ROOT/'tools/observe_frontboard_bootstrap.py')],
                dependencies=[str(ROOT/'tools/observer_mapped_image.py'), str(Path(__file__).resolve())],
                tests=[str(ROOT/'tests/test_frontboard_bootstrap_observer.py')])


def validate_portable(receipt):
    """Rebase a suite-v1 receipt onto the container's identical source tree.

    Input paths differ at /workspace; names, roles and hashes must match exactly.
    Output logs travel beside the receipt and remain hash authenticated.
    """
    receipt = Path(receipt)
    record = json.loads(receipt.read_text())
    current = inputs()
    if record['contract'] != 'suite-v1' or record['completed'] is not True or record['successful'] is not True:
        raise ValueError('incomplete qualification')
    declared = record['inputs']
    for role, paths in current.items():
        expected = {Path(p).name: digest(p) for p in paths}
        actual = {Path(p).name: h for p, h in declared[role].items()}
        if expected != actual or len(actual) != len(declared[role]):
            raise ValueError('qualification source drift')
    if record['used_inputs'] != sorted(p for group in declared.values() for p in group):
        raise ValueError('unused qualification input')
    for name in ('failures','errors','skips','unexpected_successes'): integer(record[name],0)
    if record['command'][1:] != ['-m','unittest',*[Path(p).stem for p in current['tests']]]:
        raise ValueError('wrong qualification command')
    rebased = dict(record)
    for name in ('stdout','stderr'): rebased[name] = str(receipt.with_suffix('.'+name))
    if integer(record['tests_run']) != completed(rebased):
        raise ValueError('incomplete qualification output')
    return record


def untraced(pid):
    return all(next(l.split()[1] for l in (task/'status').read_text().splitlines()
                    if l.startswith('TracerPid:')) == '0' for task in (Path('/proc')/str(pid)/'task').iterdir())


def capture(root, receipt):
    root = Path(root)
    # Validate before requesting any handoff or touching the target.
    validate_portable(receipt)
    rows = [json.loads(p.read_text()) for p in root.glob('original-*.json')]
    rows = [r for r in rows if any(p.endswith('/SpringBoard.app/SpringBoard') for p in r['images'])]
    if len(rows) != 1: raise ValueError('ambiguous original SpringBoard lifetime')
    identity = rows[0]
    pid = identity['pid']
    proc = Path('/proc')/str(pid)
    def check_birth():
        if (proc/'stat').read_text().rsplit(')',1)[1].split()[19] != str(identity['start_ticks']):
            raise ValueError('SpringBoard lifetime changed during handoff')
    check_birth()
    # Only this launcher's own application-followup observer is asked to stop.
    (root/'application-followup/observer-stop').touch()
    deadline = time.monotonic()+30
    while not untraced(pid):
        check_birth()
        if time.monotonic()>=deadline: raise ValueError('prior SpringBoard observer did not detach')
        time.sleep(.1)
    check_birth()
    identity['maps']=(proc/'maps').read_text()
    if identity['argv_hex'] != (proc/'cmdline').read_bytes().hex(): raise ValueError('SpringBoard argv changed')
    cfg=observer.configuration(identity)
    cfg['stop_path']=str(root/'bootstrap-stop')
    (root/'bootstrap-config.json').write_text(json.dumps(cfg,indent=2))
    script=root/'bootstrap.gdb';script.write_text(observer.render(cfg))
    command=['gdb','-q','-nx','-batch','-p',str(pid),'-x',str(script)]
    started=time.monotonic()
    with (root/'bootstrap.stdout').open('w') as out, (root/'bootstrap.stderr').open('w') as err:
        result=subprocess.run(command,stdout=out,stderr=err,timeout=cfg['total_seconds']+60)
    (root/'bootstrap-launch-result.json').write_text(json.dumps(dict(command=command,
        exit_code=result.returncode,elapsed_seconds=time.monotonic()-started,untraced=untraced(pid))))
    return result.returncode


class BootstrapObserver:
    def __init__(self, root, receipt):
        self.root=Path(root);self.receipt=str(Path(receipt).resolve());self.child=None

    def arm(self):
        # Host validation also ensures copied/edited tools cannot request a handoff.
        validate('suite-v1',self.receipt,**inputs())
        if any((self.root/name).exists() for name in ('bootstrap.stdout','bootstrap-config.json')):
            raise ValueError('preserve existing bootstrap capture; choose a fresh run output')
        container_repo=Path(os.environ.get('XSIM_FRONTBOARD_CONTAINER_REPO','/workspace'))
        receipt=Path(self.receipt)
        if receipt.is_relative_to(ROOT): receipt=container_repo/receipt.relative_to(ROOT)
        command=['docker','exec','--user','root','xsim-display','python3',str(container_repo/'tools/run_frontboard_bootstrap_observer.py'),
                 str(self.root),str(receipt)]
        self.child=subprocess.Popen(command,stdout=(self.root/'bootstrap-controller.stdout').open('w'),
                                    stderr=(self.root/'bootstrap-controller.stderr').open('w'))
        deadline=time.monotonic()+45
        while time.monotonic()<deadline:
            path=self.root/'bootstrap.stdout'
            if path.exists() and 'XSIM_BOOTSTRAP_ARMED ' in path.read_text(): return
            if self.child.poll() is not None: break
            time.sleep(.1)
        raise RuntimeError('bootstrap observer did not arm; no tap sent')

    def close(self):
        (self.root/'bootstrap-stop').touch()
        if self.child is not None: self.child.wait(timeout=30)


if __name__ == '__main__':
    raise SystemExit(capture(*sys.argv[1:]))
