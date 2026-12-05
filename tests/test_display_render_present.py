"""Display render-path recording and allocator byte-level controls."""
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import tempfile
import unittest
from unittest.mock import patch

from tools import measure_display_render_present as measurement


class DisplayRenderPresentTests(unittest.TestCase):
    def test_launch_helpers_verify_selected_snapshot_and_reject_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            helper = root / 'helper'
            helper.mkdir()
            for name in ('bootstrap-host-rendezvous', 'bootstrap-numeric-exec'):
                (helper / name).write_bytes(name.encode())
            snapshot = {'files': {p.name: measurement.digest(p) for p in helper.iterdir()}}
            measurement.save(helper / 'snapshot.json', snapshot)
            measurement.save(root / 'manifest.json', {'launch_helper_snapshot': {
                'path': str(helper), 'sha256': measurement.digest(helper / 'snapshot.json')}})
            for path in helper.iterdir():
                path.chmod(0o444)
            helper.chmod(0o555)
            selected = measurement.lifecycle.launch_helpers(root)
            self.assertEqual(selected, tuple('/Volumes/SystemRoot' + str(helper / n)
                for n in ('bootstrap-host-rendezvous', 'bootstrap-numeric-exec')))
            (helper / 'bootstrap-numeric-exec').chmod(0o644)
            (helper / 'bootstrap-numeric-exec').write_bytes(b'changed')
            with self.assertRaises((ValueError, AssertionError, SystemExit)):
                measurement.lifecycle.launch_helpers(root)
            helper.chmod(0o755)

    def test_restore_reaches_mldr_when_candidate_omits_provenance(self):
        accepted = {'files': {
            'host-launchd-provenance.json': {'snapshot': '/accepted/provenance'},
            'mldr': {'snapshot': '/accepted/mldr'},
            'mldr-provenance.json': {'snapshot': '/accepted/mldr-provenance'},
        }}
        report = {'files': {'mldr': {'installed_path': '/runtime/mldr'}}}
        with patch.object(measurement.lifecycle, 'command') as command:
            measurement.lifecycle.restore_accepted_providers(report, accepted)
        self.assertEqual(command.call_args_list[0].args, ('restore-mldr',
            ['docker', 'cp', '/accepted/mldr', 'xsim-display:/runtime/mldr']))
        self.assertEqual(command.call_args_list[1].args, ('restore-mode-mldr',
            measurement.lifecycle.D + ['chmod', '555', '/runtime/mldr']))

    def test_restore_rejects_missing_runtime_payload(self):
        with self.assertRaises(KeyError):
            measurement.lifecycle.restore_accepted_providers({'files': {}},
                {'files': {'mldr': {'snapshot': '/accepted/mldr'}}})

    def test_passive_followup_waits_one_hour_after_migration_milestone(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'ui-logs').mkdir()
            (root / 'ui-logs/com.apple.SpringBoard.stderr.log').write_text(
                '[SystemShell] checkIn(first): complete\n')
            clock = [0]
            def advance(_):
                self.assertFalse((root / 'finish').exists())
                clock[0] += 300
                if clock[0] == 600:
                    with (root / 'ui-logs/com.apple.SpringBoard.stderr.log').open('a') as log:
                        log.write('Milestone reached: FBSServiceMilestoneDataMigrationCompleted\n')
            with patch.object(measurement.time, 'monotonic', side_effect=lambda: clock[0]), \
                    patch.object(measurement.time, 'sleep', side_effect=advance), \
                    patch.object(measurement, 'passive_identities'), \
                    patch.object(measurement.shutil, 'disk_usage') as usage:
                usage.return_value.free = 100 * 1024 ** 3
                measurement.passive_observe(root, root / 'prefix')
            self.assertEqual(clock[0], 4200)
            self.assertEqual(json.loads((root / 'passive-progress.json').read_text())['reason'],
                             'migration-followup-complete')

    def test_passive_exit_uses_authenticated_lifetime_and_zombie_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proc = root / 'proc'
            task = proc / '123'
            task.mkdir(parents=True)
            measurement.save(root / 'candidate-installed.stdout',
                             dict(server=[dict(pid=123, starttime='456')]))
            for state, birth, expected in (('S', '456', None),
                    ('Z', '456', 'server-exited'), ('S', '457', 'server-exited')):
                fields = [state] + ['0'] * 19
                fields[19] = birth
                (task / 'stat').write_text('123 (server) ' + ' '.join(fields))
                self.assertEqual(measurement.passive_exit_reason(root, proc), expected)
            (root / 'candidate-installed.stdout').unlink()
            measurement.save(root / 'original-123-456.json', dict(pid=123,
                start_ticks='456', images={'/System/Library/CoreServices/SpringBoard.app/SpringBoard': 'hash'}))
            self.assertEqual(measurement.passive_exit_reason(root, proc), 'springboard-exited')

    def test_passive_identity_hashes_exact_executable_mapping_and_lifetime(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            proc = base / 'proc'
            task = proc / '123'
            task.mkdir(parents=True)
            fields = ['0'] * 20
            fields[19] = '456'
            (task / 'stat').write_text('123 (original) ' + ' '.join(fields))
            (task / 'cmdline').write_bytes(b'original\x00')
            seen = set()
            for path in ('/usr/libexec/backboardd', '/usr/libexec/lsd',
                         '/usr/libexec/runningboardd', '/usr/libexec/xpcproxy_sim',
                         '/Applications/Preferences.app/Preferences',
                         '/Applications/Spotlight.app/Spotlight'):
                with self.subTest(path=path):
                    (task / 'maps').write_text('1000-2000 r-xp 0000 0:0 1 ' + path + '\n')
                    image = task / 'root' / path.lstrip('/')
                    image.parent.mkdir(parents=True, exist_ok=True)
                    image.write_bytes(b'original-image')
                    measurement.passive_identities(base, seen, proc)
                    receipt = json.loads((base / 'original-123-456.json').read_text())
                    self.assertEqual(receipt['images'][path], hashlib.sha256(b'original-image').hexdigest())
                    self.assertEqual(seen, {('123', '456')})
            self.assertEqual(len(list((base / 'identity-history').glob('*.json'))), 5)

    def test_passive_scan_preserves_split_diagnostic_and_ignores_similar_logs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'server.log'
            reader = measurement.PassiveLines(path)
            self.assertEqual(reader.read(), [])
            path.write_bytes(b'normal\nXSIM_SEMAPHORE_WAIT_')
            self.assertEqual(reader.read(), [b'normal'])
            with path.open('ab') as stream:
                stream.write(b'RESULT_V90 raw=5 tid=22\n')
            lines = reader.read()
            self.assertEqual(measurement.passive_reason('server', lines[0]),
                'server-semaphore-diagnostic')
            self.assertEqual(reader.read(), [])
            self.assertIsNone(measurement.passive_reason('springboard',
                b'[SystemShell] checkIn(first): (waits for migration:YES)'))
            self.assertEqual(measurement.passive_reason('springboard',
                b'[SystemShell] checkIn(first): complete'), 'springboard-checkin-complete')

    def test_passive_deadline_and_disk_reserve_request_owned_cleanup(self):
        for free, seconds, reason in ((100 * 1024 ** 3, 0, 'observation-deadline'),
                                     (59 * 1024 ** 3, 10800, 'disk-floor-reserve')):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                with patch.object(measurement.shutil, 'disk_usage') as usage, \
                        patch.object(measurement, 'passive_identities'):
                    usage.return_value.free = free
                    measurement.passive_observe(root, root / 'prefix', seconds)
                self.assertTrue((root / 'finish').exists())
                self.assertTrue((root / 'observer-ready').exists())
                self.assertEqual(json.loads((root / 'passive-progress.json').read_text())['reason'], reason)

    def test_selected_paths_reach_container_observer_and_cleanup(self):
        with patch.object(measurement, 'ROOT', Path('/owned/output')), \
                patch.object(measurement, 'PREFIX', Path('/owned/prefix')), \
                patch.multiple(measurement.lifecycle, ROOT=None, PREFIX=None, D=None,
                    V85_MODE=False, V86_MODE=False, ENUMERATION_MODE=False,
                    DATAMIGRATION_MODE=False, MIGRATION_COMPLETE_MODE=False,
                    SERVICE_LABELS=()):
            measurement.select_lifecycle()
            self.assertEqual(measurement.lifecycle.ROOT, Path('/owned/output'))
            self.assertEqual(measurement.lifecycle.PREFIX, Path('/owned/prefix'))
            self.assertEqual(measurement.lifecycle.D[-3:], ['env',
                'XSIM_RENDER_OUTPUT=/owned/output', 'XSIM_RENDER_PREFIX=/owned/prefix'])

    def test_every_render_channel_interleaving_fits_four_hardware_slots(self):
        for role in ('springboard', 'backboardd'):
            cfg = measurement.configuration(dict(pid=1, start='2'), role)
            pending, seen = [frozenset(cfg['initial'])], set()
            while pending:
                active = pending.pop()
                if active in seen:
                    continue
                seen.add(active)
                self.assertLessEqual(len(active), 4, (role, active))
                for name in active:
                    spec = cfg['stages'][name]
                    following = set(active)
                    if spec.get('once', True):
                        following.remove(name)
                    following.difference_update(spec.get('remove', []))
                    following.update(spec.get('add', []))
                    following.update(spec.get('static_add', []))
                    choices = [None]
                    if name == 'client_send':
                        choices = ['client_wire', 'client_wire_debug']
                    elif name == 'sfb_added':
                        choices = ['sfb_present', 'sfb_add']
                    elif name == 'server_dispatch':
                        choices = ['register_begin', 'commit_receive']
                    for choice in choices:
                        pending.append(frozenset(following | ({choice} if choice else set())))
            self.assertGreaterEqual(len(seen), 4)

    def test_reused_engine_preserves_rt_trap_fault_and_bounded_detach(self):
        from tests import test_bootstrap_diagnostic_mode as signals
        with patch.object(signals, 'controller', measurement), patch.object(signals, 'render', measurement.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method):
                    getattr(signals.DiagnosticModeTests(), method)()

    def test_event_reader_preserves_split_records_without_recounting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'stream'
            reader = measurement.EventReader(path)
            self.assertEqual(reader.read(), [])
            path.write_bytes(b'noise\nXSIM_REGISTRATION_EVENT {"kind":"update_')
            self.assertEqual(reader.read(), [])
            with path.open('ab') as stream:
                stream.write(b'tick","unix_time":10}\n')
            self.assertEqual(reader.read(), [dict(kind='update_tick', unix_time=10)])
            self.assertEqual(reader.read(), [])

    def test_surface_hash_covers_pixels_including_stride_padding(self):
        raw = bytearray(8192)
        struct.pack_into('<6IQ4I', raw, 0, 0x53535358, 1, 2, 2, 16,
                         0x42475241, len(raw), 123, 4, 0, 4096)
        raw[4096:4128] = bytes(range(32))
        result = measurement.surface_metadata(raw)
        self.assertEqual(result['surface_id'], 123)
        self.assertEqual(result['seed'], 4)
        self.assertEqual(result['payload_sha256'], hashlib.sha256(bytes(range(32))).hexdigest())
        raw[4111] ^= 1
        self.assertNotEqual(measurement.surface_metadata(raw)['payload_sha256'], result['payload_sha256'])

    def test_surface_rejects_short_or_out_of_bounds_storage(self):
        for raw in (b'', bytes(4096)):
            with self.assertRaises(ValueError):
                measurement.surface_metadata(raw)
        raw = bytearray(8192)
        struct.pack_into('<6IQ4I', raw, 0, 0x53535358, 1, 1170, 2532, 4864,
                         0x42475241, len(raw), 123, 4, 0, 4096)
        with self.assertRaises(ValueError):
            measurement.surface_metadata(raw)

    def test_ended_capture_preserves_fault_cleanup_error_without_a_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'observe-springboard'
            output.mkdir()
            result = dict(pid=23, start_ticks='45', outcome='observer-error',
                error='no such process', cleanup_error='no such process',
                process_exit=dict(exit_code=None, unix_time=10),
                events=[dict(kind='fault_delivery', signal='SIGABRT')])
            (output / 'stdout').write_text('XSIM_REGISTRATION_RESULT ' + json.dumps(result) + '\n')
            measurement.save(output / 'result.json', dict(exit_code=0, finished_unix=11))
            measurement.save(root / 'observation-progress.json',
                dict(first_commit=None, total_counts={'springboard:fault_delivery': 1}, unix_time=11))
            ended = measurement.finish_observation(root)
            self.assertEqual(ended['status'], 'ended')
            self.assertFalse(ended['window_complete'])
            self.assertIsNone(ended['first_commit'])
            self.assertEqual(ended['roles']['springboard']['result']['cleanup_error'], 'no such process')
            self.assertEqual(ended['roles']['springboard']['control']['exit_code'], 0)
            self.assertEqual(ended['last_progress']['total_counts']['springboard:fault_delivery'], 1)
            self.assertIsNone(ended['roles']['backboardd']['result'])

    def test_dead_server_cleanup_requires_the_exact_owned_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for rows, live in (('', False),
                    ('42 darlingserver /owned/display-prefix-old 0 0\n', False),
                    ('42 darlingserver /owned/display-prefix 0 0\n', True)):
                def census(label, argv, **options):
                    self.assertFalse(options['check'])
                    (root / (label + '.stdout')).write_text(rows)
                with patch.object(measurement.lifecycle, 'ROOT', root), \
                        patch.object(measurement.lifecycle, 'PREFIX', Path('/owned/display-prefix')), \
                        patch.object(measurement.lifecycle, 'command', side_effect=census):
                    self.assertEqual(measurement.lifecycle.server_alive_for_cleanup(), live)

    def test_new_output_composition_preserves_prior_and_reuses_device(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            prior, output = base / 'prior', base / 'new'
            prior.mkdir()
            for name in ('device', 'ui-device', 'overlay'):
                (prior / name).mkdir()
            for name in ('installed-report.json', 'receiving.json'):
                (prior / name).write_text('{}')
            for name in ('configuration', 'ui-configuration'):
                config = prior / name
                (config / 'jobs').mkdir(parents=True)
                job = config / 'jobs/job.plist'
                job.write_bytes(plistlib.dumps(dict(StandardErrorPath=str(prior / 'logs/error'),
                    EnvironmentVariables=dict(HOME=str(prior / 'device/home'),
                        SIMULATOR_ROOT=str(prior / 'overlay')),
                    ProgramArguments=['env', 'SIMULATOR_ROOT=' + str(prior / 'overlay')])))
                measurement.save(config / 'environment.json', dict(
                    SIMULATOR_ROOT=str(prior / 'overlay'),
                    DYLD_ROOT_PATH=str(prior / 'overlay'),
                    SIMULATOR_RUNTIME_VERSION='26.5', SIMULATOR_RUNTIME_BUILD_VERSION='23F77'))
                measurement.save(config / 'manifest.json', dict(generated_files={
                    'jobs/job.plist': measurement.digest(job)}))
            before = {str(p.relative_to(prior)): p.read_bytes() for p in prior.rglob('*') if p.is_file()}
            measurement.prepare(output, prior)
            self.assertEqual(before, {str(p.relative_to(prior)): p.read_bytes() for p in prior.rglob('*') if p.is_file()})
            self.assertEqual((output / 'device').resolve(), prior / 'device')
            changed = plistlib.loads((output / 'configuration/jobs/job.plist').read_bytes())
            self.assertEqual(changed['StandardErrorPath'], str(output / 'logs/error'))
            self.assertEqual(changed['EnvironmentVariables']['SIMULATOR_ROOT'], str(prior / 'overlay'))
            self.assertEqual(changed['ProgramArguments'][1], 'SIMULATOR_ROOT=' + str(prior / 'overlay'))
            environment = json.loads((output / 'configuration/environment.json').read_text())
            self.assertEqual(environment['SIMULATOR_ROOT'], str(prior / 'overlay'))
            self.assertEqual(environment['DYLD_ROOT_PATH'], str(output / 'overlay'))
            self.assertEqual(environment['SIMULATOR_RUNTIME_VERSION'], '26.5')
            self.assertEqual(environment['SIMULATOR_RUNTIME_BUILD_VERSION'], '23F77')
            manifest = json.loads((output / 'configuration/manifest.json').read_text())
            self.assertEqual(manifest['generated_files']['jobs/job.plist'], measurement.digest(output / 'configuration/jobs/job.plist'))
            replay = base / 'replay'
            measurement.prepare(replay, output)
            replay_environment = json.loads((replay / 'configuration/environment.json').read_text())
            self.assertEqual(replay_environment['SIMULATOR_ROOT'], str(prior / 'overlay'))
            self.assertEqual(replay_environment['DYLD_ROOT_PATH'], str(replay / 'overlay'))

    def test_execute_passive_skips_duplicate_disk_floor_in_fast_shutdown(self):
        import os
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for fast_flag, expect_disk_floor in (('1', False), ('0', True)):
                recorded_calls = []

                def fake_recorded(label, argv, timeout=120, check=True):
                    recorded_calls.append((label, list(argv)))

                def fake_execute(observer_command=None):
                    measurement.lifecycle.command('load-parent', ['env', 'darling', 'shell', '/bin/launchctl'])

                with self.subTest(XSIM_FAST_SHUTDOWN=fast_flag), \
                        patch.dict(os.environ, {'XSIM_FAST_SHUTDOWN': fast_flag}, clear=False), \
                        patch.object(measurement, 'ROOT', root), \
                        patch.object(measurement, 'PREFIX', root / 'prefix'), \
                        patch.object(measurement, 'select_lifecycle'), \
                        patch.object(measurement.lifecycle, 'command', side_effect=fake_recorded), \
                        patch.object(measurement.lifecycle, 'execute', side_effect=fake_execute):
                    measurement.execute_passive()

                labels = [label for label, _argv in recorded_calls]
                if expect_disk_floor:
                    self.assertEqual(labels, ['load-parent-disk-floor', 'load-parent'])
                else:
                    self.assertEqual(labels, ['load-parent'])


if __name__ == '__main__':
    unittest.main()
