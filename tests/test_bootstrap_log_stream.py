"""Qualify the stream observer and preserve the shipped diagnosticd job."""
import hashlib
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

from tools import measure_bootstrap_log_stream as controller
from tools.prepare_simulator_bootstrap import regenerate_log_stream_service, TOOL_MARKER
from tests import test_bootstrap_diagnostic_mode as previous


class LogStreamTests(unittest.TestCase):
    def test_record_keeps_nested_regeneration_in_its_command(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp, patch.object(controller, 'ROOT', Path(tmp)), \
                patch.object(controller.sys, 'argv', ['tool', '--record', 'regen', 'docker', '--regenerate']), \
                patch.object(controller, 'record', return_value=SimpleNamespace(returncode=7)) as record, \
                patch.object(controller, 'regenerate') as regenerate:
            self.assertEqual(controller.main(), 7)
            self.assertEqual(record.call_args.args[2], ['docker', '--regenerate'])
            regenerate.assert_not_called()

    def test_original_diagnosticd_retains_demand_launch_and_mach_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output, runtime = root/'old', root/'new', root/'runtime'
            source.mkdir()
            jobs = runtime/'System/Library/LaunchDaemons'
            jobs.mkdir(parents=True)
            job = dict(Label='com.apple.diagnosticd', Program='/usr/libexec/diagnosticd',
                       MachServices={'com.apple.diagnosticd': True}, EnableTransactions=True,
                       EnablePressuredExit=True, LimitLoadToSessionType='System',
                       POSIXSpawnType='Interactive', EnvironmentVariables={
                           '__CF_USER_TEXT_ENCODING': '0x0:0:0', '__CFPREFERENCES_AVOID_DAEMON': '1'})
            original = plistlib.dumps(job)
            path = jobs/'com.apple.diagnosticd.plist'
            path.write_bytes(original)
            env = json.dumps({'HOME': '/data', 'OS_ACTIVITY_DT_MODE': 'YES'}).encode()
            (source/'environment.json').write_bytes(env)
            (source/'manifest.json').write_text(json.dumps(dict(tool=TOOL_MARKER,
                prefix='/prefix', runtime_root=str(runtime), darwin_runtime_root='/overlay',
                source_files=[], receiving_selection={'labels': ['com.apple.lsd']},
                generated_files={'environment.json': hashlib.sha256(env).hexdigest()})))
            manifest = regenerate_log_stream_service(source, output, '/prefix', '/logs')
            actual = plistlib.loads((output/'jobs/com.apple.diagnosticd.plist').read_bytes())
            environment = actual.pop('EnvironmentVariables')
            self.assertEqual(environment, dict(job['EnvironmentVariables'], HOME='/data',
                ACTIVITY_LOG_STDERR='1', OBJC_PRINT_EXCEPTIONS='YES', OBJC_PRINT_EXCEPTION_THROW='YES'))
            expected = {k: v for k, v in job.items() if k not in ('EnvironmentVariables', 'Program')}
            self.assertEqual(actual, dict(expected, Program='/overlay/usr/libexec/diagnosticd',
                RootedSimulatorPath=True, StandardOutPath='/logs/com.apple.diagnosticd.stdout.log',
                StandardErrorPath='/logs/com.apple.diagnosticd.stderr.log'))
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(manifest['source_files'][0]['sha256'], hashlib.sha256(original).hexdigest())
            self.assertEqual(manifest['receiving_selection']['labels'], ['com.apple.lsd', 'com.apple.diagnosticd'])
            self.assertEqual(sorted(p.name for p in (output/'jobs').iterdir()), ['com.apple.diagnosticd.plist'])

    def test_new_sites_are_once_only_within_hardware_limit(self):
        cfg = controller.configuration(dict(pid=1, start='2'))
        stages = cfg['stages']
        self.assertEqual(stages['stream_decision']['vm'], 0x14bc6)
        self.assertTrue(stages['stream_decision']['once'])
        self.assertEqual(stages['registration_entry']['static_add'], ['prewarm', 'stream_decision'])
        self.assertLessEqual(len(cfg['initial'])-1+len(stages['registration_entry']['static_add']), 4)
        self.assertFalse(stages['registration_return']['finish'])
        self.assertEqual(cfg['profile_seconds'], 1200)

    def test_synthetic_signals_breakpoint_fault_periodic_and_detach(self):
        with patch.object(previous, 'controller', controller), patch.object(previous, 'render', controller.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault',
                           'test_cancellation_before_discovery_records_lsd_without_attaching'):
                with self.subTest(method=method):
                    getattr(previous.DiagnosticModeTests(), method)()

    def test_daemon_census_requires_exact_original_executable_and_xpc(self):
        processes = [dict(pid=i, start=str(i), comm='mldr', state='S') for i in range(1, 5)]
        def maps(pid):
            if pid == 4: raise FileNotFoundError()
            name = 'diagnosticd' if pid == 1 else 'diagnosticd_helper' if pid == 2 else 'logd'
            rows = '1-2 r-xp 0 0:0 0 /RuntimeRoot/usr/libexec/'+name+'\n'
            if pid < 3: rows += '2-3 r-xp 0 0:0 0 /RuntimeRoot/usr/lib/system/libxpc.dylib\n'
            return rows
        rows = controller.daemon_rows(processes, maps)
        self.assertEqual([(r['name'], r['process']['pid']) for r in rows], [('diagnosticd', 1)])

    def test_log_deltas_exclude_prior_lifecycles_and_reject_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            logs = root/'logs'; logs.mkdir()
            log = logs/'com.apple.lsd.stderr.log'
            log.write_bytes(b'prior\n')
            cursors = controller.log_cursors(logs)
            log.write_bytes(b'prior\nnew\n')
            rows = controller.retain_log_deltas(logs, cursors, root/'output')
            self.assertEqual((root/'output'/log.name).read_bytes(), b'new\n')
            self.assertEqual(rows[0]['offset'], 6)
            log.write_bytes(b'')
            with self.assertRaisesRegex(ValueError, 'shrank'):
                controller.retain_log_deltas(logs, cursors, root/'refused')


if __name__ == '__main__':
    unittest.main()
