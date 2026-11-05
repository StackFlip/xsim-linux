#!/usr/bin/env python3
"""One fresh bootstrap lifecycle for GETGROUPS or a startup-container observation.

No preparation, replay, guest query or credential change is exposed here.
Qualify on both the host and owner before --execute; --commands prints argv.
Fresh attempts use --output ROOT/artifacts/group-reply-rN/runN; the whole
group-reply-rN parent must be absent before execution.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import tempfile
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_installd_seeding as seeding
from tools import observe_bootstrap_group_reply as observer
from tools import observe_bootstrap_startup_container as startup
from tools import observe_bootstrap_startup_destination as destination
from tools import bootstrap_launchd_kernel_bridge as bridge
from tools import observe_bootstrap_launchd_port as launchd_reader
from tools import launch_qualified_observer as qualifier
from tools import measure_bootstrap_log_stream as logs
from tools import measure_bootstrap_bundle_node as bundle

c = seeding.c
r = seeding.previous.prior.r
ROOT = c.LARGE / 'bootstrap-group-reply-followup-20261104-r1'
OUTPUT = ROOT / 'artifacts/group-reply-r1/run1'
SELF = '/workspace/tools/measure_bootstrap_group_reply.py'
PREPARED, PREFIX = seeding.PREPARED, seeding.PREFIX
OBSERVERS = ('tools/observe_bootstrap_group_reply.py',)
DEPENDENCIES = tuple(dict.fromkeys((
    'tools/measure_bootstrap_group_reply.py', 'tools/measure_bootstrap_installd_seeding.py',
    'tools/measure_bootstrap_applications_regular.py', 'tools/measure_bootstrap_bundle_node.py',
    'tools/measure_bootstrap_log_stream.py', 'tools/receive_bootstrap_volume_attributes.py',
    'tools/receive_bootstrap_stat_family.py', 'tools/launch_qualified_observer.py',
    'tools/observe_bootstrap_installd_seeding.py', 'tools/observe_bootstrap_store_replace.py',
    'tools/measure_bootstrap_applications_scan.py', 'tools/measure_bootstrap_springboard_mapdb.py',
    'tools/start_bootstrap_native.py', 'tools/disk_floor.py', 'tools/run_simulator_bootstrap.py',
    'tools/replay_ui_snapshot.py', 'tools/observe_bootstrap_parent_start.py',
    'tools/bootstrap_store_receipt.py', 'tools/measure_bootstrap_cfprefsd.py',
    'tools/measure_bootstrap_diagnosticd.py', 'tools/measure_bootstrap_mapdb.py',
    'tools/measure_bootstrap_registration_stage.py', 'tools/observe_bootstrap_bundle_node.py',
    'tools/observe_bootstrap_diagnosticd.py', 'tools/observe_bootstrap_registration_stage.py',
    'tools/observe_bootstrap_stat_route.py', 'tools/observe_bootstrap_volume_attributes.py',
    'tools/observe_display_container_error.py', 'tools/observe_native_getcwd.py',
    'tools/prepare_native_overlay.py', 'tools/prepare_simulator_bootstrap.py',
    'tools/profile_bootstrap_registration.py', 'tools/receive_bootstrap_sandbox_v84.py',
    'tests/test_bootstrap_installd_seeding.py',
    'tools/credential_reply_receipt.py', 'tools/observe_bootstrap_startup_container.py',
    'tools/observe_lsd_registration.py', 'tools/observer_mapped_image.py',
    *destination.DEPENDENCIES, 'tests/test_bootstrap_startup_destination.py', *r.DEPENDENCIES)))
TESTS = ('tests/test_bootstrap_group_reply_measurement.py', 'tests/test_bootstrap_group_reply.py',
         'tests/test_credential_reply_receipt.py', 'tests/test_bootstrap_lsd_user_container.py',
         'tests/test_bootstrap_startup_container.py')
CANDIDATE_MARKER_RECEIPTS = (
    (seeding.ROOT / 'artifacts/invocation6/run2/candidate-owner.stdout',
     '160c5f7f50921c1ef60f5a145de4547222f454c3897caa0ebfdfde5097dacb65'),
    (seeding.ACCESS_AUTH_ROOT / 'artifacts/prelaunch-original-selector-refusal-r3/run1/candidate-owner.stdout',
     'b4e5e5bef4b2a0bd1ae101eb649e35cf61c9ef9ba837a1cf3dd0678c650e37d8'),
    (seeding.ACCESS_AUTH_ROOT / 'artifacts/access-auth-followup-r1/run1/candidate-owner.stdout',
     '678b7a320344df44650a3d4c5bb7e08aff51c3c2c4f5686096386cfb7a6a4875'),
    (ROOT / 'artifacts/group-reply-r3/run3/candidate-owner.stdout',
     '1c3e0e1383e7d51e4d147349d3877adcac064d26232791c328c2b631c1a74fd4'),
    (ROOT / 'artifacts/group-reply-r5/run5/candidate-owner.stdout',
     '270c9bc413f7545f4692b3e6d5d9cb8161e9cdb653b899452d52bd0f547b5e0e'),
    (ROOT / 'artifacts/group-reply-r6/run6/candidate-owner.stdout',
     '93a238377067b2f30944b5d77568e46055d1788d678f133c01517710b983f3fb'),
    (ROOT / 'artifacts/group-reply-r7/run7/candidate-owner.stdout',
     '9148791882ffe21b188249c8ace5794c7bc33304af1e62b31c633df63be40f29'),
    (ROOT / 'artifacts/group-reply-r8/run8/candidate-owner.stdout',
     'f6b628b60776010e8fb6a9ed82c1ea4453aed7c66af9b4f5da99e3ba3bcb0b17'),
    (ROOT / 'artifacts/group-reply-r9/run9/candidate-owner.stdout',
     'fe23cc81b9fc933cfc823c7a4f460c00e41920999af8de8935b629901f1e971e'),
    (ROOT / 'artifacts/group-reply-r10/run10/candidate-owner.stdout',
     '379b0921d3b27bf3dff6f4a991cbfd9087f37040c341e61502330e2d07d21186'),
    (ROOT / 'artifacts/group-reply-r11/run11/candidate-owner.stdout',
     '61b7539fa44dd778ebbbfb9bbb8905877ae407a34a6a7e0104279fcd67410ece'),
)
OBSERVATIONS = ('getgroups', 'startup-container', 'startup-destination', 'startup-launchd-port')
DESTINATION_MODES = ('startup-destination', 'startup-launchd-port')
DISCOVERY_SECONDS, CLIENT_SECONDS, DETACH_SECONDS = 600, 60, 20
CAPTURE_KEYS = ('output', 'observation', 'sequence', 'discovery_started_monotonic',
                'discovery_deadline_monotonic')
LIVE_CLEANUP = ('unload-original', 'reverse-live-runtime-command', 'stop-candidate')


def qualification_inputs(observation):
    if observation not in OBSERVATIONS:
        raise ValueError('unknown observation')
    if observation == 'getgroups':
        return dict(observers=OBSERVERS, dependencies=DEPENDENCIES, tests=TESTS)
    if observation == 'startup-launchd-port':
        base = qualification_inputs('startup-destination')
        return dict(observers=(*base['observers'], 'tools/observe_bootstrap_launchd_port.py'),
                    dependencies=tuple(n for n in dict.fromkeys((*base['dependencies'], *bridge.DEPENDENCIES))
                                       if n != 'tools/observe_bootstrap_launchd_port.py'),
                    tests=(*base['tests'], 'tests/test_bootstrap_launchd_port.py',
                           'tests/test_bootstrap_launchd_kernel_bridge.py'))
    if observation == 'startup-destination':
        observers = ('tools/observe_bootstrap_startup_container.py',
                     'tools/observe_bootstrap_startup_destination.py')
        return dict(observers=observers,
                    dependencies=tuple(n for n in dict.fromkeys((*DEPENDENCIES, *OBSERVERS,
                        *destination.DEPENDENCIES)) if n not in (*observers, 'tests/test_bootstrap_startup_destination.py')),
                    tests=(*TESTS, 'tests/test_bootstrap_startup_destination.py'))
    return dict(observers=('tools/observe_bootstrap_startup_container.py',),
                dependencies=tuple(name for name in (*DEPENDENCIES, *OBSERVERS)
                                   if name != 'tools/observe_bootstrap_startup_container.py'),
                tests=TESTS)


def tooling():
    result = {}
    for name in ('gdb', 'cc'):
        path = shutil.which(name)
        if path is None:
            raise ValueError('qualification tool unavailable: ' + name)
        result[name] = dict(path=str(Path(path).resolve()), sha256=c.sha(path))
    return result


def qualify(receipt, observation='getgroups'):
    receipt = Path(receipt)
    for path in (receipt, receipt.with_suffix('.stdout'), receipt.with_suffix('.stderr')):
        fresh(path)
    receipt.parent.mkdir(parents=True, exist_ok=True)
    paths = lambda names: [c.ROOT / name for name in names]
    before = tooling()
    inputs = qualification_inputs(observation)
    result = qualifier.qualify(receipt, *(paths(inputs[key]) for key in
                                        ('observers', 'dependencies', 'tests')))
    if tooling() != before:
        raise ValueError('qualification tooling changed')
    result['tooling'] = before
    result['observation'] = observation
    # The launcher has published a new receipt exclusively; add this controller's
    # debugger/compiler pin to that receipt before it can authorize execution.
    c.save(receipt, result)


def validate_qualification(receipt, local_tools=True, observation='getgroups'):
    """Same canonical receipt across /workspace and the host repository binding."""
    value = json.loads(Path(receipt).read_text())
    expected = qualification_inputs(observation)
    if value.get('observation', 'getgroups') != observation:
        raise ValueError('qualification observation differs')
    if value.get('contract') != 'suite-v1' or value.get('completed') is not True:
        raise ValueError('missing complete suite-v1 qualification')
    if value.get('successful') is not True:
        raise ValueError('qualification did not pass without skips')
    for key in ('failures', 'errors', 'skips', 'unexpected_successes'):
        qualifier.integer(value[key], 0)
    if qualifier.completed(value) != qualifier.integer(value['tests_run']):
        raise ValueError('qualification count mismatch')
    pins = value['inputs']
    if set(pins) != set(expected):
        raise ValueError('qualification input groups differ')
    for group, names in expected.items():
        if len(pins[group]) != len(names):
            raise ValueError('qualification input membership differs: ' + group)
        for name in names:
            matches = [digest for path, digest in pins[group].items() if path.endswith('/' + name)]
            if matches != [c.sha(c.ROOT / name)]:
                raise ValueError('unqualified source or test: ' + name)
    if value['used_inputs'] != sorted(p for group in pins.values() for p in group):
        raise ValueError('qualification omitted an input')
    if value['command'][1:] != ['-m', 'unittest', *[Path(p).stem for p in pins['tests']]]:
        raise ValueError('qualification test command differs')
    if local_tools and value.get('tooling') != tooling():
        raise ValueError('qualified debugger/compiler differs in this namespace')
    return value


def fresh(path):
    path = Path(path)
    if '..' in path.parts:
        raise ValueError('output traversal is forbidden')
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('output has a symlink ancestor')
    if path.exists():
        raise ValueError('occupied attempt: ' + str(path))


def output_path(value):
    # Check before Path normalizes away explicit dot components.
    if any(part in ('.', '..') for part in value.split('/')):
        raise argparse.ArgumentTypeError('exclusive output cannot contain traversal')
    return Path(value)


def selected_output(output, closing=False):
    """Only numbered siblings of the original attempt can select output."""
    output = Path(output)
    if any(p.is_symlink() for p in (output, *output.parents)):
        raise ValueError('output has a symlink ancestor')
    if closing and output == ROOT / 'artifacts/independent-closing':
        return output  # Retained, read-only accepted-owner inspection route.
    try:
        parent, leaf = output.relative_to(ROOT / 'artifacts').parts
    except ValueError:
        raise ValueError('exclusive group-reply output required') from None
    number = parent.removeprefix('group-reply-r')
    if (not parent.startswith('group-reply-r') or not number.isascii()
            or not number.isdecimal() or number.startswith('0')
            or (leaf != 'run' + number and not (closing and leaf == 'independent-closing'))):
        raise ValueError('exclusive group-reply output required')
    return output


def marker_snapshot(prefix):
    """Read without following links or opening a nonregular marker."""
    marker = Path(prefix) / '.init.pid'
    def identity(st):
        return {name: getattr(st, 'st_' + name) for name in
                ('dev', 'ino', 'mode', 'uid', 'gid', 'size', 'mtime_ns', 'ctime_ns')}
    result = dict(path=str(marker), identity=None, raw_hex=None)
    try:
        before = marker.lstat()
    except FileNotFoundError:
        return result
    result['identity'] = identity(before)
    if stat.S_ISREG(before.st_mode):
        try:
            fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as stream:
                if identity(os.fstat(stream.fileno())) != result['identity']:
                    raise ValueError('candidate marker changed while opening')
                result['raw_hex'] = stream.read().hex()
            if identity(marker.lstat()) != result['identity']:
                raise ValueError('candidate marker changed while reading')
        except (OSError, ValueError) as error:
            result['read_error'] = str(error)
    return result


def marker_lifetime(output, prepared, prefix):
    """An absent PID needs no history; a present PID needs independent proof."""
    output = Path(output)
    preflight = output / 'candidate-marker-preflight.json'
    raw_path = output / 'candidate-marker.raw'
    proof_path = output / 'candidate-marker-lifetime.json'
    for path in (preflight, raw_path, proof_path, output / 'candidate-init.pid'):
        fresh(path)
    snapshot = marker_snapshot(prefix)
    processes = c.census()  # Same owner/namespace as the subsequent clear_marker.
    with preflight.open('x') as stream:
        json.dump(dict(marker=snapshot, census=processes), stream, indent=2)
        stream.write('\n')
    if snapshot['raw_hex'] is not None:
        with raw_path.open('xb') as stream:
            stream.write(bytes.fromhex(snapshot['raw_hex']))
    if 'read_error' in snapshot:
        raise ValueError(snapshot['read_error'])
    if snapshot['identity'] is None:
        return None
    if not stat.S_ISREG(snapshot['identity']['mode']):
        raise ValueError('init marker is not regular')
    raw = bytes.fromhex(snapshot['raw_hex'])
    if not raw.strip().isdigit():
        raise ValueError('malformed init marker')
    pid = int(raw.strip())
    current = [p for p in processes if p['pid'] == pid]
    if not current:
        return None  # container_action takes another census before archival.
    proof = dict(pid=pid, receipts=[], matches=[])
    try:
        for receipt, pin in CANDIDATE_MARKER_RECEIPTS:
            retained = dict(path=str(receipt), expected_sha256=pin, sha256=None)
            proof['receipts'].append(retained)
            try:
                data = receipt.read_bytes()
            except FileNotFoundError:
                continue
            retained['sha256'] = hashlib.sha256(data).hexdigest()
            if retained['sha256'] != pin:
                raise ValueError('retained v89/access-auth candidate receipt changed')
            value = json.loads(data)
            if value.get('passed') is True and value.get('role') == 'candidate':
                for row in value['server']:
                    if (type(row.get('pid')) is int and row['pid'] == pid
                            and row.get('comm') == 'darlingserver'
                            and isinstance(row.get('start'), str) and row['start'].isdecimal()
                            and int(row['start']) > 0 and isinstance(row.get('argv'), list)
                            and len(row['argv']) > 1 and row['argv'][1] == str(prefix)):
                        proof['matches'].append(dict(path=str(receipt), process=row))
        if len(proof['matches']) != 1:
            raise ValueError('candidate marker lacks unique pinned lifetime')
        expected = proof['matches'][0]['process']
        if (len(current) != 1 or current[0]['start'] != expected['start']
                or current[0]['state'] != 'Z' or current[0]['comm'] != 'darlingserver'):
            raise ValueError('retained init marker PID exists; preserve it')
        return expected
    finally:
        with proof_path.open('x') as stream:
            json.dump(proof, stream, indent=2)
            stream.write('\n')


def preflight(output):
    """Details have separate names from host command receipts."""
    seeding.fresh_original_preflight(c.RT, '/runtime-image.dmg', output)
    from tools.receive_bootstrap_stat_family import verify
    received = verify(PREPARED / 'provider', observer.PROVIDER_SHA)
    state = json.loads((PREPARED / 'candidate-state.json').read_text())
    if (state['source_snapshot_sha256'] != observer.PROVIDER_SHA or
            state['names']['prefix'] != str(PREFIX)):
        raise ValueError('prepared provider/prefix differs')
    c.save(Path(output) / 'group-provider-details.json',
           dict(sha256=observer.PROVIDER_SHA, files=received['files']))


def verify_preflight(output):
    original = json.loads((output / 'fresh-original-preflight-details.json').read_text())
    provider = json.loads((output / 'group-provider-details.json').read_text())
    if (original.get('verified') is not True or original.get('dmg_sha256') !=
            'e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29'
            or provider.get('sha256') != observer.PROVIDER_SHA or any(provider['files'].get(name) != digest
            for name, digest in (('darlingserver', observer.SERVER_SHA),
                ('libxsim_kernel_base_sim.dylib', observer.BASE_SHA), ('libxsim_kernel_sim.dylib', observer.TOP_SHA)))):
        raise ValueError('fresh original/provider preflight incomplete')


def detached(process):
    """A vanished, recycled or traced client never proves a clean live detach."""
    proc = Path('/proc') / str(process['pid'])
    def lifetime():
        raw = (proc / 'stat').read_text()
        fields = raw[raw.rindex(')') + 2:].split()
        if fields[19] != str(process['start']) or fields[0] in ('Z', 'X'):
            raise ValueError('original client lifetime changed')
    lifetime()
    tasks = list((proc / 'task').iterdir())
    if not tasks:
        raise ValueError('original client has no tasks')
    for task in tasks:
        status = (task / 'status').read_text()
        if next(line.split()[1] for line in status.splitlines() if line.startswith('TracerPid:')) != '0':
            raise ValueError('original client is still traced')
    lifetime()
    return dict(validated=True, tracer_pid=0, process=process, tasks=len(tasks))


def completed_pair(result, process, sequence=None):
    if (result.get('outcome') != 'following-operation' or result.get('error') is not None
            or not result.get('detach') or result.get('pid') != process['pid']
            or str(result.get('start_ticks')) != str(process['start'])):
        raise ValueError('incomplete original exchange')
    rows = result['events']
    def one(kind):
        selected = [row['capture'] for row in rows if row['kind'] == kind]
        if len(selected) != 1:
            raise ValueError('missing or ambiguous ' + kind)
        return selected[0]
    request, reply, helper = (one('group_' + name) for name in ('request', 'reply', 'result'))
    if sequence is not None and any(type(row['context'].get('sequence')) is not int
                                   or row['context']['sequence'] != sequence
                                   for row in (request, reply, helper)):
        raise ValueError('exchange belongs to another sequence')
    receipt = observer.client_receipt(request, reply, helper)
    if receipt != helper['receipt'] or receipt['agrees_with_pinned_client'] is not True:
        raise ValueError('client/decoder disagreement')
    branches = [row['kind'].removeprefix('group_') for row in rows
                if row['kind'] in ('group_accepted', 'group_rejected')]
    expected = [] if reply['transport_status'] else [helper['validation_branch']]
    if branches != expected:
        raise ValueError('missing or ambiguous actual validation branch')
    if any(str(row['context'][key]) != str(process[field])
           for row in (request, reply, helper) for key, field in
           (('host_pid', 'pid'), ('host_start', 'start'))):
        raise ValueError('exchange belongs to another original lifetime')
    return receipt


def destination_paths(output, authentication, server):
    return dict(authentication=authentication, server=server,
                **{key+'_path': str(output / ('destination-'+name+'.json')) for key, name in (
                    ('phase', 'main-phase'), ('request', 'requested'), ('selection', 'selection'), ('armed', 'armed'),
                    ('acknowledged', 'acknowledged'), ('stop', 'stop'))},
                cancel_paths=[str(output / name) for name in
                              ('observer-stop-request.json', 'wire-stop.json', 'destination-stop.json')])


def candidate_owner(output, sequence, observation='startup-destination'):
    """Only this attempt's authenticated candidate receipt, never an owner search."""
    path = output / 'candidate-owner.stdout'
    value, pin = destination.read_handshake(path)
    command_path = output / 'candidate-owner.json'
    command, command_pin = destination.read_handshake(command_path)
    argv = command['command']
    if (command['exit_code'] != 0 or command['stdout_sha256'] != pin
            or command['stdout'] != str(path) or argv[:len(c.DOCKER)] != c.DOCKER
            or any(argv.count(flag) != 1 or argv[argv.index(flag)+1] != value for flag, value in (
                ('--container-action', 'inspect'), ('--role', 'candidate'), ('--output', str(output)),
                ('--sequence', str(sequence)), ('--observation', observation)))):
        raise ValueError('candidate command receipt differs from this attempt')
    rows = value.get('server', [])
    if (value.get('passed') is not True or value.get('role') != 'candidate' or len(rows) != 1
            or value.get('providers', {}).get('/usr/bin/darlingserver') != destination.SERVER_SHA):
        raise ValueError('fresh candidate server receipt required')
    row = rows[0]
    if (row['comm'] != 'darlingserver' or row['argv'][1] != str(PREFIX)
            or row['state'] in ('Z', 'X')):
        raise ValueError('fresh candidate prefix/process differs')
    return dict(path=str(path), sha256=pin, command_sha256=command_pin, process=row,
                mapped_image='/usr/bin/darlingserver')


def candidate_server(output, sequence, observation='startup-destination'):
    candidate = candidate_owner(output, sequence, observation)
    row = candidate['process']
    identity = startup.thread_identity(row['pid'], row['pid'])
    if str(row['start']) != identity['start']:
        raise ValueError('fresh candidate server PID reused')
    return dict(candidate, identity=identity)


def cleanup_candidate(output, sequence, observation='startup-destination'):
    candidate, pin = destination.read_handshake(output / 'destination-candidate.json')
    expected = candidate_owner(output, sequence, observation)
    identity = candidate['identity']
    if (candidate != dict(expected, identity=identity)
            or not startup.same_identity(identity, identity)
            or identity['pid'] != expected['process']['pid'] or identity['tid'] != identity['pid']
            or identity['start'] != str(expected['process']['start'])
            or identity['thread_start'] != identity['start']):
        raise ValueError('cleanup candidate differs from this attempt')
    return candidate, pin


def cleanup_paths(output, label, token, recovery=None):
    if label not in LIVE_CLEANUP or not token.isascii() or not token.isdecimal():
        raise ValueError('invalid destination cleanup attempt')
    stem = 'destination-before-' + label + '-' + token
    directory = recovery if recovery is not None else output
    return directory / (stem + '-command.json'), directory / (stem + '-proof.json')


def cleanup_command(args, label, token):
    command = child(args, '--container-action')
    command.insert(command.index('--container-action') + 1, 'verify-destination-detach')
    command += ['--role', 'candidate', '--cleanup-label', label, '--cleanup-token', token]
    if getattr(args, 'recovery_output', None) is not None:
        command += ['--recovery-output', str(args.recovery_output)]
    # unload-original runs inside the root-owner original lifecycle already.
    return command[len(c.DOCKER):] if label == 'unload-original' else command


def prove_destination_detach(args):
    """Runs only through the qualified root-owner route, before any teardown."""
    _, path = cleanup_paths(args.output, args.cleanup_label, args.cleanup_token,
                            getattr(args, 'recovery_output', None))
    fresh(path)
    proof = dict(schema='bootstrap-destination-cleanup-v1', output=str(args.output),
                 sequence=args.sequence, observation=args.observation, label=args.cleanup_label,
                 token=args.cleanup_token, validated=False, error=None)
    # A failed verification is evidence too; never replace an earlier attempt.
    with path.open('x') as stream:
        try:
            if os.geteuid() != 0:
                raise ValueError('destination cleanup verification requires root owner')
            candidate, pin = cleanup_candidate(args.output, args.sequence, args.observation)
            server = candidate['identity']
            proof.update(candidate=candidate, candidate_sha256=pin)
            proc = Path('/proc') / str(server['pid'])
            proof['owner_namespace'] = str(Path('/proc/self/ns/pid').readlink())
            before = startup.thread_identity(server['pid'], server['tid'])
            proof['before'] = before
            if proof['owner_namespace'] != server['pid_namespace'] or not startup.same_identity(before, server):
                raise ValueError('candidate server lifetime/owner namespace changed before cleanup')
            def image():
                value = dict(path=str((proc / 'exe').readlink()), sha256=c.sha(proc / 'exe'),
                             argv=[v.decode() for v in (proc / 'cmdline').read_bytes().split(b'\0') if v])
                if (value['path'] != candidate['mapped_image'] or value['sha256'] != destination.SERVER_SHA
                        or value['argv'] != candidate['process']['argv']):
                    raise ValueError('candidate server image/prefix changed before cleanup')
                return value
            proof['image'] = image()
            proof['detach'] = detached(server)
            def task_snapshot(key):
                proof[key] = []
                for task in sorted((proc / 'task').iterdir(), key=lambda p: int(p.name)):
                    identity = startup.thread_identity(server['pid'], int(task.name))
                    status = (task / 'status').read_text().splitlines()
                    tracers = [line.split()[1] for line in status if line.startswith('TracerPid:')]
                    proof[key].append(dict(identity=identity, tracers=tracers))
                    if tracers != ['0']:
                        raise ValueError('candidate server task is still traced')
                return proof[key]
            tasks = task_snapshot('tasks')
            task_snapshot('tasks_after')
            proof['after'] = startup.thread_identity(server['pid'], server['tid'])
            if (not startup.same_identity(proof['after'], server) or image() != proof['image']
                    or not tasks or len(tasks) != proof['detach']['tasks']
                    or tasks != proof['tasks_after']):
                raise ValueError('candidate server changed during cleanup verification')
            if args.observation == 'startup-launchd-port':
                target = launchd_target(args.output)
                proof['launchd'] = cleanup_launchd(args, target) if target is not None else None
                if queued_server_stop(args.output):
                    # This is recovery only. Never rewrite the failed capture.
                    proof['resume_detach'] = exact_detach(server)
                    if target is None:
                        raise ValueError('queued server stop lacks launchd lifetime')
                    proof['resume_launchd_detach'] = cleanup_launchd(args, target)
                    if startup.thread_identity(server['pid'],server['tid']) != server:
                        raise ValueError('server reused before cleanup resume')
                    os.kill(server['pid'],signal.SIGCONT)
                    proof['server_resume'] = dict(process=server,signal=int(signal.SIGCONT))
            proof['validated'] = True
        except BaseException as error:
            proof['error'] = repr(error)
            raise
        finally:
            json.dump(proof, stream, indent=2)
            stream.write('\n')
    print(json.dumps(dict(proof=str(path), sha256=c.sha(path))))


def validate_cleanup(args, label, token):
    """Read retained owner evidence; never interpret an owner PID in host /proc."""
    command_path, proof_path = cleanup_paths(args.output, label, token, getattr(args, 'recovery_output', None))
    command, _ = destination.read_handshake(command_path)
    if command['command'] != cleanup_command(args, label, token) or command['exit_code'] != 0:
        raise ValueError('destination cleanup owner command failed or differs')
    for name in ('stdout', 'stderr'):
        stream = command_path.with_suffix('.' + name)
        if command[name] != str(stream) or command[name + '_sha256'] != c.sha(stream):
            raise ValueError('destination cleanup command stream differs')
    proof, proof_pin = destination.read_handshake(proof_path)
    published, _ = destination.read_handshake(command_path.with_suffix('.stdout'))
    if published != dict(proof=str(proof_path), sha256=proof_pin):
        raise ValueError('destination cleanup command/proof binding differs')
    candidate, pin = cleanup_candidate(args.output, args.sequence, args.observation)
    server = candidate['identity']
    if (proof.get('schema') != 'bootstrap-destination-cleanup-v1'
            or proof.get('output') != str(args.output) or proof.get('sequence') != args.sequence
            or proof.get('observation') != args.observation or proof.get('label') != label
            or proof.get('token') != token or proof.get('validated') is not True or proof.get('error') is not None
            or proof.get('candidate') != candidate or proof.get('candidate_sha256') != pin
            or proof.get('owner_namespace') != server['pid_namespace']
            or proof.get('before') != server or proof.get('after') != server
            or proof.get('image') != dict(path=candidate['mapped_image'], sha256=destination.SERVER_SHA,
                                         argv=candidate['process']['argv'])):
        raise ValueError('destination cleanup owner proof differs')
    detach, tasks = proof['detach'], proof['tasks']
    tids = [t['identity']['tid'] for t in tasks]
    if (proof.get('tasks_after') != tasks
            or detach.get('validated') is not True or detach.get('process') != server
            or detach.get('tracer_pid') != 0 or detach.get('tasks') != len(tasks) or not tasks
            or tids != sorted(set(tids)) or server['tid'] not in tids
            or any(t['tracers'] != ['0'] or not startup.same_identity(t['identity'], dict(server,
                   tid=t['identity']['tid'], thread_start=t['identity']['thread_start'])) for t in tasks)):
        raise ValueError('destination cleanup all-task detach unproved')
    if args.observation == 'startup-launchd-port':
        target = launchd_target(args.output)
        if target is None:
            if proof.get('launchd', 'missing') is not None:
                raise ValueError('unexpected launchd cleanup proof')
        else:
            validate_cleanup_launchd(args, proof['launchd'], target, label)
        if queued_server_stop(args.output):
            validate_exact_detach(proof['resume_detach'],server)
            validate_cleanup_launchd(args, proof['resume_launchd_detach'], target, label)
            if proof['server_resume'] != dict(process=server,signal=int(signal.SIGCONT)):
                raise ValueError('queued stop owner cleanup resume differs')
    return proof


def retained_cleanup(args):
    prefix = 'destination-before-stop-candidate-'
    directory = getattr(args, 'recovery_output', None) or args.output
    tokens = {p.name[len(prefix):].split('-', 1)[0] for p in directory.glob(prefix + '*')}
    if not tokens:
        raise ValueError('destination cleanup pre-stop owner receipt missing')
    if any(not token.isascii() or not token.isdecimal() for token in tokens):
        raise ValueError('destination cleanup attempt name differs')
    # A later failed attempt cannot be concealed by an earlier passing one.
    # Include streams/proofs: a failed command may never publish its receipt.
    return validate_cleanup(args, 'stop-candidate', max(tokens, key=int))


def retained_command(path):
    command, _ = destination.read_handshake(path)
    for name in ('stdout', 'stderr'):
        stream = path.with_suffix('.' + name)
        if command[name] != str(stream) or command[name + '_sha256'] != c.sha(stream):
            raise ValueError('retained command stream differs')
    return command


def launchd_retirement_evidence(args, target):
    """Authenticate the old unload; its qualification is history, not permission."""
    output = args.output
    prefix = 'destination-before-unload-original-'
    tokens = {p.name[len(prefix):].split('-', 1)[0] for p in output.glob(prefix + '*')}
    if not tokens or any(not t.isascii() or not t.isdecimal() for t in tokens):
        raise ValueError('prior launchd unload proof missing or ambiguous')
    token = max(tokens, key=int)
    candidate_command = retained_command(output / 'candidate-owner.json')
    argv = candidate_command['command']
    if argv.count('--qualification') != 1:
        raise ValueError('prior owner qualification ambiguous')
    prior = argparse.Namespace(**vars(args))
    prior.owner_qualification = argv[argv.index('--qualification') + 1]
    prior.recovery_output = None
    qualification, _ = destination.read_handshake(Path(prior.owner_qualification))
    if (qualification.get('contract') != 'suite-v1' or qualification.get('completed') is not True
            or qualification.get('successful') is not True
            or qualification.get('observation') != args.observation
            or any(qualification.get(key) != 0 for key in ('failures', 'errors', 'skips', 'unexpected_successes'))
            or qualifier.completed(qualification) != qualifier.integer(qualification['tests_run'])):
        raise ValueError('prior unload qualification is unproved')
    proof = validate_cleanup(prior, 'unload-original', token)
    validate_exact_detach(proof['launchd'], target)
    validate_exact_detach(json.loads((output / 'launchd-detach-validation.json').read_text()), target)
    command_path, proof_path = cleanup_paths(output, 'unload-original', token)
    before = retained_command(command_path)
    unload = retained_command(output / 'unload-original.json')
    original = retained_command(output / 'original-run.json')
    original_argv = original['command']
    expected = ['env', 'DPREFIX=' + str(PREFIX), 'timeout', '--kill-after=3', '60',
                'darling', 'shell', '/bin/launchctl', 'unload',
                '/Volumes/SystemRoot' + str(PREPARED / 'configuration/parent-job.plist')]
    if (unload['command'] != expected or unload['exit_code'] != 0
            or original_argv[:len(c.DOCKER) + 4] != [*c.DOCKER, 'python3', '-B', SELF, '--original']
            or any(original_argv.count(flag) != 1 or original_argv[original_argv.index(flag)+1] != value
                   for flag, value in (('--output', str(output)), ('--sequence', str(args.sequence)),
                       ('--observation', args.observation), ('--qualification', prior.owner_qualification)))
            or not original['started_unix'] <= before['started_unix']
            or before['elapsed_seconds'] < 0 or unload['elapsed_seconds'] < 0
            or before['started_unix'] + before['elapsed_seconds'] > unload['started_unix']
            or unload['started_unix'] + unload['elapsed_seconds'] >
               original['started_unix'] + original['elapsed_seconds']):
        raise ValueError('completed same-run unload is unproved')
    names = ['candidate-owner.json', 'candidate-owner.stdout', 'candidate-owner.stderr',
             'destination-candidate.json', 'launchd-detach-validation.json',
             'destination/configuration.json', 'destination-selection.json',
             'destination-acknowledged.json', 'kernel-transport.json']
    names += ['kernel-transport/' + name for name in retained_transport(output)['files']]
    names += [str(path.relative_to(output)) for path in (command_path, proof_path)]
    names += [stem + suffix for stem in (command_path.stem, 'unload-original', 'original-run')
              for suffix in ('.json', '.stdout', '.stderr')]
    paths = {output / name for name in names} | {Path(prior.owner_qualification)}
    return {str(path): c.sha(path) for path in sorted(paths)}


def cleanup_launchd(args, target):
    # Only a wholly absent PID directory can take the retired branch. A reused
    # PID, zombie, disappearing task, permission error or traced lifetime refuses.
    proc = Path('/proc') / str(target['pid'])
    try:
        proc.lstat()
    except FileNotFoundError:
        if args.cleanup_label == 'unload-original':
            raise ValueError('launchd absent before verified unload') from None
    else:
        raw = (proc / 'stat').read_text()
        if raw[raw.rindex(')') + 2:].split()[0] in ('Z', 'X'):
            raise ValueError('launchd retirement requires unambiguous PID absence')
        return exact_detach(target)
    evidence = launchd_retirement_evidence(args, target)
    candidate, _ = cleanup_candidate(args.output, args.sequence, args.observation)
    namespace = str(Path('/proc/self/ns/pid').readlink())
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    if namespace != candidate['identity']['pid_namespace'] or boot != target['boot_id']:
        raise ValueError('launchd retirement owner namespace/boot differs')
    samples = []
    for _ in range(2):
        try:
            proc.lstat()
        except FileNotFoundError:
            samples.append(dict(path='/proc/' + str(target['pid']), absent=True))
        else:
            raise ValueError('launchd PID reappeared during retirement proof')
    return dict(status='retired', process=target, owner_namespace=namespace,
                boot_id=boot, absent_samples=samples, evidence=evidence)


def validate_cleanup_launchd(args, proof, target, label):
    if proof.get('status') != 'retired':
        return validate_exact_detach(proof, target)
    candidate, _ = cleanup_candidate(args.output, args.sequence, args.observation)
    if (label == 'unload-original' or proof != dict(status='retired', process=target,
            owner_namespace=candidate['identity']['pid_namespace'], boot_id=target['boot_id'],
            absent_samples=[dict(path='/proc/' + str(target['pid']), absent=True)] * 2,
            evidence=launchd_retirement_evidence(args, target))):
        raise ValueError('launchd retirement proof differs')


def queued_server_stop(output):
    path = output/'destination/result.json'
    if not path.exists():
        return False
    return json.loads(path.read_text()).get('kernel_bridge', {}).get('server_stop_queued', False) is True


def launchd_images():
    return dict(launchd=str(c.RT / 'sbin/launchd_sim'),
                xpc=str(c.RT / 'usr/lib/system/libxpc.dylib'),
                objc=str(c.RT / 'usr/lib/libobjc.A.dylib'))


def exact_detach(identity):
    """Current owner /proc, including births and two complete task censuses."""
    def sample():
        if startup.thread_identity(identity['pid'], identity['tid']) != identity:
            raise ValueError('target lifetime changed before detach proof')
        rows = []
        for path in sorted((Path('/proc') / str(identity['pid']) / 'task').iterdir(),
                           key=lambda path: int(path.name)):
            task = startup.thread_identity(identity['pid'], int(path.name))
            tracers = [line.split()[1] for line in (path/'status').read_text().splitlines()
                       if line.startswith('TracerPid:')]
            if tracers != ['0']:
                raise ValueError('target task still traced')
            rows.append(dict(identity=task, tracers=tracers))
        if not rows or identity not in [row['identity'] for row in rows]:
            raise ValueError('target task census incomplete')
        return rows
    before = sample()
    after = sample()
    if before != after or startup.thread_identity(identity['pid'], identity['tid']) != identity:
        raise ValueError('target tasks changed during detach proof')
    return dict(validated=True, process=identity, tracer_pid=0, tasks=len(before),
                task_records=before, tasks_after=after)


def validate_exact_detach(proof, identity):
    rows = proof.get('task_records', [])
    tids = [row['identity']['tid'] for row in rows]
    if (proof.get('validated') is not True or proof.get('process') != identity
            or proof.get('tracer_pid') != 0 or not rows or proof.get('tasks') != len(rows)
            or proof.get('tasks_after') != rows or tids != sorted(set(tids))
            or identity not in [row['identity'] for row in rows]
            or any(row['tracers'] != ['0'] or not startup.same_identity(row['identity'],
                dict(identity, tid=row['identity']['tid'], thread_start=row['identity']['thread_start']))
                for row in rows)):
        raise ValueError('current all-task detach proof differs')


def validate_launchd_packet(output, option, packet, server, sequence, deadline):
    w = packet['witness']
    selection, selection_sha = destination.read_handshake(output/'destination-selection.json')
    ack, _ = destination.read_handshake(output/'destination-acknowledged.json')
    destination.validate_ack(ack, selection, selection_sha, server, deadline)
    if (packet['witness_sha256'] != launchd_reader.digest(w)
            or w['selection_sha256'] != selection_sha or w['sequence'] != sequence
            or w['server'] != server or w['deadline'] != deadline
            or w['nonce'] != option['nonce'] or option['deadline'] != deadline
            or w['bridge']['directory'] != option['directory']
            or w['hold']['selection'] != selection
            or not launchd_reader.identity_valid(w['launchd'])):
        raise ValueError('fresh launchd witness differs from current selection/option')
    return w


def retained_transport(output):
    inventory = json.loads((output/'kernel-transport.json').read_text())
    directory = output/'kernel-transport'
    names = {path.name for path in directory.iterdir()}
    if names != set(inventory['files']):
        raise ValueError('retained transport membership differs')
    for name, pin in inventory['files'].items():
        path = directory/name
        if path.is_symlink() or not path.is_file() or c.sha(path) != pin:
            raise ValueError('retained transport bytes differ')
    return inventory


def launchd_target(output):
    """Use only the newly retained, selection-bound witness; no process search."""
    config_path = output/'destination/configuration.json'
    if not config_path.exists():
        if (output/'launchd').exists() or (output/'kernel-transport.json').exists():
            raise ValueError('missing destination configuration for launchd cleanup')
        return None
    config = json.loads(config_path.read_text())
    inventory = retained_transport(output)
    option = config['kernel_bridge']
    if inventory['directory'] != option['directory']:
        raise ValueError('retained transport directory differs')
    packet_path = output/'kernel-transport/witness.json'
    if not packet_path.exists():
        if (output/'launchd').exists():
            raise ValueError('launchd observer without retained witness')
        return None
    packet, _ = destination.read_handshake(packet_path)
    return validate_launchd_packet(output, option, packet, config['server'],
                                  config['scope']['sequence'], config['deadline'])['launchd']


def coordinated_destination(output, config, debugger, record, cancel_paths=()):
    """Keep the private transport alive through both joins and retain every JSON."""
    parent = Path(tempfile.mkdtemp(prefix='xsl-'))
    workers, errors = [], []
    detail = dict(outcome='missing-witness', error=None, deadline=config['deadline'],
                  image_paths=launchd_images(), controller=startup.thread_identity(os.getpid(),os.getpid()), source_pins={name:c.sha(c.ROOT/name)
                      for name in dict.fromkeys((*destination.DEPENDENCIES, *bridge.DEPENDENCIES))})
    def run_server():
        try:
            result, command = destination.run_observer(config, output/'destination', debugger)
            record.update(outcome=result['outcome'], result=result, command=command)
        except BaseException as error:
            errors.append(repr(error))
            record.update(outcome='observer-error', error=repr(error))
    def run_reader(packet):
        try:
            result, command = bridge.run_launchd(packet, detail['image_paths'], output/'launchd', debugger)
            detail.update(outcome=result['outcome'], result=result, command=command)
        except BaseException as error:
            detail.update(outcome='observer-error', error=repr(error))
            Path(config['stop_path']).touch(exist_ok=True)
    try:
        config['kernel_bridge'] = bridge.option(parent/'bridge', config['deadline'])
        # Construct with the option so the committed validation and source union run.
        config = destination.configuration(config['authentication'], config['server'],
            config['selection_path'], config['armed_path'], config['acknowledged_path'],
            config['stop_path'], config['deadline'], mapped_image=config['mapped_image'],
            scope=config['scope'], kernel_bridge=config['kernel_bridge'])
        detail['option'] = config['kernel_bridge']
        worker = threading.Thread(target=run_server)
        workers.append(worker); worker.start()
        witness_path = parent/'bridge/witness.json'
        while not witness_path.exists():
            if any(Path(p).exists() for p in (*cancel_paths, config['stop_path'])):
                detail['outcome'] = 'cancelled'; break
            if time.monotonic() >= config['deadline']:
                detail['outcome'] = 'deadline'; break
            if not worker.is_alive():
                break
            time.sleep(.01)
        else:
            packet, pin = destination.read_handshake(witness_path)
            validate_launchd_packet(output, config['kernel_bridge'], packet, config['server'],
                                   config['scope']['sequence'], config['deadline'])
            if any(Path(p).exists() for p in (*cancel_paths, config['stop_path'])) or time.monotonic() >= config['deadline']:
                raise ValueError('launchd witness arrived after cancellation/deadline')
            detail.update(packet=packet, witness_file_sha256=pin, outcome='observing')
            reader = threading.Thread(target=run_reader, args=(packet,))
            workers.append(reader); reader.start()
        while any(worker.is_alive() for worker in workers):
            if (any(Path(p).exists() for p in (*cancel_paths, config['stop_path'])) or errors
                    or time.monotonic() >= config['deadline']):
                Path(config['stop_path']).touch(exist_ok=True)
                (parent/'bridge/cancel-reader').touch(exist_ok=True)
            if time.monotonic() >= config['deadline'] + DETACH_SECONDS:
                raise ValueError('coordinated observer detach deadline incomplete')
            for worker in workers:
                worker.join(.01)
        if errors:
            raise ValueError('destination worker failed: '+repr(errors))
    except BaseException as error:
        detail.update(outcome='observer-error', error=repr(error))
        Path(config['stop_path']).touch(exist_ok=True)
        if (parent/'bridge').exists():
            (parent/'bridge/cancel-reader').touch(exist_ok=True)
    finally:
        for worker in workers:
            worker.join(max(0, config['deadline']+DETACH_SECONDS-time.monotonic()))
        detail['workers_alive'] = [worker.is_alive() for worker in workers]
        directory = output/'kernel-transport'; directory.mkdir(exist_ok=False)
        pins = {}
        for path in sorted((parent/'bridge').glob('*.json')):
            if path.is_symlink() or not path.is_file():
                raise ValueError('nonregular private transport JSON')
            raw = path.read_bytes()
            (directory/path.name).write_bytes(raw)
            pins[path.name] = hashlib.sha256(raw).hexdigest()
        c.save(output/'kernel-transport.json', dict(directory=str(parent/'bridge'), files=pins,
               workers_alive=detail['workers_alive']))
        if not any(detail['workers_alive']):
            shutil.rmtree(parent)
        else:
            detail['retained_private_parent'] = str(parent)
        # Keep raw command/result even if the helper raised after publishing them.
        for key in ('command', 'result'):
            path = output/('launchd/'+key+'.json')
            if path.exists():
                detail[key] = json.loads(path.read_text())
        detail['artifact_pins'] = {path.name:c.sha(path) for path in (output/'launchd').glob('*')
                                   if path.is_file() and not path.is_symlink()}
        detail['debugger'] = dict(path=shutil.which(debugger),sha256=c.sha(shutil.which(debugger)))
        try:
            target = launchd_target(output)
            if target is not None:
                c.save(output/'launchd-detach-validation.json', exact_detach(target))
        except BaseException as error:
            detail['detach_error'] = repr(error)
        c.save(output/'launchd-supervision.json', detail)


def supervise_destination(output, config, debugger):
    """Arm late, use the client's absolute deadline, and always prove detach."""
    paths = config['destination']
    deadline, phase = config['discovery_deadline'], None
    record = dict(outcome='prerequisite-not-reached', error=None, deadline=None, attached=False)
    try:
        while True:
            current = startup.read_phase(config)
            if phase is not None and current != phase:
                raise ValueError('main phase changed after publication')
            phase = current
            if phase is not None:
                deadline = startup.validate_phase(config, phase)
                record.update(deadline=deadline, phase=phase, outcome='not-selected')
            if any(Path(p).exists() for p in paths['cancel_paths']):
                record['outcome'] = 'cancelled'
                return
            if time.monotonic() >= deadline:
                return
            if Path(paths['request_path']).exists():
                if phase is None:
                    raise ValueError('final-send request before main phase')
                break
            time.sleep(.01)
        request, _ = destination.read_handshake(paths['request_path'])
        if (request['sequence'] != config['sequence'] or request['client_deadline'] != deadline
                or any(request['sender'][k] != phase['context'][k] for k in
                       ('pid', 'start', 'boot_id', 'pid_namespace'))):
            raise ValueError('final-send request scope differs')
        config = destination.configuration(paths['authentication'], paths['server'],
            paths['selection_path'], paths['armed_path'], paths['acknowledged_path'],
            paths['stop_path'], deadline, mapped_image='/usr/bin/darlingserver', scope=request)
        record['attached'] = True
        if 'launchd_images' in paths:
            if paths['launchd_images'] != launchd_images():
                raise ValueError('current launchd image paths differ')
            coordinated_destination(output, config, debugger, record, paths['cancel_paths'])
        else:
            result, command = destination.run_observer(config, output / 'destination', debugger)
            record.update(outcome=result['outcome'], result=result, command=command)
    except BaseException as error:
        record.update(outcome='observer-error', error=repr(error))
        Path(paths['stop_path']).touch(exist_ok=True)
    finally:
        try:
            before = startup.thread_identity(paths['server']['pid'], paths['server']['tid'])
            validation = exact_detach(paths['server']) if 'launchd_images' in paths else detached(paths['server'])
            after = startup.thread_identity(paths['server']['pid'], paths['server']['tid'])
            if not startup.same_identity(before, paths['server']) or before != after:
                raise ValueError('server lifetime changed during independent detach')
            c.save(output / 'destination-detach-validation.json', validation)
        except BaseException as error:
            record['detach_error'] = repr(error)
        c.save(output / 'destination-supervision.json', record)


def _destination_receipt(output, process, readiness):
    """Rebuild the cross-observer join from raw files, including measured failures."""
    verify_preflight(output)
    config = json.loads((output / 'client/configuration.json').read_text())
    paths = config['destination']
    phase = capture_phase(output, readiness)
    deadline = phase['client_deadline'] if phase else None
    auth = paths['authentication']
    is_bridge = readiness['observation'] == 'startup-launchd-port'
    layout = dict({k:v[2] for k,v in destination.FIELDS.items()}, header_size=32, tls_size=16)
    if is_bridge:
        layout.update({k:v[2] for k,v in bridge.FIELDS.items()}, entry_size=24,
                      entry_bits_size=4, entry_object_size=8, table_size_width=4)
    expected_paths = destination_paths(output, json.loads(
        (output / 'destination-prerequisites.json').read_text()), paths['server'])
    if is_bridge:
        expected_paths['launchd_images'] = launchd_images()
    if (auth['kind'] != 'frozen-v89' or auth['image_sha256'] != destination.SERVER_SHA
            or auth['provider_sha256'] != destination.PROVIDER_SHA
            or auth['source_archive_sha256'] != destination.ARCHIVE_SHA
            or auth['image'] != str(PREPARED / 'provider/darlingserver')
            or auth['sites'] != destination.SITES
            or auth['layout'] != layout or (is_bridge and auth.get('kernel_bridge_layout') is not True)):
        raise ValueError('destination frozen source/image/DWARF prerequisite differs')
    candidate = json.loads((output / 'destination-candidate.json').read_text())
    raw_candidate, pin = destination.read_handshake(output / 'candidate-owner.stdout')
    if (pin != candidate['sha256'] or c.sha(output / 'candidate-owner.json') != candidate['command_sha256']
            or raw_candidate.get('passed') is not True
            or raw_candidate.get('role') != 'candidate' or raw_candidate['server'] != [candidate['process']]
            or raw_candidate.get('providers', {}).get('/usr/bin/darlingserver') != destination.SERVER_SHA
            or candidate['process']['argv'][1] != str(PREFIX)
            or str(candidate['process']['start']) != candidate['identity']['start']
            or candidate['process']['pid'] != candidate['identity']['pid']
            or paths != expected_paths or paths['server'] != candidate['identity']
            or candidate['mapped_image'] != '/usr/bin/darlingserver'):
        raise ValueError('destination candidate receipt/source join differs')
    supervision = json.loads((output / 'destination-supervision.json').read_text())
    if supervision['deadline'] != deadline or supervision.get('phase') != phase:
        raise ValueError('destination deadline restarted')
    client = json.loads((output / 'client/result.json').read_text())
    client_detach = json.loads((output / 'observer-detach-validation.json').read_text())
    # This controller-only flag is published after technical validation. It is
    # checked separately by capture_detach(completed=True), not part of the
    # immutable process/tracer evidence joined before that publication.
    client_detach.pop('completed', None)
    server_detach = json.loads((output / 'destination-detach-validation.json').read_text())
    for validation, expected in ((client_detach, process), (server_detach, candidate['identity'])):
        if (validation.get('validated') is not True or validation.get('tracer_pid') != 0
                or validation.get('process') != expected or validation.get('tasks', 0) <= 0):
            raise ValueError('both independent detach records required')
    result = dict(schema='bootstrap-startup-destination-capture-v1',
        **{k: readiness[k] for k in CAPTURE_KEYS}, process=process, candidate=candidate,
        authentication=paths['authentication'], client_deadline=deadline, phase=phase,
        preflight_pins={name:c.sha(output/name) for name in
                        ('fresh-original-preflight-details.json','group-provider-details.json')},
        client_detach=client_detach, server_detach=server_detach,
        supervision=supervision, outcome=supervision['outcome'], message_delivery='unproved')
    if not supervision['attached']:
        if client.get('destination') or Path(paths['selection_path']).exists():
            raise ValueError('selection without server observer')
        if phase is None:
            if client['outcome'] == 'prerequisite-not-reached':
                result['outcome'] = 'prerequisite-not-reached'
            else:
                result['outcome'] = client['outcome']
        elif any(e['kind'] == 'container_call' for e in client['events']):
            result['outcome'] = 'selected-request-without-chain'
        return result
    if phase is None:
        raise ValueError('server attached before main phase')
    if not all((output / ('destination/'+name+'.json')).exists() for name in
               ('configuration', 'result', 'command')):
        result.update(outcome='observer-error', available_artifacts={str(p.relative_to(output)):c.sha(p)
            for p in (output/'destination').glob('*') if p.is_file()})
        return result
    server_config = json.loads((output / 'destination/configuration.json').read_text())
    server_result = json.loads((output / 'destination/result.json').read_text())
    command = json.loads((output / 'destination/command.json').read_text())
    if supervision.get('error'):
        result.update(outcome='observer-error', server_result=server_result, command=command)
        return result
    if supervision.get('result') != server_result or supervision.get('command') != command:
        raise ValueError('destination supervision differs from raw capture')
    result.update(server_result=server_result, command=command)
    if server_result.get('error') is not None:
        result['outcome'] = 'observer-error'
        return result
    if (server_config['authentication'] != paths['authentication']
            or server_config['server'] != paths['server'] or server_config['deadline'] != deadline
            or server_config['mapped_image'] != candidate['mapped_image']
            or server_result['authentication'] != paths['authentication'] or server_result['deadline'] != deadline
            or command['exit_code'] != 0 or command.get('detach_verified') is not True
            or command.get('lifetime_after') != paths['server'] or any(command['tracers'])
            or 'forced-kill' in command['end_reason']
            or server_result['detach'] in ('unproved', 'inferior-exited')
            or server_result['detach'].startswith('failed')
            or command['source_pins'] != server_config['source_pins']
            or any(c.sha(c.ROOT / n) != h for n, h in command['source_pins'].items())):
        raise ValueError('destination server source/lifetime/detach differs')
    source_names = set(destination.DEPENDENCIES) | (set(bridge.DEPENDENCIES) if is_bridge else set())
    if set(command['source_pins']) != source_names:
        raise ValueError('destination source pin membership differs')
    if is_bridge:
        expected_config = dict(authentication=auth, server=paths['server'],
            mapped_image=candidate['mapped_image'], deadline=deadline,
            source_pins=command['source_pins'], scope=server_config['scope'], max_events=512,
            kernel_bridge=server_config['kernel_bridge'],
            **{k:paths[k] for k in ('selection_path','armed_path','acknowledged_path','stop_path')})
        if server_config != expected_config:
            raise ValueError('bridge destination configuration membership differs')
    elif 'kernel_bridge' in server_config:
        raise ValueError('unexpected bridge in destination-only mode')
    validations = server_result['validations']
    if ({v['role'] for v in validations} != set(destination.SITES) or len(validations) != 3
            or any(v['sha256'] != destination.SERVER_SHA
                   or v['instruction_bytes'] != auth['site_bytes'][v['role']]
                   or v['mapping'].split(maxsplit=5)[-1] != candidate['mapped_image'] for v in validations)):
        raise ValueError('destination server mapped image/site proof differs')
    if (server_result.get('outcome') == 'snapshot') != (server_result.get('snapshot') is not None):
        raise ValueError('destination outcome/snapshot contradiction')
    result['outcome'] = server_result['outcome']
    if not Path(paths['selection_path']).exists():
        return result
    selection, digest = destination.read_handshake(paths['selection_path'])
    destination.validate_selection(selection)
    if (selection['sequence'] != readiness['sequence']
            or selection['sender']['pid'] != process['pid']
            or selection['sender']['start'] != str(process['start'])
            or server_config['scope'] != dict(sender=selection['sender'], sequence=readiness['sequence'],
                                             client_deadline=deadline)):
        raise ValueError('destination selection mode/sequence/lifetime differs')
    result.update(selection=selection, selection_sha256=digest)
    if not Path(paths['acknowledged_path']).exists():
        result['outcome'] = 'acknowledgement-incomplete'
        return result
    ack, _ = destination.read_handshake(paths['acknowledged_path'])
    destination.validate_ack(ack, selection, digest, paths['server'], deadline)
    if server_result.get('selection') != selection or server_result.get('acknowledgement') != ack:
        raise ValueError('server acknowledged another selection')
    result['acknowledgement'] = ack
    final = client.get('destination')
    if not final or final['selection'] != selection or final['selection_sha256'] != digest or final['acknowledgement'] != ack:
        result['outcome'] = 'client-release-unproved'
        return result
    if not selection['selected_monotonic_ns']/1e9 <= final['released_monotonic'] <= deadline:
        raise ValueError('final send released outside original client interval')
    events = client['events']
    joined = [e for e in events if e['kind'] == 'dispatch_entry' and e.get('joined')]
    sends = [e for e in events if e['kind'] == 'final_send' and e.get('joined')]
    if (len(joined) != 1 or len(sends) != 1 or
            hashlib.sha256(json.dumps(joined[0], sort_keys=True).encode()).hexdigest() != selection['startup_event_sha256']
            or sends[0]['context'] != selection['sender']
            or sends[0]['registers']['r14'] != selection['dispatch_message']
            or sends[0]['registers']['rbp'] != selection['final_frame']
            or sends[0]['chain'] != selection['frame_chain']
            or joined[0]['channel'] != selection['channel']
            or joined[0]['request']['object'] != selection['dispatch_message']):
        raise ValueError('final send lacks joined original invocation')
    snapshot = server_result['snapshot']
    if snapshot is not None:
        entry = snapshot['entry']
        if (type(snapshot['raw_result']) is not int or snapshot['raw_result'] != snapshot['result_register_64'] & 0xffffffff
                or entry['selection'] != selection or entry['user_header'] != selection['wire'][:48]
                or entry['body'] != selection['wire'][48:]
                or entry['user_address'] != selection['user_address']
                or not startup.same_identity(entry['sender']['host'], selection['sender'])
                or not selection['selected_monotonic_ns'] <= entry['monotonic_ns'] <= snapshot['monotonic_ns'] <= deadline*1e9):
            raise ValueError('copyin entry/result does not join exact selection')
        result['outcome'] = ('copyin-failure' if snapshot['raw_result'] else
                             'copyin-success-identity-unproved' if snapshot['identity'] != 'paired-copyin-success'
                             else 'copyin-success' if snapshot['destination'].get('ownership') != 'unproved'
                             else 'copyin-success-owner-unproved')
        if snapshot['raw_result'] and (snapshot['identity'] != 'paired-copyin-frame-failure'
                or snapshot['destination'] is not None or any(k in snapshot for k in ('header','body','translated_remote_port'))):
            raise ValueError('copyin failure must retain no destination/result reads')
    else:
        result.update(outcome='selected-request-without-chain', server_outcome=server_result['outcome'])
    return result


def destination_receipt(output, process, readiness):
    base = _destination_receipt(output, process, readiness)
    if readiness['observation'] != 'startup-launchd-port':
        return base
    result = dict(base, schema='bootstrap-startup-launchd-port-capture-v1',
                  destination_outcome=base['outcome'], outcome='launchd-unproved',
                  launchd_role=None, message_delivery='unproved', closure='separate-owner-checks')
    supervision_path = output/'launchd-supervision.json'
    if not supervision_path.exists():
        result['launchd_failure'] = 'no launchd witness/observer'
        return result
    supervision = json.loads(supervision_path.read_text())
    result['launchd_supervision'] = supervision
    try:
        result.update(validate_launchd_join(output, base, supervision))
    except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
        result['launchd_failure'] = repr(error)
    return result


def launchd_receipt_configuration(witness, witness_sha256):
    """Reconstruct immutable reader inputs after expiry without restarting time."""
    return dict(witness=witness, witness_sha256=witness_sha256,
        selection_sha256=witness['selection_sha256'], launchd=witness['launchd'],
        deadline=witness['deadline'], globals=launchd_reader.GLOBALS,
        sites=launchd_reader.SITES,
        images={key:launchd_reader.image_spec(launchd_images()[key], pin)
                for key,pin in launchd_reader.PINS.items()}, limits=launchd_reader.LIMITS)


def validate_launchd_join(output, base, supervision):
    """Rebuild the join; raw results and cleanup do not override one another."""
    config = json.loads((output/'destination/configuration.json').read_text())
    option = config['kernel_bridge']
    inventory = retained_transport(output)
    transport = {name:json.loads((output/'kernel-transport'/name).read_text())
                 for name in inventory['files']}
    packet = transport['witness.json']
    w = validate_launchd_packet(output, option, packet, config['server'],
                               base['sequence'], base['client_deadline'])
    if (supervision.get('error') or supervision.get('detach_error')
            or supervision.get('workers_alive') != [False, False]
            or inventory.get('workers_alive') != [False, False]
            or supervision['packet'] != packet or supervision['option'] != option
            or supervision['witness_file_sha256'] != inventory['files']['witness.json']
            or supervision['deadline'] != base['client_deadline']
            or supervision['image_paths'] != launchd_images()):
        raise ValueError('launchd supervisor incomplete')
    if base['outcome'] not in ('copyin-success', 'copyin-success-owner-unproved'):
        raise ValueError('selected copyin not proved')
    expected_pins = {name:c.sha(c.ROOT/name) for name in
                     dict.fromkeys((*destination.DEPENDENCIES, *bridge.DEPENDENCIES))}
    if supervision['source_pins'] != expected_pins:
        raise ValueError('bridge/reader source membership or content differs')
    holder = base['server_result']['kernel_bridge']
    if (holder != transport['holder-result.json'] or holder['outcome'] != 'attested'
            or holder.get('error') or holder.get('server_stop_queued')
            or holder['witness'] != w or holder['witness_sha256'] != packet['witness_sha256']):
        raise ValueError('held kernel attestation incomplete or server stop queued')
    reader_config = json.loads((output/'launchd/configuration.json').read_text())
    expected_config = launchd_receipt_configuration(w, packet['witness_sha256'])
    if reader_config != expected_config:
        raise ValueError('launchd original-image/configuration membership differs')
    if supervision['artifact_pins'] != {path.name:c.sha(path) for path in (output/'launchd').iterdir()
            if path.is_file() and not path.is_symlink()}:
        raise ValueError('launchd raw artifact bytes or membership differ')
    observed = json.loads((output/'launchd/result.json').read_text())
    command = json.loads((output/'launchd/command.json').read_text())
    rows = [json.loads(line.split(' ',1)[1]) for line in (output/'launchd/stdout').read_text().splitlines()
            if line.startswith('XSIM_LAUNCHD_PORT ')]
    if (supervision['result'] != observed or supervision['command'] != command or rows != [observed]
            or command.get('error') or command.get('release_error') or command['exit_code'] != 0
            or shutil.which(command['command'][0]) != supervision['debugger']['path']
            or c.sha(supervision['debugger']['path']) != supervision['debugger']['sha256']
            or 'forced-kill' in command['end_reason']
            or command['script_sha256'] != hashlib.sha256(bridge.render(expected_config).encode()).hexdigest()
            or observed['outcome'] != 'matched' or observed['stop_reasons']
            or observed['detach'].get('verified') is not True
            or observed['witness'] != w or observed['witness_sha256'] != packet['witness_sha256']
            or observed['selection_sha256'] != w['selection_sha256']
            or not observed['scan']['complete'] or observed['scan']['stop_reasons']
            or observed['role'] != observed['scan']['role'] or not observed['role']
            or observed['state_before'] != observed['state_after']):
        raise ValueError('launchd raw result/command/scan/detach incomplete')
    if (command['detach'] != dict(verified=True, tracers=command['detach']['tracers'], lifetime=w['launchd'])
            or not command['detach']['tracers'] or any(command['detach']['tracers'])
            or not command['release'].get('released')
            or holder['launchd_detach'] != command['release']['detach']
            or holder['launchd_detach']['lifetime'] != w['launchd']
            or not holder['launchd_detach']['verified'] or any(holder['launchd_detach']['tracers'])):
        raise ValueError('launchd release/detach differs')
    validate_exact_detach(base['server_detach'], w['server'])
    launchd_detach = json.loads((output/'launchd-detach-validation.json').read_text())
    validate_exact_detach(launchd_detach, w['launchd'])
    if len(holder['samples']) != 3 or len(holder['requests']) != 4:
        raise ValueError('kernel fresh sample/request count differs')
    if holder['samples'][0]['snapshot']['destination_chain'] != base['server_result']['snapshot']['destination_chain']:
        raise ValueError('root/terminal chain differs from selected copyin')
    request_ids, times, debuggers = [], [], []
    for index, phase in enumerate(('register','before','after','release')):
        request = transport['server-request-%d.json'%index]
        response = transport['server-response-%d.json'%index]
        if (request != holder['requests'][index] or request != transport['client-'+phase+'-request.json']
                or response != transport['client-'+phase+'-response.json']
                or response['request_id'] != request['request_id']
                or response['request_sha256'] != launchd_reader.digest(request)
                or request['phase'] != phase or request['nonce'] != w['nonce']
                or request['selection_sha256'] != w['selection_sha256']
                or request['witness_sha256'] != packet['witness_sha256']
                or request['deadline'] != w['deadline'] or request['sequence'] != w['sequence']
                or request['server'] != w['server'] or request['launchd'] != w['launchd']
                or response.get('error')):
            raise ValueError('fresh transport request/response join differs')
        request_ids.append(request['request_id']); times.append(response['checked_monotonic'])
        debuggers.append(request['debugger'])
        if phase not in ('before','after'):
            continue
        sample = holder['samples'][index]
        expected = dict(schema='launchd-terminal-attestation-v1', phase=phase,
            witness_sha256=packet['witness_sha256'], selection_sha256=w['selection_sha256'],
            nonce=w['nonce'], sequence=w['sequence'], server=w['server'], launchd=w['launchd'],
            terminal=w['terminal'], owner=w['owner'], retained=w['retained'], deadline=w['deadline'],
            server_stopped=True, reference_retained=True,
            launchd_state_sha256=launchd_reader.digest(observed['state_'+phase]),
            entry=dict(space=w['terminal']['space'], name=w['terminal']['name'],
                       object=w['terminal']['object'], receive_right=True))
        if (observed['kernel_'+phase] != response
                or observed['kernel_'+phase+'_candidate'] != response
                or any(response.get(key) != value for key,value in expected.items())
                or request['stopped_state'] != observed['state_'+phase]
                or response['kernel_sample_index'] != index
                or not sample['reads'] or sample.get('error')
                or response['kernel_reads'] != sample['reads']
                or response['entry_evidence'] != sample['entry_evidence']
                or sample['entry_evidence'] != w['hold']['entry_evidence']
                or sample['server_state'] != w['hold']['server_state']
                or response['server_state'] != sample['server_state']
                or sample['registers'] != w['hold']['registers']
                or {k:v for k,v in sample['snapshot'].items() if k != 'monotonic_ns'} !=
                   {k:v for k,v in holder['samples'][0]['snapshot'].items() if k != 'monotonic_ns'}):
            raise ValueError('fresh before/after kernel proof differs')
    if (len(set(request_ids)) != 4 or times != sorted(set(times))
            or any(debugger != debuggers[0] for debugger in debuggers[:3])
            or debuggers[3] != supervision['controller']
            or not launchd_reader.identity_valid(debuggers[0])
            or not w['created_monotonic'] <= times[0] < times[-1] < w['deadline']):
        raise ValueError('kernel request freshness/deadline differs')
    return dict(outcome='launchd-role-proved', launchd_role=observed['role'],
                launchd_result=observed, launchd_command=command, launchd_detach=launchd_detach,
                root_object=w['retained']['root_object'], terminal=w['terminal'],
                kernel_before=observed['kernel_before'], kernel_after=observed['kernel_after'],
                transport=inventory)


def startup_receipt(output, process, readiness):
    try:
        return _startup_receipt(output, process, readiness)
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as error:
        raise ValueError('malformed startup receipt: ' + str(error)) from error


def _startup_receipt(output, process, readiness):
    """Validate a bounded observation, without deriving a GETGROUPS exchange."""
    config = json.loads((output / 'client/configuration.json').read_text())
    expected = startup.configuration(process, readiness['sequence'], CLIENT_SECONDS,
                                     discovery_deadline=readiness['discovery_deadline_monotonic'])
    expected['release_path'] = str(output / 'lsd-armed')
    is_destination = readiness['observation'] in DESTINATION_MODES
    if is_destination:
        expected = startup.configuration(process, readiness['sequence'], CLIENT_SECONDS,
            discovery_deadline=readiness['discovery_deadline_monotonic'], destination=config['destination'])
        expected['release_path'] = str(output / 'lsd-armed')
    if config != expected:
        raise ValueError('startup configuration/lifetime/deadline differs')
    result = json.loads((output / 'client/result.json').read_text())
    command = json.loads((output / 'client/command.json').read_text())
    if (result.get('schema') != 'bootstrap-startup-container-v1'
            or result.get('outcome') not in ('bounded', 'container-return', 'outer-return', 'prerequisite-not-reached')
            or result['error'] is not None
            or not isinstance(result.get('detach'), str)
            or result['detach'] in ('', 'failed', 'inferior-exited')
            or type(result.get('sequence')) is not int
            or result['sequence'] != readiness['sequence']
            or result.get('provider_sha256') != expected['provider_sha256']
            or result.get('discovery_deadline') != expected['discovery_deadline']):
        raise ValueError('startup result mode/sequence/deadline or completion differs')
    armed = qualifier.finite(result['armed_monotonic'])
    elapsed = qualifier.finite(result['elapsed_seconds'])
    if is_destination:
        phase = capture_phase(output, readiness)
        begun = qualifier.finite(result['observer_started_monotonic'])
        end = phase['client_deadline'] if phase else expected['discovery_deadline']
        if (not readiness['discovery_started_monotonic'] <= begun <= armed < expected['discovery_deadline']
                or not 0 < elapsed or begun + elapsed > end + DETACH_SECONDS
                or (result['outcome'] == 'bounded' and begun + elapsed < end)
                or result['observation_deadline'] != end
                or result['client_deadline'] != (end if phase else None)
                or (phase and not armed <= phase['main_monotonic'] <= begun + elapsed)
                or (not phase and result['outcome'] != 'prerequisite-not-reached')
                or (not phase and begun + elapsed < end)
                or (phase and result['outcome'] == 'prerequisite-not-reached')):
            raise ValueError('startup phase deadline/window differs')
    else:
        begun = qualifier.finite(result['client_deadline']) - CLIENT_SECONDS
        if (not readiness['discovery_started_monotonic'] <= begun <= armed < expected['discovery_deadline']
                or not 0 < elapsed <= CLIENT_SECONDS + DETACH_SECONDS
                or (result['outcome'] == 'bounded' and elapsed < CLIENT_SECONDS)):
            raise ValueError('startup client deadline/window differs')
    if armed > begun + elapsed or begun + elapsed > time.monotonic():
        raise ValueError('startup client completion window differs')
    if (type(command.get('exit_code')) is not int or command['exit_code'] != 0
            or command.get('watchdog') is not False or command.get('detach_error') or command.get('phase_error')
            or not isinstance(command.get('threads_after_detach'), list)
            or not command['threads_after_detach']
            or any(type(row.get('tid')) is not int or row['tid'] <= 0
                   or type(row.get('tracer_pid')) is not int or row['tracer_pid'] != 0
                   for row in command['threads_after_detach'])):
        raise ValueError('startup debugger/detach receipt incomplete')
    # Every configured image and site is authenticated by the actual observer.
    validations = result['validations']
    roles = {*expected['images'], *expected['sites']}
    if (not isinstance(validations, list) or len(validations) != len(roles)
            or {row['role'] for row in validations} != roles):
        raise ValueError('startup image validation membership differs')
    authentication = result['authentication']
    maps = authentication['maps_text']
    if (authentication['pid'] != process['pid']
            or authentication['start_ticks'] != str(process['start'])
            or authentication['maps_limit'] != startup.MAPS_LIMIT
            or authentication['truncated'] is not False
            or not isinstance(maps, str)
            or len(maps.encode('utf-8', errors='surrogateescape')) > startup.MAPS_LIMIT
            or hashlib.sha256(maps.encode('utf-8', errors='surrogateescape')).hexdigest()
               != authentication['maps_sha256']
            or set(authentication['images']) != set(expected['images'])):
        raise ValueError('startup authentication maps/lifetime differ')
    anchors = {}
    for key, image in expected['images'].items():
        facts = {}
        anchors[key] = startup.select_image_anchor(maps, image, facts)
        facts['authenticated'] = True
        if authentication['images'][key] != facts:
            raise ValueError('startup image selection facts differ')
    for row in validations:
        role = row['role']
        site = expected['sites'].get(role)
        key = site['image'] if site else role
        image = expected['images'][key]
        anchor = anchors[key]
        mapping = row['mapping'].split(maxsplit=5)
        if (len(mapping) != 6 or not mapping[1].startswith('r-x')
                or not mapping[5].endswith(image['suffix'])
                or row['sha256'] != image['sha256']
                or row['mapping'] not in authentication['images'][key]['executable_mappings']
                or row['device'] != anchor['device'] or row['inode'] != anchor['inode']
                or not row['path'].startswith('/proc/%d/' % process['pid'])):
            raise ValueError('startup image pin/lifetime differs')
        base, limit = (int(v, 16) for v in mapping[0].split('-'))
        offset = int(mapping[2], 16)
        address = anchor['slide'] + site['vm'] if site else anchor['address']
        if (type(row['address']) is not int or row['address'] != address
                or not base <= address < limit or row['file_offset'] != offset + address - base
                or row['inode'] != int(mapping[4]) or row['device'] != mapping[3]
                or len(bytes.fromhex(row['instruction_bytes'])) != 16):
            raise ValueError('startup mapped site differs')
    for name in ('events', 'receives'):
        if not isinstance(result[name], list):
            raise ValueError('malformed startup observations')
    contexts = [row['context'] for row in result['events'] + result['receives']]
    contexts += [result[name]['context'] for name in ('container', 'dispatch') if name in result]
    stack = result.get('terminal_stack', {})
    if 'context' in stack:
        contexts.append(stack['context'])
    for context in contexts:
        if (type(context['pid']) is not int or context['pid'] != process['pid']
                or context['start'] != str(process['start'])
                or type(context['tid']) is not int or context['tid'] <= 0
                or not isinstance(context['thread_start'], str) or not context['thread_start'].isdecimal()
                or int(context['thread_start']) <= 0
                or any(not isinstance(context[key], str) or not context[key]
                       for key in ('boot_id', 'pid_namespace'))):
            raise ValueError('startup event belongs to another original lifetime')
    if (any(row['kind'] not in expected['sites'] for row in result['events'])
            or result['transaction_join'] not in ('unproved', 'proved-stopped-client-frame-chain')
            or result['path_result'] not in ('unobserved', 'unreturned', 'null', 'nonnull')
            or result['before_db_bootstrap'] not in ('unproved', 'path-returned-on-pinned-startup-chain')):
        raise ValueError('malformed startup technical result')
    if is_destination:
        mains = [row for row in result['events'] if row['kind'] == 'main_entry']
        changes = result['site_changes']
        if (not changes or changes[0]['active'] != ['main_entry']
                or any(len(row['active']) > 4 or 'main_entry' in row['active'] for row in changes[1:])
                or result['hit_counts'].get('main_entry', 0) != int(phase is not None)
                or len(mains) != int(phase is not None)
                or (phase and (mains[0]['context'] != phase['context']
                    or mains[0]['registers']['rip'] != next(
                        v['address'] for v in validations if v['role'] == 'main_entry')))
                or (not phase and result['events'])
                or any(not phase['main_monotonic'] <= row['monotonic_ns']/1e9 <= end
                       for row in result['events'])
                or (phase and phase['authentication_sha256'] != startup.object_digest(authentication))):
            raise ValueError('startup main phase authentication/events differ')
    calls = [row for row in result['events'] if row['kind'] == 'container_call']
    returns = [row for row in result['events'] if row['kind'] == 'container_return']
    if (len(calls) > 1 or len(returns) > 1 or (returns and not calls)
            or (not calls and result['path_result'] != 'unobserved')
            or (calls and not returns and result['path_result'] != 'unreturned')
            or (returns and result['path_result'] != ('nonnull' if returns[0]['rax'] else 'null'))
            or (result['outcome'] == 'container-return' and not returns)
            or (result['outcome'] == 'outer-return' and not expected['outer'])
            or (result['transaction_join'] != 'unproved' and not any(
                row['kind'] == 'dispatch_entry' and row.get('joined') is True for row in result['events']))
            or (result['before_db_bootstrap'] != 'unproved' and not returns)):
        raise ValueError('startup technical proof lacks observed events')
    # An unreturned receive must stay unreturned; no EAX, bytes or branch invented.
    for row in result['receives']:
        if (row['status'] not in ('returned', 'unreturned')
                or row['receive_join'] not in ('proved', 'unproved')
                or result['transaction_join'] == 'unproved'
                or (row['status'] == 'returned' and not all(
                    key in row for key in ('eax', 'after', 'retry_branch', 'branch_target')))
                or (row['status'] == 'unreturned' and any(
                    key in row for key in ('eax', 'after', 'retry_branch', 'branch_target')))):
            raise ValueError('malformed startup receive result')
    if not result['events'] and (result['receives'] or result['transaction_join'] != 'unproved'
            or result['path_result'] != 'unobserved' or result['before_db_bootstrap'] != 'unproved'):
        raise ValueError('empty startup observation claims technical proof')
    return dict(schema='bootstrap-startup-container-capture-v1',
                **{key: readiness[key] for key in CAPTURE_KEYS}, process=process,
                provider_sha256=expected['provider_sha256'], images=expected['images'], result=result)


def completed_capture(output, process, readiness):
    if readiness['observation'] in DESTINATION_MODES:
        receipt = destination_receipt(output, process, readiness)
        if receipt != json.loads((output / 'startup-destination-result.json').read_text()):
            raise ValueError('destination receipt differs from completed observer results')
        if receipt['outcome'] not in (('launchd-role-proved',) if readiness['observation'] == 'startup-launchd-port'
                                     else ('copyin-success', 'copyin-success-owner-unproved')) or receipt['supervision']['error']:
            raise ValueError('destination observation incomplete: ' + receipt['outcome'])
        startup_receipt(output, process, readiness)
    elif readiness['observation'] == 'startup-container':
        if startup_receipt(output, process, readiness) != json.loads(
                (output / 'startup-container-result.json').read_text()):
            raise ValueError('startup receipt differs from completed client result')
    else:
        result = json.loads((output / 'client/result.json').read_text())
        exchange = json.loads((output / 'group-exchange.json').read_text())
        if completed_pair(result, process, readiness['sequence']) != exchange:
            raise ValueError('group exchange differs from the completed client result')


def publish_capture(path, value):
    """Readers see a whole receipt, never a partially written terminal marker."""
    temporary = path.with_suffix('.tmp')
    fresh(temporary)
    c.save(temporary, value)
    temporary.replace(path)


def capture_readiness(output, sequence, observation='getgroups'):
    value = json.loads((output / 'observer-required.json').read_text())
    if not isinstance(value, dict):
        raise ValueError('malformed observer readiness receipt')
    value.setdefault('observation', 'getgroups')  # Historical group receipts have no selector.
    start = qualifier.finite(value['discovery_started_monotonic'])
    end = qualifier.finite(value['discovery_deadline_monotonic'])
    if (value.get('observation') != observation
            or value['output'] != str(output) or type(value['sequence']) is not int
            or value['sequence'] != sequence or end - start != DISCOVERY_SECONDS
            or start > time.monotonic()):
        raise ValueError('group observer readiness differs from this capture')
    return value


def capture_phase(output, readiness):
    """Read the single atomic phase, checking its raw client/configuration join."""
    path = output / 'destination-main-phase.json'
    if not path.exists():
        config_path = output / 'client/configuration.json'
        if config_path.exists():
            result_path = output / 'client/result.json'
            if result_path.exists() and json.loads(result_path.read_text()).get('phase') is not None:
                raise ValueError('main phase receipt disappeared')
        return None
    config = json.loads((output / 'client/configuration.json').read_text())
    phase = startup.read_phase(config)
    if (config['phase_path'] != str(path) or phase is None
            or config['seconds'] != CLIENT_SECONDS or config['sequence'] != readiness['sequence']
            or config['discovery_deadline'] != readiness['discovery_deadline_monotonic']
            or not readiness['discovery_started_monotonic'] <= phase['main_monotonic'] <= time.monotonic()):
        raise ValueError('main phase capture scope differs')
    result_path = output / 'client/result.json'
    if result_path.exists():
        result = json.loads(result_path.read_text())
        if (result.get('phase') != phase or result.get('phase_sha256') != c.sha(path)):
            raise ValueError('main phase differs from raw client result')
    return phase


def observation_deadline(output, readiness):
    if readiness['observation'] not in DESTINATION_MODES:
        return readiness['discovery_deadline_monotonic'] + CLIENT_SECONDS
    phase = capture_phase(output, readiness)
    return phase['client_deadline'] if phase else readiness['discovery_deadline_monotonic']


def capture_terminal(output, readiness):
    value = json.loads((output / 'observer-finished.json').read_text())
    if not isinstance(value, dict):
        raise ValueError('malformed observer terminal receipt')
    finished = qualifier.finite(value['finished_monotonic'])
    if (any(value.get(key, 'getgroups' if key == 'observation' else None) != readiness[key]
            for key in CAPTURE_KEYS)
            or type(value.get('sequence')) is not int
            or not readiness['discovery_started_monotonic'] <= finished <= time.monotonic()
            or finished > observation_deadline(output, readiness) + DETACH_SECONDS
            or not isinstance(value.get('errors'), list)
            or any(not isinstance(error, str) for error in value['errors'])):
        raise ValueError('group observer terminal receipt differs from this capture')
    return value


def capture_client_detach(output, completed=False):
    process = json.loads((output / 'lsd-identity.json').read_text())['process']
    validation = json.loads((output / 'observer-detach-validation.json').read_text())
    if (validation.get('validated') is not True or validation.get('tracer_pid') != 0
            or type(validation.get('tracer_pid')) is not int
            or validation.get('process') != process
            or (completed and validation.get('completed') is not True)):
        raise ValueError('original client detach incomplete before unload')
    return process


def capture_detach(output, completed=False):
    process = capture_client_detach(output, completed)
    ready = output / 'observer-required.json'
    if ready.exists() and json.loads(ready.read_text()).get('observation') in DESTINATION_MODES:
        candidate = json.loads((output / 'destination-candidate.json').read_text())
        server = json.loads((output / 'destination-detach-validation.json').read_text())
        if (server.get('validated') is not True or server.get('tracer_pid') != 0
                or server.get('process') != candidate['identity'] or server.get('tasks', 0) <= 0):
            raise ValueError('server detach incomplete before original unload')
        if json.loads(ready.read_text()).get('observation') == 'startup-launchd-port':
            target = launchd_target(output)
            if target is not None:
                validate_exact_detach(json.loads((output/'launchd-detach-validation.json').read_text()), target)
    return process


def wait_for_capture(output, sequence, readiness):
    # This bound is derived once from discovery, never from helper completion.
    end = readiness['discovery_deadline_monotonic'] + CLIENT_SECONDS + DETACH_SECONDS
    published = None
    errors, terminal = [], None
    try:
        while True:
            if readiness['observation'] in DESTINATION_MODES:
                phase = capture_phase(output, readiness)
                if published is not None and phase != published:
                    raise ValueError('main phase changed after publication')
                published = phase
                end = observation_deadline(output, readiness) + DETACH_SECONDS
            if any((output / name).exists() for name in ('observer-stop-request.json', 'wire-stop.json')):
                raise ValueError('group observer completion cancelled by owner cleanup')
            if (output / 'observer-finished.json').exists():
                terminal = capture_terminal(output, readiness)
                if terminal['errors']:
                    raise ValueError('group observer failed: ' + repr(terminal['errors']))
                process = capture_detach(output, completed=True)
                completed_capture(output, process, readiness)
                return
            if time.monotonic() >= end:
                raise ValueError('group observer completion deadline incomplete')
            time.sleep(.1)
    except BaseException as error:
        errors.append(repr(error))
        raise
    finally:
        # A later cleanup refusal must not erase the original supervision reason.
        c.save(output / 'group-completion.json', dict(readiness=readiness,
            supervision_deadline_monotonic=end, finished_monotonic=time.monotonic(),
            terminal=terminal, errors=errors))


def capture(output, sequence, debugger, observation='getgroups'):
    """Discover only this owner's lsd, then hand an explicit PID/start to observer."""
    output = Path(output)
    fresh(output / 'client')
    for name in ('observer-required.json', 'observer-finished.json', 'launchd-armed',
                 'lsd-identity.json', 'observer-detach-validation.json',
                 'group-exchange.json', 'startup-container-result.json', 'startup-destination-result.json',
                 'destination', 'destination-prerequisites.json', 'destination-candidate.json',
                 'destination-supervision.json', 'destination-detach-validation.json',
                 'destination-requested.json', 'destination-selection.json', 'destination-armed.json',
                 'destination-acknowledged.json', 'destination-stop.json', 'destination-main-phase.json',
                 'launchd', 'launchd-supervision.json', 'launchd-detach-validation.json',
                 'kernel-transport', 'kernel-transport.json'):
        fresh(output / name)
    is_destination = observation in DESTINATION_MODES
    module = startup if observation != 'getgroups' else observer
    qualification_inputs(observation)
    errors, process, server_worker, paths = [], None, None, None
    start = time.monotonic()
    end = start + DISCOVERY_SECONDS
    readiness = dict(output=str(output), observation=observation, sequence=sequence, unix_time=time.time(),
                     discovery_started_monotonic=start, discovery_deadline_monotonic=end)
    publish_capture(output / 'observer-required.json', readiness)
    # The established natural request starts lsd after this readiness handshake.
    # This marker makes no claim that lsd itself is already armed.
    try:
        if is_destination:
            # Archive/source/DWARF work consumes discovery, never the client's
            # remaining interval. Natural load/release waits for launchd-armed.
            authentication = destination.authenticate_provider(PREPARED / 'provider',
                c.LARGE / 'native-sandbox-posix-shm-v89/snapshot',
                **({'kernel_bridge': True} if observation == 'startup-launchd-port' else {}))
            c.save(output / 'destination-prerequisites.json', authentication)
            while not (output / 'candidate-owner.json').exists():
                if time.monotonic() >= end or any((output / n).exists() for n in
                        ('observer-stop-request.json', 'wire-stop.json')):
                    raise ValueError('fresh candidate receipt unavailable in discovery scope')
                time.sleep(.1)
            candidate = candidate_server(output, sequence, observation) if observation == 'startup-launchd-port' else candidate_server(output, sequence)
            c.save(output / 'destination-candidate.json', candidate)
            paths = destination_paths(output, authentication, candidate['identity'])
            if observation == 'startup-launchd-port':
                paths['launchd_images'] = launchd_images()
        (output / 'launchd-armed').touch(exist_ok=False)
        while time.monotonic() < end:
            if any((output / name).exists() for name in ('observer-stop-request.json', 'wire-stop.json')):
                raise ValueError('owner cleanup before original client authentication')
            if not all((output / name).exists() for name in
                       ('fresh-original-preflight-details.json', 'group-provider-details.json')):
                time.sleep(.1)
                continue
            verify_preflight(output)
            selected = []
            for p in c.census():
                if p['comm'] != 'mldr' or p['state'] == 'Z':
                    continue
                try:
                    maps = Path('/proc', str(p['pid']), 'maps').read_text()
                except OSError:
                    continue
                suffixes = [image['suffix'] for image in startup.configuration(
                    p, sequence, CLIENT_SECONDS, discovery_deadline=end)['images'].values()
                    ] if observation != 'getgroups' else (
                        '/RuntimeRoot/usr/libexec/lsd', '/libxsim_kernel_base.dylib', '/libxsim_kernel.dylib')
                if all(any('r-x' in row and row.endswith(suffix) for row in maps.splitlines())
                       for suffix in suffixes):
                    selected.append((p, maps))
            if len(selected) > 1:
                raise ValueError('ambiguous original lsd')
            if selected:
                break
            time.sleep(.1)
        else:
            raise ValueError('original client mapping deadline incomplete')
        process, maps = selected[0]
        proof = c.authenticate_original(process, maps, '/RuntimeRoot/usr/libexec/lsd', module.LSD_SHA)
        c.save(output / 'lsd-identity.json', dict(process=process, maps=maps, proof=proof))
        config = (startup.configuration(process, sequence, CLIENT_SECONDS, discovery_deadline=end)
                  if observation != 'getgroups' else observer.configuration(process, sequence, CLIENT_SECONDS))
        if is_destination:
            config = startup.configuration(process, sequence, CLIENT_SECONDS, discovery_deadline=end,
                                           destination=paths)
        config['release_path'] = str(output / 'lsd-armed')
        if is_destination:
            server_worker = threading.Thread(target=supervise_destination, args=(output, config, debugger))
            server_worker.start()
        try:
            result = module.run_observer(config, output / 'client', debugger)
        finally:
            try:
                if server_worker is not None:
                    # A malformed phase must not bypass cancellation or the join.
                    Path(paths['stop_path']).touch(exist_ok=True)
                    join_end = end + CLIENT_SECONDS + DETACH_SECONDS
                    phase_error = None
                    try:
                        join_end = observation_deadline(output, readiness) + DETACH_SECONDS
                    except (ValueError, KeyError, OSError) as error:
                        phase_error = error
                    server_worker.join(max(0, join_end-time.monotonic()))
                    if server_worker.is_alive():
                        raise ValueError('destination observer detach deadline incomplete')
                    if phase_error is not None:
                        raise phase_error
            finally:
                c.save(output / 'observer-detach-validation.json', detached(process))
        if is_destination:
            c.save(output / 'startup-destination-result.json', destination_receipt(output, process, readiness))
            completed_capture(output, process, readiness)
        elif observation == 'startup-container':
            if result != json.loads((output / 'client/result.json').read_text()):
                raise ValueError('startup returned result differs from saved result')
            c.save(output / 'startup-container-result.json', startup_receipt(output, process, readiness))
        else:
            c.save(output / 'group-exchange.json', completed_pair(result, process, sequence))
        validation = json.loads((output / 'observer-detach-validation.json').read_text())
        validation['completed'] = True
        c.save(output / 'observer-detach-validation.json', validation)
        # Retain the debugger stream; completion uses our terminal receipt.
        (output / 'registration-observer.stdout').write_bytes((output / 'client/gdb.stdout').read_bytes())
    except BaseException as error:
        errors.append(repr(error))
        if is_destination and process is not None and (output / 'destination-supervision.json').exists():
            try:
                c.save(output / 'startup-destination-result.json', destination_receipt(output, process, readiness))
            except BaseException as receipt_error:
                c.save(output / 'destination-receipt-error.json', dict(error=repr(receipt_error)))
        raise
    finally:
        publish_capture(output / 'observer-finished.json', dict(readiness,
            unix_time=time.time(), finished_monotonic=time.monotonic(), errors=errors))


@contextlib.contextmanager
def lifecycle(args):
    """Bind existing lifecycle helpers without invoking historical mode mains."""
    saved = []
    def bind(module, name, value):
        saved.append((module, name, getattr(module, name)))
        setattr(module, name, value)
    original_run, original_action, original_clear = c.run, c.container_action, c.clear_marker
    recovery = getattr(args, 'recovery_output', None)
    try:
        if recovery is not None:
            # Helpers still read the historical run. Every new write goes to a
            # separately bound recovery directory, including child receipts.
            original_save, raw_run = c.save, original_run
            def destination_path(path):
                path = Path(path)
                return recovery / path.relative_to(args.output) if path.is_relative_to(args.output) else path
            def save(path, value):
                path = destination_path(path)
                fresh(path)
                return original_save(path, value)
            def recovery_run(*positional, **keywords):
                old = c.OUT
                c.OUT = destination_path(old)
                try:
                    return raw_run(*positional, **keywords)
                finally:
                    c.OUT = old
            original_run = recovery_run
            bind(c, 'save', save)
        for name in r.DEPENDENCIES:
            # This lifecycle source is independently qualified above. Keep the
            # received composition's remaining frozen dependency gates intact.
            if name != 'tools/run_bootstrap_lsd_user_container.py' and c.sha(c.ROOT / name) != c.sha(PREPARED / 'dependencies' / name):
                raise ValueError('frozen lifecycle dependency drift: ' + name)
        for name, value in dict(PREPARED=PREPARED, PREFIX=PREFIX, PROVIDER=observer.PROVIDER_SHA,
                DESCRIPTOR_HANDOFF=PREPARED / 'provider', DESCRIPTOR_ROOT=PREPARED.parent).items():
            bind(r, name, value)
        manifest = seeding.previous.prior.receiving.verify(PREPARED / 'provider', observer.PROVIDER_SHA)
        bind(r, 'ADAPTERS', {n: manifest['files'][n] for n in
                           ('darlingserver', 'libxsim_kernel.dylib', 'libxsim_kernel_sim.dylib', 'libsystem_sim_kernel.dylib')})
        bind(c, 'pinned_platform_state', r.guard)
        bind(c, 'candidate_marker_lifetime', marker_lifetime)
        def clear(prefix, destination, processes, expected=None):
            if recovery is not None:
                destination = destination_path(destination)
            if Path(prefix) == PREFIX:
                retained = json.loads((c.OUT / 'candidate-marker-preflight.json').read_text())
                if marker_snapshot(prefix) != retained['marker']:
                    raise ValueError('candidate marker changed before archival')
                fresh(destination)
            return original_clear(prefix, destination, processes, expected)
        bind(c, 'clear_marker', clear)
        def action(operation, role):
            if operation == 'install' and role == 'candidate':
                c.wait_quiet()
                r.companion_files()
            result = original_action(operation, role)
            if operation == 'install' and role == 'accepted' and (c.OUT / 'companions-before.json').exists():
                r.companion_files(reverse=True)
            return result
        bind(c, 'container_action', action)
        bind(seeding.previous, 'PREFIX', PREFIX)
        bind(seeding.previous.prior.prior.m, 'original_run', c.original_run)
        bind(c, 'original_run', seeding.previous.original)
        for name, value in dict(OUT=args.output, CANDIDATE_STATE=PREPARED / 'candidate-state.json',
                POWER=c.LARGE / 'bootstrap-lsd-user-container-20261028-r1/power.sock',
                PARENT_START_OBSERVATION=True, CONTAINER_RESULT=True, LIVE_RUNTIME=True,
                RESOURCE_IDENTIFIER=True, POST_HELPER_SECONDS=90).items():
            bind(c, name, value)
        def routed(label, command, *positional, **keywords):
            command = list(command)
            own = {str(c.ROOT / 'tools/run_bootstrap_lsd_user_container.py'),
                   '/workspace/tools/run_bootstrap_lsd_user_container.py', SELF,
                   str(c.ROOT / 'tools/measure_bootstrap_group_reply.py')}
            if any(str(v) in own for v in command):
                inside = command[:len(c.DOCKER)] == c.DOCKER
                script = SELF if inside else str(c.ROOT / 'tools/measure_bootstrap_group_reply.py')
                command = [script if str(v) in own else v for v in command]
                receipt = args.owner_qualification if inside else args.qualification
                if recovery is not None and '--output' in command:
                    index = command.index('--output') + 1
                    if Path(command[index]).is_relative_to(recovery):
                        command[index] = str(args.output)
                options = [('--output', str(args.output if recovery is not None else c.OUT)), ('--qualification', receipt),
                           ('--sequence', str(args.sequence)), ('--observation', args.observation)]
                if recovery is not None:
                    options.append(('--recovery-output', str(recovery)))
                if not inside:
                    options.append(('--owner-qualification', args.owner_qualification))
                for flag, value in options:
                    if flag in command:
                        if command.count(flag) != 1 or command[command.index(flag) + 1] != value:
                            raise ValueError('child output/qualification/sequence differs')
                    else:
                        command += [flag, value]
            if label == 'genuine-request' or label == 'load-original' and args.observation in DESTINATION_MODES:
                end = time.monotonic() + (DISCOVERY_SECONDS if args.observation in DESTINATION_MODES else 60)
                while not (args.output / 'launchd-armed').exists():
                    if args.observation in DESTINATION_MODES and (args.output / 'observer-required.json').exists():
                        end = capture_readiness(args.output, args.sequence, args.observation)['discovery_deadline_monotonic']
                    if (args.output / 'observer-finished.json').exists() or time.monotonic() >= end:
                        raise ValueError('observer readiness absent before natural request')
                    time.sleep(.1)
                readiness = capture_readiness(args.output, args.sequence, args.observation)
            cleanup = label == 'unload-original' or (args.observation in DESTINATION_MODES and label in
                ('reverse-live-runtime-command', 'stop-candidate', 'restore-accepted-files', 'reverse-runtime-command'))
            if cleanup and (args.output / 'observer-required.json').exists():
                # The committed observer owns its 60s deadline and at most 20s
                # watchdog cleanup. Do not unload a client underneath its detach.
                ready = capture_readiness(args.output, args.sequence, args.observation)
                end = (observation_deadline(args.output, ready) + DETACH_SECONDS
                       if args.observation in DESTINATION_MODES else time.monotonic() + 90)
                while not (args.output / 'observer-finished.json').exists():
                    if args.observation in DESTINATION_MODES:
                        end = observation_deadline(args.output, ready) + DETACH_SECONDS
                    if time.monotonic() >= end:
                        raise ValueError('observer cleanup incomplete before unload')
                    time.sleep(.1)
                readiness = capture_readiness(args.output, args.sequence, args.observation)
                terminal = capture_terminal(args.output, readiness)
                if (args.output / 'lsd-identity.json').exists():
                    process = (capture_client_detach(args.output)
                        if args.observation == 'startup-launchd-port' and terminal['errors']
                        else capture_detach(args.output))
                    if not terminal['errors'] and recovery is None:
                        completed_capture(args.output, process, readiness)
                if args.observation in DESTINATION_MODES and (args.output / 'destination-candidate.json').exists():
                    if label in LIVE_CLEANUP:
                        token = str(time.time_ns())
                        receipt, proof = cleanup_paths(args.output, label, token, recovery)
                        for path in (receipt, receipt.with_suffix('.stdout'), receipt.with_suffix('.stderr'), proof):
                            fresh(path)
                        original_run(receipt.stem, cleanup_command(args, label, token), 60, check=False)
                        validate_cleanup(args, label, token)
                    else:
                        # The candidate may have stopped; require its successful
                        # owner-side pre-stop proof, including command streams.
                        retained_cleanup(args)
            if label == 'original-run':
                original_run('group-image-preflight-command', child(args, '--preflight'), 14400)
                original_run('group-log-cursors-command', child(args, '--logs-before'), 120)
            if label in ('candidate-start', 'load-original', 'genuine-request') or any(
                    str(v).endswith('/start_bootstrap_native.py') for v in command):
                floor = c.DOCKER + ['python3', '/workspace/tools/disk_floor.py'] if command[0] == 'docker' else [
                    sys.executable, str(c.ROOT / 'tools/disk_floor.py')]
                original_run('disk-floor-' + label, floor, 60)
            try:
                if label == 'owner-restored':
                    result = original_run(label, command, *positional, **dict(keywords, check=False))
                    return result if result['exit_code'] == 0 else c.verify_settled('owner-restored-settled')
                result = original_run(label, command, *positional, **keywords)
                if label == 'genuine-request':
                    wait_for_capture(args.output, args.sequence, readiness)
                    # The selected capture has finished. Skip the unrelated registration
                    # sentinel/shorter post-helper loop in the shared controller.
                    c.POST_HELPER_SECONDS = 0
                return result
            finally:
                if label == 'original-run':
                    original_run('group-log-deltas-command', child(args, '--logs-after'), 120)
        bind(c, 'run', routed)
        yield
    finally:
        for module, name, value in reversed(saved):
            setattr(module, name, value)


def child(args, action):
    return [*c.DOCKER, 'python3', '-B', SELF, action, '--output', str(args.output),
            '--qualification', args.owner_qualification, '--sequence', str(args.sequence),
            '--observation', args.observation]


def recovery_binding(args):
    # Bind every receipt/stream and observer input used by cleanup. The unrelated
    # root-only loader dumps and large server logs are never opened or rewritten.
    paths = {p for p in args.output.iterdir() if p.suffix in ('.json', '.stdout', '.stderr')}
    for name in ('client', 'destination', 'launchd', 'kernel-transport'):
        directory = args.output / name
        if directory.exists():
            paths.update(directory.rglob('*'))
    companions = args.output / 'companions-before.json'
    if companions.exists():
        paths.update(Path(row['backup']) for row in json.loads(companions.read_text()) if row['existed'])
    files = {}
    for path in sorted(paths):
        if path.is_symlink():
            raise ValueError('historical recovery input is symlinked')
        if path.is_file():
            files[str(path.relative_to(args.output))] = c.sha(path)
    return dict(schema='bootstrap-cleanup-recovery-v1', output=str(args.output),
                sequence=args.sequence, observation=args.observation, files=files)


def recovery_scope(args):
    path = args.recovery_output
    number = path.name.removeprefix('cleanup-recovery-')
    if (path.parent != args.output.parent or not path.name.startswith('cleanup-recovery-')
            or not number.isascii() or not number.isdecimal()
            or any(p.is_symlink() for p in (path, *path.parents))):
        raise ValueError('separate numbered cleanup recovery directory required')
    if args.cleanup_only:
        fresh(path)
        binding = recovery_binding(args)
        path.mkdir()
        c.save(path / 'recovery-binding.json', binding)
    elif (not path.is_dir() or json.loads((path / 'recovery-binding.json').read_text()) != recovery_binding(args)):
        raise ValueError('historical recovery input changed')


def cleanup_only(args):
    """Finish an unloaded attempt; never call execute, measure or original."""
    result = dict(restored=False, error=None, capture_reclassified=False,
                  historical_output=str(args.output), recovery_output=str(args.recovery_output))
    try:
        ready = capture_readiness(args.output, args.sequence, args.observation)
        terminal = capture_terminal(args.output, ready)
        result['capture_errors'] = terminal['errors']
        target = launchd_target(args.output)
        if target is None:
            raise ValueError('cleanup continuation requires retained launchd witness')
        launchd_retirement_evidence(args, target)
        if (args.output / 'live-runtime-stage.json').exists() and not (args.output / 'live-runtime-reversed.json').exists():
            c.run('reverse-live-runtime-command', c.inner('reverse-live-runtime', 'candidate'))
        state = c.owned_state('candidate')
        if state['names']['prefix'] != str(PREFIX):
            raise ValueError('cleanup candidate state prefix differs')
        c.run('stop-candidate', [*c.DOCKER, 'env', 'DPREFIX=' + str(PREFIX),
                               'timeout', '--kill-after=3', '40', 'darling', 'shutdown'], 55)
        c.run('restore-accepted-files', c.inner('install'))
        c.run('archive-accepted-stopped-marker', c.inner('archive-accepted-stopped'))
        old = c.OUT
        try:
            c.OUT = args.recovery_output
            c.start('accepted', 'restored')
        finally:
            c.OUT = old
        c.run('owner-restored', c.inner('inspect'))
        if (args.output / 'runtime-stage.json').exists() and not (args.output / 'runtime-reversed.json').exists():
            c.run('reverse-runtime-command', c.inner('reverse-runtime', 'candidate'))
        c.verify_settled('cleanup-owner-settled-')
        old_out, old_argv, old_c_out = r.OUT, sys.argv, c.OUT
        try:
            r.OUT, sys.argv = args.recovery_output, [SELF, '--closing']
            r.independent()
        finally:
            r.OUT, sys.argv, c.OUT = old_out, old_argv, old_c_out
        if json.loads((args.recovery_output / 'recovery-binding.json').read_text()) != recovery_binding(args):
            raise ValueError('historical capture changed during restoration')
        result['restored'] = True
    except BaseException as error:
        result['error'] = repr(error)
        raise
    finally:
        c.save(args.recovery_output / 'cleanup-result.json', result)
    return 0


def execute(args):
    output = selected_output(args.output)
    fresh(output.parent)
    output.parent.mkdir(parents=True, exist_ok=False)
    output.mkdir(exist_ok=False)
    errors = []
    def observe():
        try:
            # This transport timer starts before the child records discovery.
            # Keep its startup allowance; the child enforces Ddis/Dcap +20s.
            c.run('group-observation-command', child(args, '--observe'), 750)
        except BaseException as error:
            errors.append(repr(error))
    worker = threading.Thread(target=observe)
    staged = False
    try:
        c.run('entry-owner', c.inner('inspect'))
        c.run('stage-runtime-command', c.inner('stage-runtime', 'candidate'))
        staged = True
        worker.start()
        c.measure()
    finally:
        if worker.ident is not None:
            # The original controller may already have published this as root.
            # Never overwrite that cross-user receipt or its earlier timestamp.
            try:
                with (output / 'observer-stop-request.json').open('x') as stream:
                    json.dump(dict(unix_time=time.time()), stream)
            except FileExistsError:
                pass
            worker.join(100)
        try:
            if staged or (output / 'runtime-stage.json').exists():
                c.run('reverse-runtime-command', c.inner('reverse-runtime', 'candidate'))
        finally:
            try:
                c.run('final-settled', [sys.executable, '-B', str(c.ROOT / 'tools/run_bootstrap_lsd_user_container.py'),
                                      '--verify-restored', *c.control_options()], 240)
            finally:
                old = r.OUT
                try:
                    r.OUT = output.parent
                    # Reuse the independent owner/Mach/power/quiet closing checks.
                    old_argv = sys.argv
                    try:
                        sys.argv = [__file__, '--closing']
                        r.independent()
                    finally:
                        sys.argv = old_argv
                finally:
                    r.OUT = old
                    c.OUT = output
                    c.save(output / 'group-controller-closure.json',
                           dict(observer_alive=worker.is_alive(), errors=errors))
    if errors or worker.is_alive():
        raise ValueError('incomplete capture: ' + repr(errors))
    receipt = json.loads((output / 'original-run.json').read_text())
    result_name = {'startup-container': 'startup-container-result.json',
                   'startup-destination': 'startup-destination-result.json',
                   'startup-launchd-port': 'startup-destination-result.json'}.get(args.observation, 'group-exchange.json')
    if receipt['exit_code'] or not (output / result_name).exists():
        raise ValueError('original lifecycle or client exchange incomplete')
    if args.observation != 'getgroups':
        readiness = capture_readiness(output, args.sequence, args.observation)
        terminal = capture_terminal(output, readiness)
        if terminal['errors']:
            raise ValueError('startup capture failed: ' + repr(terminal['errors']))
        completed_capture(output, capture_detach(output, completed=True), readiness)


def commands(output=None, sequence=0, observation='getgroups'):
    output = selected_output(OUTPUT if output is None else output)
    prefix = '' if output == OUTPUT else output.parent.name + '-'
    host = str(ROOT / (prefix + 'host-qualification.json'))
    owner = str(ROOT / (prefix + 'owner-qualification.json'))
    script = str(c.ROOT / 'tools/measure_bootstrap_group_reply.py')
    qualification_inputs(observation)
    selection = ['--observation', observation]
    return dict(qualify_host=[sys.executable, '-B', script, '--qualify', host, *selection],
                qualify_owner=[*c.DOCKER, 'python3', '-B', SELF, '--qualify', owner, *selection],
                execute=[sys.executable, '-B', script, '--execute', '--output', str(output), '--qualification', host,
                         '--owner-qualification', owner, '--sequence', str(sequence), *selection],
                closure=[sys.executable, '-B', script, '--verify-restored', '--qualification', host,
                         '--owner-qualification', owner, '--output', str(output), '--sequence', str(sequence), *selection])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--commands', action='store_true')
    action.add_argument('--qualify', type=Path)
    for name in ('execute', 'observe', 'preflight', 'logs-before', 'logs-after', 'original', 'verify-restored', 'cleanup-only'):
        action.add_argument('--' + name, action='store_true')
    action.add_argument('--container-action', choices=('inspect', 'install', 'archive-marker', 'verify-destination-detach',
        'archive-accepted-stopped', 'stage-runtime', 'reverse-runtime', 'live-runtime', 'reverse-live-runtime'))
    parser.add_argument('--cleanup-label', choices=LIVE_CLEANUP)
    parser.add_argument('--cleanup-token')
    parser.add_argument('--recovery-output', type=output_path)
    parser.add_argument('--qualification')
    parser.add_argument('--owner-qualification')
    parser.add_argument('--sequence', type=int, default=0)
    parser.add_argument('--observation', choices=OBSERVATIONS, default='getgroups')
    parser.add_argument('--output', type=output_path, default=OUTPUT)
    parser.add_argument('--role', choices=('accepted', 'candidate'), default='accepted')
    # Only exact inherited control options are accepted; they cannot select state.
    parser.add_argument('--candidate-state', type=Path, default=PREPARED / 'candidate-state.json')
    parser.add_argument('--power-socket', type=Path, default=c.LARGE / 'bootstrap-lsd-user-container-20261028-r1/power.sock')
    parser.add_argument('--post-helper-seconds', type=int, default=90)
    for flag in ('container-result', 'parent-start-observation', 'resource-identifier'):
        parser.add_argument('--' + flag, action='store_true')
    args = parser.parse_args(argv)
    if args.recovery_output is not None:
        permitted = {'verify-destination-detach', 'reverse-live-runtime', 'reverse-runtime',
                     'install', 'archive-accepted-stopped', 'inspect'}
        if (args.observation != 'startup-launchd-port'
                or not (args.cleanup_only or args.container_action in permitted)
                or args.container_action == 'install' and args.role != 'accepted'
                or args.cleanup_label == 'unload-original'):
            raise ValueError('recovery output is restricted to cleanup continuation')
    elif args.cleanup_only:
        raise ValueError('cleanup continuation requires separate recovery output')
    if args.container_action == 'verify-destination-detach':
        if (args.observation not in DESTINATION_MODES or args.role != 'candidate'
                or args.cleanup_label is None or args.cleanup_token is None):
            raise ValueError('explicit candidate destination cleanup scope required')
    elif args.cleanup_label is not None or args.cleanup_token is not None:
        raise ValueError('cleanup scope requires the owner verification action')
    if args.commands:
        print(json.dumps(commands(args.output, args.sequence, args.observation), indent=2))
        return 0
    if args.qualify:
        qualify(args.qualify, args.observation)
        return 0
    closing = args.container_action == 'inspect' and args.role == 'accepted'
    args.output = selected_output(args.output, closing=closing)
    if (args.candidate_state != PREPARED / 'candidate-state.json'
            or args.power_socket != c.LARGE / 'bootstrap-lsd-user-container-20261028-r1/power.sock'
            or args.post_helper_seconds != 90 or args.sequence < 0):
        raise ValueError('exclusive group-reply output/state/window required')
    if not args.qualification:
        raise ValueError('fresh lifecycle qualification required')
    validate_qualification(args.qualification, observation=args.observation)
    args.owner_qualification = args.owner_qualification or args.qualification
    if (args.execute or args.cleanup_only) and args.observation in DESTINATION_MODES and args.owner_qualification == args.qualification:
        raise ValueError('distinct host and owner qualifications required for destination observation')
    if args.owner_qualification != args.qualification:
        validate_qualification(args.owner_qualification, local_tools=False, observation=args.observation)
    if args.execute:
        fresh(args.output.parent)
    else:
        if any(p.is_symlink() for p in (args.output, *args.output.parents)) or not args.output.is_dir():
            raise ValueError('scoped owner attempt is absent or symlinked')
    if args.recovery_output is not None:
        recovery_scope(args)
    with lifecycle(args):
        if args.cleanup_only:
            return cleanup_only(args)
        if args.execute:
            return execute(args)
        if args.observe:
            return capture(args.output, args.sequence, tooling()['gdb']['path'], args.observation)
        if args.preflight:
            return preflight(args.output)
        if args.verify_restored:
            # Activation retries, final settlement and a later independent
            # closure command must keep distinct command receipts.
            if args.observation in DESTINATION_MODES and not (args.output / 'observer-required.json').exists():
                c.verify_settled('group-verify-restored-%d-' % time.time_ns())
                raise ValueError('destination capture absent at independent closure')
            if (args.output / 'observer-required.json').exists():
                if args.observation in DESTINATION_MODES and (args.output / 'destination-candidate.json').exists():
                    retained_cleanup(args)
                readiness = capture_readiness(args.output, args.sequence, args.observation)
                terminal = capture_terminal(args.output, readiness)
                if args.observation in DESTINATION_MODES and terminal['errors']:
                    c.verify_settled('group-verify-restored-%d-' % time.time_ns())
                    raise ValueError('destination capture failed: ' + repr(terminal['errors']))
                if not terminal['errors']:
                    completed_capture(args.output, capture_detach(args.output, completed=True), readiness)
            c.verify_settled('group-verify-restored-%d-' % time.time_ns())
            return 0
        if args.container_action:
            if args.container_action == 'verify-destination-detach':
                return prove_destination_detach(args)
            return c.container_action(args.container_action, args.role)
        if args.original:
            return c.original_run()
        manifest = json.loads((PREPARED / 'configuration/manifest.json').read_text())
        directory = manifest['exception_logging']['log_directory'].removeprefix('/Volumes/SystemRoot')
        cursor = args.output / 'original-log-cursors.json'
        if args.logs_before:
            c.save(cursor, logs.log_cursors(directory))
        else:
            c.save(args.output / 'original-log-deltas.json', logs.retain_log_deltas(directory,
                   json.loads(cursor.read_text()), args.output / 'logging-output'))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print('group lifecycle refused: ' + str(error), file=sys.stderr)
        sys.exit(2)
