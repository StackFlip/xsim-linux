"""Offline qualification of the fresh owner route; no Docker or Apple process."""
import argparse
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import signal
import resource
import threading
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from tools import measure_bootstrap_group_reply as m


@contextlib.contextmanager
def scope():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        output = root / 'artifacts/group-reply-r1/run1'
        with patch.object(m, 'ROOT', root), patch.object(m, 'OUTPUT', output):
            yield root, output


def arguments(output=None, observation='getgroups'):
    return argparse.Namespace(qualification='/host.json', owner_qualification='/owner.json',
                              sequence=7, output=m.OUTPUT if output is None else output,
                              observation=observation)


def preflight_files(output):
    m.c.save(output / 'fresh-original-preflight-details.json', dict(verified=True,
        dmg_sha256='e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29'))
    m.c.save(output / 'group-provider-details.json', dict(sha256=m.observer.PROVIDER_SHA,
        files={'darlingserver': m.observer.SERVER_SHA, 'libxsim_kernel_base_sim.dylib': m.observer.BASE_SHA,
               'libxsim_kernel_sim.dylib': m.observer.TOP_SHA}))


def qualification(path, observation='getgroups'):
    """Authored launcher receipt for exercising its read-only refusal boundary."""
    started = time.time() - 1
    stdout, stderr = path.with_suffix('.stdout'), path.with_suffix('.stderr')
    stdout.write_text('')
    stderr.write_text('Ran 1 test in 0.010s\n\nOK\n')
    inputs = {group: {str(m.c.ROOT / name): m.c.sha(m.c.ROOT / name) for name in names}
              for group, names in m.qualification_inputs(observation).items()}
    value = dict(contract='suite-v1', completed=True, successful=True, inputs=inputs,
                 used_inputs=sorted(p for group in inputs.values() for p in group), tests_run=1,
                 failures=0, errors=0, skips=0, unexpected_successes=0, exit_code=0,
                 started_unix_time=started, finished_unix_time=started + .01, elapsed_seconds=.01,
                 command=[sys.executable, '-m', 'unittest', *[Path(p).stem for p in inputs['tests']]],
                 tooling=m.tooling(), observation=observation)
    for name, stream in (('stdout', stdout), ('stderr', stderr)):
        value[name] = str(stream)
        value[name + '_sha256'] = m.c.sha(stream)
    m.c.save(path, value)
    return value


def verification_cli(root, fail=False):
    """Run the actual __main__/sys.exit boundary with a synthetic owner backend."""
    code = r'''
import json, runpy, sys
from pathlib import Path
from unittest.mock import patch
from tools import measure_bootstrap_group_reply as m
sys.path.insert(0, str(m.c.ROOT / 'tests'))
from test_bootstrap_group_reply_measurement import qualification
root, fail = Path(sys.argv[1]), sys.argv[2] == 'fail'
large = root / 'cache'
output = large / 'bootstrap-group-reply-followup-20261104-r1/artifacts/group-reply-r2/run2'
output.mkdir(parents=True)
receipt = root / 'qualification.json'
qualification(receipt)
sha = m.c.sha
def pinned(path):
    path = Path(path)
    try:
        name = path.relative_to(m.PREPARED / 'dependencies')
    except ValueError:
        return sha(path)
    return sha(m.c.ROOT / name)
def owner(label, command, *args, **kwargs):
    with (root / 'owner-calls.jsonl').open('a') as stream:
        stream.write(json.dumps(dict(label=label, command=command)) + '\n')
    assert command[:len(m.c.DOCKER)] == m.c.DOCKER
    assert command[command.index('--container-action') + 1] == 'inspect'
    assert command[command.index('--output') + 1] == str(output)
    if fail:
        raise RuntimeError('synthetic strict verifier failure')
    return dict(exit_code=0, strict_owner_pass=True)
manifest = dict(files={n: n for n in ('darlingserver', 'libxsim_kernel.dylib',
    'libxsim_kernel_sim.dylib', 'libsystem_sim_kernel.dylib')})
sys.argv = [str(m.c.ROOT / 'tools/measure_bootstrap_group_reply.py'),
    '--verify-restored', '--output', str(output), '--qualification', str(receipt)]
with patch.object(m.c, 'LARGE', large), patch.object(m.c, 'sha', side_effect=pinned), \
        patch.object(m.c, 'run', side_effect=owner), \
        patch.object(m.seeding.previous.prior.receiving, 'verify', return_value=manifest):
    runpy.run_path(sys.argv[0], run_name='__main__')
'''
    return subprocess.run([sys.executable, '-B', '-c', code, str(root), 'fail' if fail else 'pass'],
                          cwd=m.c.ROOT, capture_output=True, text=True, timeout=30)


@contextlib.contextmanager
def lifecycle(args=None):
    manifest = dict(files={n: n for n in ('darlingserver', 'libxsim_kernel.dylib',
                     'libxsim_kernel_sim.dylib', 'libsystem_sim_kernel.dylib')})
    with patch.object(m.seeding.previous.prior.receiving, 'verify', return_value=manifest), \
            patch.object(m.c, 'sha', return_value='fixture-pin'):
        with m.lifecycle(args or arguments()):
            yield


class AuthoredClock:
    def __init__(self):
        self.now = 1000.0
        self.events = []

    def monotonic(self):
        return self.now

    def later(self, when, action):
        self.events.append((when, action))
        self.events.sort(key=lambda event: event[0])

    def sleep(self, seconds):
        end = self.now + seconds
        while self.events and self.events[0][0] <= end:
            self.now, action = self.events.pop(0)
            action()
        self.now = end


def capture_readiness(output, clock, sequence=7, observation='getgroups'):
    value = dict(output=str(output), observation=observation, sequence=sequence, unix_time=time.time(),
                 discovery_started_monotonic=clock.now,
                 discovery_deadline_monotonic=clock.now + 600)
    m.c.save(output / 'observer-required.json', value)
    (output / 'launchd-armed').touch()
    return value


def capture_finished(output, clock, readiness, errors=()):
    value = dict(readiness, unix_time=time.time(), finished_monotonic=clock.now,
                 errors=list(errors))
    m.c.save(output / 'observer-finished.json', value)
    return value


def capture_pair(output, sequence=7, detached=True):
    # Authored wire bytes use the real decoder and completed_pair validator.
    from test_bootstrap_group_reply import frame
    from test_credential_reply_receipt import request, reply
    context = dict(frame(), sequence=sequence)
    process = dict(pid=context['host_pid'], start=context['host_start'])
    req = dict(context=context, raw=request().hex(), output={})
    post = dict(context=context, raw=reply(-45, 0).hex(), transport_status=0, output={})
    final = dict(context=context, signed_return=-45, validation_branch='accepted')
    final['receipt'] = m.observer.client_receipt(req, post, final)
    result = dict(outcome='following-operation', error=None, detach='detached',
                  pid=process['pid'], start_ticks=process['start'], events=[
        dict(kind='group_request', capture=req), dict(kind='group_reply', capture=post),
        dict(kind='group_accepted'), dict(kind='group_result', capture=final)])
    (output / 'client').mkdir(exist_ok=True)
    m.c.save(output / 'client/result.json', result)
    (output / 'client/gdb.stdout').write_text('authored GETGROUPS output\n')
    m.c.save(output / 'lsd-identity.json', dict(process=process, proof={}))
    m.c.save(output / 'group-exchange.json', m.completed_pair(result, process))
    m.c.save(output / 'observer-detach-validation.json', dict(
        process=process, validated=detached, completed=detached, tracer_pid=0 if detached else 12))


def phase_files(output, config, context, entered, result=None, authentication=None):
    phase = dict(schema='bootstrap-startup-main-phase-v1',
        configuration_sha256=m.startup.object_digest(config),
        authentication_sha256=m.startup.object_digest(authentication or {}),
        context=context, main_monotonic=entered, client_deadline=entered+config['seconds'],
        discovery_deadline=config['discovery_deadline'], site=config['sites']['main_entry'])
    digest = m.destination.publish(config['phase_path'], phase)
    if result is not None:
        result.update(phase=phase, phase_sha256=digest, client_deadline=phase['client_deadline'],
                      observation_deadline=phase['client_deadline'])
    return phase


def startup_files(output, readiness, clock, state='empty', publish=True):
    """Authored receipt envelope around the committed observer's state machine."""
    from test_bootstrap_startup_container import StateTests
    fixture = StateTests(); fixture.setUp()
    if state != 'empty':
        registers = fixture.join()
        fixture.fake.words(registers['rsp'], 0x2703)
        fixture.hit('receive_pre', registers)
        if state == 'returned':
            fixture.hit('receive_post', dict(registers, rax=0))
            fixture.hit('container_return', dict(fixture.r, rax=0x400100))
    result = fixture.state.result
    result.update(outcome='container-return' if state == 'returned' else 'bounded',
        detach='detached', sequence=readiness['sequence'],
        discovery_deadline=readiness['discovery_deadline_monotonic'],
        client_deadline=clock.now, elapsed_seconds=60, armed_monotonic=clock.now-59.99,
        provider_sha256=m.startup.PROVIDER_SHA)
    process = dict(pid=10, start='20', comm='mldr', state='S')
    config = m.startup.configuration(process, readiness['sequence'], 60,
                                    discovery_deadline=readiness['discovery_deadline_monotonic'])
    config['release_path'] = str(output / 'lsd-armed')
    if readiness['observation'] == 'startup-destination':
        config = m.startup.configuration(process, readiness['sequence'], 60,
            discovery_deadline=readiness['discovery_deadline_monotonic'],
            destination={'phase_path':str(output/'destination-main-phase.json')})
        config['release_path'] = str(output/'lsd-armed')
        result['observer_started_monotonic'] = clock.now-60
        result['armed_monotonic'] = clock.now-60
    slides = {key: 0x1000000*(index+1) for index, key in enumerate(config['images'])}
    maps = ''.join('%x-%x r-xp %08x 00:01 42 /fixture%s\n' % (
        slides[key]+segment['vm'], slides[key]+segment['vm']+segment['size'],
        segment['file_offset'], image['suffix']) for key, image in config['images'].items()
        for segment in image['executable_segments'])
    auth = dict(pid=process['pid'], start_ticks=process['start'], maps_limit=m.startup.MAPS_LIMIT,
                maps_text=maps, maps_sha256=hashlib.sha256(maps.encode()).hexdigest(),
                truncated=False, images={})
    for key, image in config['images'].items():
        facts = auth['images'][key] = {}
        m.startup.select_image_anchor(maps, image, facts)
        facts['authenticated'] = True
    result['authentication'] = auth
    validations = []
    for role in (*config['images'], *config['sites']):
        site = config['sites'].get(role)
        key = site['image'] if site else role
        image = config['images'][key]
        anchor = auth['images'][key]['selected']
        address = slides[key]+site['vm'] if site else anchor['address']
        base = slides[key]+image['text_vm']
        validations.append(dict(role=role, sha256=image['sha256'],
            mapping='%x-%x r-xp %08x 00:01 42 /fixture%s' % (
                base, base+image['executable_segments'][0]['size'], image['text_file_offset'], image['suffix']),
            path='/proc/10/map_files/%x-%x' % (base, base+image['executable_segments'][0]['size']),
            address=address, file_offset=image['text_file_offset']+address-base,
            inode=42, device='00:01', instruction_bytes='01'*16))
    result['validations'] = validations
    if readiness['observation'] == 'startup-destination':
        context = dict(pid=10, start='20', tid=11,
            thread_start='21', boot_id='boot', pid_namespace='ns')
        entered = clock.now-60
        phase_files(output, config, context, entered, result, auth)
        for index, event in enumerate(result['events']):
            event['monotonic_ns'] = int((entered+.001*(index+1))*1e9)
        result['hit_counts']['main_entry']=1
        result['site_changes']=[dict(active=['main_entry']),dict(active=['container_call','container_return','dispatch_entry'])]
        result['events'].insert(0, dict(kind='main_entry',context=context,
            registers=dict(rip=next(v['address'] for v in validations if v['role']=='main_entry')),
            monotonic_ns=int(entered*1e9)))
    client = output / 'client'; client.mkdir(exist_ok=True)
    m.c.save(client / 'configuration.json', config)
    m.c.save(client / 'result.json', result)
    m.c.save(client / 'command.json', dict(exit_code=0, watchdog=False,
                                        threads_after_detach=[dict(tid=10, tracer_pid=0)]))
    (client / 'gdb.stdout').write_text('authored startup observer output\n')
    m.c.save(output / 'lsd-identity.json', dict(process=process, proof={}))
    m.c.save(output / 'observer-detach-validation.json', dict(
        process=process, validated=True, completed=True, tracer_pid=0))
    receipt = m.startup_receipt(output, process, readiness)
    if publish:
        m.c.save(output / 'startup-container-result.json', receipt)
    return process, config, result, receipt


@contextlib.contextmanager
def completion_controller(observation='getgroups'):
    """Real original body and routing; only external operations/time are authored."""
    with scope() as (root, old):
        output = root / 'artifacts/group-reply-r4/run4'
        output.mkdir(parents=True)
        prefix = root / 'prefix'; (prefix / 'private/var/log').mkdir(parents=True)
        (prefix / 'private/var/log/dserver.log').write_text('authored log')
        config = root / 'configuration'; config.mkdir()
        (root / 'device/data/Library/Logs').mkdir(parents=True)
        spec = root / 'spec.json'
        command = ['env', 'DPREFIX=' + str(prefix), 'timeout', '130', 'darling', 'shell',
                   '/authored/wrapper', '/authored/helper', '-i', 'UNCHANGED=1']
        m.c.save(spec, dict(helper='/authored/helper', helper_sha256='fixture-pin',
            numeric_wrapper='/authored/wrapper', numeric_wrapper_sha256='fixture-pin',
            manifest_sha256='fixture-pin', job_sha256='fixture-pin', exact_command=command))
        state = dict(names=dict(prefix=str(prefix)), configuration=str(config),
                     source_snapshot_sha256=m.observer.PROVIDER_SHA, run_spec=str(spec))
        (output / 'identity-1-launchd_sim.json').write_text('{}')
        clock = AuthoredClock()
        readiness = capture_readiness(output, clock, observation=observation)
        calls = []
        helper = dict(exit_code=1, elapsed_seconds=121.212864399, command=command)
        def run(label, argv, *args, **kwargs):
            calls.append((label, argv, clock.now))
            if label == 'genuine-request':
                clock.sleep(helper['elapsed_seconds'])
                m.c.save(output / 'genuine-request.json', helper)
                return helper
            return dict(exit_code=0)
        with patch.object(m.c, 'run', side_effect=run), patch.object(m.c, 'owned_state', return_value=state), \
                patch.object(m.c, 'observe_originals'), patch.object(m.bundle, 'analysis_view'), \
                patch.object(m.seeding.previous, 'applications_view'), \
                patch.object(m.time, 'monotonic', side_effect=clock.monotonic), \
                patch.object(m.time, 'sleep', side_effect=clock.sleep), lifecycle(arguments(output, observation)):
            m.c.PARENT_START_OBSERVATION = m.c.CONTAINER_RESULT = False
            yield dict(output=output, clock=clock, readiness=readiness, calls=calls,
                       helper=helper, invoke=m.c.original_run)


@contextlib.contextmanager
def marker_controller(raw=b'123\n', censuses=((), ()), priors=()):
    """Actual selected lifecycle/action/clear seam; only the owner is authored."""
    with scope() as (root, old):
        output = root / 'artifacts/group-reply-r3/run3'
        output.mkdir(parents=True)
        prefix = root / 'bvr89p'; prefix.mkdir()
        marker = prefix / '.init.pid'
        if raw is not None:
            marker.write_bytes(raw)
        prepared = root / 'prepared'
        state = dict(names=dict(prefix=str(prefix)))
        pins = []
        for index, values in enumerate(priors):
            receipt = root / ('prior-%d.json' % index)
            process = dict(pid=123, start='456', state='S', comm='darlingserver',
                           argv=['darlingserver', str(prefix)])
            process.update(values)
            m.c.save(receipt, dict(passed=True, role='candidate', server=[process]))
            pins.append((receipt, m.c.sha(receipt)))
        sha = m.c.sha
        def pinned(path):
            try:
                relative = Path(path).relative_to(prepared / 'dependencies')
            except ValueError:
                return sha(path)
            return sha(m.c.ROOT / relative)
        manifest = dict(files={n: n for n in ('darlingserver', 'libxsim_kernel.dylib',
                         'libxsim_kernel_sim.dylib', 'libsystem_sim_kernel.dylib')})
        with contextlib.ExitStack() as stack:
            for module, name, value in ((m, 'PREPARED', prepared), (m, 'PREFIX', prefix),
                    (m, 'CANDIDATE_MARKER_RECEIPTS', tuple(pins))):
                stack.enter_context(patch.object(module, name, value))
            stack.enter_context(patch.object(m, 'validate_qualification'))
            stack.enter_context(patch.object(m.seeding.previous.prior.receiving, 'verify', return_value=manifest))
            stack.enter_context(patch.object(m.c, 'sha', side_effect=pinned))
            stack.enter_context(patch.object(m.c, 'owned_state', return_value=state))
            stack.enter_context(patch.object(m.c, 'wait_quiet'))
            census = stack.enter_context(patch.object(m.c, 'census', side_effect=censuses))
            clear = stack.enter_context(patch.object(m.c, 'clear_marker', wraps=m.c.clear_marker))
            run = stack.enter_context(patch.object(m.c, 'run', side_effect=AssertionError('external command')))
            original = stack.enter_context(patch.object(m.c, 'original_run', side_effect=AssertionError('original launch')))
            stack.enter_context(patch.object(m.r, 'candidate_marker_lifetime', side_effect=AssertionError('unpinned history')))
            stdout = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            def invoke():
                return m.main(['--container-action', 'archive-marker', '--role', 'candidate',
                               '--output', str(output), '--qualification', '/authored.json'])
            yield dict(root=root, output=output, prefix=prefix, marker=marker, pins=pins,
                       census=census, clear=clear, run=run, original=original, invoke=invoke, stdout=stdout)


class QualificationTests(unittest.TestCase):
    def test_cli_strict_restoration_success_exits_zero(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = verification_cli(Path(temporary))
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = (Path(temporary) / 'owner-calls.jsonl').read_text().splitlines()
            self.assertEqual(len(calls), 1)
            self.assertIn('group-verify-restored-', json.loads(calls[0])['label'])

    def test_cli_strict_restoration_failure_stays_nonzero(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = verification_cli(Path(temporary), fail=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('synthetic strict verifier failure', result.stderr)
            self.assertEqual(len((Path(temporary) / 'owner-calls.jsonl').read_text().splitlines()), 1)

    def test_complete_exact_receipt_and_each_source_test_tool_mismatch(self):
        with scope() as (root, output):
            path = root / 'qualified.json'
            original = qualification(path)
            self.assertEqual(m.validate_qualification(path), original)
            for group in original['inputs']:
                for source in original['inputs'][group]:
                    value = copy.deepcopy(original)
                    value['inputs'][group][source] = '0' * 64
                    m.c.save(path, value)
                    with self.subTest(source=source), patch.object(m, 'lifecycle') as owner:
                        with self.assertRaisesRegex(ValueError, 'unqualified'):
                            m.main(['--execute', '--qualification', str(path)])
                        owner.assert_not_called()
                        self.assertFalse(output.parent.exists())
            for key, bad in (('completed', False), ('skips', 1), ('used_inputs', []),
                             ('tooling', {}), ('tests_run', 0), ('tests_run', True),
                             ('failures', False), ('command', ['false'])):
                value = copy.deepcopy(original); value[key] = bad
                m.c.save(path, value)
                with self.subTest(key=key), self.assertRaises((ValueError, KeyError)):
                    m.validate_qualification(path)
            m.c.save(path, original)
            stderr = Path(original['stderr']); stderr.write_text('incomplete\n')
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                m.validate_qualification(path)

    def test_exclusive_scope_and_occupied_attempt_refuse_before_owner_operations(self):
        with scope() as (root, output), patch.object(m, 'validate_qualification'), \
                patch.object(m, 'lifecycle') as owner:
            for argv in (['--execute', '--output', '/old/access-auth/run1'],
                         ['--execute', '--post-helper-seconds', '6000'],
                         ['--execute', '--candidate-state', '/other/state'], ['--execute', '--sequence', '-1']):
                with self.assertRaisesRegex(ValueError, 'exclusive'):
                    m.main([*argv, '--qualification', '/fresh'])
            with self.assertRaisesRegex(ValueError, 'qualification required'):
                m.main(['--execute'])
            output.mkdir(parents=True); (output / 'preserved').write_text('old bytes')
            with self.assertRaisesRegex(ValueError, 'occupied'):
                m.main(['--execute', '--qualification', '/fresh'])
            self.assertEqual((output / 'preserved').read_text(), 'old bytes')
            owner.assert_not_called()
            link = root / 'link'; link.symlink_to(output, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'symlink'):
                m.fresh(link / 'new')

    def test_cli_rejects_replay_and_mixed_selectors_and_renders_concrete_commands(self):
        script = str(m.c.ROOT / 'tools/measure_bootstrap_group_reply.py')
        for extra in (['--execute', '--attempt2'], ['--execute', '--observe'], ['--prepare']):
            result = subprocess.run([sys.executable, '-B', script, *extra], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
        result = subprocess.run([sys.executable, '-B', script, '--commands'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = json.loads(result.stdout)
        self.assertEqual(commands['qualify_owner'][:len(m.c.DOCKER)], m.c.DOCKER)
        self.assertIn('--owner-qualification', commands['execute'])
        self.assertEqual(commands['closure'][3], '--verify-restored')

    def test_commands_select_fresh_run2_without_changing_state_or_window(self):
        output = m.ROOT / 'artifacts/group-reply-r2/run2'
        result = subprocess.run([sys.executable, '-B', str(m.c.ROOT / 'tools/measure_bootstrap_group_reply.py'),
                                 '--commands', '--output', str(output), '--sequence', '7'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = json.loads(result.stdout)
        for action in ('execute', 'closure'):
            command = commands[action]
            self.assertEqual(command[command.index('--output') + 1], str(output))
            self.assertEqual(command[command.index('--sequence') + 1], '7')
            self.assertNotIn('group-reply-r1/run1', ' '.join(command))
        self.assertNotEqual(commands['qualify_host'][-1], str(m.ROOT / 'host-qualification.json'))
        self.assertNotEqual(commands['qualify_owner'][-1], str(m.ROOT / 'owner-qualification.json'))

    def test_invalid_or_occupied_run2_is_rejected_before_owner_operations(self):
        invalid = ('group-reply-r2/run1', 'group-reply-r0/run0', 'group-reply-r02/run02',
                   'group-reply-r2/run2/extra', 'different/run2', 'group-reply-r2/independent-closing',
                   'group-reply-r2/../group-reply-r3/run3', 'group-reply-r2/./run2')
        with scope() as (root, old), patch.object(m, 'validate_qualification'), \
                patch.object(m, 'lifecycle') as owner, patch.object(m.c, 'run') as run:
            old.mkdir(parents=True)
            preserved = old / 'preserved'; preserved.write_bytes(b'run1\x00unchanged')
            for suffix in (*invalid, '/tmp/unscoped/run2'):
                path = str(root / 'artifacts') + '/' + suffix if not suffix.startswith('/') else suffix
                with self.subTest(path=path), self.assertRaises((ValueError, SystemExit)):
                    m.main(['--execute', '--output', path, '--qualification', '/fresh'])
            output = root / 'artifacts/group-reply-r2/run2'
            output.parent.mkdir()
            (output.parent / 'occupied').write_bytes(b'parent only')
            with self.assertRaisesRegex(ValueError, 'occupied'):
                m.main(['--execute', '--output', str(output), '--qualification', '/fresh'])
            self.assertFalse(output.exists())
            self.assertEqual(preserved.read_bytes(), b'run1\x00unchanged')
            owner.assert_not_called(); run.assert_not_called()
        for location in ('root', 'artifacts', 'parent', 'output'):
            with self.subTest(symlink=location), scope() as (root, old), \
                    patch.object(m, 'validate_qualification'), patch.object(m, 'lifecycle') as owner:
                target = root / 'target'; target.mkdir()
                output = root / 'artifacts/group-reply-r2/run2'
                link = {'root': root / 'alias', 'artifacts': root / 'artifacts',
                        'parent': output.parent, 'output': output}[location]
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(target, target_is_directory=True)
                with patch.object(m, 'ROOT', link if location == 'root' else root):
                    selected = link / 'artifacts/group-reply-r2/run2' if location == 'root' else output
                    with self.assertRaisesRegex(ValueError, 'symlink'):
                        m.main(['--execute', '--output', str(selected), '--qualification', '/fresh'])
                owner.assert_not_called()


class RoutingTests(unittest.TestCase):
    def test_final_settlement_and_later_closure_keep_distinct_executable_receipts(self):
        with scope() as (root, output):
            output.mkdir(parents=True)
            labels = []
            def inspect(label, command, *args):
                with (output / (label + '.stdout')).open('x') as stream:
                    stream.write('authored strict owner pass')
                labels.append(label)
                return dict(exit_code=0)
            with patch.object(m, 'validate_qualification'), patch.object(m, 'lifecycle', return_value=contextlib.nullcontext()), \
                    patch.object(m.c, 'run', side_effect=inspect):
                for _ in range(2):
                    m.main(['--verify-restored', '--qualification', '/host', '--owner-qualification', '/owner'])
            self.assertEqual(len(set(labels)), 2)
            self.assertTrue(all(label.startswith('group-verify-restored-') for label in labels))

    def test_reused_preflight_and_old_continuation_modes_keep_their_host_checks(self):
        # The legacy module's one Docker mixed-user test is outside this offline
        # suite. Pin that file and execute the host checks of the reused helpers.
        import test_bootstrap_installd_seeding as legacy
        fixture = legacy.InstalldSeedingTests()
        fixture.test_fresh_original_preflight_preserves_absence_and_hash_refusal()
        fixture.test_v89_exact_pins_r14_base_and_prefix_alias()
        continuation = legacy.ContinuationEvidenceTests()
        continuation.test_new_invocation_preserves_prior_attempts_and_prepared_prefix()
        continuation.test_access_auth_selector_is_exclusive_and_cannot_reuse_invocation6()

    def test_retained_marker_uses_v89_pin_and_exact_prefix_pid_without_old_followup(self):
        self.assertEqual(m.CANDIDATE_MARKER_RECEIPTS[0], (
            m.seeding.ROOT / 'artifacts/invocation6/run2/candidate-owner.stdout',
            '160c5f7f50921c1ef60f5a145de4547222f454c3897caa0ebfdfde5097dacb65'))
        zombie = dict(pid=123, start='456', state='Z', comm='darlingserver', argv=[])
        with marker_controller(censuses=([zombie], [zombie]), priors=({},)) as fixture:
            fixture['invoke']()
            self.assertEqual(fixture['clear'].call_args.args[3]['start'], '456')
            self.assertEqual((fixture['output'] / 'candidate-init.pid').read_bytes(), b'123\n')

    def test_real_main_dispatches_every_scoped_helper_without_historical_main(self):
        with scope() as (root, old):
            old.mkdir(parents=True)
            old_cursor = old / 'original-log-cursors.json'
            old_cursor.write_bytes(b'untouched run1 cursor')
            output = root / 'artifacts/group-reply-r2/run2'
            output.mkdir(parents=True)
            (output / 'original-log-cursors.json').write_text('{}')
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(m, 'validate_qualification'))
                stack.enter_context(patch.object(m, 'lifecycle', side_effect=lambda args: contextlib.nullcontext()))
                capture = stack.enter_context(patch.object(m, 'capture'))
                preflight = stack.enter_context(patch.object(m, 'preflight'))
                action = stack.enter_context(patch.object(m.c, 'container_action'))
                original = stack.enter_context(patch.object(m.c, 'original_run'))
                settled = stack.enter_context(patch.object(m.c, 'verify_settled'))
                stack.enter_context(patch.object(m.logs, 'log_cursors', return_value={}))
                deltas = stack.enter_context(patch.object(m.logs, 'retain_log_deltas', return_value=[]))
                stack.enter_context(patch.object(Path, 'read_text', autospec=True, side_effect=lambda p, *a, **k:
                    json.dumps(dict(exception_logging=dict(log_directory='/fixture/logs'))) if p.name == 'manifest.json' else '{}'))
                for flag in ('--observe', '--preflight', '--original', '--verify-restored', '--logs-before', '--logs-after'):
                    m.main([flag, '--qualification', '/fresh', '--sequence', '7', '--output', str(output)])
                for operation in ('inspect', 'install', 'archive-marker', 'archive-accepted-stopped',
                                  'stage-runtime', 'reverse-runtime', 'live-runtime', 'reverse-live-runtime'):
                    m.main(['--container-action', operation, '--role', 'candidate', '--qualification', '/fresh',
                            '--output', str(output)])
                closing = output.parent / 'independent-closing'; closing.mkdir()
                m.main(['--container-action', 'inspect', '--qualification', '/fresh', '--output', str(closing)])
                with self.assertRaisesRegex(ValueError, 'exclusive'):
                    m.main(['--container-action', 'inspect', '--role', 'candidate', '--qualification', '/fresh', '--output', str(closing)])
                capture.assert_called_once_with(output, 7, m.tooling()['gdb']['path'], 'getgroups')
                preflight.assert_called_once_with(output)
                self.assertEqual(action.call_count, 9)
                original.assert_called_once(); settled.assert_called_once()
                self.assertEqual(deltas.call_args.args[-1], output / 'logging-output')
            self.assertEqual(old_cursor.read_bytes(), b'untouched run1 cursor')
            self.assertTrue((output / 'original-log-deltas.json').exists())

    def test_real_lifecycle_routes_children_deadlines_settling_and_restores_bindings(self):
        with scope() as (root, output):
            output.mkdir(parents=True)
            before = (m.c.run, m.c.original_run, m.c.container_action, m.c.OUT,
                      m.r.PREPARED, m.seeding.previous.PREFIX, m.c.clear_marker,
                      m.c.candidate_marker_lifetime)
            seen = []
            def run(label, command, *args, **kwargs):
                seen.append((label, command, args, kwargs))
                return dict(exit_code=int(label == 'owner-restored'), stdout='fixture')
            with patch.object(m.c, 'run', side_effect=run), lifecycle():
                self.assertEqual(m.c.POST_HELPER_SECONDS, 90)
                self.assertEqual(m.c.CANDIDATE_STATE, m.PREPARED / 'candidate-state.json')
                for flag in ('--observe', '--preflight', '--logs-before', '--logs-after'):
                    command = m.child(arguments(), flag)
                    m.c.run('helper-' + flag[2:], command)
                    routed = seen[-1][1]
                    self.assertEqual(routed.count('--qualification'), 1)
                    self.assertEqual(routed.count('--sequence'), 1)
                    self.assertEqual(routed[routed.index('--qualification') + 1], '/owner.json')
                for operation in ('inspect', 'install', 'archive-marker', 'stage-runtime', 'reverse-runtime'):
                    m.c.run('action-' + operation, m.c.inner(operation, 'candidate'))
                    routed = seen[-1][1]
                    self.assertIn(m.SELF, routed)
                    self.assertIn(str(output), routed)
                m.c.run('closing', [sys.executable, '-B', str(m.c.ROOT / 'tools/run_bootstrap_lsd_user_container.py'),
                                   '--verify-restored', *m.c.control_options()])
                self.assertIn('--owner-qualification', seen[-1][1])
                self.assertEqual(seen[-1][1].count('--owner-qualification'), 1)
                with self.assertRaisesRegex(ValueError, 'differs'):
                    m.c.run('bad', [*m.child(arguments(), '--observe'), '--sequence', '8'])
                with self.assertRaisesRegex(ValueError, 'differs'):
                    m.c.run('bad-output', [*m.child(arguments(), '--observe'), '--output', '/foreign/run1'])
                m.c.run('original-run', m.child(arguments(), '--original'), 500, False)
                labels = [row[0] for row in seen]
                self.assertLess(labels.index('group-image-preflight-command'), labels.index('original-run'))
                self.assertLess(labels.index('original-run'), labels.index('group-log-deltas-command'))
                count = len(seen)
                m.c.run('stop-candidate', ['env', 'DPREFIX=/fixture', 'darling', 'shutdown'])
                m.c.run('unload-original', ['env', 'DPREFIX=/fixture', 'darling', 'shell', '/bin/launchctl', 'unload'])
                self.assertEqual([row[0] for row in seen[count:]], ['stop-candidate', 'unload-original'])
                m.c.run('candidate-start', [*m.c.DOCKER, 'sh', '-c', 'darling shell /usr/bin/id'])
                self.assertEqual([row[0] for row in seen[-2:]], ['disk-floor-candidate-start', 'candidate-start'])
                m.c.run('owner-restored', m.c.inner('inspect'))
                self.assertEqual(seen[-1][0], 'owner-restored-settled1')
                self.assertFalse(seen[-2][3]['check'])
                self.assertIs(m.c.original_run, m.seeding.previous.original)
            self.assertEqual((m.c.run, m.c.original_run, m.c.container_action, m.c.OUT,
                              m.r.PREPARED, m.seeding.previous.PREFIX, m.c.clear_marker,
                              m.c.candidate_marker_lifetime), before)

    def test_existing_original_body_runs_through_application_views_and_natural_handshake(self):
        with scope() as (root, old):
            old.mkdir(parents=True)
            (old / 'observer-required.json').write_text('{}')
            (old / 'observer-finished.json').write_text('{}')
            (old / 'lsd-identity.json').write_text('{}')
            (old / 'observer-detach-validation.json').write_text('{"validated": false}')
            output = root / 'artifacts/group-reply-r2/run2'
            output.mkdir(parents=True)
            prefix = root / 'prefix'; (prefix / 'private/var/log').mkdir(parents=True)
            (prefix / 'private/var/log/dserver.log').write_text('authored log')
            config = root / 'configuration'; config.mkdir()
            (root / 'device/data/Library/Logs').mkdir(parents=True)
            spec = root / 'spec.json'
            command = ['env', 'DPREFIX=' + str(prefix), 'timeout', '60', 'darling', 'shell',
                       '/authored/wrapper', '/authored/helper', '-i']
            m.c.save(spec, dict(helper='/authored/helper', helper_sha256='fixture-pin',
                numeric_wrapper='/authored/wrapper', numeric_wrapper_sha256='fixture-pin',
                manifest_sha256='fixture-pin', job_sha256='fixture-pin', exact_command=command))
            state = dict(names=dict(prefix=str(prefix)), configuration=str(config),
                         source_snapshot_sha256=m.observer.PROVIDER_SHA, run_spec=str(spec))
            (output / 'identity-1-launchd_sim.json').write_text('{}')
            clock = AuthoredClock()
            readiness = capture_readiness(output, clock)
            capture_finished(output, clock, readiness, ['authored pre-request stop'])
            seen = []
            def run(label, command, *args, **kwargs):
                seen.append((label, command))
                if label == 'genuine-request':
                    self.assertEqual(command[1], 'DPREFIX=' + str(prefix))
                    raise RuntimeError('authored natural-operation boundary')
                return dict(exit_code=0)
            with patch.object(m.time, 'monotonic', side_effect=clock.monotonic), \
                    patch.object(m.c, 'run', side_effect=run), patch.object(m.c, 'owned_state', return_value=state), \
                    patch.object(m.c, 'observe_originals'), patch.object(m.bundle, 'analysis_view') as analysis, \
                    patch.object(m.seeding.previous, 'applications_view') as applications, lifecycle(arguments(output)):
                # Suppress unrelated passive sampling only for this authored
                # body test. The real binding keeps both production flags true.
                m.c.PARENT_START_OBSERVATION = m.c.CONTAINER_RESULT = False
                with self.assertRaisesRegex(RuntimeError, 'natural-operation boundary'):
                    m.c.original_run()
                self.assertEqual(analysis.call_args_list[-1].kwargs, dict(reverse=True))
                self.assertEqual(applications.call_args_list[-1].kwargs, dict(reverse=True))
            self.assertIn('unload-original', [label for label, _ in seen])
            self.assertTrue((output / 'original-complete.json').exists())

    def test_companion_install_waits_for_quiet_and_restores_only_when_recorded(self):
        with scope() as (root, output):
            output.mkdir(parents=True)
            seen = []
            with patch.object(m.c, 'container_action', side_effect=lambda *a: seen.append(a)), \
                    patch.object(m.c, 'wait_quiet', side_effect=lambda: seen.append('quiet')), \
                    patch.object(m.r, 'companion_files', side_effect=lambda **k: seen.append(k)), lifecycle():
                m.c.container_action('install', 'candidate')
                self.assertEqual(seen, ['quiet', {}, ('install', 'candidate')])
                m.c.container_action('install', 'accepted')
                self.assertNotIn(dict(reverse=True), seen)
                (output / 'companions-before.json').write_text('[]')
                m.c.container_action('install', 'accepted')
                self.assertEqual(seen[-2:], [('install', 'accepted'), dict(reverse=True)])

    def test_preflight_details_and_recorded_command_cannot_collide(self):
        with scope() as (root, output):
            output.mkdir(parents=True)
            receipt = output / 'group-image-preflight-command.json'
            receipt.write_text('host-owned command')
            def original(runtime, dmg, target):
                m.c.save(Path(target) / 'fresh-original-preflight-details.json', dict(verified=True))
            state = dict(source_snapshot_sha256=m.observer.PROVIDER_SHA, names=dict(prefix=str(m.PREFIX)))
            state_path = root / 'prepared'; state_path.mkdir()
            (state_path / 'candidate-state.json').write_text(json.dumps(state))
            with patch.object(m, 'PREPARED', state_path), patch.object(m.seeding, 'fresh_original_preflight', side_effect=original), \
                    patch.object(m.seeding.previous.prior.receiving, 'verify', return_value=dict(files={})):
                m.preflight(output)
            self.assertEqual(receipt.read_text(), 'host-owned command')
            self.assertTrue((output / 'fresh-original-preflight-details.json').exists())
            self.assertTrue((output / 'group-provider-details.json').exists())


class CompletionTests(unittest.TestCase):
    def test_real_route_waits_past_90_after_nonzero_helper_until_client_detaches(self):
        with completion_controller() as f:
            output, clock = f['output'], f['clock']
            discovered = clock.now + f['helper']['elapsed_seconds'] + 92.753728867
            finished = discovered + 60
            def complete():
                self.assertFalse((output / 'observer-stop-request.json').exists())
                capture_pair(output)
                capture_finished(output, clock, f['readiness'])
            clock.later(discovered, lambda: self.assertFalse(
                (output / 'observer-stop-request.json').exists()))
            clock.later(finished, complete)
            f['invoke']()
            unload = next(t for name, _, t in f['calls'] if name == 'unload-original')
            self.assertGreaterEqual(unload, finished)
            self.assertLess(unload, finished + .2)
            self.assertEqual(m.c.POST_HELPER_SECONDS, 0)
            self.assertEqual(json.loads((output / 'post-helper.json').read_text())['seconds'], 0)
            self.assertNotIn('XSIM_REGISTRATION_RESULT', (output / 'client/gdb.stdout').read_text())
            self.assertEqual(json.loads((output / 'genuine-request.json').read_text()), f['helper'])
            self.assertEqual(json.loads((output / 'group-completion.json').read_text())['errors'], [])
            self.assertEqual(next(argv for name, argv, _ in f['calls'] if name == 'genuine-request'),
                             f['helper']['command'])
            self.assertTrue((output / 'original-complete.json').exists())

    def test_terminal_error_keeps_its_reason_and_runs_bounded_cleanup(self):
        for discovered in (False, True):
            with self.subTest(discovered=discovered), completion_controller() as f:
                clock, output = f['clock'], f['output']
                def complete():
                    if discovered:
                        capture_pair(output)
                        validation = json.loads((output / 'observer-detach-validation.json').read_text())
                        validation.pop('completed')
                        m.c.save(output / 'observer-detach-validation.json', validation)
                        (output / 'group-exchange.json').unlink()
                    capture_finished(output, clock, f['readiness'],
                                     ["RuntimeError('authored observer error')"])
                clock.later(clock.now + 240, complete)
                with self.assertRaisesRegex(ValueError, 'authored observer error'):
                    f['invoke']()
                self.assertIn('unload-original', [name for name, _, _ in f['calls']])
                self.assertTrue((output / 'original-complete.json').exists())
                self.assertFalse((output / 'group-exchange.json').exists())
                self.assertLess(clock.now, 1241)

    def test_missing_client_uses_original_deadline_without_post_helper_extension(self):
        with completion_controller() as f:
            clock, output = f['clock'], f['output']
            deadline = f['readiness']['discovery_deadline_monotonic']
            clock.later(deadline, lambda: capture_finished(output, clock, f['readiness'],
                ["ValueError('original client mapping deadline incomplete')"]))
            with self.assertRaisesRegex(ValueError, 'original client mapping deadline incomplete'):
                f['invoke']()
            self.assertLess(clock.now, deadline + .2)
            self.assertEqual(json.loads((output / 'observer-required.json').read_text()), f['readiness'])

    def test_stale_wrong_sequence_or_late_terminal_never_authorizes_cleanup(self):
        for kind in ('stale', 'sequence', 'output', 'late'):
            with self.subTest(kind=kind), completion_controller() as f:
                output, clock = f['output'], f['clock']
                def complete():
                    capture_pair(output)
                    value = capture_finished(output, clock, f['readiness'])
                    if kind == 'stale': value['discovery_deadline_monotonic'] -= 1
                    if kind == 'sequence': value['sequence'] += 1
                    if kind == 'output': value['output'] = '/other/run4'
                    if kind == 'late': value['finished_monotonic'] = f['readiness']['discovery_deadline_monotonic'] + 81
                    m.c.save(output / 'observer-finished.json', value)
                clock.later(clock.now + 220, complete)
                with self.assertRaisesRegex(ValueError, 'terminal|completion'):
                    f['invoke']()
                self.assertNotIn('unload-original', [name for name, _, _ in f['calls']])
                self.assertLess(clock.now, 1221)

    def test_cancellation_waits_for_terminal_detach_before_cleanup(self):
        with completion_controller() as f:
            output, clock = f['output'], f['clock']
            clock.later(clock.now + 220, lambda: m.c.save(
                output / 'wire-stop.json', dict(reason='authored cancellation')))
            def complete():
                capture_pair(output)
                capture_finished(output, clock, f['readiness'], ["RuntimeError('cancelled')"])
            clock.later(clock.now + 225, complete)
            with self.assertRaisesRegex(ValueError, 'cancel'):
                f['invoke']()
            self.assertGreaterEqual(next(t for n, _, t in f['calls'] if n == 'unload-original'), 1225)
            self.assertLess(clock.now, 1226)
            self.assertIn('cancelled', json.loads((output / 'group-completion.json').read_text())['errors'][0])

    def test_incomplete_detach_and_mismatched_exchange_refuse_unload(self):
        for kind in ('detach', 'sequence', 'exchange'):
            with self.subTest(kind=kind), completion_controller() as f:
                output, clock = f['output'], f['clock']
                def complete():
                    capture_pair(output, sequence=8 if kind == 'sequence' else 7,
                                 detached=kind != 'detach')
                    if kind == 'exchange': m.c.save(output / 'group-exchange.json', {})
                    capture_finished(output, clock, f['readiness'])
                clock.later(clock.now + 220, complete)
                with self.assertRaisesRegex(ValueError, 'detach|sequence|exchange'):
                    f['invoke']()
                if kind == 'detach':
                    self.assertNotIn('unload-original', [name for name, _, _ in f['calls']])
                self.assertLess(clock.now, 1221)

    def test_absent_terminal_times_out_and_cleanup_remains_bounded(self):
        with completion_controller() as f:
            deadline = f['readiness']['discovery_deadline_monotonic']
            with self.assertRaisesRegex(ValueError, 'cleanup incomplete'):
                f['invoke']()
            self.assertLess(f['clock'].now, deadline + 201)
            self.assertNotIn('unload-original', [name for name, _, _ in f['calls']])
            self.assertFalse((f['output'] / 'observer-finished.json').exists())
            self.assertTrue((f['output'] / 'observer-stop-request.json').exists())
            self.assertIn('completion deadline incomplete', json.loads(
                (f['output'] / 'group-completion.json').read_text())['errors'][0])

    def test_late_terminal_after_supervision_timeout_cannot_restart_or_succeed(self):
        with completion_controller() as f:
            output, clock = f['output'], f['clock']
            late = f['readiness']['discovery_deadline_monotonic'] + 85
            def complete():
                capture_pair(output)
                capture_finished(output, clock, f['readiness'])
            clock.later(late, complete)
            with self.assertRaisesRegex(ValueError, 'terminal receipt'):
                f['invoke']()
            self.assertIn('completion deadline incomplete', json.loads(
                (output / 'group-completion.json').read_text())['errors'][0])
            self.assertNotIn('unload-original', [name for name, _, _ in f['calls']])
            self.assertLess(clock.now, late + .2)
            self.assertEqual(json.loads((output / 'observer-required.json').read_text()), f['readiness'])

    def test_capture_publishes_one_deadline_and_expires_it_without_a_client(self):
        with scope() as (_, output):
            output.mkdir(parents=True)
            preflight_files(output)
            clock = AuthoredClock()
            with patch.object(m.time, 'monotonic', side_effect=clock.monotonic), \
                    patch.object(m.time, 'sleep', side_effect=clock.sleep), \
                    patch.object(m.c, 'census', return_value=[]):
                with self.assertRaisesRegex(ValueError, 'mapping deadline incomplete'):
                    m.capture(output, 7, '/qualified/gdb')
            ready = json.loads((output / 'observer-required.json').read_text())
            done = json.loads((output / 'observer-finished.json').read_text())
            self.assertEqual(ready['discovery_deadline_monotonic'], 1600)
            self.assertEqual(done['discovery_deadline_monotonic'], 1600)
            self.assertEqual(done['sequence'], 7)
            self.assertTrue(done['errors'])
            self.assertLess(clock.now, 1600.2)

    def test_capture_refuses_stale_receipts_without_overwriting_them(self):
        for name in ('observer-required.json', 'observer-finished.json', 'launchd-armed'):
            with self.subTest(name=name), scope() as (_, output):
                output.mkdir(parents=True)
                stale = output / name
                stale.write_bytes(b'previous attempt, preserve verbatim')
                with patch.object(m.c, 'census') as census, self.assertRaisesRegex(ValueError, 'occupied'):
                    m.capture(output, 7, '/qualified/gdb')
                census.assert_not_called()
                self.assertEqual(stale.read_bytes(), b'previous attempt, preserve verbatim')


class CaptureTests(unittest.TestCase):
    def test_actual_rendered_signal_exchange_results_and_incomplete_deadline(self):
        # Reuse the committed executable SIGRTMIN+1/int3/fault fixture, including
        # its real helper/branch code. No second copy of observer signal logic.
        import test_bootstrap_group_reply as fixture
        for scenario in (0, 1, 7, 99):
            result, receipt = fixture.GroupReplyTests().capture(scenario, finish=True,
                                                              seconds=.2 if scenario == 99 else 3)
            process = dict(pid=result['pid'], start=result['start_ticks'])
            if scenario == 99:
                with self.assertRaisesRegex(ValueError, 'incomplete'):
                    m.completed_pair(result, process)
                continue
            self.assertEqual(m.completed_pair(result, process), receipt)
            if scenario == 0:
                with scope() as (root, output):
                    output.mkdir(parents=True); preflight_files(output)
                    selected = dict(process, comm='mldr', state='S')
                    maps = '\n'.join('1-2 r-xp 0 00:00 0 ' + suffix for suffix in
                        ('/RuntimeRoot/usr/libexec/lsd', '/libxsim_kernel_base.dylib', '/libxsim_kernel.dylib'))
                    read_text = Path.read_text
                    def read(path, *args, **kwargs):
                        return maps if str(path) == '/proc/%d/maps' % process['pid'] else read_text(path, *args, **kwargs)
                    def retain(config, destination, debugger):
                        destination.mkdir()
                        (destination / 'gdb.stdout').write_text('XSIM_REGISTRATION_RESULT ' + json.dumps(result) + '\n')
                        return result
                    with patch.object(m.c, 'census', return_value=[selected]), patch.object(Path, 'read_text', read), \
                            patch.object(m.c, 'authenticate_original', return_value={}), \
                            patch.object(m.observer, 'run_observer', side_effect=retain), \
                            patch.object(m, 'detached', return_value=dict(validated=True, tracer_pid=0, process=selected)):
                        m.capture(output, 7, '/qualified/gdb')
                    self.assertEqual(json.loads((output / 'group-exchange.json').read_text()), receipt)
                    self.assertTrue(json.loads((output / 'observer-detach-validation.json').read_text())['completed'])
                    self.assertEqual((output / 'registration-observer.stdout').read_bytes(),
                                     (output / 'client/gdb.stdout').read_bytes())
            for corruption in ('duplicate', 'branch', 'agreement', 'lifetime', 'detach'):
                bad = copy.deepcopy(result)
                if corruption == 'duplicate': bad['events'].append(bad['events'][0])
                if corruption == 'branch': bad['events'] = [e for e in bad['events'] if e['kind'] != 'group_accepted' and e['kind'] != 'group_rejected'] if scenario != 7 else [*bad['events'], dict(kind='group_accepted')]
                if corruption == 'agreement': bad['events'][-1]['capture']['receipt']['agrees_with_pinned_client'] = False
                if corruption == 'lifetime': bad['start_ticks'] = '1'
                if corruption == 'detach': bad['detach'] = None
                with self.subTest(scenario=scenario, corruption=corruption), self.assertRaises(ValueError):
                    m.completed_pair(bad, process)

    def test_capture_refusal_always_finishes_and_retains_clean_detach_separately(self):
        with scope() as (root, old):
            output = root / 'artifacts/group-reply-r2/run2'
            output.mkdir(parents=True)
            preflight_files(output)
            process = dict(pid=123, start='456', comm='mldr', state='S')
            maps = '\n'.join('1-2 r-xp 00000000 00:00 0 ' + suffix for suffix in
                           ('/RuntimeRoot/usr/libexec/lsd', '/libxsim_kernel_base.dylib', '/libxsim_kernel.dylib'))
            original_read = Path.read_text
            def read(path, *args, **kwargs):
                return maps if str(path) == '/proc/123/maps' else original_read(path, *args, **kwargs)
            with patch.object(m.c, 'census', return_value=[process]), patch.object(Path, 'read_text', read), \
                    patch.object(m.c, 'authenticate_original', return_value=dict(authenticated=True)), \
                    patch.object(m.observer, 'run_observer', side_effect=RuntimeError('synthetic refusal')) as run, \
                    patch.object(m, 'detached', return_value=dict(validated=True, tracer_pid=0, process=process)) as detach:
                with self.assertRaisesRegex(RuntimeError, 'synthetic refusal'):
                    m.capture(output, 7, '/qualified/gdb')
                cfg, destination, debugger = run.call_args.args
                self.assertEqual((cfg['pid'], cfg['start_ticks'], cfg['seconds']), (123, '456', 60))
                self.assertEqual((destination, debugger), (output / 'client', '/qualified/gdb'))
                self.assertEqual(cfg['release_path'], str(output / 'lsd-armed'))
                detach.assert_called_once_with(process)
            self.assertFalse((output / 'group-exchange.json').exists())
            self.assertTrue(json.loads((output / 'observer-finished.json').read_text())['errors'])
            self.assertTrue(json.loads((output / 'observer-detach-validation.json').read_text())['validated'])

    def test_detach_requires_same_live_lifetime_and_every_task_untraced(self):
        import os
        pid = os.getpid()
        raw = Path('/proc', str(pid), 'stat').read_text()
        process = dict(pid=pid, start=raw[raw.rindex(')') + 2:].split()[19])
        self.assertEqual(m.detached(process)['tracer_pid'], 0)
        with self.assertRaisesRegex(ValueError, 'lifetime changed'):
            m.detached(dict(process, start='1'))
        original = Path.read_text
        def read(path, *args, **kwargs):
            return 'TracerPid:\t99\n' if path.name == 'status' else original(path, *args, **kwargs)
        with patch.object(Path, 'read_text', read), self.assertRaisesRegex(ValueError, 'still traced'):
            m.detached(process)


class StartupLifecycleTests(unittest.TestCase):
    def test_historical_group_readiness_defaults_only_to_getgroups(self):
        with scope() as (_, output):
            output.mkdir(parents=True); clock = AuthoredClock()
            with patch.object(m.time, 'monotonic', side_effect=clock.monotonic):
                ready = capture_readiness(output, clock)
                del ready['observation']
                m.c.save(output / 'observer-required.json', ready)
                capture_finished(output, clock, ready)
                current = m.capture_readiness(output, 7)
                self.assertEqual(current['observation'], 'getgroups')
                m.capture_terminal(output, current)
                with self.assertRaisesRegex(ValueError, 'readiness'):
                    m.capture_readiness(output, 7, 'startup-container')

    def test_commands_qualification_and_every_child_keep_explicit_observation(self):
        with scope() as (root, output):
            plan = m.commands(output, 9, 'startup-container')
            for command in plan.values():
                self.assertEqual(command.count('--observation'), 1)
                self.assertEqual(command[command.index('--observation')+1], 'startup-container')
            selected = m.qualification_inputs('startup-container')
            self.assertEqual(selected['observers'], ('tools/observe_bootstrap_startup_container.py',))
            for name in ('tools/observe_lsd_registration.py', 'tools/observer_mapped_image.py',
                         'tools/launch_qualified_observer.py'):
                self.assertIn(name, selected['dependencies'])
            self.assertIn('tests/test_bootstrap_startup_container.py', selected['tests'])
            for names in selected.values():
                self.assertEqual(len(names), len(set(names)))
            path = root / 'qualify.json'
            with patch.object(m.qualifier, 'qualify', return_value={}) as qualify:
                m.main(['--qualify', str(path), '--observation', 'startup-container'])
            self.assertEqual(qualify.call_args.args[1:], tuple(
                [m.c.ROOT / name for name in selected[key]] for key in
                ('observers', 'dependencies', 'tests')))
            self.assertEqual(json.loads(path.read_text())['observation'], 'startup-container')
            output.mkdir(parents=True)
            calls = []
            with patch.object(m.c, 'run', side_effect=lambda label, cmd, *a, **k:
                    calls.append(cmd) or dict(exit_code=0)), lifecycle(arguments(output, 'startup-container')):
                for flag in ('--observe', '--preflight', '--logs-before', '--logs-after', '--original'):
                    m.c.run('child', m.child(arguments(output, 'startup-container'), flag))
                m.c.run('settle', [sys.executable, str(m.c.ROOT / 'tools/run_bootstrap_lsd_user_container.py'),
                                  '--verify-restored'])
                m.c.run('closing', m.c.inner('inspect'))
                bad = m.child(arguments(output, 'getgroups'), '--observe')
                with self.assertRaisesRegex(ValueError, 'differs'):
                    m.c.run('wrong-mode', bad)
            self.assertTrue(calls)
            for command in calls:
                self.assertEqual(command[command.index('--observation')+1], 'startup-container')

    def test_selected_membership_checked_in_host_and_owner_namespaces(self):
        with scope() as (root, output):
            path = root / 'qualification.json'
            original = qualification(path, 'startup-container')
            for owner in (False, True):
                good = copy.deepcopy(original)
                if owner:
                    good['inputs'] = {key: {'/workspace/'+str(Path(p).relative_to(m.c.ROOT)): pin
                        for p, pin in rows.items()} for key, rows in good['inputs'].items()}
                    good['used_inputs'] = sorted(p for rows in good['inputs'].values() for p in rows)
                    good['command'] = ['python3', '-m', 'unittest', *[Path(p).stem for p in good['inputs']['tests']]]
                m.c.save(path, good)
                m.validate_qualification(path, local_tools=not owner, observation='startup-container')
                with self.assertRaisesRegex(ValueError, 'observation'):
                    m.validate_qualification(path, local_tools=False)
                for group in good['inputs']:
                    for source in good['inputs'][group]:
                        bad = copy.deepcopy(good); bad['inputs'][group][source] = '0'*64
                        m.c.save(path, bad)
                        with self.subTest(owner=owner, source=source), self.assertRaisesRegex(ValueError, 'unqualified'):
                            m.validate_qualification(path, local_tools=False, observation='startup-container')
                bad = copy.deepcopy(good)
                bad['inputs']['observers'] = original['inputs']['dependencies']
                m.c.save(path, bad)
                with self.assertRaisesRegex(ValueError, 'membership'):
                    m.validate_qualification(path, local_tools=False, observation='startup-container')

    def test_main_passes_mode_to_observer_and_both_qualification_checks(self):
        with scope() as (_, output), patch.object(m, 'validate_qualification') as qualify, \
                patch.object(m, 'lifecycle', return_value=contextlib.nullcontext()), \
                patch.object(m, 'capture') as capture:
            output.mkdir(parents=True)
            m.main(['--observe', '--output', str(output), '--qualification', '/host',
                    '--owner-qualification', '/owner', '--sequence', '9', '--observation', 'startup-container'])
            capture.assert_called_once_with(output, 9, m.tooling()['gdb']['path'], 'startup-container')
            self.assertEqual(qualify.call_args_list[0].kwargs, dict(observation='startup-container'))
            self.assertEqual(qualify.call_args_list[1].kwargs,
                             dict(local_tools=False, observation='startup-container'))

    def test_bounded_empty_unreturned_and_returned_keep_distinct_technical_results(self):
        for state in ('empty', 'unreturned', 'returned'):
            with self.subTest(state=state), completion_controller('startup-container') as f:
                output, clock = f['output'], f['clock']
                def complete():
                    startup_files(output, f['readiness'], clock, state)
                    capture_finished(output, clock, f['readiness'])
                clock.later(1240, complete)
                with patch.object(m, 'completed_pair', side_effect=AssertionError('GETGROUPS validator')):
                    f['invoke']()
                self.assertEqual(next(t for n, _, t in f['calls'] if n == 'unload-original'), clock.now)
                self.assertGreaterEqual(clock.now, 1240)
                self.assertLess(clock.now, 1241)
                self.assertEqual(json.loads((output / 'post-helper.json').read_text())['seconds'], 0)
                result = json.loads((output / 'startup-container-result.json').read_text())['result']
                self.assertFalse((output / 'group-exchange.json').exists())
                self.assertEqual(result['path_result'], {'empty': 'unobserved',
                    'unreturned': 'unreturned', 'returned': 'nonnull'}[state])
                if state == 'empty':
                    self.assertEqual(result['events'], [])
                    self.assertEqual(result['transaction_join'], 'unproved')
                elif state == 'unreturned':
                    self.assertEqual(result['receives'][0]['status'], 'unreturned')
                    self.assertNotIn('eax', result['receives'][0])

    def test_mismatched_or_malformed_startup_receipts_refuse_before_unload(self):
        cases = ('mode', 'sequence', 'config-lifetime', 'config-deadline', 'config-window',
                 'deadline', 'client-deadline', 'short-window', 'late-arm', 'pin', 'missing-image', 'wrong-site',
                 'event-lifetime', 'error', 'detach', 'command-error', 'watchdog', 'traced',
                 'empty-proof', 'invented-return', 'invented-reply', 'schema', 'missing-field', 'malformed', 'receipt',
                 'auth-absent', 'auth-lifetime', 'auth-hash', 'auth-truncated', 'auth-facts', 'auth-conflict')
        for case in cases:
            with self.subTest(case=case), completion_controller('startup-container') as f:
                output, clock = f['output'], f['clock']
                def complete():
                    process, config, result, receipt = startup_files(output, f['readiness'], clock, 'unreturned')
                    command = json.loads((output / 'client/command.json').read_text())
                    if case == 'mode': receipt['observation'] = 'getgroups'
                    if case == 'sequence': result['sequence'] += 1
                    if case == 'config-lifetime': config['start_ticks'] = 'old'
                    if case == 'config-deadline': config['discovery_deadline'] += 1
                    if case == 'config-window': config['seconds'] = 61
                    if case == 'deadline': result['discovery_deadline'] += 1
                    if case == 'client-deadline': result['client_deadline'] = 1059
                    if case == 'short-window': result['elapsed_seconds'] = 59
                    if case == 'late-arm': result['armed_monotonic'] = 1600
                    if case == 'pin': result['validations'][0]['sha256'] = '0'*64
                    if case == 'missing-image': result['validations'].pop()
                    if case == 'wrong-site': result['validations'][-1]['address'] += 1
                    if case == 'event-lifetime': result['events'][0]['context']['start'] = 'old'
                    if case == 'error': result['error'] = 'client failure'
                    if case == 'detach': result['detach'] = 'failed'
                    if case == 'command-error': command['exit_code'] = 1
                    if case == 'watchdog': command['watchdog'] = True
                    if case == 'traced': command['threads_after_detach'][0]['tracer_pid'] = 99
                    if case == 'empty-proof': result['events'] = []; result['receives'] = []
                    if case == 'invented-return': result['outcome'] = 'container-return'
                    if case == 'invented-reply': result['receives'][0]['eax'] = 0
                    if case == 'schema': result['schema'] = 'GETGROUPS'
                    if case == 'missing-field': result.pop('before_db_bootstrap')
                    if case == 'malformed': result['validations'] = [None]
                    if case == 'receipt': receipt['process']['start'] = 'old'
                    if case == 'auth-absent': result.pop('authentication')
                    if case == 'auth-lifetime': result['authentication']['start_ticks'] = 'old'
                    if case == 'auth-hash': result['authentication']['maps_text'] += '\n'
                    if case == 'auth-truncated': result['authentication']['truncated'] = True
                    if case == 'auth-facts': result['authentication']['images']['kernel']['selected']['slide'] += 1
                    if case == 'auth-conflict':
                        auth = result['authentication']
                        row = auth['images']['kernel']['executable_mappings'][0].split(maxsplit=5)
                        row[0] = 'e000000-e093000'
                        auth['maps_text'] += ' '.join(row)+'\n'
                        auth['maps_sha256'] = hashlib.sha256(auth['maps_text'].encode()).hexdigest()
                    m.c.save(output / 'client/configuration.json', config)
                    m.c.save(output / 'client/result.json', result)
                    m.c.save(output / 'client/command.json', command)
                    m.c.save(output / 'startup-container-result.json', receipt)
                    capture_finished(output, clock, f['readiness'])
                clock.later(1240, complete)
                with self.assertRaises(ValueError):
                    f['invoke']()
                self.assertNotIn('unload-original', [name for name, _, _ in f['calls']])
                self.assertTrue(json.loads((output / 'group-completion.json').read_text())['errors'])

    def test_independent_closure_rechecks_mode_sequence_and_startup_receipt(self):
        with scope() as (_, output):
            output.mkdir(parents=True); clock = AuthoredClock()
            with patch.object(m.time, 'monotonic', side_effect=clock.monotonic):
                ready = capture_readiness(output, clock, observation='startup-container')
                clock.sleep(240)
                startup_files(output, ready, clock)
                capture_finished(output, clock, ready)
                with patch.object(m, 'validate_qualification'), \
                        patch.object(m, 'lifecycle', return_value=contextlib.nullcontext()), \
                        patch.object(m.c, 'verify_settled') as settled:
                    for mode, sequence in (('getgroups', '7'), ('startup-container', '8')):
                        with self.assertRaises(ValueError):
                            m.main(['--verify-restored', '--output', str(output), '--qualification', '/host',
                                    '--observation', mode, '--sequence', sequence])
                    settled.assert_not_called()
                    m.main(['--verify-restored', '--output', str(output), '--qualification', '/host',
                            '--observation', 'startup-container', '--sequence', '7'])
                    settled.assert_called_once()

    def test_execute_uses_startup_receipt_and_still_runs_shared_cleanup(self):
        with scope() as (_, output):
            args = arguments(output, 'startup-container'); clock = AuthoredClock(); calls = []
            def run(label, command, *a, **kw):
                calls.append(label)
                if label == 'group-observation-command':
                    self.assertIn('startup-container', command)
                    ready = capture_readiness(output, clock, observation='startup-container')
                    clock.sleep(240)
                    startup_files(output, ready, clock)
                    capture_finished(output, clock, ready)
                return dict(exit_code=0)
            with patch.object(m.time, 'monotonic', side_effect=clock.monotonic), \
                    patch.object(m.c, 'run', side_effect=run), \
                    patch.object(m.c, 'measure', side_effect=lambda: m.c.save(
                        output / 'original-run.json', dict(exit_code=0))), \
                    patch.object(m.r, 'independent', side_effect=lambda: calls.append('independent')):
                m.execute(args)
            self.assertEqual(calls[-3:], ['reverse-runtime-command', 'final-settled', 'independent'])
            self.assertFalse((output / 'group-exchange.json').exists())
            self.assertFalse(json.loads((output / 'group-controller-closure.json').read_text())['observer_alive'])

    def test_authentication_cannot_restart_expired_discovery_before_debugger(self):
        with scope() as (_, output):
            output.mkdir(parents=True); preflight_files(output)
            clock = AuthoredClock(); process = dict(pid=10, start='20', comm='mldr', state='S')
            images = m.startup.configuration(process, 7)['images']
            maps = '\n'.join('1-2 r-xp 0 00:00 0 '+v['suffix'] for v in images.values())
            read_text = Path.read_text
            def read(path, *a, **kw):
                return maps if str(path) == '/proc/10/maps' else read_text(path, *a, **kw)
            with patch.object(m.time, 'monotonic', side_effect=clock.monotonic), \
                    patch.object(m.time, 'sleep', side_effect=clock.sleep), \
                    patch.object(m.c, 'census', return_value=[process]), patch.object(Path, 'read_text', read), \
                    patch.object(m.c, 'authenticate_original', side_effect=lambda *a: clock.sleep(601) or {}), \
                    patch.object(m.startup.subprocess, 'Popen') as launch, \
                    patch.object(m, 'detached', return_value=dict(process=process, validated=True, tracer_pid=0)):
                with self.assertRaisesRegex(ValueError, 'discovery deadline expired before debugger'):
                    m.capture(output, 7, '/qualified/gdb', 'startup-container')
                launch.assert_not_called()
            terminal = json.loads((output / 'observer-finished.json').read_text())
            self.assertEqual(terminal['discovery_deadline_monotonic'], 1600)
            self.assertTrue(terminal['errors'])

    def test_terminal_mode_and_discovery_deadline_cannot_change(self):
        for field, value in (('observation', 'getgroups'), ('sequence', 8),
                             ('discovery_deadline_monotonic', 1601)):
            with self.subTest(field=field), completion_controller('startup-container') as f:
                def complete():
                    startup_files(f['output'], f['readiness'], f['clock'])
                    terminal = capture_finished(f['output'], f['clock'], f['readiness'])
                    terminal[field] = value
                    m.c.save(f['output'] / 'observer-finished.json', terminal)
                f['clock'].later(1240, complete)
                with self.assertRaisesRegex(ValueError, 'terminal'):
                    f['invoke']()
                self.assertNotIn('unload-original', [n for n, _, _ in f['calls']])

    def test_discovery_waits_for_all_images_on_original_clock_and_passes_deadline(self):
        for missing in (None, 'core', 'dispatch', 'kernel'):
            with self.subTest(missing=missing), scope() as (_, output):
                output.mkdir(parents=True); preflight_files(output)
                clock = AuthoredClock()
                process = dict(pid=10, start='20', state='S', comm='mldr')
                images = m.startup.configuration(process, 7)['images']
                complete_maps = '\n'.join('1-2 r-xp 0 00:00 0 '+image['suffix'] for image in images.values())
                read_text = Path.read_text
                def read(path, *a, **kw):
                    if str(path) == '/proc/10/maps':
                        return '\n'.join(line for line in complete_maps.splitlines()
                            if missing is None or clock.now >= 1599 or not line.endswith(images[missing]['suffix']))
                    return read_text(path, *a, **kw)
                def observe(config, destination, debugger):
                    self.assertLess(clock.now, 1600)
                    self.assertGreaterEqual(clock.now, 1000 if missing is None else 1599)
                    self.assertEqual(config['discovery_deadline'], 1600)
                    self.assertEqual(config['seconds'], 60)
                    readiness = json.loads((output / 'observer-required.json').read_text())
                    clock.sleep(60)
                    return startup_files(output, readiness, clock, publish=False)[2]
                with patch.object(m.time, 'monotonic', side_effect=clock.monotonic), \
                        patch.object(m.time, 'sleep', side_effect=clock.sleep), \
                        patch.object(m.c, 'census', return_value=[process]), patch.object(Path, 'read_text', read), \
                        patch.object(m.c, 'authenticate_original', return_value={'authenticated': True}), \
                        patch.object(m.startup, 'run_observer', side_effect=observe) as run, \
                        patch.object(m, 'detached', return_value=dict(validated=True, tracer_pid=0, process=process)):
                    m.capture(output, 7, '/qualified/gdb', 'startup-container')
                    run.assert_called_once()
                self.assertFalse((output / 'group-exchange.json').exists())
                terminal = json.loads((output / 'observer-finished.json').read_text())
                self.assertEqual(terminal['discovery_deadline_monotonic'], 1600)
                self.assertEqual(terminal['errors'], [])

    def test_missing_image_expires_at_600_and_client_error_keeps_detach_separate(self):
        for failure in ('missing-image', 'client', 'detach'):
            with self.subTest(failure=failure), scope() as (_, output):
                output.mkdir(parents=True); preflight_files(output)
                clock = AuthoredClock(); process = dict(pid=10, start='20', comm='mldr', state='S')
                images = m.startup.configuration(process, 7)['images']
                maps = '\n'.join('1-2 r-xp 0 00:00 0 '+v['suffix'] for k, v in images.items()
                                 if failure != 'missing-image' or k != 'core')
                read_text = Path.read_text
                def read(path, *a, **kw):
                    return maps if str(path) == '/proc/10/maps' else read_text(path, *a, **kw)
                with patch.object(m.time, 'monotonic', side_effect=clock.monotonic), \
                        patch.object(m.time, 'sleep', side_effect=clock.sleep), \
                        patch.object(m.c, 'census', return_value=[process]), patch.object(Path, 'read_text', read), \
                        patch.object(m.c, 'authenticate_original', return_value={}), \
                        patch.object(m.startup, 'run_observer', side_effect=RuntimeError('client failure')) as run, \
                        patch.object(m, 'detached', side_effect=ValueError('detach failure') if failure == 'detach'
                                     else lambda p: dict(process=p, validated=True, tracer_pid=0)):
                    with self.assertRaisesRegex((ValueError, RuntimeError),
                            {'missing-image': 'mapping deadline', 'client': 'client failure', 'detach': 'detach failure'}[failure]):
                        m.capture(output, 7, '/qualified/gdb', 'startup-container')
                if failure == 'missing-image':
                    run.assert_not_called(); self.assertLess(clock.now, 1600.2)
                elif failure == 'client':
                    self.assertNotIn('completed', json.loads((output / 'observer-detach-validation.json').read_text()))
                else:
                    self.assertFalse((output / 'observer-detach-validation.json').exists())
                self.assertFalse((output / 'startup-container-result.json').exists())
                self.assertTrue(json.loads((output / 'observer-finished.json').read_text())['errors'])

    def test_startup_output_collisions_and_traversal_refuse_before_discovery(self):
        for name in ('client', 'startup-container-result.json', 'group-exchange.json', 'lsd-identity.json'):
            with self.subTest(name=name), scope() as (_, output):
                output.mkdir(parents=True)
                old = output / name; old.write_bytes(b'preserve\x00bytes')
                with patch.object(m.c, 'census') as census, self.assertRaisesRegex(ValueError, 'occupied'):
                    m.capture(output, 7, '/qualified/gdb', 'startup-container')
                census.assert_not_called(); self.assertEqual(old.read_bytes(), b'preserve\x00bytes')
        with scope() as (_, output), patch.object(m, 'lifecycle') as owner:
            with self.assertRaises(SystemExit):
                m.main(['--execute', '--observation', 'startup-container', '--output',
                        str(output.parent / '..' / output.parent.name / output.name)])
            owner.assert_not_called()


class DestinationLifecycleTests(unittest.TestCase):
    def setUp(self):
        # These receipts describe a completed authored capture at 1000..1060.
        # Validate them on that clock, including on hosts booted less than
        # 1000 seconds ago. Individual advancing-clock tests override this.
        self.enterContext(patch.object(m.time, 'monotonic', return_value=1060.0))

    def test_explicit_mode_pins_both_observers_and_tests_and_next_commands(self):
        plan = m.commands(m.ROOT / 'artifacts/group-reply-r8/run8', 8, 'startup-destination')
        self.assertNotEqual(plan['qualify_host'][4], plan['qualify_owner'][-3])
        for name, command in plan.items():
            self.assertEqual(command[command.index('--observation')+1], 'startup-destination')
            if name in ('execute', 'closure'):
                self.assertEqual(command[command.index('--sequence')+1], '8')
        inputs = m.qualification_inputs('startup-destination')
        for name in ('startup_container', 'startup_destination'):
            self.assertIn('tools/observe_bootstrap_'+name+'.py', inputs['observers'])
            self.assertIn('tests/test_bootstrap_'+name+'.py', inputs['tests'])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'q.json'
            original = qualification(path, 'startup-destination')
            m.validate_qualification(path, observation='startup-destination')
            for group in inputs:
                bad = copy.deepcopy(original)
                key = next(iter(bad['inputs'][group]))
                bad['inputs'][group][key] = '0'*64
                m.c.save(path, bad)
                with self.assertRaises(ValueError):
                    m.validate_qualification(path, local_tools=False, observation='startup-destination')

    def test_fresh_candidate_exact_role_prefix_provider_and_pid_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            identity = dict(pid=17, start='18', tid=17, thread_start='18', boot_id='b', pid_namespace='n')
            value = dict(passed=True, role='candidate', providers={'/usr/bin/darlingserver': m.destination.SERVER_SHA},
                         server=[dict(pid=17, start='18', comm='darlingserver', state='S',
                                      argv=['darlingserver', str(m.PREFIX)])])
            with patch.object(m.startup, 'thread_identity', return_value=identity):
                m.c.save(out/'candidate-owner.stdout', value)
                m.c.save(out/'candidate-owner.json', dict(exit_code=0,stdout=str(out/'candidate-owner.stdout'),
                    stdout_sha256=m.c.sha(out/'candidate-owner.stdout'),command=[*m.c.DOCKER,'python3',m.SELF,
                        '--container-action','inspect','--role','candidate','--output',str(out),
                        '--sequence','8','--observation','startup-destination']))
                self.assertEqual(m.candidate_server(out,8)['identity'], identity)
                for field in ('role', 'passed', 'providers', 'server'):
                    bad = copy.deepcopy(value)
                    bad[field] = {'role':'accepted', 'passed':False, 'providers':{}, 'server':[]}[field]
                    m.c.save(out/'candidate-owner.stdout', bad)
                    with self.assertRaises(ValueError):m.candidate_server(out,8)
                m.c.save(out/'candidate-owner.stdout', value)
                with patch.object(m.startup, 'thread_identity', return_value=dict(identity, start='19')):
                    with self.assertRaisesRegex(ValueError, 'reused'):m.candidate_server(out,8)

    def test_run7_pin_retained_and_reused_pid_refused(self):
        self.assertIn((m.ROOT/'artifacts/group-reply-r7/run7/candidate-owner.stdout',
            '9148791882ffe21b188249c8ace5794c7bc33304af1e62b31c633df63be40f29'), m.CANDIDATE_MARKER_RECEIPTS)
        for start in ('1359662', '1359663'):
            zombie = dict(pid=7485, start=start, state='Z', comm='darlingserver')
            with marker_controller(raw=b'7485\n', censuses=([zombie], [zombie]),
                    priors=({'pid':7485, 'start':'1359662'},)) as f:
                if start == '1359662':
                    f['invoke']()
                    self.assertEqual(f['clear'].call_args.args[3]['start'], start)
                else:
                    with self.assertRaises(ValueError):f['invoke']()
                    self.assertEqual(f['marker'].read_bytes(), b'7485\n')

    def test_late_server_arming_same_deadline_cancellation_and_detach(self):
        for mode in ('snapshot', 'deadline', 'error', 'cancelled', 'not-selected'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp); clock = AuthoredClock(); deadline = 1060
                server = dict(pid=10, start='20', tid=10, thread_start='20', boot_id='b', pid_namespace='n')
                paths = m.destination_paths(out, {'kind':'fixture'}, server)
                config=m.startup.configuration(server,8,60,discovery_deadline=1600,destination=paths)
                phase_files(out,config,server,1000)
                request = dict(sender=server, sequence=8, client_deadline=deadline)
                def request_late():m.destination.publish(paths['request_path'], request)
                if mode == 'cancelled':clock.later(1002, lambda: Path(paths['cancel_paths'][0]).touch())
                elif mode != 'not-selected':clock.later(1045, request_late)
                configured = []
                def configure(*args, **kwargs):
                    self.assertTrue(1045 <= clock.now < 1045.02)
                    self.assertEqual(args[6], deadline)
                    self.assertEqual(kwargs['scope'], request)
                    configured.append(True)
                    return {'deadline':deadline}
                def run(config, output, debugger):
                    if mode == 'error':raise RuntimeError('authored server error')
                    return dict(outcome=mode), dict(exit_code=0)
                with patch.object(m.time, 'monotonic', clock.monotonic), patch.object(m.time, 'sleep', clock.sleep), \
                        patch.object(m.destination, 'configuration', side_effect=configure), \
                        patch.object(m.destination, 'run_observer', side_effect=run) as capture, \
                        patch.object(m.startup, 'thread_identity', return_value=server), \
                        patch.object(m, 'detached', return_value=dict(validated=True, process=server, tasks=2, tracer_pid=0)):
                    m.supervise_destination(out, config, 'gdb')
                receipt = json.loads((out/'destination-supervision.json').read_text())
                self.assertEqual(receipt['outcome'], 'observer-error' if mode == 'error' else mode)
                self.assertTrue((out/'destination-detach-validation.json').exists())
                self.assertEqual(capture.call_count, int(mode not in ('not-selected', 'cancelled')))
                self.assertLessEqual(clock.now, deadline+.01)

    def destination_files(self, out, raw_result=0, ownership='unproved'):
        from test_bootstrap_startup_destination import SelectionTests
        clock=AuthoredClock();ready=capture_readiness(out,clock,sequence=8,observation='startup-destination')
        preflight_files(out)
        sender=dict(pid=10,start='20',tid=10,thread_start='20',boot_id='b',pid_namespace='n')
        server=dict(sender,pid=30,tid=30,start='40',thread_start='40')
        auth=dict(kind='frozen-v89',image_sha256=m.destination.SERVER_SHA,
            provider_sha256=m.destination.PROVIDER_SHA,source_archive_sha256=m.destination.ARCHIVE_SHA,
            image=str(m.PREPARED/'provider/darlingserver'),sites=m.destination.SITES,
            layout=dict({k:v[2] for k,v in m.destination.FIELDS.items()},header_size=32,tls_size=16),
            site_bytes={k:'00'*16 for k in m.destination.SITES})
        paths=m.destination_paths(out,auth,server);deadline=1060
        selected=SelectionTests().selection()
        selected.update(sender=sender,sequence=8,selected_monotonic_ns=1050_000_000_000,
            selector_kind='authenticated-original-send',
            dispatch_frame=1,dispatch_caller_frame=2,dispatch_return_pc=3,final_frame=1,
            frame_chain=dict(frames=[dict(frame=1,saved_frame=2,return_pc=3)]),
            image_validations=dict(lsd=dict(sha256=m.destination.LSD_SHA,file_offset=0x4000),
                **{n:dict(sha256=m.destination.DISPATCH_SHA,file_offset=0x4000+vm,
                          instruction_bytes=m.destination.SEND_BYTES[vm])
                   for n,vm in (('send',0x20d84),('post',0x20d89))}))
        joined=dict(kind='dispatch_entry',joined=True,context=sender,channel=selected['channel'],request=dict(object=selected['dispatch_message']))
        selected['startup_event_sha256']=hashlib.sha256(json.dumps(joined,sort_keys=True).encode()).hexdigest()
        candidate_row=dict(pid=30,start='40',argv=['darlingserver',str(m.PREFIX)])
        m.c.save(out/'candidate-owner.stdout',dict(passed=True,role='candidate',server=[candidate_row],providers={'/usr/bin/darlingserver':m.destination.SERVER_SHA}))
        m.c.save(out/'candidate-owner.json',{'fixture':'fresh-command'})
        m.c.save(out/'destination-candidate.json',dict(sha256=m.c.sha(out/'candidate-owner.stdout'),
            command_sha256=m.c.sha(out/'candidate-owner.json'),process=candidate_row,identity=server,
            mapped_image='/usr/bin/darlingserver'))
        m.c.save(out/'destination-prerequisites.json',auth)
        (out/'client').mkdir()
        config=m.startup.configuration(sender,8,60,discovery_deadline=1600,destination=paths)
        m.c.save(out/'client/configuration.json',config)
        phase=phase_files(out,config,sender,1000)
        digest=m.destination.publish(paths['selection_path'],selected)
        ack=dict(selection_sha256=digest,server=server,sender=sender,sequence=8,deadline=deadline)
        m.destination.publish(paths['acknowledged_path'],ack)
        m.c.save(out/'client/result.json',dict(phase=phase,phase_sha256=m.c.sha(out/'destination-main-phase.json'),destination=dict(selection=selected,selection_sha256=digest,
            acknowledgement=ack,released_monotonic=1051),events=[joined,dict(kind='final_send',joined=True,context=sender,registers=dict(r14=selected['dispatch_message'],rbp=1),chain=selected['frame_chain'])]))
        for name,process in (('observer',sender),('destination',server)):
            m.c.save(out/(name+'-detach-validation.json'),dict(validated=True,tracer_pid=0,process=process,tasks=2))
        (out/'destination').mkdir()
        pins={n:m.c.sha(m.c.ROOT/n) for n in m.destination.DEPENDENCIES}
        m.c.save(out/'destination/configuration.json',dict(authentication=auth,server=server,
            mapped_image='/usr/bin/darlingserver',deadline=deadline,source_pins=pins,
            scope=dict(sender=sender,sequence=8,client_deadline=deadline)))
        snapshot=dict(raw_result=raw_result,result_register_64=raw_result,
            identity='paired-copyin-frame-failure' if raw_result else 'paired-copyin-success',
            destination=None if raw_result else dict(ownership=ownership),monotonic_ns=1052_000_000_000,
            entry=dict(selection=selected,user_header=selected['wire'][:48],body=selected['wire'][48:],
                user_address=selected['user_address'],sender=dict(host=sender),monotonic_ns=1051_000_000_000))
        result=dict(authentication=auth,deadline=deadline,detach='detached',selection=selected,
            acknowledgement=ack,snapshot=snapshot,outcome='snapshot',
            validations=[dict(role=k,sha256=m.destination.SERVER_SHA,instruction_bytes='00'*16,
                              mapping='1000-2000 r-xp 0000 00:01 12 /usr/bin/darlingserver') for k in m.destination.SITES])
        command=dict(exit_code=0,detach_verified=True,lifetime_after=server,tracers=[0,0],
                     source_pins=pins,end_reason='completed')
        m.c.save(out/'destination/result.json',result);m.c.save(out/'destination/command.json',command)
        m.c.save(out/'destination-supervision.json',dict(deadline=deadline,phase=phase,attached=True,outcome='snapshot',
                                                       result=result,command=command,error=None))
        return sender,ready

    def test_raw_failure_unproved_owner_deadline_and_exact_join_receipt(self):
        for raw,ownership,expected in ((0,'unproved','copyin-success-owner-unproved'),
                (0,'reciprocal-task-process-and-proc-lifetime','copyin-success'),
                (0x10000003,'unproved','copyin-failure')):
            with tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);sender,ready=self.destination_files(out,raw,ownership)
                receipt=m.destination_receipt(out,sender,ready)
                self.assertEqual(receipt['outcome'],expected)
                if raw:self.assertIsNone(receipt['server_result']['snapshot']['destination'])
        for case in ('hash','sequence','server-start','body','raw-result','server-detach','client-detach','pins','deadline'):
            with self.subTest(case=case),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);sender,ready=self.destination_files(out)
                if case in ('hash','sequence','server-start'):
                    p=out/'destination-acknowledged.json';v=json.loads(p.read_text())
                    if case=='hash':v['selection_sha256']='0'*64
                    elif case=='sequence':v['sequence']+=1
                    else:v['server']['start']='41'
                elif case in ('body','raw-result'):
                    p=out/'destination/result.json';v=json.loads(p.read_text())
                    if case=='body':v['snapshot']['entry']['body']='00'
                    else:v['snapshot']['raw_result']=7
                    sup=json.loads((out/'destination-supervision.json').read_text());sup['result']=v
                    m.c.save(out/'destination-supervision.json',sup)
                elif case.endswith('detach'):
                    p=out/('destination-detach-validation.json' if case=='server-detach' else 'observer-detach-validation.json')
                    v=json.loads(p.read_text());v['tracer_pid']=42
                elif case=='pins':
                    p=out/'destination/command.json';v=json.loads(p.read_text());v['source_pins']={}
                else:
                    p=out/'client/configuration.json';v=json.loads(p.read_text());v['client_deadline']=1061
                m.c.save(p,v)
                with self.assertRaises(ValueError):m.destination_receipt(out,sender,ready)

    def test_main_not_reached_and_selected_request_without_chain_are_distinct(self):
        for reached,selected,expected in ((False,False,'prerequisite-not-reached'),
                (True,False,'not-selected'),(True,True,'selected-request-without-chain')):
            with self.subTest(expected=expected),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);sender,ready=self.destination_files(out)
                client=json.loads((out/'client/result.json').read_text())
                phase=client.get('phase')
                client.pop('destination');client['events']=([dict(kind='container_call')] if selected else [])
                if not reached:
                    (out/'destination-main-phase.json').unlink()
                    client.pop('phase');client.pop('phase_sha256')
                    client['outcome']='prerequisite-not-reached';phase=None
                (out/'destination-selection.json').unlink()
                m.c.save(out/'client/result.json',client)
                m.c.save(out/'destination-supervision.json',dict(attached=False,error=None,
                    deadline=1060 if reached else None,phase=phase,outcome='not-selected'))
                result=m.destination_receipt(out,sender,ready)
                self.assertEqual(result['outcome'],expected)
                self.assertEqual(result['message_delivery'],'unproved')

    def test_fast_return_uses_observer_start_without_restarting_client_deadline(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);clock=AuthoredClock()
            ready=capture_readiness(out,clock,observation='startup-destination')
            clock.now+=60
            process,config,result,_=startup_files(out,ready,clock,'returned',publish=False)
            result.update(observer_started_monotonic=1000,armed_monotonic=1000,elapsed_seconds=.1)
            clock.now=1001.2
            m.c.save(out/'client/result.json',result)
            with patch.object(m.time,'monotonic',clock.monotonic):
                receipt=m.startup_receipt(out,process,ready)
                self.assertEqual(receipt['result']['client_deadline'],1060)
                for key,value in (('observer_started_monotonic',999),('armed_monotonic',1061)):
                    bad=dict(result,**{key:value});m.c.save(out/'client/result.json',bad)
                    with self.assertRaises(ValueError):m.startup_receipt(out,process,ready)

    def test_controller_completion_flag_does_not_change_joined_detach_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);sender,ready=self.destination_files(out)
            before=m.destination_receipt(out,sender,ready)
            path=out/'observer-detach-validation.json'
            validation=json.loads(path.read_text());validation['completed']=True;m.c.save(path,validation)
            self.assertEqual(before,m.destination_receipt(out,sender,ready))

    def test_no_match_deadline_error_and_unproved_success_remain_distinct(self):
        for outcome in ('deadline','event-bound','observer-error','copyin-success-identity-unproved'):
            with self.subTest(outcome=outcome),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);sender,ready=self.destination_files(out)
                p=out/'destination/result.json';v=json.loads(p.read_text())
                if outcome=='copyin-success-identity-unproved':
                    v['snapshot']['identity']='unproved';v['snapshot']['destination']=None
                else:
                    v['snapshot']=None;v['outcome']=outcome
                if outcome=='observer-error':v['error']='authored authentication failure'
                sup=json.loads((out/'destination-supervision.json').read_text());sup['result']=v;sup['outcome']=v['outcome']
                m.c.save(p,v);m.c.save(out/'destination-supervision.json',sup)
                receipt=m.destination_receipt(out,sender,ready)
                expected='selected-request-without-chain' if outcome in ('deadline','event-bound') else outcome
                self.assertEqual(receipt['outcome'],expected)
                if expected=='selected-request-without-chain':self.assertEqual(receipt['server_outcome'],outcome)
                self.assertEqual(receipt['message_delivery'],'unproved')

    def test_unproved_server_detach_blocks_shutdown_and_restoration(self):
        with cleanup_controller() as fixture:
            (fixture['proc'] / '10114/task/10130/status').write_text('TracerPid:\t99\n')
            for label in m.LIVE_CLEANUP:
                with self.assertRaisesRegex(ValueError, 'owner command failed'):
                    m.c.run(label, ['authored-command'])
            for label in ('restore-accepted-files', 'reverse-runtime-command'):
                with self.assertRaisesRegex(ValueError, 'owner command failed'):
                    m.c.run(label, ['authored-command'])
            self.assertFalse(fixture['actions'])

    def test_prerequisite_failure_precedes_natural_launch_and_keeps_terminal_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            with patch.object(m.destination,'authenticate_provider',side_effect=ValueError('frozen prerequisite')) as auth, \
                    patch.object(m.c,'census') as census, patch.object(m.startup,'run_observer') as observer:
                with self.assertRaisesRegex(ValueError,'frozen prerequisite'):
                    m.capture(out,8,'gdb','startup-destination')
            auth.assert_called_once();census.assert_not_called();observer.assert_not_called()
            self.assertFalse((out/'launchd-armed').exists())
            terminal=json.loads((out/'observer-finished.json').read_text())
            self.assertIn('frozen prerequisite',terminal['errors'][0])
            self.assertEqual(terminal['discovery_deadline_monotonic']-terminal['discovery_started_monotonic'],600)

    def test_completion_and_independent_closure_reject_raw_failure_or_drift(self):
        with scope() as (_, output):
            output.mkdir(parents=True)
            clock = AuthoredClock(); ready = capture_readiness(output, clock, observation='startup-destination')
            capture_pair(output)
            record = dict(outcome='copyin-failure', supervision=dict(error=None))
            m.c.save(output/'startup-destination-result.json', record)
            with patch.object(m, 'destination_receipt', return_value=record):
                with self.assertRaisesRegex(ValueError, 'copyin-failure'):
                    m.completed_capture(output, {}, ready)
            capture_finished(output, clock, ready)
            with patch.object(m, 'validate_qualification'), lifecycle(arguments(output, 'startup-destination')), \
                    patch.object(m, 'capture_detach', return_value={}), \
                    patch.object(m, 'completed_capture', side_effect=ValueError('exact selection mismatch')), \
                    patch.object(m.c, 'verify_settled') as restored:
                with self.assertRaisesRegex(ValueError, 'exact selection mismatch'):
                    m.main(['--verify-restored', '--output', str(output), '--qualification', '/fixture',
                            '--observation', 'startup-destination', '--sequence', '7'])
                restored.assert_not_called()


@contextlib.contextmanager
def cleanup_controller(observation='startup-destination', active=True):
    """Execute generated owner argv through real main with two authored /proc views.

    Only command execution, qualification and files representing the kernel are
    fixtures. Routing, candidate joins, lifetime checks and proof validation run.
    """
    with scope() as (root, out):
        out.mkdir(parents=True)
        args = arguments(out, observation)
        clock = AuthoredClock()
        ready = capture_readiness(out, clock, observation=args.observation)
        capture_finished(out, clock, ready)
        server = dict(pid=10114, start='2042794', tid=10114, thread_start='2042794',
                      boot_id='owner-boot', pid_namespace='pid:[4026533234]')
        row = dict(pid=server['pid'], start=server['start'], comm='darlingserver', state='S',
                   argv=['darlingserver', str(m.PREFIX), '0', '0', '4', '0'])
        candidate_command = [*m.c.DOCKER, 'python3', '-B', m.SELF, '--container-action', 'inspect',
            '--role', 'candidate', '--output', str(out), '--sequence', '7',
            '--observation', args.observation, '--qualification', args.owner_qualification]
        m.c.save(out / 'candidate-owner.stdout', dict(passed=True, role='candidate', server=[row],
            providers={'/usr/bin/darlingserver':m.destination.SERVER_SHA}))
        m.c.save(out / 'candidate-owner.json', dict(command=candidate_command, exit_code=0,
            stdout=str(out/'candidate-owner.stdout'), stdout_sha256=m.c.sha(out/'candidate-owner.stdout'),
            stderr=str(out/'candidate-owner.stderr'), stderr_sha256=hashlib.sha256(b'').hexdigest()))
        (out/'candidate-owner.stderr').write_text('')
        m.c.save(out / 'destination-candidate.json', dict(path=str(out/'candidate-owner.stdout'),
            sha256=m.c.sha(out/'candidate-owner.stdout'), command_sha256=m.c.sha(out/'candidate-owner.json'),
            process=row, identity=server, mapped_image='/usr/bin/darlingserver'))
        proc = root / 'owner-proc'; host = root / 'host-proc'
        decoy = host / '10114/stat'; decoy.parent.mkdir(parents=True)
        decoy.write_text('HOST DECOY: this PID is unrelated\n')
        def stat_line(pid, start):
            return str(pid) + ' (darlingserver) S ' + '0 '*18 + str(start) + '\n'
        for tid, start in ((10114, '2042794'), (10130, '2042801')):
            task = proc / ('10114/task/%d' % tid); task.mkdir(parents=True)
            (task/'stat').write_text(stat_line(tid, start))
            (task/'status').write_text('TracerPid:\t0\n')
        (proc/'10114/stat').write_text(stat_line(10114, '2042794'))
        (proc/'10114/cmdline').write_bytes(b'\0'.join(s.encode() for s in row['argv'])+b'\0')
        image = root/'authored-server'; image.write_bytes(b'authored server image')
        (proc/'10114/exe').symlink_to('/usr/bin/darlingserver')
        for name in ('10114/ns', 'self/ns'):
            (proc/name).mkdir(parents=True)
            (proc/name/'pid').symlink_to(server['pid_namespace'])
        (proc/'sys/kernel/random').mkdir(parents=True)
        (proc/'sys/kernel/random/boot_id').write_text(server['boot_id'])
        real_sha = m.c.sha
        f = dict(out=out, args=args, proc=proc, decoy=decoy, server=server,
                 actions=[], events=[], commands=[], qualification=[], owner=False, mutate=None)
        def path(*parts):
            value = Path(*parts)
            if value == Path('/proc') or Path('/proc') in value.parents:
                if not f['owner']:
                    raise AssertionError('host PID decoy must never be read: ' + str(value))
                return proc / value.relative_to('/proc')
            return value
        def sha(value):
            value = Path(value)
            if value == proc/'10114/exe':
                return f.get('image_sha', m.destination.SERVER_SHA)
            try:
                value = m.c.ROOT / value.relative_to(m.PREPARED/'dependencies')
            except ValueError:
                pass
            return real_sha(value)
        def qualify(receipt, **kwargs):
            f['qualification'].append((receipt, kwargs))
            if receipt != args.owner_qualification and not (not active and receipt == args.qualification):
                raise AssertionError('wrong qualification selected for owner')
        def run(label, command, *positional, **keywords):
            if '--cleanup-label' not in command:
                f['actions'].append(label);f['events'].append(('action',label))
                if f.get('fail_action') == label:
                    raise RuntimeError('authored cleanup failure: ' + label)
                if label == 'stop-candidate':
                    shutil.rmtree(proc/'10114')
                if label in ('reverse-live-runtime-command', 'reverse-runtime-command'):
                    name = 'live-runtime-reversed.json' if label.startswith('reverse-live') else 'runtime-reversed.json'
                    m.c.save(out/name, dict(reversed=True))
                return dict(exit_code=0)
            f['commands'].append(command)
            action = command[command.index('--cleanup-label')+1]
            prefix = ['python3','-B',m.SELF] if action == 'unload-original' else [*m.c.DOCKER,'python3','-B',m.SELF]
            if command[:len(prefix)] != prefix:
                raise AssertionError('wrong host/owner command route')
            f['events'].append(('verify',action))
            error = ''
            stdout = io.StringIO()
            f['owner'] = True
            try:
                with contextlib.redirect_stdout(stdout):
                    m.main(command[len(prefix):])
            except Exception as exc:
                error = repr(exc)
            finally:
                f['owner'] = False
            directory = Path(command[command.index('--recovery-output')+1]) if '--recovery-output' in command else out
            command_path=directory/(label+'.json')
            receipt=dict(command=command,exit_code=int(bool(error)), started_unix=10., elapsed_seconds=.1)
            for name, text in (('stdout',stdout.getvalue()),('stderr',error)):
                stream=command_path.with_suffix('.'+name);stream.write_text(text)
                receipt[name]=str(stream);receipt[name+'_sha256']=real_sha(stream)
            m.c.save(command_path, receipt)
            if f['mutate']:
                f['mutate'](command_path)
            return receipt
        manifest=dict(files={n:n for n in ('darlingserver','libxsim_kernel.dylib',
                                          'libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib')})
        with patch.object(m.time, 'monotonic', side_effect=clock.monotonic), \
                patch.object(m.c,'run',side_effect=run), patch.object(m.c,'sha',side_effect=sha), \
                patch.object(m.seeding.previous.prior.receiving,'verify',return_value=manifest), \
                patch.object(m,'Path',side_effect=path), patch.object(m.startup,'Path',side_effect=path), \
                patch.object(m,'validate_qualification',side_effect=qualify), patch.object(m.os,'geteuid',return_value=0):
            with m.lifecycle(args) if active else contextlib.nullcontext():
                yield f


def launchd_cleanup_history(f, active=True):
    """A failed capture, real generated pre-unload proof and completed unload."""
    out, proc, server = f['out'], f['proc'], f['server']
    target = dict(server, pid=20214, tid=20214, start='2043000', thread_start='2043000',
                  pid_namespace='pid:[4026533390]')
    for tid in (20214, 20215):
        task = proc/('20214/task/%s' % tid); task.mkdir(parents=True)
        (task/'stat').write_text('%s (launchd_sim) S %s2043000\n' % (tid, '0 '*18))
        (task/'status').write_text('TracerPid:\t0\n')
    (proc/'20214/stat').write_text('20214 (launchd_sim) S ' + '0 '*18 + '2043000\n')
    (proc/'20214/ns').mkdir()
    (proc/'20214/ns/pid').symlink_to(target['pid_namespace'])
    selection = dict(sender=server, sequence=7)
    m.c.save(out/'destination-selection.json', selection)
    pin = m.c.sha(out/'destination-selection.json')
    ack = dict(selection_sha256=pin, server=server, sender=server, sequence=7, deadline=1060)
    m.c.save(out/'destination-acknowledged.json', ack)
    option = dict(nonce='a'*64, directory='/fixture/bridge', deadline=1060)
    witness = dict(selection_sha256=pin, sequence=7, server=server, deadline=1060,
        nonce=option['nonce'], bridge=dict(directory=option['directory']),
        hold=dict(selection=selection), launchd=target)
    (out/'destination').mkdir()
    m.c.save(out/'destination/configuration.json', dict(kernel_bridge=option, server=server,
        scope=dict(sequence=7), deadline=1060))
    (out/'kernel-transport').mkdir()
    m.c.save(out/'kernel-transport/witness.json',dict(witness=witness,
        witness_sha256=m.launchd_reader.digest(witness)))
    m.c.save(out/'kernel-transport.json',dict(directory=option['directory'],
        files={'witness.json':m.c.sha(out/'kernel-transport/witness.json')}))
    ready=json.loads((out/'observer-required.json').read_text())
    capture_finished(out,AuthoredClock(),ready,errors=['original reader refused'])
    f['owner'] = True
    try:
        m.c.save(out/'launchd-detach-validation.json', m.exact_detach(target))
    finally:
        f['owner'] = False
    with m.lifecycle(f['args']) if not active else contextlib.nullcontext():
        m.c.run('unload-original',['authored-unload'])
    def command(name, argv, start, elapsed, code=0):
        value=dict(command=argv,started_unix=start,elapsed_seconds=elapsed,exit_code=code)
        for stream in ('stdout','stderr'):
            path=out/(name+'.'+stream);path.write_text('')
            value[stream]=str(path);value[stream+'_sha256']=m.c.sha(path)
        m.c.save(out/(name+'.json'), value)
    command('unload-original', ['env','DPREFIX='+str(m.PREFIX),'timeout','--kill-after=3','60',
        'darling','shell','/bin/launchctl','unload','/Volumes/SystemRoot'+str(m.PREPARED/'configuration/parent-job.plist')],11,1)
    command('original-run', [*m.c.DOCKER,'python3','-B',m.SELF,'--original','--output',str(out),
        '--sequence','7','--observation','startup-launchd-port','--qualification','/owner.json'],1,12,2)
    # The old qualification is pinned as historical evidence, never re-authorizes code.
    old = out/'historical-owner-qualification.json'; qualification(old,'startup-launchd-port')
    for path in (out/'candidate-owner.json', out/'original-run.json',
                 next(out.glob('destination-before-unload-original-*-command.json'))):
        value=json.loads(path.read_text());i=value['command'].index('--qualification')+1
        value['command'][i]=str(old);m.c.save(path,value)
    candidate=json.loads((out/'destination-candidate.json').read_text())
    candidate['command_sha256']=m.c.sha(out/'candidate-owner.json')
    m.c.save(out/'destination-candidate.json',candidate)
    proof_path=next(out.glob('destination-before-unload-original-*-proof.json'))
    proof=json.loads(proof_path.read_text());proof['candidate']=candidate
    proof['candidate_sha256']=m.c.sha(out/'destination-candidate.json');m.c.save(proof_path,proof)
    cmd=next(out.glob('destination-before-unload-original-*-command.json'))
    m.c.save(cmd.with_suffix('.stdout'),dict(proof=str(proof_path),sha256=m.c.sha(proof_path)))
    value=json.loads(cmd.read_text());value['stdout_sha256']=m.c.sha(cmd.with_suffix('.stdout'));m.c.save(cmd,value)
    f.update(target=target, old_qualification=old)
    f['actions'].clear();f['events'].clear();f['commands'].clear()
    return target


class PhaseSupervisionTests(unittest.TestCase):
    def test_main_late_in_discovery_reaches_server_with_exact_deadline_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);clock=AuthoredClock();server=dict(pid=30,start='40',tid=30,
                thread_start='40',boot_id='b',pid_namespace='n')
            sender=dict(server,pid=10,start='20',tid=10,thread_start='20')
            paths=m.destination_paths(out,{'fixture':True},server)
            config=m.startup.configuration(sender,8,60,discovery_deadline=1600,destination=paths)
            clock.later(1590,lambda:phase_files(out,config,sender,1590))
            request=dict(sender=sender,sequence=8,client_deadline=1650)
            clock.later(1649,lambda:m.destination.publish(paths['request_path'],request))
            with patch.object(m.time,'monotonic',clock.monotonic),patch.object(m.time,'sleep',clock.sleep), \
                    patch.object(m.destination,'configuration',return_value={}) as configure, \
                    patch.object(m.destination,'run_observer',return_value=({'outcome':'snapshot'},{})) as run, \
                    patch.object(m.startup,'thread_identity',return_value=server), \
                    patch.object(m,'detached',return_value=dict(validated=True,process=server,tracer_pid=0,tasks=2)):
                m.supervise_destination(out,config,'gdb')
            self.assertEqual(configure.call_count,1);self.assertEqual(run.call_count,1)
            self.assertEqual(configure.call_args.args[6],1650)
            self.assertLess(clock.now,1650)

    def test_no_phase_never_attaches_and_uses_discovery_not_extra_capture_time(self):
        for cancelled in (False,True):
            with self.subTest(cancelled=cancelled),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);clock=AuthoredClock();server=dict(pid=10,start='20',tid=10,
                    thread_start='20',boot_id='b',pid_namespace='n')
                paths=m.destination_paths(out,{},server)
                config=m.startup.configuration(server,8,60,discovery_deadline=1600,destination=paths)
                if cancelled:clock.later(1090,lambda:Path(paths['cancel_paths'][0]).touch())
                with patch.object(m.time,'monotonic',clock.monotonic),patch.object(m.time,'sleep',clock.sleep), \
                        patch.object(m.destination,'run_observer') as run, \
                        patch.object(m.startup,'thread_identity',return_value=server), \
                        patch.object(m,'detached',return_value=dict(validated=True,process=server,tracer_pid=0,tasks=2)):
                    m.supervise_destination(out,config,'gdb')
                run.assert_not_called()
                self.assertLess(clock.now,(1090 if cancelled else 1600)+.02)
                result=json.loads((out/'destination-supervision.json').read_text())
                self.assertEqual(result['outcome'],'cancelled' if cancelled else 'prerequisite-not-reached')
                self.assertIsNone(result['deadline'])

    def test_real_genuine_request_wait_precedes_shared_finally_for_phase_and_no_entry(self):
        for reached in (True,False):
            with self.subTest(reached=reached),completion_controller('startup-destination') as f:
                out,clock,ready=f['output'],f['clock'],f['readiness']
                process=dict(pid=10,start='20')
                config=m.startup.configuration(process,7,60,discovery_deadline=1600,
                    destination=dict(phase_path=str(out/'destination-main-phase.json')))
                phase=[]
                def enter():
                    self.assertFalse((out/'observer-stop-request.json').exists())
                    (out/'client').mkdir();m.c.save(out/'client/configuration.json',config)
                    phase.append(phase_files(out,config,dict(pid=10,start='20',tid=10,
                        thread_start='20',boot_id='b',pid_namespace='n'),1590))
                if reached:clock.later(1590,enter)
                finish=1650 if reached else 1600
                def complete():
                    self.assertFalse((out/'observer-stop-request.json').exists())
                    if reached:
                        m.c.save(out/'client/result.json',dict(phase=phase[0],
                            phase_sha256=m.c.sha(out/'destination-main-phase.json')))
                        m.c.save(out/'lsd-identity.json',dict(process=process))
                        m.c.save(out/'observer-detach-validation.json',dict(process=process,
                            validated=True,completed=True,tracer_pid=0))
                        m.c.save(out/'destination-candidate.json',dict(identity=process))
                        m.c.save(out/'destination-detach-validation.json',dict(process=process,
                            validated=True,tracer_pid=0,tasks=2))
                    capture_finished(out,clock,ready,errors=[] if reached else ['prerequisite-not-reached'])
                clock.later(finish,complete)
                # This test exercises the real controller body and route; cross-observer
                # receipt validation is qualified separately with raw fixture receipts.
                with patch.object(m,'completed_capture'),patch.object(m,'cleanup_command',return_value=[]), \
                        patch.object(m,'validate_cleanup'),patch.object(m,'retained_cleanup'):
                    if reached:f['invoke']()
                    else:
                        with self.assertRaisesRegex(ValueError,'prerequisite-not-reached'):f['invoke']()
                unload=next(t for name,_,t in f['calls'] if name=='unload-original')
                self.assertGreaterEqual(unload,finish);self.assertLess(unload,finish+.2)
                self.assertTrue((out/'observer-stop-request.json').exists())
                completion=json.loads((out/'group-completion.json').read_text())
                self.assertEqual(completion['supervision_deadline_monotonic'],finish+20)

    def test_bounded_phase_receipt_cannot_end_before_published_deadline(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);clock=AuthoredClock();ready=capture_readiness(out,clock,observation='startup-destination')
            clock.now=1060
            with patch.object(m.time,'monotonic',clock.monotonic):
                process,_,result,_=startup_files(out,ready,clock,publish=False)
                result['elapsed_seconds']-=1
                m.c.save(out/'client/result.json',result)
                with self.assertRaisesRegex(ValueError,'phase deadline/window'):
                    m.startup_receipt(out,process,ready)

    def test_main_absent_raw_startup_receipt_cannot_claim_a_capture_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);clock=AuthoredClock();ready=capture_readiness(out,clock,observation='startup-destination')
            clock.now=1060
            with patch.object(m.time,'monotonic',clock.monotonic):
                process,config,result,_=startup_files(out,ready,clock,publish=False)
            (out/'destination-main-phase.json').unlink()
            result.pop('phase');result.pop('phase_sha256')
            result.update(client_deadline=None,observation_deadline=1600,outcome='prerequisite-not-reached',
                events=[],site_changes=[dict(active=['main_entry'])],hit_counts={},elapsed_seconds=600)
            m.c.save(out/'client/result.json',result)
            clock.now=1600.1
            with patch.object(m.time,'monotonic',clock.monotonic):
                receipt=m.startup_receipt(out,process,ready)
                self.assertIsNone(receipt['result']['client_deadline'])
                result['client_deadline']=1660;m.c.save(out/'client/result.json',result)
                with self.assertRaises(ValueError):m.startup_receipt(out,process,ready)

    def test_terminal_is_bounded_by_active_phase_deadline_and_tampering_refuses(self):
        for reached in (False,True):
            with self.subTest(reached=reached),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);clock=AuthoredClock();ready=capture_readiness(out,clock,observation='startup-destination')
                if reached:
                    config=m.startup.configuration(dict(pid=10,start='20'),7,60,discovery_deadline=1600,
                        destination=dict(phase_path=str(out/'destination-main-phase.json')))
                    (out/'client').mkdir();m.c.save(out/'client/configuration.json',config)
                    phase_files(out,config,dict(pid=10,start='20',tid=10,thread_start='20',
                        boot_id='b',pid_namespace='n'),1200)
                clock.now=1280 if reached else 1620
                with patch.object(m.time,'monotonic',clock.monotonic):
                    capture_finished(out,clock,ready)
                    m.capture_terminal(out,ready)
                    clock.now+=.1;capture_finished(out,clock,ready)
                    with self.assertRaises(ValueError):m.capture_terminal(out,ready)
                    if reached:
                        path=out/'destination-main-phase.json';value=json.loads(path.read_text())
                        value['client_deadline']+=1;m.c.save(path,value)
                        with self.assertRaises(ValueError):m.observation_deadline(out,ready)

    def test_retained_run9_pin_and_reused_owner_pid(self):
        self.assertIn((m.ROOT/'artifacts/group-reply-r9/run9/candidate-owner.stdout',
            'fe23cc81b9fc933cfc823c7a4f460c00e41920999af8de8935b629901f1e971e'),m.CANDIDATE_MARKER_RECEIPTS)
        for start in ('2297408','2297409'):
            row=dict(CandidateMarkerTests.zombie,pid=13988,start=start)
            with marker_controller(raw=b'13988\n',censuses=([row],[row]),
                    priors=({'pid':13988,'start':'2297408'},)) as f:
                if start=='2297408':f['invoke']()
                else:
                    with self.assertRaises(ValueError):f['invoke']()
                    self.assertFalse(f['clear'].called)


class DestinationCleanupTests(unittest.TestCase):
    def test_host_never_interprets_owner_pid_before_cleanup(self):
        with scope() as (_, out):
            out.mkdir(parents=True)
            clock = AuthoredClock()
            ready = capture_readiness(out, clock, observation='startup-destination')
            capture_finished(out, clock, ready, errors=['authored capture failure'])
            server = dict(pid=10114, start='2042794', tid=10114, thread_start='2042794',
                          boot_id='owner-boot', pid_namespace='pid:[owner]')
            m.c.save(out / 'destination-candidate.json', dict(identity=server))
            calls = []
            def owner(label, command, *args, **kwargs):
                calls.append((label, command))
                raise ValueError('authored owner refusal')
            with patch.object(m.c, 'run', side_effect=owner), lifecycle(arguments(out, 'startup-destination')), \
                    patch.object(m.startup, 'thread_identity', side_effect=AssertionError('host PID decoy read')):
                with self.assertRaisesRegex(ValueError, 'authored owner refusal'):
                    m.c.run('stop-candidate', ['authored-stop'])
            self.assertEqual(calls[0][1][:len(m.c.DOCKER)], m.c.DOCKER)

    def test_generated_owner_checks_precede_all_cleanup_and_restoration(self):
        with cleanup_controller() as f:
            for label in (*m.LIVE_CLEANUP, 'restore-accepted-files', 'reverse-runtime-command'):
                m.c.run(label, ['authored-'+label])
            self.assertEqual(f['events'], [item for label in m.LIVE_CLEANUP
                for item in (('verify',label),('action',label))] +
                [('action','restore-accepted-files'),('action','reverse-runtime-command')])
            self.assertEqual(len(f['qualification']), 3)
            self.assertTrue(all(item == ('/owner.json', {'observation':'startup-destination'})
                                for item in f['qualification']))
            self.assertEqual(f['decoy'].read_text(), 'HOST DECOY: this PID is unrelated\n')
            self.assertFalse((f['proc']/'10114').exists())
            self.assertTrue(m.retained_cleanup(f['args'])['validated'])
            self.assertEqual(len(list(f['out'].glob('destination-before-*-proof.json'))),3)
            with patch.object(m,'capture_detach',return_value={}), \
                    patch.object(m,'completed_capture'), patch.object(m.c,'verify_settled') as closing:
                m.main(['--verify-restored','--output',str(f['out']), '--qualification','/owner.json',
                        '--observation','startup-destination','--sequence','7'])
                closing.assert_called_once()

    def test_owner_reuse_tracing_namespace_image_and_prefix_fail_closed(self):
        for case in ('pid','thread','boot','namespace','owner-namespace','traced-task','image','prefix','zombie'):
            with self.subTest(case=case), cleanup_controller() as f:
                proc=f['proc']
                if case in ('pid','zombie'):
                    p=proc/'10114/stat';p.write_text(p.read_text().replace('2042794','2042795')
                        if case=='pid' else p.read_text().replace(') S ',') Z '))
                elif case=='thread':
                    p=proc/'10114/task/10114/stat';p.write_text(p.read_text().replace('2042794','2042795'))
                elif case=='boot':(proc/'sys/kernel/random/boot_id').write_text('other-boot')
                elif case in ('namespace','owner-namespace'):
                    p=proc/('10114/ns/pid' if case=='namespace' else 'self/ns/pid')
                    p.unlink();p.symlink_to('pid:[other]')
                elif case=='traced-task':(proc/'10114/task/10130/status').write_text('TracerPid:\t99\n')
                elif case=='image':f['image_sha']='0'*64
                else:(proc/'10114/cmdline').write_bytes(b'darlingserver\0/other-prefix\0')
                with self.assertRaisesRegex(ValueError,'owner command failed'):
                    m.c.run('stop-candidate',['authored-stop'])
                self.assertFalse(f['actions'])
                proofs=list(f['out'].glob('destination-before-*-proof.json'))
                self.assertEqual(len(proofs),1)
                proof=json.loads(proofs[0].read_text())
                self.assertFalse(proof['validated']);self.assertTrue(proof['error'])

    def test_command_proof_stream_and_same_attempt_mismatches_refuse(self):
        for case in ('command','proof','proof-is-command','missing-command','missing-proof',
                     'failed-command','stream','candidate','sequence','traced-proof','rebound-traced-proof'):
            with self.subTest(case=case), cleanup_controller() as f:
                def mutate(path):
                    proof=path.with_name(path.name.replace('-command.json','-proof.json'))
                    if case.startswith('missing-'):
                        (path if case=='missing-command' else proof).unlink();return
                    target=path if case in ('command','failed-command','stream') else proof
                    v=json.loads(target.read_text())
                    if case=='command':v['command'][v['command'].index('--qualification')+1]='/wrong.json'
                    elif case=='failed-command':v['exit_code']=1
                    elif case=='stream':v['stdout']=str(proof)
                    elif case=='proof':v['token']='0'
                    elif case=='sequence':v['sequence']=8
                    elif case=='candidate':v['candidate']['identity']['start']='2042795'
                    elif case in ('traced-proof','rebound-traced-proof'):v['tasks'][1]['tracers']=['99']
                    else:v=json.loads(path.read_text())
                    m.c.save(target,v)
                    if case=='rebound-traced-proof':
                        stream=path.with_suffix('.stdout')
                        m.c.save(stream,dict(proof=str(proof),sha256=m.c.sha(proof)))
                        receipt=json.loads(path.read_text());receipt['stdout_sha256']=m.c.sha(stream)
                        m.c.save(path,receipt)
                f['mutate']=mutate
                with self.assertRaises((ValueError,FileNotFoundError)):
                    m.c.run('stop-candidate',['authored-stop'])
                self.assertFalse(f['actions'])

    def test_missing_pre_stop_proof_blocks_restoration_and_later_failed_attempt_is_retained(self):
        with cleanup_controller() as f:
            for label in ('restore-accepted-files','reverse-runtime-command'):
                with self.assertRaisesRegex(ValueError,'receipt missing'):
                    m.c.run(label,['authored-restore'])
            m.c.run('stop-candidate',['authored-stop'])
            first={p:p.read_bytes() for p in f['out'].glob('destination-before-*')}
            with self.assertRaisesRegex(ValueError,'owner command failed'):
                m.c.run('stop-candidate',['authored-stop-again'])
            with self.assertRaisesRegex(ValueError,'owner command failed'):
                m.c.run('restore-accepted-files',['authored-restore'])
            self.assertEqual(f['actions'],['stop-candidate'])
            self.assertTrue(all(p.read_bytes()==raw for p,raw in first.items()))
            self.assertEqual(len(list(f['out'].glob('destination-before-*-command.json'))),2)

    def test_later_missing_command_receipt_cannot_fall_back_to_prior_success(self):
        with cleanup_controller() as f:
            m.c.run('stop-candidate',['authored-stop'])
            f['mutate']=lambda path:path.unlink()
            with self.assertRaises(FileNotFoundError):
                m.c.run('stop-candidate',['authored-stop-again'])
            with self.assertRaises(FileNotFoundError):
                m.c.run('restore-accepted-files',['authored-restore'])
            self.assertEqual(f['actions'],['stop-candidate'])
            self.assertEqual(len(list(f['out'].glob('destination-before-*-command.stderr'))),2)

    def test_task_reuse_between_all_task_snapshots_refuses_cleanup(self):
        with cleanup_controller() as f:
            identity=m.startup.thread_identity
            sampled=[]
            def reuse(pid,tid):
                if tid==10130:
                    sampled.append(tid)
                    if len(sampled)==2:
                        p=f['proc']/'10114/task/10130/stat'
                        p.write_text(p.read_text().replace('2042801','2042802'))
                return identity(pid,tid)
            with patch.object(m.startup,'thread_identity',side_effect=reuse):
                with self.assertRaisesRegex(ValueError,'owner command failed'):
                    m.c.run('stop-candidate',['authored-stop'])
            self.assertFalse(f['actions'])
            proof=json.loads(next(f['out'].glob('*-proof.json')).read_text())
            self.assertNotEqual(proof['tasks'],proof['tasks_after'])

    def test_owner_qualification_failure_precedes_any_pid_read(self):
        with cleanup_controller() as f, patch.object(m,'validate_qualification',side_effect=ValueError('stale qualification')), \
                patch.object(m.startup,'thread_identity',side_effect=AssertionError('unqualified PID read')):
            with self.assertRaisesRegex(ValueError,'owner command failed'):
                m.c.run('stop-candidate',['authored-stop'])
            self.assertFalse(f['actions'])
            self.assertFalse(list(f['out'].glob('*-proof.json')))
            self.assertIn('stale qualification',next(f['out'].glob('*-command.stderr')).read_text())

    def test_owner_action_requires_exact_scope_and_fresh_proof(self):
        with cleanup_controller() as f:
            m.c.run('reverse-live-runtime-command',['authored-reverse'])
            command=f['commands'][0]
            f['owner']=True
            try:
                with self.assertRaisesRegex(ValueError,'occupied'):
                    m.main(command[len(m.c.DOCKER)+3:])
            finally:f['owner']=False
            with self.assertRaisesRegex(ValueError,'explicit candidate'):
                m.main(['--container-action','verify-destination-detach'])


class ExitedLaunchdCleanupTests(unittest.TestCase):
    def test_exited_after_verified_unload_reverses_and_stops_without_touching_history(self):
        with cleanup_controller('startup-launchd-port') as f:
            target=launchd_cleanup_history(f)
            original={p:p.read_bytes() for p in f['out'].rglob('*') if p.is_file()}
            shutil.rmtree(f['proc']/str(target['pid']))
            for label in ('reverse-live-runtime-command','stop-candidate','restore-accepted-files'):
                m.c.run(label,['authored-'+label])
            proof=m.retained_cleanup(f['args'])
            self.assertEqual(proof['launchd']['status'],'retired')
            self.assertEqual(len(proof['launchd']['absent_samples']),2)
            self.assertEqual(f['actions'],['reverse-live-runtime-command','stop-candidate','restore-accepted-files'])
            self.assertTrue(all(path.read_bytes()==raw for path,raw in original.items()))
            self.assertIn(str(f['old_qualification']),proof['launchd']['evidence'])

    def test_live_target_still_requires_fresh_all_task_proof(self):
        for state in ('live','traced','reused','partial','zombie','wrong-namespace'):
            with self.subTest(state=state),cleanup_controller('startup-launchd-port') as f:
                target=launchd_cleanup_history(f)
                proc=f['proc']/str(target['pid'])
                if state=='traced':(proc/'task/20215/status').write_text('TracerPid:\t99\n')
                elif state=='reused':
                    path=proc/'stat';path.write_text(path.read_text().replace('2043000','2043001'))
                elif state=='partial':(proc/'stat').unlink()
                elif state=='zombie':
                    path=proc/'stat';path.write_text(path.read_text().replace(') S ',') Z '))
                elif state=='wrong-namespace':
                    path=proc/'ns/pid';path.unlink();path.symlink_to('pid:[wrong]')
                if state=='live':
                    m.c.run('stop-candidate',['authored-stop'])
                    self.assertNotIn('status',m.retained_cleanup(f['args'])['launchd'])
                else:
                    with self.assertRaisesRegex(ValueError,'owner command failed'):
                        m.c.run('stop-candidate',['authored-stop'])
                    self.assertFalse(f['actions'])

    def test_absence_without_complete_matching_history_refuses(self):
        cases=('missing-proof','wrong-proof','failed-proof','proof-stream','failed-unload',
               'unload-command','unload-stream','unload-time','original-sequence',
               'detach-traced','witness','owner-namespace','candidate-reused','later-failed-proof')
        for case in cases:
            with self.subTest(case=case),cleanup_controller('startup-launchd-port') as f:
                target=launchd_cleanup_history(f)
                out=f['out'];shutil.rmtree(f['proc']/str(target['pid']))
                proof=next(out.glob('destination-before-unload-original-*-proof.json'))
                cmd=next(out.glob('destination-before-unload-original-*-command.json'))
                if case=='missing-proof':proof.unlink()
                elif case in ('wrong-proof','failed-proof'):
                    value=json.loads(proof.read_text())
                    if case=='wrong-proof':value['launchd']['process']['start']='other'
                    else:value['validated']=False
                    m.c.save(proof,value)
                elif case=='proof-stream':cmd.with_suffix('.stdout').write_text('{}')
                elif case.startswith('unload') or case=='failed-unload':
                    path=out/'unload-original.json';value=json.loads(path.read_text())
                    if case=='failed-unload':value['exit_code']=1
                    elif case=='unload-command':value['command'][1]='DPREFIX=/other'
                    elif case=='unload-time':value['started_unix']=0
                    else:(out/'unload-original.stderr').write_text('changed')
                    m.c.save(path,value)
                elif case=='original-sequence':
                    path=out/'original-run.json';value=json.loads(path.read_text())
                    value['command'][value['command'].index('--sequence')+1]='8';m.c.save(path,value)
                elif case=='detach-traced':
                    path=out/'launchd-detach-validation.json';value=json.loads(path.read_text())
                    value['task_records'][0]['tracers']=['99'];m.c.save(path,value)
                elif case=='witness':(out/'kernel-transport/witness.json').write_text('{}')
                elif case=='owner-namespace':
                    path=f['proc']/'self/ns/pid';path.unlink();path.symlink_to('pid:[wrong]')
                elif case=='candidate-reused':
                    path=f['proc']/'10114/stat';path.write_text(path.read_text().replace('2042794','2042795'))
                else:
                    (out/'destination-before-unload-original-99999999999999999999-command.stderr').write_text('failed')
                with self.assertRaises((ValueError,FileNotFoundError,KeyError)):
                    m.c.run('stop-candidate',['authored-stop'])
                self.assertFalse(f['actions'])

    def test_reappearance_and_permission_error_never_become_absence(self):
        for case in ('reappeared','permission'):
            with self.subTest(case=case),cleanup_controller('startup-launchd-port') as f:
                target=launchd_cleanup_history(f);proc=f['proc']/str(target['pid'])
                shutil.rmtree(proc);original=Path.lstat;calls=[]
                def lstat(path,*args,**kwargs):
                    if path==proc:
                        calls.append(path)
                        if case=='permission':raise PermissionError('authored permission failure')
                        if len(calls)==2:proc.mkdir()
                    return original(path,*args,**kwargs)
                with patch.object(Path,'lstat',lstat):
                    with self.assertRaises(ValueError):m.c.run('stop-candidate',['authored-stop'])
                self.assertFalse(f['actions'])

    def test_absent_before_unload_never_retires(self):
        with cleanup_controller('startup-launchd-port') as f:
            target=launchd_cleanup_history(f)
            shutil.rmtree(f['proc']/str(target['pid']))
            with self.assertRaises(ValueError):m.c.run('unload-original',['authored-unload'])
            self.assertFalse(f['actions'])

    def test_cleanup_only_cli_uses_separate_receipts_and_never_replays(self):
        for failure in (None,'reverse-live-runtime-command','stop-candidate','restore-accepted-files'):
            with self.subTest(failure=failure),cleanup_controller('startup-launchd-port',active=False) as f:
                target=launchd_cleanup_history(f,active=False)
                shutil.rmtree(f['proc']/str(target['pid']))
                out=f['out'];recovery=out.parent/'cleanup-recovery-1'
                for name in ('live-runtime-stage.json','runtime-stage.json'):
                    m.c.save(out/name,dict(authored=True))
                original={p:p.read_bytes() for p in out.rglob('*') if p.is_file()}
                f['fail_action']=failure
                argv=['--cleanup-only','--output',str(out),'--recovery-output',str(recovery),
                      '--qualification','/host.json','--owner-qualification','/owner.json',
                      '--sequence','7','--observation','startup-launchd-port']
                def start(role,label):
                    self.assertEqual((role,label),('accepted','restored'))
                    self.assertEqual(m.c.OUT,recovery)
                    m.c.run('restored-startup',['authored-start-accepted'])
                with patch.object(m.c,'owned_state',return_value=dict(names=dict(prefix=str(m.PREFIX)))), \
                        patch.object(m.c,'start',side_effect=start),patch.object(m.c,'verify_settled') as settle, \
                        patch.object(m.r,'independent') as independent, \
                        patch.object(m,'execute',side_effect=AssertionError('capture replay')), \
                        patch.object(m.c,'original_run',side_effect=AssertionError('original launch')):
                    if failure:
                        with self.assertRaisesRegex(RuntimeError,'authored cleanup failure'):m.main(argv)
                        independent.assert_not_called()
                    else:
                        self.assertEqual(m.main(argv),0)
                        settle.assert_called_once();independent.assert_called_once()
                result=json.loads((recovery/'cleanup-result.json').read_text())
                self.assertEqual(result['restored'],failure is None)
                self.assertFalse(result['capture_reclassified'])
                self.assertTrue(all(p.read_bytes()==raw for p,raw in original.items()))
                self.assertNotIn('unload-original',f['actions'])
                if failure is None:
                    self.assertEqual(f['actions'],['reverse-live-runtime-command','stop-candidate',
                        'restore-accepted-files','archive-accepted-stopped-marker','restored-startup',
                        'owner-restored','reverse-runtime-command'])
                    self.assertTrue((recovery/'runtime-reversed.json').exists())
                    with self.assertRaisesRegex(ValueError,'occupied'):m.main(argv)

    def test_recovery_scope_refuses_changed_history_and_noncleanup_actions(self):
        with scope() as (_,out):
            out.mkdir(parents=True);(out/'witness.json').write_text('original')
            recovery=out.parent/'cleanup-recovery-1'
            args=arguments(out,'startup-launchd-port');args.recovery_output=recovery;args.cleanup_only=True
            m.recovery_scope(args);args.cleanup_only=False
            (out/'witness.json').write_text('changed')
            with self.assertRaisesRegex(ValueError,'input changed'):m.recovery_scope(args)
            for action in ('--execute','--observe','--original','--verify-restored'):
                with self.assertRaisesRegex(ValueError,'restricted'):
                    m.main([action,'--recovery-output',str(recovery),'--observation','startup-launchd-port'])


class LaunchdLifecycleTests(unittest.TestCase):
    def test_explicit_inputs_commands_and_run10_archival_only(self):
        inputs = m.qualification_inputs('startup-launchd-port')
        self.assertEqual(len([n for rows in inputs.values() for n in rows]),
                         len(set(n for rows in inputs.values() for n in rows)))
        for name in (*m.bridge.DEPENDENCIES, *m.destination.DEPENDENCIES):
            self.assertIn(name, inputs['observers'] + inputs['dependencies'])
        self.assertIn('tests/test_bootstrap_launchd_kernel_bridge.py', inputs['tests'])
        self.assertIn('tests/test_bootstrap_launchd_port.py', inputs['tests'])
        self.assertEqual((m.DISCOVERY_SECONDS,m.CLIENT_SECONDS,m.DETACH_SECONDS),(600,60,20))
        self.assertEqual(m.bridge.CLEANUP_SECONDS,2)
        plan=m.commands(m.ROOT/'artifacts/group-reply-r11/run11',11,'startup-launchd-port')
        for command in plan.values():
            self.assertEqual(command[command.index('--observation')+1],'startup-launchd-port')
        self.assertNotEqual(plan['qualify_host'][4],plan['qualify_owner'][-3])
        self.assertIn((m.ROOT/'artifacts/group-reply-r10/run10/candidate-owner.stdout',
            '379b0921d3b27bf3dff6f4a991cbfd9087f37040c341e61502330e2d07d21186'),m.CANDIDATE_MARKER_RECEIPTS)
        for start in ('3201801','3201802'):
            zombie=dict(pid=17321,start=start,state='Z',comm='darlingserver')
            with marker_controller(raw=b'17321\n',censuses=([zombie],[zombie]),
                    priors=({'pid':17321,'start':'3201801'},)) as f:
                if start=='3201801':f['invoke']()
                else:
                    with self.assertRaises(ValueError):f['invoke']()
                    self.assertEqual(f['marker'].read_bytes(),b'17321\n')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'q.json';value=qualification(path,'startup-launchd-port')
            m.validate_qualification(path,observation='startup-launchd-port')
            for name in (*m.bridge.DEPENDENCIES,'tests/test_bootstrap_group_reply_measurement.py'):
                bad=copy.deepcopy(value)
                group=next(g for g,rows in bad['inputs'].items() if str(m.c.ROOT/name) in rows)
                bad['inputs'][group][str(m.c.ROOT/name)]='0'*64;m.c.save(path,bad)
                with self.assertRaises(ValueError):m.validate_qualification(path,observation='startup-launchd-port')

    def test_original_reader_render_pin_reconstructed_after_sorted_json(self):
        w=json.loads(json.dumps(dict(selection_sha256='a'*64,launchd={},deadline=time.monotonic()+1),sort_keys=True))
        with patch.object(m.launchd_reader,'validate'),patch.object(m.launchd_reader,'image_spec',
                side_effect=lambda path,pin:dict(suffix=path,sha256=pin)):
            original=m.launchd_reader.configuration(w,'b'*64,w['selection_sha256'],w['launchd'],
                m.launchd_images(),w['deadline'])
            reloaded=json.loads(json.dumps(original,sort_keys=True))
            self.assertEqual(original,reloaded)
            rebuilt=m.launchd_receipt_configuration(w,'b'*64)
            self.assertEqual(m.bridge.render(original),m.bridge.render(rebuilt))

    def test_wrong_witness_join_never_selects_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            sender,ready=DestinationLifecycleTests().destination_files(out)
            server=json.loads((out/'destination-candidate.json').read_text())['identity']
            selected,pin=m.destination.read_handshake(out/'destination-selection.json')
            option=dict(nonce='a'*64,directory='/fresh/private/bridge',deadline=1060)
            w=dict(selection_sha256=pin,sequence=8,server=server,deadline=1060,nonce=option['nonce'],
                   bridge=dict(directory=option['directory']),hold=dict(selection=selected),launchd=sender)
            packet=dict(witness=w,witness_sha256=m.launchd_reader.digest(w))
            self.assertEqual(m.validate_launchd_packet(out,option,packet,server,8,1060),w)
            for key,value in (('server',sender),('launchd',dict(sender,start='0')),('deadline',1061),
                              ('sequence',9),('nonce','b'*64),('selection_sha256','c'*64)):
                bad=copy.deepcopy(packet);bad['witness'][key]=value
                bad['witness_sha256']=m.launchd_reader.digest(bad['witness'])
                with self.subTest(key=key),self.assertRaises(ValueError):
                    m.validate_launchd_packet(out,option,bad,server,8,1060)

    def test_live_all_task_detach_and_reuse_refusals(self):
        identity=m.startup.thread_identity(os.getpid(),os.getpid())
        proof=m.exact_detach(identity);m.validate_exact_detach(proof,identity)
        for kind in ('birth','tracer','tasks'):
            bad=copy.deepcopy(proof)
            if kind=='birth':bad['task_records'][0]['identity']['start']='1'
            elif kind=='tracer':bad['task_records'][0]['tracers']=['99']
            else:bad['tasks_after']=[]
            with self.assertRaises(ValueError):m.validate_exact_detach(bad,identity)
        with self.assertRaises(ValueError):m.exact_detach(dict(identity,start='1'))

    def test_optional_failure_needs_current_owner_proof_before_cleanup(self):
        for kind in ('clean','traced','wrong-birth'):
            with self.subTest(kind=kind),cleanup_controller('startup-launchd-port') as f:
                target=f['server']
                ready=json.loads((f['out']/'observer-required.json').read_text())
                capture_finished(f['out'],AuthoredClock(),ready,errors=['cleanup-unproved; server_stop_queued'])
                # No recorded success can replace the current owner all-task read.
                with patch.object(m,'launchd_target',return_value=target):
                    if kind=='traced':(f['proc']/'10114/task/10130/status').write_text('TracerPid:\t99\n')
                    if kind=='wrong-birth':target=dict(target,start='1')
                    with patch.object(m,'launchd_target',return_value=target):
                        if kind=='clean':
                            m.c.run('stop-candidate',['authored-stop'])
                            proof=m.retained_cleanup(f['args'])
                            self.assertTrue(proof['launchd']['validated'])
                            self.assertEqual(f['actions'],['stop-candidate'])
                        else:
                            with self.assertRaises(ValueError):m.c.run('stop-candidate',['authored-stop'])
                            self.assertEqual(f['actions'],[])
                self.assertTrue(json.loads((f['out']/'observer-finished.json').read_text())['errors'])


    def test_bridge_layout_source_and_configuration_membership_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);sender,ready=DestinationLifecycleTests().destination_files(out)
            ready['observation']='startup-launchd-port'
            auth=json.loads((out/'destination-prerequisites.json').read_text())
            auth['layout'].update({k:v[2] for k,v in m.bridge.FIELDS.items()},entry_size=24,
                entry_bits_size=4,entry_object_size=8,table_size_width=4)
            auth['kernel_bridge_layout']=True
            config=json.loads((out/'client/configuration.json').read_text())
            config['destination']['authentication']=auth;config['destination']['launchd_images']=m.launchd_images()
            m.c.save(out/'client/configuration.json',config);m.c.save(out/'destination-prerequisites.json',auth)
            server=json.loads((out/'destination/configuration.json').read_text())
            pins={n:m.c.sha(m.c.ROOT/n) for n in (*m.destination.DEPENDENCIES,*m.bridge.DEPENDENCIES)}
            server.update(authentication=auth,source_pins=pins,max_events=512,
                kernel_bridge=dict(directory='/new/private',nonce='a'*64,deadline=1060),
                **{key:config['destination'][key] for key in ('selection_path','armed_path','acknowledged_path','stop_path')})
            raw=json.loads((out/'destination/result.json').read_text());raw['authentication']=auth
            command=json.loads((out/'destination/command.json').read_text());command['source_pins']=pins
            supervision=json.loads((out/'destination-supervision.json').read_text())
            phase=json.loads((out/'destination-main-phase.json').read_text())
            phase['configuration_sha256']=m.startup.object_digest(config)
            m.c.save(out/'destination-main-phase.json',phase)
            client=json.loads((out/'client/result.json').read_text())
            client.update(phase=phase,phase_sha256=m.c.sha(out/'destination-main-phase.json'))
            m.c.save(out/'client/result.json',client)
            supervision.update(result=raw,command=command,phase=phase)
            m.c.save(out/'destination/result.json',raw);m.c.save(out/'destination/command.json',command)
            m.c.save(out/'destination-supervision.json',supervision);m.c.save(out/'destination/configuration.json',server)
            with patch.object(m.time,'monotonic',return_value=1100):
                self.assertEqual(m._destination_receipt(out,sender,ready)['outcome'],'copyin-success-owner-unproved')
                result=m.destination_receipt(out,sender,ready)
                self.assertEqual(result['destination_outcome'],'copyin-success-owner-unproved')
                self.assertEqual(result['outcome'],'launchd-unproved');self.assertIsNone(result['launchd_role'])
                for change in ('layout','flag','source','configuration','image-path'):
                    with self.subTest(change=change):
                        altered=copy.deepcopy(config);bad_server=copy.deepcopy(server)
                        if change=='layout':del altered['destination']['authentication']['layout']['entry_bits_size']
                        elif change=='flag':altered['destination']['authentication']['kernel_bridge_layout']=False
                        elif change=='source':
                            del bad_server['source_pins']['tools/bootstrap_launchd_kernel_bridge.py']
                        elif change=='configuration':bad_server['extra']='unreviewed'
                        else:altered['destination']['launchd_images']['launchd']='/old/launchd'
                        m.c.save(out/'client/configuration.json',altered)
                        m.c.save(out/'destination/configuration.json',bad_server)
                        with self.assertRaises(ValueError):m._destination_receipt(out,sender,ready)
                m.c.save(out/'client/configuration.json',config);m.c.save(out/'destination/configuration.json',server)

    def test_missing_witness_cancel_deadline_and_worker_failure_join_before_removal(self):
        for mode in ('missing','cancel','deadline','worker-error'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);deadline=time.monotonic()+(.05 if mode=='deadline' else 1)
                identity=m.startup.thread_identity(os.getpid(),os.getpid())
                config=dict(authentication={},server=identity,deadline=deadline,mapped_image='/fixture',
                    selection_path=str(out/'selection'),armed_path=str(out/'armed'),
                    acknowledged_path=str(out/'ack'),stop_path=str(out/'stop'),
                    scope=dict(sequence=1,sender=identity,client_deadline=deadline))
                observed=[]
                def configure(*args,**kwargs):
                    return dict(config,kernel_bridge=kwargs['kernel_bridge'])
                def run(cfg,path,debugger):
                    path.mkdir();m.c.save(path/'configuration.json',cfg)
                    observed.append(Path(cfg['kernel_bridge']['directory']))
                    if mode=='worker-error':raise RuntimeError('fixture worker failed')
                    if mode=='cancel':(out/'cancel').touch()
                    if mode=='deadline':
                        while time.monotonic()<deadline+.02:time.sleep(.005)
                    m.c.save(observed[0]/'holder-result.json',dict(outcome='unproved'))
                    return dict(outcome='bounded'),dict(exit_code=0)
                record={}
                with patch.object(m.destination,'configuration',side_effect=configure), \
                        patch.object(m.destination,'run_observer',side_effect=run), \
                        patch.object(m.bridge,'run_launchd') as reader:
                    m.coordinated_destination(out,config,'gdb',record,[str(out/'cancel')])
                reader.assert_not_called()
                detail=json.loads((out/'launchd-supervision.json').read_text())
                self.assertEqual(detail['workers_alive'],[False]);self.assertFalse(observed[0].exists())
                self.assertNotIn('packet',detail)
                self.assertIn(detail['outcome'],('missing-witness','cancelled','deadline','observer-error'))
                self.assertEqual(m.retained_transport(out)['workers_alive'],[False])
                if mode!='worker-error':self.assertTrue((out/'kernel-transport/holder-result.json').exists())

    def test_queued_stop_resumes_only_after_both_owner_detach_proofs(self):
        for traced in (False,True):
            with self.subTest(traced=traced),cleanup_controller('startup-launchd-port') as f:
                (f['out']/'destination').mkdir()
                m.c.save(f['out']/'destination/result.json',dict(kernel_bridge=dict(
                    outcome='cleanup-unproved',server_stop_queued=True)))
                with patch.object(m,'launchd_target',return_value=f['server']),patch.object(m.os,'kill') as kill:
                    if traced:
                        (f['proc']/'10114/task/10130/status').write_text('TracerPid:\t99\n')
                        with self.assertRaises(ValueError):m.c.run('stop-candidate',['authored-stop'])
                        kill.assert_not_called()
                    else:
                        m.c.run('stop-candidate',['authored-stop'])
                        kill.assert_called_once_with(f['server']['pid'],signal.SIGCONT)
                        self.assertEqual(m.retained_cleanup(f['args'])['server_resume']['signal'],signal.SIGCONT)
                self.assertEqual(json.loads((f['out']/'destination/result.json').read_text())['kernel_bridge']['outcome'],
                                 'cleanup-unproved')


class CoordinatedLaunchdHostTests(unittest.TestCase):
    """Actual client/server/launchd GDBs; only original-image inputs are fixtures."""
    @classmethod
    def setUpClass(cls):
        import test_bootstrap_startup_destination as server_fixture
        import test_bootstrap_launchd_port as launchd_fixture
        cls.temp=tempfile.TemporaryDirectory(prefix='lifecycle-bridge-',dir='/mnt/DATA/xsim-linux-cache')
        cls.root=Path(cls.temp.name)
        cls.evidence=Path(os.environ.get('XSIM_LAUNCHD_LIFECYCLE_EVIDENCE',cls.root/'evidence'))
        cls.evidence.mkdir(parents=True,exist_ok=True)
        source=server_fixture.FIXTURE.replace('#include <signal.h>','#include <signal.h>\n#include <pthread.h>')
        source=source.replace('int main(int argc,char**argv){',
            'static void*worker(void*){for(;;)usleep(10000);return 0;}\nint main(int argc,char**argv){\n'
            'pthread_t th;pthread_create(&th,0,worker,0);')
        source=source.replace('if(!strcmp(mode,"joined"))','if(!strcmp(mode,"chain_bridge"))')
        source=source.replace('mark("after");*(volatile int*)0=1;',
            'mark("after");snprintf(path,sizeof(path),"%s/finish",root);'
            'while(access(path,F_OK))usleep(1000);*(volatile int*)0=1;')
        cls.source=cls.root/'server.cpp';cls.source.write_text(source)
        cls.binary=cls.root/'server'
        server_fixture.record_command(['g++','-g','-O0','-pthread','-no-pie','-fno-omit-frame-pointer',
            str(cls.source),'-o',str(cls.binary)],cls.evidence/'compile-server')
        raw=server_fixture.record_command(['nm',str(cls.binary)],cls.evidence/'symbols-server').stdout
        syms={r[2]:int(r[0],16) for line in raw.decode().splitlines() if len(r:=line.split())==3}
        cls.auth=m.destination.inspect_image(cls.binary,dict(entry=syms['ipc_kmsg_copyin'],
            result=syms['fixture_result'],caller=syms['fixture_caller']),kernel_bridge=True)
        cls.auth.update(kind='authored-host-fixture',source_sha256=m.c.sha(cls.source))
        m.c.save(cls.evidence/'authentication.json',cls.auth)
        with patch.dict(os.environ,XSIM_LAUNCHD_PORT_EVIDENCE=str(cls.evidence/'launchd-build')):
            launchd_fixture.ObserverTests.setUpClass()
        cls.counter=0

    @classmethod
    def tearDownClass(cls):
        import test_bootstrap_launchd_port as launchd_fixture
        launchd_fixture.ObserverTests.tearDownClass();cls.temp.cleanup()

    def wait_path(self,path,seconds=10):
        end=time.monotonic()+seconds
        while not path.exists() and time.monotonic()<end:time.sleep(.01)
        self.assertTrue(path.exists(),str(path))

    def coordinated(self, mode='service', injection=''):
        import test_bootstrap_startup_container as client_fixture
        import test_bootstrap_launchd_port as launchd_fixture
        type(self).counter+=1
        out=self.evidence/('%03d-%s-%s'%(self.counter,mode,injection or 'normal'));out.mkdir()
        work=self.root/out.name;work.mkdir()
        (work/'body').write_bytes(m.destination.BODY)
        launch_binary=launchd_fixture.ObserverTests.binary
        launch=subprocess.Popen([str(launch_binary),mode],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,preexec_fn=lambda:resource.setrlimit(resource.RLIMIT_CORE,(0,0)))
        self.assertEqual(launch.stdout.readline(),b'ready\n');(work/'holder').write_text(str(launch.pid))
        streams=[(out/name).open('wb') for name in ('server.stdout','server.stderr')]
        argv=[str(self.binary),str(work),'chain_bridge']
        server=subprocess.Popen(argv,stdout=streams[0],stderr=streams[1],
            preexec_fn=lambda:resource.setrlimit(resource.RLIMIT_CORE,(0,0)))
        workers=[];started=time.monotonic();values={}
        try:
            self.wait_path(work/'ready')
            server_id=m.startup.thread_identity(server.pid,server.pid)
            paths=m.destination_paths(out,self.auth,server_id);paths['launchd_images']=m.launchd_images()
            setup=dict(root=work,paths=paths)
            configure=m.destination.configuration
            def fixture_configuration(*args,**kwargs):
                kwargs['allow_fixture']=True;kwargs['mapped_image']=str(self.binary)
                return configure(*args,**kwargs)
            def client():
                try:values['client']=client_fixture.HostQualificationTests().capture(11,seconds=10,
                        destination_setup=setup,discovery=12)
                except BaseException as error:values['client_error']=repr(error)
            def sender():
                self.wait_path(Path(paths['selection_path']))
                selected,_=m.destination.read_handshake(paths['selection_path'])
                (work/'sender').write_text(str(selected['sender']['pid'])+' '+str(selected['user_address']))
            reader_configuration=m.launchd_reader.configuration
            def fixture_reader(w,wh,sh,identity,images,deadline):
                cfg=launchd_fixture.ObserverTests().config(launch)
                cfg.update(witness=w,witness_sha256=wh,selection_sha256=sh,launchd=identity,deadline=deadline)
                return cfg
            original_render=m.bridge.render
            def injected_render(config):
                text=original_render(config)
                if injection:
                    code=('from test_bootstrap_launchd_kernel_bridge import inject_client\n'
                          'inject_client('+repr(injection)+')\n')
                    text=text.replace('exchange(',code+'exchange(',1)
                return text
            client_dir=out/'client-fixtures'
            with patch.object(m.destination,'configuration',side_effect=fixture_configuration), \
                    patch.object(m.launchd_reader,'configuration',side_effect=fixture_reader), \
                    patch.object(m.bridge,'render',side_effect=injected_render), \
                    patch.dict(os.environ,XSIM_STARTUP_CONTAINER_QUALIFICATION_OUTPUT=str(client_dir),
                        PYTHONPATH=os.pathsep.join([str(m.c.ROOT),str(m.c.ROOT/'tests')]),PYTHONDONTWRITEBYTECODE='1'):
                thread=threading.Thread(target=client);workers.append(thread);thread.start()
                until=time.monotonic()+10
                while 'config' not in setup and time.monotonic()<until:time.sleep(.01)
                self.assertIn('config',setup)
                writer=threading.Thread(target=sender);workers.append(writer);writer.start()
                m.supervise_destination(out,setup['config'],'gdb')
                (work/'done').touch()
                for thread in workers:thread.join(15);self.assertFalse(thread.is_alive())
            self.assertNotIn('client_error',values)
            detail=json.loads((out/'launchd-supervision.json').read_text())
            captured=json.loads((out/'destination/result.json').read_text())
            command=json.loads((out/'destination/command.json').read_text())
            values.update(server=captured,server_command=command,launchd=detail)
            self.assertTrue(command['detach_verified'])
            self.assertEqual(captured['selection'],values['client']['destination']['selection'])
            self.assertEqual(captured['deadline'],values['client']['client_deadline'])
            self.assertEqual(detail['deadline'],values['client']['client_deadline'])
            m.validate_exact_detach(json.loads((out/'destination-detach-validation.json').read_text()),server_id)
            launch_id=m.startup.thread_identity(launch.pid,launch.pid)
            m.validate_exact_detach(json.loads((out/'launchd-detach-validation.json').read_text()),launch_id)
            self.assertFalse(Path(detail['option']['directory']).exists())
            self.assertTrue((out/'kernel-transport/holder-result.json').exists())
            if mode=='service' and not injection:
                base=dict(sequence=7,client_deadline=captured['deadline'],outcome='copyin-success-owner-unproved',
                    server_result=captured,server_detach=json.loads((out/'destination-detach-validation.json').read_text()))
                cfg=json.loads((out/'launchd/configuration.json').read_text())
                with patch.object(m,'launchd_receipt_configuration',side_effect=lambda w,wh:
                        fixture_reader(w,wh,w['selection_sha256'],w['launchd'],{},w['deadline'])):
                    result=m.validate_launchd_join(out,base,detail)
                    self.assertEqual(result['outcome'],'launchd-role-proved')
                    self.assertEqual(result['launchd_role']['kind'],'service-demand')
                    self.assertNotEqual(result['root_object'],result['terminal']['object'])
                    for field in ('error','workers_alive','source_pins','witness_file_sha256'):
                        bad=copy.deepcopy(detail)
                        bad[field]={'error':'failed','workers_alive':[False,True],
                            'source_pins':{},'witness_file_sha256':'0'*64}[field]
                        with self.subTest(field=field),self.assertRaises(ValueError):
                            m.validate_launchd_join(out,base,bad)
                    for field,value in (('server_stop_queued',True),('outcome','cleanup-unproved')):
                        bad=copy.deepcopy(base);bad['server_result']['kernel_bridge'][field]=value
                        with self.assertRaises(ValueError):m.validate_launchd_join(out,bad,detail)
                    values['joined']=result
            else:
                self.assertEqual(detail['result']['outcome'],'unproved')
                self.assertIsNone(detail['result']['role'])
            self.assertTrue((work/'rt').exists());self.assertTrue((work/'trap').exists())
            (work/'finish').touch();server.wait(timeout=3)
            self.assertEqual(server.returncode,-signal.SIGSEGV)
            launch.stdin.write(b'g');launch.stdin.flush();stdout,stderr=launch.communicate(timeout=3)
            self.assertEqual(launch.returncode,-signal.SIGSEGV)
            self.assertIn(b'RTF',stdout)
            (out/'launchd.stdout').write_bytes(b'ready\n'+stdout);(out/'launchd.stderr').write_bytes(stderr)
            return values
        finally:
            Path(paths['stop_path']).touch();(work/'done').touch();(work/'finish').touch()
            for thread in workers:thread.join(15)
            for proc in (server,launch):
                if proc.poll() is None:proc.kill()
                proc.wait()
                for stream in (proc.stdin,proc.stdout,proc.stderr):
                    if stream is not None:stream.close()
            for stream in streams:stream.close()
            m.c.save(out/'processes.json',dict(elapsed_seconds=time.monotonic()-started,
                server=dict(command=argv,exit_code=server.returncode,source_sha256=m.c.sha(self.source),image_sha256=m.c.sha(self.binary)),
                launchd=dict(command=[str(launch_binary),mode],exit_code=launch.returncode,image_sha256=m.c.sha(launch_binary))))
            m.c.save(out/'results.json',values)

    def test_actual_three_observers_and_fresh_join(self):
        self.coordinated()

    def test_actual_partial_scan_and_failed_reader_detach_stay_unproved(self):
        self.coordinated('unreadable')
        self.coordinated(injection='reader_detach_failure')


class CandidateMarkerTests(unittest.TestCase):
    zombie = dict(pid=123, start='456', state='Z', comm='darlingserver', argv=[])

    def test_run5_literal_pin_and_exact_candidate_lifetime_guard(self):
        self.assertIn((m.ROOT / 'artifacts/group-reply-r3/run3/candidate-owner.stdout',
            '1c3e0e1383e7d51e4d147349d3877adcac064d26232791c328c2b631c1a74fd4'), m.CANDIDATE_MARKER_RECEIPTS)
        self.assertIn((m.ROOT / 'artifacts/group-reply-r5/run5/candidate-owner.stdout',
            '270c9bc413f7545f4692b3e6d5d9cb8161e9cdb653b899452d52bd0f547b5e0e'), m.CANDIDATE_MARKER_RECEIPTS)
        zombie = dict(self.zombie, pid=4002, start='739228')
        for start in ('739228', '739229'):
            with self.subTest(start=start), marker_controller(raw=b'4002\n',
                    censuses=([dict(zombie, start=start)], [dict(zombie, start=start)]),
                    priors=({'pid': 1674, 'start': '272784'}, {'pid': 4002, 'start': '739228'})) as f:
                if start == '739228':
                    f['invoke']()
                    self.assertEqual(f['clear'].call_args.args[3]['start'], '739228')
                else:
                    with self.assertRaisesRegex(ValueError, 'PID exists'):
                        f['invoke']()
                    self.preserved(f, b'4002\n')

    def test_run6_literal_pin_preserves_history_and_refuses_pid_reuse(self):
        self.assertEqual(len(m.CANDIDATE_MARKER_RECEIPTS), 11)
        self.assertIn((m.ROOT / 'artifacts/group-reply-r6/run6/candidate-owner.stdout',
            '93a238377067b2f30944b5d77568e46055d1788d678f133c01517710b983f3fb'), m.CANDIDATE_MARKER_RECEIPTS)
        for start in ('1228548', '1228549'):
            zombie = dict(self.zombie, pid=5907, start=start)
            with self.subTest(start=start), marker_controller(raw=b'5907\n',
                    censuses=([zombie], [zombie]), priors=({'pid': 4002, 'start': '739228'},
                    {'pid': 5907, 'start': '1228548'})) as f:
                if start == '1228548':
                    f['invoke']()
                    self.assertEqual(f['clear'].call_args.args[3]['start'], '1228548')
                else:
                    with self.assertRaisesRegex(ValueError, 'PID exists'):
                        f['invoke']()
                    self.preserved(f, b'5907\n')

    def test_run8_literal_pin_and_owner_pid_reuse(self):
        self.assertIn((m.ROOT / 'artifacts/group-reply-r8/run8/candidate-owner.stdout',
            'f6b628b60776010e8fb6a9ed82c1ea4453aed7c66af9b4f5da99e3ba3bcb0b17'), m.CANDIDATE_MARKER_RECEIPTS)
        for start in ('2042794','2042795'):
            zombie=dict(self.zombie,pid=10114,start=start)
            with self.subTest(start=start), marker_controller(raw=b'10114\n',
                    censuses=([zombie],[zombie]),priors=({'pid':10114,'start':'2042794'},)) as f:
                if start=='2042794':
                    f['invoke']()
                    self.assertEqual(f['clear'].call_args.args[3]['start'],'2042794')
                else:
                    with self.assertRaisesRegex(ValueError,'PID exists'):f['invoke']()
                    self.preserved(f,b'10114\n')

    def preserved(self, fixture, raw=b'123\n'):
        self.assertEqual(fixture['marker'].read_bytes(), raw)
        self.assertFalse((fixture['output'] / 'candidate-init.pid').exists())
        fixture['original'].assert_not_called()

    def test_absent_pid_archives_raw_bytes_without_reading_irrelevant_history(self):
        raw = b' \t123\n'
        with marker_controller(raw=raw, priors=({},)) as f:
            f['pins'][0][0].write_bytes(b'changed irrelevant receipt')
            before = f['marker'].stat()
            f['invoke']()
            self.assertEqual((f['output'] / 'candidate-init.pid').read_bytes(), raw)
            self.assertEqual((f['output'] / 'candidate-marker.raw').read_bytes(), raw)
            recorded = json.loads((f['output'] / 'candidate-marker-preflight.json').read_text())
            self.assertEqual(recorded['marker']['identity']['ino'], before.st_ino)
            self.assertEqual(recorded['marker']['identity']['dev'], before.st_dev)
            self.assertEqual(recorded['census'], [])
            self.assertEqual(f['census'].call_count, 2)
            self.assertIsNone(f['clear'].call_args.args[3])
            self.assertFalse((f['output'] / 'candidate-marker-lifetime.json').exists())
            f['run'].assert_not_called(); f['original'].assert_not_called()

    def test_actual_measure_reaches_candidate_start_after_archival_without_original_launch(self):
        with marker_controller() as f:
            calls = []
            def run(label, command, *args, **kwargs):
                calls.append(label)
                if label == 'archive-candidate-marker':
                    self.assertIn('--container-action', command)
                    self.assertIn(m.SELF, command)
                    m.c.container_action('archive-marker', 'candidate')
                if label == 'candidate-start':
                    self.assertFalse(f['marker'].exists())
                    self.assertEqual((f['output'] / 'candidate-init.pid').read_bytes(), b'123\n')
                    raise RuntimeError('authored candidate startup boundary')
                self.assertNotEqual(label, 'original-run')
                return dict(exit_code=0)
            f['run'].side_effect = run
            with m.lifecycle(arguments(f['output'])):
                with self.assertRaisesRegex(RuntimeError, 'authored candidate startup boundary'):
                    m.c.measure()
            self.assertIn('candidate-start', calls)
            self.assertLess(calls.index('archive-candidate-marker'), calls.index('candidate-start'))
            self.assertIn('disk-floor-candidate-start', calls)
            f['original'].assert_not_called()

    def test_newer_pinned_candidate_zombie_matches_independent_receipt(self):
        with marker_controller(censuses=([self.zombie], [self.zombie]),
                               priors=({'pid': 3514, 'start': '1677376'}, {})) as f:
            f['invoke']()
            proof = json.loads((f['output'] / 'candidate-marker-lifetime.json').read_text())
            self.assertEqual(len(proof['matches']), 1)
            self.assertEqual(proof['matches'][0]['path'], str(f['pins'][1][0]))
            self.assertEqual([(p['path'], p['sha256']) for p in proof['receipts']],
                             [(str(p), pin) for p, pin in f['pins']])
            self.assertEqual(f['clear'].call_args.args[3]['state'], 'S')
            self.assertEqual((f['output'] / 'candidate-init.pid').read_bytes(), b'123\n')

    def test_present_reused_live_unrelated_or_ambiguous_census_refuses(self):
        cases = ([dict(self.zombie, start='457')], [dict(self.zombie, state='S')],
                 [dict(self.zombie, comm='unrelated')], [self.zombie, self.zombie])
        for current in cases:
            with self.subTest(current=current), marker_controller(censuses=(current,), priors=({},)) as f:
                with self.assertRaisesRegex(ValueError, 'PID exists'):
                    f['invoke']()
                self.preserved(f)
                f['clear'].assert_not_called()

    def test_present_pid_requires_unique_matching_prior_not_current_census(self):
        for prior in ((), ({'pid': 999},), ({'argv': ['darlingserver', '/unrelated']},),
                      ({'comm': 'unrelated'},), ({'start': ''},), ({}, {})):
            with self.subTest(prior=prior), marker_controller(censuses=([self.zombie],), priors=prior) as f:
                with self.assertRaisesRegex(ValueError, 'unique pinned lifetime'):
                    f['invoke']()
                self.preserved(f)
                f['clear'].assert_not_called()

    def test_missing_changed_and_malformed_pinned_receipts_refuse_and_retain_hashes(self):
        for kind in ('missing', 'changed', 'malformed', 'not-passed', 'wrong-role'):
            with self.subTest(kind=kind), marker_controller(censuses=([self.zombie],), priors=({},)) as f:
                receipt, pin = f['pins'][0]
                if kind == 'missing':
                    receipt.unlink()
                elif kind == 'changed':
                    receipt.write_bytes(receipt.read_bytes() + b'\n')
                else:
                    if kind == 'malformed':
                        receipt.write_bytes(b'not JSON')
                    else:
                        value = json.loads(receipt.read_text())
                        value['passed' if kind == 'not-passed' else 'role'] = False if kind == 'not-passed' else 'accepted'
                        m.c.save(receipt, value)
                    m.CANDIDATE_MARKER_RECEIPTS = ((receipt, m.c.sha(receipt)),)
                with self.assertRaises(ValueError):
                    f['invoke']()
                self.preserved(f)
                proof = json.loads((f['output'] / 'candidate-marker-lifetime.json').read_text())
                self.assertEqual(proof['receipts'][0]['sha256'], None if kind == 'missing' else m.c.sha(receipt))

    def test_pid_appearing_or_reused_in_final_census_still_refuses(self):
        for initial, final, prior in (([], [self.zombie], ()),
                ([], [dict(self.zombie, state='S')], ({},)),
                ([self.zombie], [dict(self.zombie, start='457')], ({},)),
                ([self.zombie], [dict(self.zombie, state='S')], ({},)),
                ([self.zombie], [dict(self.zombie, comm='unrelated')], ({},))):
            with self.subTest(initial=initial, final=final), marker_controller(
                    censuses=(initial, final), priors=prior) as f:
                with self.assertRaisesRegex(ValueError, 'PID exists'):
                    f['invoke']()
                self.preserved(f)
                self.assertEqual(f['clear'].call_count, 1)

    def test_marker_changes_before_shared_clear_preserve_new_bytes_and_original_evidence(self):
        for kind in ('contents', 'identity', 'missing', 'symlink', 'appeared'):
            raw = None if kind == 'appeared' else b'123\n'
            with self.subTest(kind=kind), marker_controller(raw=raw) as f:
                count = 0
                def census():
                    nonlocal count
                    count += 1
                    if count == 2:
                        if kind == 'identity':
                            f['marker'].rename(f['root'] / 'old-marker')
                            f['marker'].write_bytes(b'123\n')
                        elif kind == 'missing':
                            f['marker'].unlink()
                        elif kind == 'symlink':
                            target = f['root'] / 'target'; target.write_bytes(b'999\n')
                            f['marker'].unlink(); f['marker'].symlink_to(target)
                        else:
                            f['marker'].write_bytes(b'999\n')
                    return []
                f['census'].side_effect = census
                with self.assertRaisesRegex(ValueError, 'marker changed'):
                    f['invoke']()
                f['clear'].assert_not_called()
                self.assertFalse((f['output'] / 'candidate-init.pid').exists())
                if kind != 'missing':
                    self.assertEqual(f['marker'].read_bytes(), b'123\n' if kind == 'identity' else b'999\n')
                if raw is not None:
                    self.assertEqual((f['output'] / 'candidate-marker.raw').read_bytes(), raw)

    def test_missing_malformed_and_nonregular_markers_retain_truthful_evidence(self):
        with marker_controller(raw=None) as f:
            f['invoke']()
            self.assertTrue(json.loads(f['stdout'].getvalue())['absent'])
            self.assertIsNone(json.loads((f['output'] / 'candidate-marker-preflight.json').read_text())['marker']['identity'])
        for raw in (b'', b'abc\n', b'123\xff', b'-123', b'123\x00'):
            with self.subTest(raw=raw), marker_controller(raw=raw) as f:
                with self.assertRaisesRegex(ValueError, 'malformed init marker'):
                    f['invoke']()
                self.preserved(f, raw)
                self.assertEqual((f['output'] / 'candidate-marker.raw').read_bytes(), raw)
        for kind in ('directory', 'symlink', 'dangling', 'fifo'):
            with self.subTest(kind=kind), marker_controller(raw=None) as f:
                if kind == 'directory':
                    f['marker'].mkdir()
                elif kind == 'fifo':
                    os.mkfifo(f['marker'])
                else:
                    target = f['root'] / 'target'
                    if kind == 'symlink':
                        target.write_bytes(b'123\n')
                    f['marker'].symlink_to(target)
                before = f['marker'].lstat()
                with self.assertRaisesRegex(ValueError, 'not regular'):
                    f['invoke']()
                self.assertEqual(f['marker'].lstat(), before)
                f['clear'].assert_not_called()
                recorded = json.loads((f['output'] / 'candidate-marker-preflight.json').read_text())
                self.assertEqual(recorded['marker']['identity']['mode'], before.st_mode)
                self.assertIsNone(recorded['marker']['raw_hex'])

    def test_selected_marker_evidence_and_archive_are_exclusive(self):
        for name in ('candidate-marker-preflight.json', 'candidate-marker.raw',
                     'candidate-marker-lifetime.json', 'candidate-init.pid'):
            with self.subTest(name=name), marker_controller() as f:
                occupied = f['output'] / name; occupied.write_bytes(b'preserve previous evidence')
                with self.assertRaisesRegex(ValueError, 'occupied'):
                    f['invoke']()
                self.assertEqual(f['marker'].read_bytes(), b'123\n')
                f['clear'].assert_not_called()
                self.assertEqual(occupied.read_bytes(), b'preserve previous evidence')


class ClockIsolationTests(unittest.TestCase):
    def test_authored_captures_ignore_host_uptime_in_both_orders(self):
        cases = (
            (RoutingTests, 'test_existing_original_body_runs_through_application_views_and_natural_handshake'),
            (ExitedLaunchdCleanupTests, 'test_absence_without_complete_matching_history_refuses'),
            (DestinationCleanupTests, 'test_owner_reuse_tracing_namespace_image_and_prefix_fail_closed'),
            (DestinationLifecycleTests, 'test_controller_completion_flag_does_not_change_joined_detach_evidence'),
        )
        # A fractional host time also exposes rounding in (start + 600) - start.
        for uptime in (500.1, 5000.1):
            for order in (cases, cases[::-1]):
                with self.subTest(uptime=uptime, order=order), \
                        patch.object(m.time, 'monotonic', return_value=uptime):
                    result = unittest.TestResult()
                    unittest.TestSuite(cls(name) for cls, name in order).run(result)
                    self.assertEqual(result.errors, [])
                    self.assertEqual(result.failures, [])
                    self.assertEqual(m.time.monotonic(), uptime)

    def test_future_authored_readiness_still_refuses(self):
        with scope() as (_, output):
            output.mkdir(parents=True)
            clock = AuthoredClock()
            capture_readiness(output, clock)
            with patch.object(m.time, 'monotonic', return_value=clock.now - 1):
                with self.assertRaisesRegex(ValueError, 'readiness differs'):
                    m.capture_readiness(output, 7)


class ExecuteTests(unittest.TestCase):
    def test_attempt_parent_is_reserved_exclusively_before_owner_calls(self):
        with scope() as (root, old):
            output = root / 'artifacts/group-reply-r2/run2'
            mkdir = Path.mkdir
            def compete(path, *args, **kwargs):
                if path == output.parent:
                    mkdir(path, parents=True)
                    (path / 'other-attempt').write_bytes(b'occupied during selection')
                return mkdir(path, *args, **kwargs)
            with patch.object(Path, 'mkdir', compete), patch.object(m.c, 'run') as owner:
                with self.assertRaises(FileExistsError):
                    m.execute(arguments(output))
            owner.assert_not_called()
            self.assertFalse(output.exists())
            self.assertEqual((output.parent / 'other-attempt').read_bytes(), b'occupied during selection')

    def test_run2_real_lifecycle_measure_and_independent_closing_preserve_run1(self):
        with scope() as (root, old):
            old.mkdir(parents=True)
            (old / 'launchd-armed').touch()
            (old / 'observer-required.json').write_text('{}')
            (old / 'observer-finished.json').write_text('{}')
            (old / 'lsd-identity.json').write_text('{}')
            (old / 'observer-detach-validation.json').write_text('{"validated": false}')
            (old / 'prelaunch-refusal').write_bytes(b'run1\x00original refusal\xff')
            previous_closing = root / 'artifacts/independent-closing'
            previous_closing.mkdir()
            (previous_closing / 'owner.json').write_bytes(b'previous independent check')
            preserved = {p: p.read_bytes() for p in (root / 'artifacts').rglob('*') if p.is_file()}
            output = root / 'artifacts/group-reply-r2/run2'
            closing = output.parent / 'independent-closing'
            args = arguments(output)
            backend = root / 'backend'
            power = backend / 'bootstrap-lsd-user-container-20261028-r1/power.sock'
            power.parent.mkdir(parents=True)
            bridge = dict(pid=12345, start='6789', argv=[
                str(backend / 'native-iokit-power-v68-provider-r1/production/iokit_power_bridge'),
                '--socket', str(power)])
            calls = []
            def run(label, command, *positional, **keywords):
                calls.append((label, command, m.c.OUT))
                self.assertIn(m.c.OUT, (output, closing))
                self.assertNotIn(str(old), command)
                result = dict(exit_code=0)
                with (m.c.OUT / (label + '.json')).open('x') as stream:
                    json.dump(result, stream)
                if label == 'group-observation-command':
                    (output / 'launchd-armed').touch()
                    m.c.save(output / 'observer-required.json', {})
                    m.c.save(output / 'observer-finished.json', {})
                    m.c.save(output / 'lsd-identity.json', {})
                    m.c.save(output / 'observer-detach-validation.json', dict(validated=True, tracer_pid=0))
                    m.c.save(output / 'group-exchange.json', {})
                return result
            def state(role):
                return dict(names=dict(prefix=str(m.PREFIX if role == 'candidate' else backend / 'bootstrap-r45-prefix')))
            def start(role, label):
                m.c.run(label + '-startup', ['python3', '/workspace/tools/start_bootstrap_native.py'])
            before = m.c.OUT, m.r.OUT, m.c.run
            with socket.socket(socket.AF_UNIX) as sock:
                sock.bind(str(power))
                with patch.object(m.c, 'run', side_effect=run), patch.object(m.c, 'owned_state', side_effect=state), \
                        patch.object(m.c, 'start', side_effect=start), patch.object(m.c, 'census', return_value=[bridge]), \
                        patch.object(m.r, 'DATA', backend), lifecycle(args):
                    with patch.object(m.c, 'sha', return_value='ad2695dfb6b9640fbb45cbadf453a3b1f1d4a01d85c48986ec25281f886466e0'):
                        m.execute(args)
            self.assertEqual((m.c.OUT, m.r.OUT, m.c.run), before)
            self.assertEqual({p: p.read_bytes() for p in preserved}, preserved)
            labels = [label for label, _, _ in calls]
            for label in ('stage-runtime-command', 'install-candidate', 'archive-candidate-marker',
                          'group-observation-command', 'group-image-preflight-command',
                          'group-log-cursors-command', 'original-run', 'group-log-deltas-command',
                          'restore-accepted-files', 'owner-restored', 'reverse-runtime-command', 'final-settled'):
                command, destination = next((cmd, out) for name, cmd, out in calls if name == label)
                self.assertEqual(destination, output)
                self.assertEqual(command.count('--output'), 1)
                self.assertEqual(command[command.index('--output') + 1], str(output))
                self.assertIn(m.SELF if command[:len(m.c.DOCKER)] == m.c.DOCKER else
                              str(m.c.ROOT / 'tools/measure_bootstrap_group_reply.py'), command)
                self.assertEqual(command[command.index('--sequence') + 1], '7')
                self.assertEqual(command[command.index('--qualification') + 1],
                                 '/owner.json' if command[:len(m.c.DOCKER)] == m.c.DOCKER else '/host.json')
            final = next(cmd for label, cmd, _ in calls if label == 'final-settled')
            self.assertIn('--verify-restored', final)
            original = next(cmd for label, cmd, _ in calls if label == 'original-run')
            self.assertIn('--parent-start-observation', original)
            self.assertIn('--container-result', original)
            self.assertEqual(original[original.index('--post-helper-seconds') + 1], '90')
            for label in ('owner', 'mach', 'owner-closing'):
                command, destination = next((cmd, out) for name, cmd, out in calls if name == label)
                self.assertEqual(destination, closing)
                if label != 'mach':
                    self.assertEqual(command[command.index('--output') + 1], str(closing))
            self.assertTrue((closing / 'bridge.json').exists())
            self.assertFalse(json.loads((output / 'group-controller-closure.json').read_text())['observer_alive'])
            with patch.object(m.c, 'run') as owner, self.assertRaisesRegex(ValueError, 'occupied'):
                m.execute(args)
            owner.assert_not_called()

    def test_owner_refusal_and_capture_failure_still_reverse_settle_and_independently_close(self):
        for failure in ('stage-runtime-command', 'measure', 'capture', None):
            with self.subTest(failure=failure), scope() as (root, output):
                calls = []
                def run(label, command, *args, **kwargs):
                    calls.append(label)
                    if label == failure or (failure == 'capture' and label == 'group-observation-command'):
                        raise RuntimeError('fixture ' + label)
                    if label == 'group-observation-command':
                        m.c.save(output / 'group-exchange.json', {})
                    return dict(exit_code=0)
                def measure():
                    calls.append('measure')
                    (output / 'observer-stop-request.json').write_text('original owner timestamp')
                    if failure == 'measure': raise RuntimeError('fixture measure')
                    m.c.save(output / 'original-run.json', dict(exit_code=0))
                with patch.object(m.c, 'run', side_effect=run), patch.object(m.c, 'measure', side_effect=measure), \
                        patch.object(m.r, 'independent', side_effect=lambda: calls.append('independent')):
                    if failure:
                        with self.assertRaises((RuntimeError, ValueError)): m.execute(arguments())
                    else:
                        m.execute(arguments())
                    with self.assertRaisesRegex(ValueError, 'occupied'):
                        m.execute(arguments())
                self.assertEqual(calls[-2:], ['final-settled', 'independent'])
                self.assertEqual('reverse-runtime-command' in calls, failure != 'stage-runtime-command')
                closure = json.loads((output / 'group-controller-closure.json').read_text())
                self.assertFalse(closure['observer_alive'])
                self.assertEqual(bool(closure['errors']), failure == 'capture')
                if failure != 'stage-runtime-command':
                    self.assertEqual((output / 'observer-stop-request.json').read_text(), 'original owner timestamp')

    def test_execute_keeps_inherited_restoration_on_candidate_install_refusal(self):
        # Execute the existing measure() body with authored owner states and a
        # failed install boundary; exercise its real restoration finally block.
        with scope() as (root, output):
            output.mkdir(parents=True)
            calls = []
            def run(label, command, *args, **kwargs):
                calls.append(label)
                if label == 'install-candidate': raise RuntimeError('synthetic install refusal')
                return dict(exit_code=0, stdout='strict-pass.stdout')
            def state(role): return dict(names=dict(prefix='/fixture/' + role))
            with patch.object(m.c, 'run', side_effect=run), patch.object(m.c, 'owned_state', side_effect=state), \
                    patch.object(m.c, 'OUT', output), patch.object(m.c, 'start') as start:
                with self.assertRaisesRegex(RuntimeError, 'install refusal'): m.c.measure()
                start.assert_called_once_with('accepted', 'restored')
            self.assertEqual(calls[-4:], ['stop-candidate', 'restore-accepted-files',
                                         'archive-accepted-stopped-marker', 'owner-restored'])


if __name__ == '__main__':
    unittest.main()
