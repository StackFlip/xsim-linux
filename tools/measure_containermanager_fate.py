"""Passive bootstrap manager lifetime capture using the existing owner lifecycle.

No debugger, process-memory reads, signals, or new cleanup operations.
"""
import argparse
import contextlib
import json
import math
from pathlib import Path
import shutil
import sys
import threading
import time
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_group_reply as group

c = group.c
OUT = c.LARGE / 'bootstrap-containermanagerd-fate-20261105-r1' / 'run1'
SELF = '/workspace/tools/measure_containermanager_fate.py'
IMAGE = 'usr/libexec/containermanagerd_system'
IMAGE_SHA = '70b2d4aca8aa41e43ccbfe04ae149ed4323a82af7331f649288d335965a9eed4'


def snapshot(root):
    """Keep kernel text verbatim; stat's exit_code remains a raw wait status."""
    result = {}
    for name in ('status', 'stat', 'wchan', 'maps'):
        try:
            result[name] = (root / name).read_text()
        except OSError as error:
            result[name] = {'error': repr(error)}
    result['tasks'] = {}
    try:
        for task in (root / 'task').iterdir():
            try:
                result['tasks'][task.name] = (task / 'stat').read_text()
            except OSError as error:
                result['tasks'][task.name] = {'error': repr(error)}
    except OSError as error:
        result['task_error'] = repr(error)
    return result


def selected(process):
    return bool(process['argv'] and Path(process['argv'][0]).name in
                ('containermanagerd_system', 'containermanagerd', 'lsd', 'launchd_sim'))


class Sampler:
    def __init__(self, output):
        self.output = output
        self.stop = threading.Event()
        self.first = None
        self.lsd_first = None
        self.alive = False
        self.error = None

    def run(self):
        try:
            with (self.output / 'manager-samples.jsonl').open('x') as stream:
                while not self.stop.is_set():
                    now = time.monotonic()
                    rows = []
                    for process in c.census():
                        if selected(process):
                            root = Path('/proc', str(process['pid']))
                            # Restrict selection to this run's owned candidate.
                            chain = {p['pid']: p for p in c.census()}
                            ancestor = process
                            for _ in range(12):
                                if ancestor['comm'] == 'darlingserver':
                                    break
                                ancestor = chain.get(ancestor['ppid'], {})
                                if not ancestor:
                                    break
                            if ancestor.get('argv', [None, None])[1:2] != [str(group.PREFIX)]:
                                continue
                            rows.append(dict(process=process, snapshot=snapshot(root)))
                    if rows and self.first is None:
                        self.first = now
                    if self.lsd_first is None and any(
                            Path(row['process']['argv'][0]).name == 'lsd'
                            for row in rows):
                        self.lsd_first = now
                    self.alive = any(row['process']['state'] != 'Z' for row in rows)
                    stream.write(json.dumps(dict(monotonic=now, unix_time=time.time(), rows=rows))+'\n')
                    stream.flush()
                    self.stop.wait(.2)
        except BaseException as error:
            self.error = repr(error)


def remaining_window(start, duration, now):
    return max(0, math.ceil(start + duration - now))


@contextlib.contextmanager
def binding(post_helper_seconds=90, lsd_seconds=0):
    args = SimpleNamespace(output=OUT, qualification='', owner_qualification='',
                           sequence=1, observation='getgroups', recovery_output=None)
    raw_run = c.run
    # Exact prior owner receipt, checked by the existing marker validator.
    receipt = group.ROOT / 'artifacts/group-reply-r12/run12/candidate-owner.stdout'
    old_receipts = group.CANDIDATE_MARKER_RECEIPTS
    group.CANDIDATE_MARKER_RECEIPTS += (
        (receipt, '82249f092125aad3df77ed40415eac8fd8f00c93bfd40f940e74c90bab2a5f16'),
        (c.LARGE / 'bootstrap-containermanagerd-fate-20261105-r1/run1/candidate-owner.stdout',
         '455ae5b2857e58d25ab743a959693cfc8be59824d7e4f86d6b8f783bd9932815'),
        (c.LARGE / 'bootstrap-lsd-class10-receiver-20261105-r1/run1/candidate-owner.stdout',
         '2443e3ba049dce193679d2a393e2517fa1c2fa7f6622ac281d91be3b8128b1e0'),
    )
    try:
        with group.lifecycle(args):
            c.POST_HELPER_SECONDS = post_helper_seconds
            sampler = Sampler(OUT)
            worker = None
            def run(label, command, *positional, **keywords):
                nonlocal worker
                command = list(command)
                scripts = ('/workspace/tools/run_bootstrap_lsd_user_container.py',
                           str(c.ROOT / 'tools/run_bootstrap_lsd_user_container.py'))
                command = [SELF if v in scripts and command[0] == 'docker' else
                           str(c.ROOT / 'tools/measure_containermanager_fate.py') if v in scripts else v
                           for v in command]
                if label in ('candidate-start', 'load-original', 'genuine-request') or any(
                        str(v).endswith('/start_bootstrap_native.py') for v in command):
                    floor = c.DOCKER + ['python3', '/workspace/tools/disk_floor.py'] if command[0] == 'docker' else [
                        sys.executable, str(c.ROOT / 'tools/disk_floor.py')]
                    raw_run('disk-floor-'+label, floor, 60)
                if '--post-helper-seconds' in command:
                    command[command.index('--post-helper-seconds') + 1] = str(post_helper_seconds)
                if lsd_seconds and SELF in command:
                    command += ['--lsd-seconds', str(lsd_seconds)]
                if label == 'original-run':
                    raw_run('image-preflight', c.DOCKER+['python3', SELF, '--preflight'], 14400)
                    positional = (max(positional[0], lsd_seconds + 600), *positional[1:])
                if label == 'load-original':
                    worker = threading.Thread(target=sampler.run)
                    worker.start()
                if label == 'unload-original' and worker:
                    # Keep the original process alive for its full passive interval.
                    while sampler.first is not None and sampler.alive and time.monotonic() < sampler.first+180:
                        if sampler.error:
                            raise RuntimeError(sampler.error)
                        time.sleep(.2)
                    sampler.stop.set()
                    worker.join(10)
                    c.save(OUT/'manager-sampling-result.json', dict(first=sampler.first,
                        ended=time.monotonic(), alive=sampler.alive, error=sampler.error))
                    # The lifecycle retains bounded server windows and complete job logs.
                    # Do not extend the window by copying the multi-GB server log.
                result = raw_run(label, command, *positional, **keywords)
                if label == 'genuine-request' and lsd_seconds:
                    deadline = time.monotonic() + 180
                    while sampler.lsd_first is None and time.monotonic() < deadline:
                        if sampler.error:
                            raise RuntimeError(sampler.error)
                        time.sleep(.2)
                    if sampler.lsd_first is None:
                        raise RuntimeError('lsd not passively observed within startup deadline')
                    c.POST_HELPER_SECONDS = remaining_window(
                        sampler.lsd_first, lsd_seconds, time.monotonic())
                    c.save(OUT/'lsd-window.json', dict(first_monotonic=sampler.lsd_first,
                        duration_seconds=lsd_seconds, deadline_monotonic=sampler.lsd_first+lsd_seconds,
                        remaining_seconds=c.POST_HELPER_SECONDS))
                return result
            c.run = run
            try:
                yield
            finally:
                sampler.stop.set()
                if worker:
                    worker.join(10)
                c.run = raw_run
    finally:
        group.CANDIDATE_MARKER_RECEIPTS = old_receipts


def main():
    global OUT
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--verify-restored', action='store_true')
    parser.add_argument('--container-action')
    parser.add_argument('--role', default='accepted')
    parser.add_argument('--output')
    parser.add_argument('--power-socket')
    parser.add_argument('--candidate-state')
    parser.add_argument('--post-helper-seconds', type=int, default=90)
    parser.add_argument('--lsd-seconds', type=int, default=0)
    for flag in ('container-result', 'parent-start-observation', 'resource-identifier'):
        parser.add_argument('--'+flag, action='store_true')
    args = parser.parse_args()
    if args.output:
        OUT = Path(args.output)
    if args.post_helper_seconds < 0 or args.lsd_seconds < 0:
        parser.error('window durations must be nonnegative')
    with binding(args.post_helper_seconds, args.lsd_seconds):
        if args.preflight:
            group.preflight(OUT)
            group.verify_preflight(OUT)
            c.save(OUT/'manager-image.json', dict(path=str(c.RT/IMAGE), sha256=c.sha(c.RT/IMAGE)))
            assert c.sha(c.RT/IMAGE) == IMAGE_SHA
        elif args.container_action:
            c.container_action(args.container_action, args.role)
        elif args.original:
            c.original_run()
        elif args.verify_restored:
            c.verify_settled('final-settled')
        elif args.execute:
            OUT.mkdir(parents=True, exist_ok=False)
            staged = False
            try:
                c.run('entry-owner', c.inner('inspect'))
                c.run('stage-runtime', c.inner('stage-runtime', 'candidate'))
                staged = True
                c.measure()
            finally:
                if staged:
                    c.run('reverse-runtime', c.inner('reverse-runtime', 'candidate'))
                c.verify_settled('final-settled')
                old = group.r.OUT
                try:
                    group.r.OUT = OUT
                    group.r.independent()
                finally:
                    group.r.OUT = old
        else:
            parser.error('an action is required')


if __name__ == '__main__':
    main()
