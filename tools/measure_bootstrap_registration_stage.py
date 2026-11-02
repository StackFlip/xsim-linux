"""R4 stage capture; reuse R3's owned prefix and reversible namespace repair."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_bundle_node as prior
from tools.observe_bootstrap_registration_stage import configuration, render
from tools.observe_native_getcwd import record

ROOT = prior.c.LARGE/'bootstrap-lsd-registration-stage-20261102-r4'
SELF = '/workspace/tools/measure_bootstrap_registration_stage.py'


def marker_lifetime(output,prepared,prefix):
    """Reuse R3's uniquely measured marker, keeping prefix/PID checks."""
    marker=Path(prefix)/'.init.pid'
    if not marker.exists():return None
    pid=int(marker.read_text())
    paths=[prepared/'candidate-owner.stdout',
           *(Path(output).parent).glob('run*/candidate-owner.stdout'),
           *(prior.c.LARGE/'bootstrap-lsd-bundle-node-20261102-r3/artifacts').glob('run*/candidate-owner.stdout'),
           *(prior.c.LARGE/'bootstrap-stat-family-receiving-20261102-r2/artifacts').glob('run*/candidate-owner.stdout')]
    matches=[json.loads(path.read_text())['server'][0] for path in dict.fromkeys(paths) if path.exists()]
    matches=[row for row in matches if row['pid']==pid and row['argv'][1]==prefix]
    if len(matches)!=1:raise ValueError('candidate marker lacks unique measured prefix/PID lifetime')
    return matches[0]


def capture(output):
    names=['tools/observe_bootstrap_registration_stage.py','tools/measure_bootstrap_registration_stage.py',
           'tools/observe_bootstrap_bundle_node.py','tools/measure_bootstrap_bundle_node.py',
           'tools/observe_lsd_registration.py','tools/observe_bootstrap_stat_route.py',
           'tests/test_bootstrap_registration_stage.py','tests/test_bootstrap_stat_route_observer.py']
    prior.c.save(Path(output)/'stage-source-pins.json',{name:prior.c.sha(prior.c.ROOT/name) for name in names})
    return ORIGINAL_CAPTURE(output)


ORIGINAL_CAPTURE=prior.capture


def original():
    # No authored probe is necessary: raw adapter calls are observed in lsd.
    prior.analysis_view()
    try:
        prior.c.run('disk-floor-original',['python3','/workspace/tools/disk_floor.py'])
        prior.m.original_run()
    finally:
        prior.analysis_view(reverse=True)


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        index=sys.argv.index('--record')
        return record(ROOT,sys.argv[index+1],sys.argv[index+2:],10800).returncode
    prior.ROOT=ROOT
    prior.SELF=SELF
    prior.configuration=configuration
    prior.render=render
    prior.capture=capture
    prior.probe_then_original=original
    prior.r.candidate_marker_lifetime=marker_lifetime
    oldrun=prior.c.run
    def routed(label,command,*args,**kwargs):
        command=[SELF if str(v)=='/workspace/tools/measure_bootstrap_bundle_node.py' else str(prior.c.ROOT/'tools/measure_bootstrap_registration_stage.py') if str(v)==str(prior.c.ROOT/'tools/measure_bootstrap_bundle_node.py') else v for v in command]
        return oldrun(label,command,*args,**kwargs)
    prior.c.run=routed
    prior.main()


if __name__=='__main__':
    sys.exit(main())
