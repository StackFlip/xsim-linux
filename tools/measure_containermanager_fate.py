"""Passive bootstrap manager lifetime capture using the existing owner lifecycle.

No debugger, process-memory reads, signals, or new cleanup operations.
"""
import argparse
import contextlib
import json
import math
import os
import plistlib
from pathlib import Path
import shutil
import subprocess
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
GROUP_ROOT = c.LARGE / 'bootstrap-lsd-groups-store-save-20261105-r1'
GROUP_HELPER = c.LARGE / 'bootstrap-host-rendezvous-groups-20261105-r1'
GROUP_PREFIX = c.LARGE / 'bgs5p'
GROUP_MODE = False
OWNERSHIP_ROOT = None
STORE_OBSERVER = False
SKIP_IPC_COMPARISON = False
LSD_STARTUP_SECONDS = 600
IMAGE_SHA = '70b2d4aca8aa41e43ccbfe04ae149ed4323a82af7331f649288d335965a9eed4'


def relocate_groups(value, old_prepared, old_prefix):
    if isinstance(value, str):
        return value.replace(str(old_prepared), str(GROUP_ROOT / 'prepared')).replace(str(old_prefix), str(GROUP_PREFIX))
    if isinstance(value, list):
        return [relocate_groups(v, old_prepared, old_prefix) for v in value]
    if isinstance(value, dict):
        return {k: relocate_groups(v, old_prepared, old_prefix) for k, v in value.items()}
    return value


def select_groups():
    group.PREPARED = GROUP_ROOT / 'prepared'
    group.PREFIX = GROUP_PREFIX
    group.seeding.PREPARED = group.PREPARED
    group.seeding.PREFIX = GROUP_PREFIX
    group.seeding.previous.PREPARED = group.PREPARED
    group.observer.PROVIDER_SHA = c.sha(group.PREPARED / 'provider/snapshot.json')
    files = json.loads((group.PREPARED / 'provider/snapshot.json').read_text())['files']
    group.observer.BASE_SHA = files['libxsim_kernel_base_sim.dylib']
    group.observer.TOP_SHA = files['libxsim_kernel_sim.dylib']
    group.observer.SERVER_SHA = files['darlingserver']


def prepare_receiving(source, destination, prefix, provider):
    """Receive a verified frozen provider into a fresh owned cold composition."""
    from tools.observe_native_getcwd import record
    from tools.receive_bootstrap_stat_family import verify
    global GROUP_ROOT
    source, destination, prefix, provider = map(Path, (source, destination, prefix, provider))
    manifest = verify(provider, c.sha(provider / 'snapshot.json'))
    if prefix.exists() or destination.exists():
        raise ValueError('receiving paths must be fresh')
    old = json.loads((source / 'prepared/candidate-state.json').read_text())
    old_prefix = Path(old['names']['prefix'])
    if any(p['state'] != 'Z' and str(old_prefix) in p['argv'] for p in c.census()):
        raise ValueError('source prefix is live')
    GROUP_ROOT = source
    prepare_ownership(destination)
    for src, dst in ((old_prefix, prefix), (Path(str(old_prefix)+'-bridge'), Path(str(prefix)+'-bridge'))):
        record(destination, 'clone-'+dst.name, group.r.cold_prefix_clone_command(src, dst), 600).check_returncode()
    for name in ('.init.pid', '.darlingserver.sock'):
        (prefix / name).unlink(missing_ok=True)
    finish_receiving(destination, prefix, provider, old_prefix, manifest, source)


def finish_receiving(destination, prefix, provider, old_prefix, manifest, source):
    from tools.observe_native_getcwd import record
    prepared = destination / 'prepared'
    record(destination, 'receiving-authoring-owner', c.DOCKER + ['chown',
        f'{os.getuid()}:{os.getgid()}', str(prepared)]).check_returncode()
    (prepared / 'provider').rename(prepared / 'source-provider')
    shutil.copytree(provider, prepared / 'provider', symlinks=True)
    def relocate(value):
        if isinstance(value, str): return value.replace(str(old_prefix), str(prefix))
        if isinstance(value, list): return [relocate(v) for v in value]
        if isinstance(value, dict): return {k:relocate(v) for k,v in value.items()}
        return value
    config = prepared / 'configuration'
    for path in config.rglob('*'):
        if not path.is_file() or path.is_symlink(): continue
        if path.suffix == '.plist': path.write_bytes(plistlib.dumps(relocate(plistlib.loads(path.read_bytes())), sort_keys=False))
        elif path.suffix == '.json': c.save(path, relocate(json.loads(path.read_text())))
        else: path.write_text(relocate(path.read_text()))
    contents = json.loads((config/'manifest.json').read_text())
    contents['generated_files'] = {n:c.sha(config/n) for n in contents['generated_files']}
    c.save(config/'manifest.json', contents)
    state = relocate(json.loads((prepared/'candidate-state.json').read_text()))
    state.update(source_snapshot_sha256=c.sha(provider/'snapshot.json'),
                 providers={n:manifest['files'][n] for n in state['providers']})
    c.save(prepared/'candidate-state.json', state)
    spec = relocate(json.loads((prepared/'run-spec.json').read_text()))
    spec.update(manifest_sha256=c.sha(config/'manifest.json'), job_sha256=c.sha(config/'jobs/com.apple.lsd.plist'))
    c.save(prepared/'run-spec.json', spec)
    c.save(destination/'receiving.json', dict(source=str(source), prefix=str(prefix),
        provider=str(provider), snapshot_sha256=c.sha(provider/'snapshot.json'), verified_files=manifest['files']))


def prepare_ownership(destination):
    """Cold-copy owned state, retaining the provider set and existing prefix."""
    from tools.observe_native_getcwd import record
    global GROUP_ROOT
    source = GROUP_ROOT / 'prepared'
    destination = Path(destination)
    if destination.exists() or destination.resolve().is_relative_to(source.resolve()):
        raise ValueError('ownership destination must be new and outside source')
    destination.mkdir(parents=True)
    command = group.r.cold_prefix_clone_command(source, destination / 'prepared')
    record(destination, 'cold-clone', command, 600).check_returncode()
    GROUP_ROOT = destination
    prepared = destination / 'prepared'
    record(destination, 'clone-authoring-owner', c.DOCKER + ['chown', '-R', '-h',
        f'{os.getuid()}:{os.getgid()}', *[str(prepared / name) for name in
        ('configuration', 'overlay', 'run-spec.json', 'candidate-state.json')]]).check_returncode()
    for link in (prepared / 'overlay').rglob('*'):
        if link.is_symlink():
            target = Path(os.path.normpath(str(link.parent / os.readlink(link))))
            # Relative links already follow the clone; only absolute old paths move.
            if target.is_relative_to(source):
                link.unlink()
                link.symlink_to(os.path.relpath(prepared / target.relative_to(source), link.parent))
    config = prepared / 'configuration'
    for path in config.rglob('*'):
        if not path.is_file() or path.is_symlink():
            continue
        path.chmod(0o644)
        if path.suffix == '.plist':
            path.write_bytes(plistlib.dumps(relocate_groups(plistlib.loads(path.read_bytes()), source, GROUP_PREFIX), sort_keys=False))
        elif path.suffix == '.json':
            c.save(path, relocate_groups(json.loads(path.read_text()), source, GROUP_PREFIX))
        else:
            path.write_text(relocate_groups(path.read_text(), source, GROUP_PREFIX))
    manifest = json.loads((config / 'manifest.json').read_text())
    manifest['generated_files'] = {name: c.sha(config / name) for name in manifest['generated_files']}
    c.save(config / 'manifest.json', manifest)
    for name in ('run-spec.json', 'candidate-state.json'):
        value = relocate_groups(json.loads((prepared / name).read_text()), source, GROUP_PREFIX)
        if name == 'run-spec.json':
            value.update(manifest_sha256=c.sha(config / 'manifest.json'),
                         job_sha256=c.sha(config / 'jobs/com.apple.lsd.plist'))
        c.save(prepared / name, value)
    data = prepared / 'device/data'
    paths = [data, data / 'var/db', data / 'var/db/lsd']
    stat_command = c.DOCKER + ['stat', '-c', '%n uid=%u gid=%g mode=%a', *map(str, paths)]
    record(destination, 'ownership-before', stat_command).check_returncode()
    record(destination, 'ownership-change', c.DOCKER + ['chown', '-R', '-h', '1000:1000', str(data)], 600).check_returncode()
    record(destination, 'ownership-after', stat_command).check_returncode()


def prepare_groups():
    """Clone cold bootstrap state; only authored paths and helper pins change."""
    from tools.observe_native_getcwd import record
    old, prefix = group.PREPARED, group.PREFIX
    prepared = GROUP_ROOT / 'prepared'
    assert not prepared.exists() and not GROUP_PREFIX.exists()
    assert not any(p['state'] != 'Z' and str(prefix) in p['argv'] for p in c.census())
    manifest = json.loads((GROUP_HELPER / 'snapshot.json').read_text())
    assert not GROUP_HELPER.stat().st_mode & 0o222
    for name, digest in manifest['files'].items():
        assert c.sha(GROUP_HELPER / name) == digest
        assert not (GROUP_HELPER / name).stat().st_mode & 0o222
    GROUP_ROOT.mkdir(exist_ok=True)
    prepared.mkdir()
    for src, dst in ((prefix, GROUP_PREFIX), (Path(str(prefix)+'-bridge'), Path(str(GROUP_PREFIX)+'-bridge'))):
        command = group.r.cold_prefix_clone_command(src, dst)[len(c.DOCKER):]
        record(GROUP_ROOT, 'clone-'+dst.name, command, 600).check_returncode()
    for name in ('.init.pid', '.darlingserver.sock'):
        (GROUP_PREFIX / name).unlink(missing_ok=True)
    for name in ('overlay', 'configuration', 'device', 'dependencies', 'provider'):
        record(GROUP_ROOT, 'clone-'+name, ['cp', '-a', '--reflink=always', old/name, prepared/name], 600).check_returncode()
    relocate = lambda value: relocate_groups(value, old, prefix)
    for original in (old/'overlay').rglob('*'):
        if original.is_symlink():
            target = relocate(os.path.normpath(str(original.parent/os.readlink(original))))
            link = prepared/'overlay'/original.relative_to(old/'overlay')
            link.unlink()
            link.symlink_to(os.path.relpath(target, link.parent))
    config = prepared / 'configuration'
    for path in config.rglob('*'):
        if not path.is_file():
            continue
        path.chmod(0o644)
        if path.suffix == '.plist':
            path.write_bytes(plistlib.dumps(relocate(plistlib.loads(path.read_bytes())), sort_keys=False))
        elif path.suffix == '.json':
            c.save(path, relocate(json.loads(path.read_text())))
        else:
            path.write_text(relocate(path.read_text()))
    numeric = GROUP_HELPER/'bootstrap-numeric-exec'
    parent = config/'parent-job.plist'
    job = plistlib.loads(parent.read_bytes())
    job['ProgramArguments'][0] = '/Volumes/SystemRoot'+str(numeric)
    parent.write_bytes(plistlib.dumps(job, sort_keys=False))
    data = json.loads((config/'manifest.json').read_text())
    data['receiving_selection'].update(numeric_parent_wrapper='/Volumes/SystemRoot'+str(numeric),
                                      numeric_parent_wrapper_sha256=c.sha(numeric))
    data['generated_files'] = {name:c.sha(config/name) for name in data['generated_files']}
    c.save(config/'manifest.json', data)
    group.seeding.prepare_log_sink(data, prepared)
    spec = relocate(json.loads((old/'run-spec.json').read_text()))
    spec.update(numeric_wrapper=str(numeric), numeric_wrapper_sha256=c.sha(numeric),
                numeric_wrapper_source=str(GROUP_HELPER/'bootstrap_numeric_exec.c'),
                manifest_sha256=c.sha(config/'manifest.json'), job_sha256=c.sha(config/'jobs/com.apple.lsd.plist'))
    # Both original launchd_sim and the genuine request use the verified helper.
    spec['exact_command'] = ['/Volumes/SystemRoot'+str(numeric) if v.endswith('/bootstrap-numeric-exec') else v for v in spec['exact_command']]
    spec['numeric_wrapper'] = str(numeric)
    c.save(prepared/'run-spec.json', spec)
    state = relocate(json.loads((old/'candidate-state.json').read_text()))
    c.save(prepared/'candidate-state.json', state)
    c.save(GROUP_ROOT/'groups-preparation.json', dict(helper_snapshot=str(GROUP_HELPER/'snapshot.json'),
        helper_snapshot_sha256=c.sha(GROUP_HELPER/'snapshot.json'), kernel_snapshot_sha256=state['source_snapshot_sha256'],
        old_prefix=str(prefix), prefix=str(GROUP_PREFIX), apple_files_modified=False))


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


def wait_for_idle(output, sample=None, sleep=time.sleep):
    """Record the brief's host gate without operating on another owner."""
    output = Path(output)
    started = time.time()
    if sample is None:
        def sample():
            command = ['pgrep', '-af', 'unittest|measure_display_render_present|run_display_passive_capture']
            result = subprocess.run(command, capture_output=True, text=True)
            if result.returncode not in (0, 1):
                raise RuntimeError(result.stderr)
            return dict(command=command, exit_code=result.returncode,
                        stdout=result.stdout, stderr=result.stderr, load1=os.getloadavg()[0])
    with (output / 'idle-observations.jsonl').open('x') as stream:
        while True:
            row = dict(sample(), unix_time=time.time())
            stream.write(json.dumps(row)+'\n'); stream.flush()
            if row['exit_code'] == 1 and row['load1'] < 6:
                c.save(output / 'idle-complete.json', dict(started_unix_time=started,
                    ended_unix_time=row['unix_time'], elapsed_seconds=row['unix_time']-started, final=row))
                return
            sleep(30)


def store_observer_command(output):
    command = c.DOCKER + ['python3', '-m', 'tools.observe_bootstrap_store_replace', str(output), str(GROUP_PREFIX)]
    if c.sha(group.PREPARED / 'provider/snapshot.json') == '06ff37a1dff125379fa33da18b07186e30cf089c9f58cd48f53badaed90f5357':
        command.append('setattrlist')
    return command


def store_inventory(output):
    directory = group.PREPARED / 'device/data/var/db/lsd'
    rows = []
    for path in sorted(directory.glob('*')):
        if not path.is_file() or path.is_symlink(): continue
        stat = path.stat()
        receipt = {}
        try:
            digest = c.sha(path)
        except PermissionError:
            command = c.DOCKER + ['sha256sum', str(path)]
            started = time.monotonic()
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            digest = result.stdout.split()[0]
            receipt = dict(command=command, exit_code=result.returncode,
                elapsed_seconds=time.monotonic()-started, stdout=result.stdout, stderr=result.stderr)
        rows.append(dict(path=str(path), size=stat.st_size, mtime_ns=stat.st_mtime_ns,
                         uid=stat.st_uid, gid=stat.st_gid, sha256=digest, hash_receipt=receipt))
    c.save(output, dict(unix_time=time.time(), directory=str(directory), files=rows))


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
    from tools import observe_bootstrap_container_result as results
    original_join = results.join_samples
    group.CANDIDATE_MARKER_RECEIPTS += (
        (receipt, '82249f092125aad3df77ed40415eac8fd8f00c93bfd40f940e74c90bab2a5f16'),
        (c.LARGE / 'bootstrap-containermanagerd-fate-20261105-r1/run1/candidate-owner.stdout',
         '455ae5b2857e58d25ab743a959693cfc8be59824d7e4f86d6b8f783bd9932815'),
        (c.LARGE / 'bootstrap-lsd-class10-receiver-20261105-r1/run1/candidate-owner.stdout',
         '2443e3ba049dce193679d2a393e2517fa1c2fa7f6622ac281d91be3b8128b1e0'),
        (c.LARGE / 'bootstrap-lsd-store-save-isolated-20261106-r1/run2/candidate-owner.stdout',
         'aa5feff9caace2a40c2ed769c3ecab17845b58fe8983610aed08f89ee81b0df0'),
        (c.LARGE / 'bootstrap-lsd-store-ownership-20261106-r1-copy2/run2/candidate-owner.stdout',
         'e3a9fc374cb8c596f38d473043d0b6ba67a70fb17d3243a0cf433c0e1158fa8f'),
        (c.LARGE / 'bootstrap-lsd-store-ownership-20261106-r2/run1/candidate-owner.stdout',
         '6e13a44f73ba08bd051ede53d1c5340b86eb0901ec8ac75ba9b5e671ef0552cf'),
        (c.LARGE / 'bootstrap-lsd-store-calltrace-20261106-r1/run1/candidate-owner.stdout',
         '6bd4315443b51f8a40f22a943d8760421893ee1bef533ed6e045d821bee6db94'),
        (c.LARGE / 'bootstrap-lsd-store-branch-20261106-r1/run2/candidate-owner.stdout',
         '5537e508e06382b144e81f4b5b53031bc88de7c690ed12d419bf339c6a8d72ff'),
        (c.LARGE / 'bootstrap-lsd-store-filetype-20261106-r2/run4/candidate-owner.stdout',
         '78b157063729b11c1b920a20166f63328e1707de87eb6238e677719a570aa328'),
        (c.LARGE / 'bootstrap-lsd-listxattr-20261107-r1/run1/candidate-owner.stdout',
         '3e184636ff0879f6d4082b1c36a082e10adf36339c4f6f5415971052934a63d1'),
        (c.LARGE / 'bootstrap-lsd-setattrlist-20261107-r1/run1/candidate-owner.stdout',
         'a73b47318a5f14961c8a748458422709daf24941341fc34c3320c8b1eb114ff3'),
        (c.LARGE / 'bootstrap-lsd-setattrlist-20261107-r1/restart/candidate-owner.stdout',
         'd44cddc3ff9338b0853f2adb57d4206efa6a67fb9600467b6a7bc939d5b95b1f'),
        (c.LARGE / 'bootstrap-lsd-setattrlist-20261107-r1/restart2/candidate-owner.stdout',
         '54049ba318da7294472d13cce0efaa375abd8043184b059f13e715fb14731b3e'),
        (c.LARGE / 'bootstrap-lsd-system-apps-20261107-r1/run2/candidate-owner.stdout',
         '2ecb18196c9b010c78c0dea018df56e7179dbb6d64b6d80a7fd54c7660603123'),
        (c.LARGE / 'bootstrap-lsd-system-apps-20261107-r1/control/run1/candidate-owner.stdout',
         'e83e87bce5d188c5976367f24ace270bf1240436cafe240ec2984ae13384659a'),
        (c.LARGE / 'bootstrap-systemstatusd-20261108-r1/run3/candidate-owner.stdout',
         'd6b496ddda30f2f31be9027687eda79b368bcc39a408b6ad87b5ae0901ff6363'),
        (c.LARGE / 'bootstrap-systemstatusd-20261108-r1/run4/candidate-owner.stdout',
         '2ee71bffadd96130069f97793e9d2ca42ac5389f7fd2f68061d5599d29cc3984'),
        (c.LARGE / 'bootstrap-systemstatusd-role2-20261108-r3/run1/candidate-owner.stdout',
         '73b5c60eafef20247526bc6eef6567227e44ab1a9fe4e1a0620a7724ccf1be48'),
    )
    try:
        with group.lifecycle(args):
            if SKIP_IPC_COMPARISON:
                results.join_samples = lambda output: dict(performed=False,
                    reason='store persistence run; container byte comparison omitted',
                    raw_samples=str(output / 'ipc-samples.jsonl'))
            c.POST_HELPER_SECONDS = post_helper_seconds
            sampler = Sampler(OUT)
            worker = None
            observer_worker = None
            observer_errors = []
            def run(label, command, *positional, **keywords):
                nonlocal worker, observer_worker
                command = list(command)
                scripts = ('/workspace/tools/run_bootstrap_lsd_user_container.py',
                           str(c.ROOT / 'tools/run_bootstrap_lsd_user_container.py'))
                command = [SELF if v in scripts and command[0] == 'docker' else
                           str(c.ROOT / 'tools/measure_containermanager_fate.py') if v in scripts else v
                           for v in command]
                if STORE_OBSERVER and SELF in command:
                    command += ['--store-observer']
                if GROUP_MODE and SELF in command:
                    command += ['--group-prefix', str(GROUP_PREFIX)]
                    command += ['--groups-store-save']
                    if OWNERSHIP_ROOT is not None:
                        command += ['--ownership-root', str(OWNERSHIP_ROOT)]
                if SKIP_IPC_COMPARISON and SELF in command:
                    command += ['--skip-ipc-comparison']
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
                    preflight = c.DOCKER+['python3', SELF, '--preflight']
                    if GROUP_MODE:
                        preflight += ['--groups-store-save', '--group-prefix', str(GROUP_PREFIX)]
                        if OWNERSHIP_ROOT is not None:
                            preflight += ['--ownership-root', str(OWNERSHIP_ROOT)]
                    raw_run('image-preflight', preflight, 14400)
                    if STORE_OBSERVER:
                        def observe():
                            try:
                                raw_run('store-observation', store_observer_command(OUT / 'store-observer'),
                                        max(4000, lsd_seconds + 2 * LSD_STARTUP_SECONDS + 120))
                            except BaseException as error:
                                observer_errors.append(repr(error))
                        observer_worker = threading.Thread(target=observe)
                        observer_worker.start()
                    positional = (max(positional[0], lsd_seconds + 2 * LSD_STARTUP_SECONDS), *positional[1:])
                if label == 'genuine-request' and lsd_seconds:
                    # Give the request launcher and our passive discovery loop
                    # the same startup allowance. Preserve its kill grace.
                    timeout_index = command.index('timeout')
                    seconds_index = timeout_index + 1
                    while command[seconds_index].startswith('-'):
                        seconds_index += 1
                    command[seconds_index] = str(LSD_STARTUP_SECONDS)
                    positional = (max(positional[0], LSD_STARTUP_SECONDS + 30), *positional[1:])
                if label == 'load-original':
                    worker = threading.Thread(target=sampler.run)
                    worker.start()
                if label == 'unload-original' and STORE_OBSERVER:
                    path = OUT / 'store-observer' / 'observer-stop-request.json'
                    if path.parent.exists():
                        c.save(path, dict(reason='owner lifecycle cleanup'))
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
                    deadline = time.monotonic() + LSD_STARTUP_SECONDS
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
                if observer_worker:
                    observer_worker.join(40)
                    c.save(OUT / 'store-observer-result.json', dict(
                        alive=observer_worker.is_alive(), errors=observer_errors))
                    if observer_worker.is_alive() or observer_errors:
                        raise RuntimeError('store observer did not finish: '+repr(observer_errors))
                c.run = raw_run
    finally:
        group.CANDIDATE_MARKER_RECEIPTS = old_receipts
        results.join_samples = original_join


def main():
    global OUT, GROUP_MODE, GROUP_ROOT, GROUP_PREFIX, OWNERSHIP_ROOT, STORE_OBSERVER, SKIP_IPC_COMPARISON
    parser = argparse.ArgumentParser()
    parser.add_argument('--groups-store-save', action='store_true')
    parser.add_argument('--prepare-groups', action='store_true')
    parser.add_argument('--prepare-ownership', type=Path)
    parser.add_argument('--receive-provider', type=Path)
    parser.add_argument('--source-root', type=Path)
    parser.add_argument('--group-prefix', type=Path)
    parser.add_argument('--ownership-root', type=Path)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--store-observer', action='store_true')
    parser.add_argument('--skip-ipc-comparison', action='store_true')
    parser.add_argument('--wait-idle', action='store_true')
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('--original', action='store_true')
    parser.add_argument('--verify-restored', action='store_true')
    parser.add_argument('--restore-owner', action='store_true')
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
    if args.wait_idle:
        return wait_for_idle(OUT)
    STORE_OBSERVER = args.store_observer
    SKIP_IPC_COMPARISON = args.skip_ipc_comparison
    GROUP_MODE = args.groups_store_save
    if args.receive_provider:
        if not (args.source_root and args.prepare_ownership and args.group_prefix):
            parser.error('receiving requires source root, ownership destination and group prefix')
        return prepare_receiving(args.source_root, args.prepare_ownership, args.group_prefix, args.receive_provider)
    if args.group_prefix:
        GROUP_PREFIX = args.group_prefix
    if args.prepare_ownership:
        return prepare_ownership(args.prepare_ownership)
    if args.ownership_root:
        if not GROUP_MODE:
            parser.error('--ownership-root requires --groups-store-save')
        OWNERSHIP_ROOT = GROUP_ROOT = args.ownership_root
    if args.prepare_groups:
        return prepare_groups()
    if GROUP_MODE:
        select_groups()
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
        elif args.restore_owner:
            OUT.mkdir(parents=True, exist_ok=False)
            c.run('archive-accepted-marker', c.inner('archive-marker'))
            if not any(str(c.POWER) in row['argv'] for row in c.census()):
                c.run('bridge-launch', ['systemd-run', '--user',
                    '--unit=xsim-bootstrap-listxattr-power', '--property=KillMode=process',
                    str(c.LARGE/'native-iokit-power-v68-provider-r1/production/iokit_power_bridge'),
                    '--socket', str(c.POWER), '--log', str(OUT/'power.jsonl'), '--owner', 'bootstrap'])
                time.sleep(1)
            c.start('accepted', 'recovered')
            c.verify_settled('owner-recovered')
        elif args.execute:
            OUT.mkdir(parents=True, exist_ok=False)
            store_inventory(OUT / 'stores-before.json')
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
                store_inventory(OUT / 'stores-after.json')
        else:
            parser.error('an action is required')


if __name__ == '__main__':
    main()
