"""Offline qualification of the fresh owner route; no Docker or Apple process."""
import argparse
import contextlib
import copy
import json
from pathlib import Path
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


def arguments():
    return argparse.Namespace(qualification='/host.json', owner_qualification='/owner.json',
                              sequence=7, output=m.OUTPUT)


def preflight_files(output):
    m.c.save(output / 'fresh-original-preflight-details.json', dict(verified=True,
        dmg_sha256='e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29'))
    m.c.save(output / 'group-provider-details.json', dict(sha256=m.observer.PROVIDER_SHA,
        files={'darlingserver': m.observer.SERVER_SHA, 'libxsim_kernel_base_sim.dylib': m.observer.BASE_SHA,
               'libxsim_kernel_sim.dylib': m.observer.TOP_SHA}))


def qualification(path):
    """Authored launcher receipt for exercising its read-only refusal boundary."""
    started = time.time() - 1
    stdout, stderr = path.with_suffix('.stdout'), path.with_suffix('.stderr')
    stdout.write_text('')
    stderr.write_text('Ran 1 test in 0.010s\n\nOK\n')
    inputs = {group: {str(m.c.ROOT / name): m.c.sha(m.c.ROOT / name) for name in names}
              for group, names in dict(observers=m.OBSERVERS, dependencies=m.DEPENDENCIES, tests=m.TESTS).items()}
    value = dict(contract='suite-v1', completed=True, successful=True, inputs=inputs,
                 used_inputs=sorted(p for group in inputs.values() for p in group), tests_run=1,
                 failures=0, errors=0, skips=0, unexpected_successes=0, exit_code=0,
                 started_unix_time=started, finished_unix_time=started + .01, elapsed_seconds=.01,
                 command=[sys.executable, '-m', 'unittest', *[Path(p).stem for p in inputs['tests']]],
                 tooling=m.tooling())
    for name, stream in (('stdout', stdout), ('stderr', stderr)):
        value[name] = str(stream)
        value[name + '_sha256'] = m.c.sha(stream)
    m.c.save(path, value)
    return value


@contextlib.contextmanager
def lifecycle(args=None):
    manifest = dict(files={n: n for n in ('darlingserver', 'libxsim_kernel.dylib',
                     'libxsim_kernel_sim.dylib', 'libsystem_sim_kernel.dylib')})
    with patch.object(m.seeding.previous.prior.receiving, 'verify', return_value=manifest), \
            patch.object(m.c, 'sha', return_value='fixture-pin'):
        with m.lifecycle(args or arguments()):
            yield


class QualificationTests(unittest.TestCase):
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
        with scope() as (root, output):
            prefix = root / 'bvr89p'; prefix.mkdir(); (prefix / '.init.pid').write_text('123')
            receipt = root / 'artifacts/invocation6/run2/candidate-owner.stdout'
            receipt.parent.mkdir(parents=True)
            process = dict(pid=123, start='456', argv=['darlingserver', str(prefix)])
            m.c.save(receipt, dict(passed=True, role='candidate', server=[process]))
            with patch.object(m.seeding, 'ROOT', root), patch.object(m.r, 'candidate_marker_lifetime', return_value=None) as fallback:
                with patch.object(m.c, 'sha', return_value='160c5f7f50921c1ef60f5a145de4547222f454c3897caa0ebfdfde5097dacb65'):
                    self.assertEqual(m.marker_lifetime(output, m.PREPARED, prefix), process)
                    fallback.assert_not_called()
                    (prefix / '.init.pid').write_text('999')
                    self.assertIsNone(m.marker_lifetime(output, m.PREPARED, prefix))
                    fallback.assert_called_once()
                with self.assertRaisesRegex(ValueError, 'receipt changed'):
                    m.marker_lifetime(output, m.PREPARED, prefix)

    def test_real_main_dispatches_every_scoped_helper_without_historical_main(self):
        with scope() as (root, output):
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
                stack.enter_context(patch.object(m.logs, 'retain_log_deltas', return_value=[]))
                stack.enter_context(patch.object(Path, 'read_text', autospec=True, side_effect=lambda p, *a, **k:
                    json.dumps(dict(exception_logging=dict(log_directory='/fixture/logs'))) if p.name == 'manifest.json' else '{}'))
                for flag in ('--observe', '--preflight', '--original', '--verify-restored', '--logs-before', '--logs-after'):
                    m.main([flag, '--qualification', '/fresh', '--sequence', '7'])
                for operation in ('inspect', 'install', 'archive-marker', 'archive-accepted-stopped',
                                  'stage-runtime', 'reverse-runtime', 'live-runtime', 'reverse-live-runtime'):
                    m.main(['--container-action', operation, '--role', 'candidate', '--qualification', '/fresh'])
                closing = root / 'artifacts/independent-closing'; closing.mkdir()
                m.main(['--container-action', 'inspect', '--qualification', '/fresh', '--output', str(closing)])
                with self.assertRaisesRegex(ValueError, 'exclusive'):
                    m.main(['--container-action', 'inspect', '--role', 'candidate', '--qualification', '/fresh', '--output', str(closing)])
                capture.assert_called_once_with(output, 7, m.tooling()['gdb']['path'])
                preflight.assert_called_once_with(output)
                self.assertEqual(action.call_count, 9)
                original.assert_called_once(); settled.assert_called_once()

    def test_real_lifecycle_routes_children_deadlines_settling_and_restores_bindings(self):
        with scope() as (root, output):
            output.mkdir(parents=True)
            before = (m.c.run, m.c.original_run, m.c.container_action, m.c.OUT,
                      m.r.PREPARED, m.seeding.previous.PREFIX)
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
                              m.r.PREPARED, m.seeding.previous.PREFIX), before)

    def test_existing_original_body_runs_through_application_views_and_natural_handshake(self):
        with scope() as (root, output):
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
            (output / 'observer-required.json').write_text('{}')
            (output / 'observer-finished.json').write_text('{}')
            (output / 'launchd-armed').touch()
            seen = []
            def run(label, command, *args, **kwargs):
                seen.append((label, command))
                if label == 'genuine-request':
                    self.assertEqual(command[1], 'DPREFIX=' + str(prefix))
                    raise RuntimeError('authored natural-operation boundary')
                return dict(exit_code=0)
            with patch.object(m.c, 'run', side_effect=run), patch.object(m.c, 'owned_state', return_value=state), \
                    patch.object(m.c, 'observe_originals'), patch.object(m.bundle, 'analysis_view') as analysis, \
                    patch.object(m.seeding.previous, 'applications_view') as applications, lifecycle():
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
        with scope() as (root, output):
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


class ExecuteTests(unittest.TestCase):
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
