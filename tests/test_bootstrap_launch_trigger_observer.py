"""Original ABI expressions, phased hardware sites and same-invocation returns."""
from test_bootstrap_helper_authentication import AuthenticationFixture, W, sha
import json
import shutil
import signal
import subprocess
import launch_observer
from pathlib import Path
import importlib.util
from test_bootstrap_helper_authentication import PRELOOKUP


class PreparedEntryContractTests(__import__('unittest').TestCase):
    def test_entry_site_and_invocation_join_precede_existing_phases(self):
        path=PRELOOKUP.resolve()/'launch_observer.py'
        spec=importlib.util.spec_from_file_location('prepared_launch_renderer',path)
        renderer=importlib.util.module_from_spec(spec);spec.loader.exec_module(renderer)
        config=json.loads(path.with_name('launch-trigger-config.json').read_text())
        self.assertEqual(config['initial'],['spawn_entry'])
        self.assertEqual(config['stages']['spawn_entry']['vm'],0xdc5)
        self.assertEqual({config['stages'][n]['vm'] for n in config['stages'] if n not in ('spawn_entry','outer_spawn_return')},
                         {0xe0b,0xf16,0xf2b,0xfbe,0x108b,0x110c})
        config['request']={}
        script=renderer.render(config,source_root='/workspace')
        self.assertLess(script.index("prearm_guard(CONFIG,pid)"),script.index("for name in CONFIG['initial']: add(name)"))
        self.assertLess(script.index("for name in CONFIG['initial']: add(name)"),script.index("'armed.json'"))
        self.assertIn("saved['spawn_entry']['output_pid_address']",script)
        self.assertNotIn('gdb.BP_BREAKPOINT,',script)


class LaunchTriggerObserverTests(AuthenticationFixture):
    def observe(self, child, directory, mode, through_fault=False):
        original = json.loads((W / 'launch-trigger-config.json').read_text())
        proof = self.auth(child, directory)
        config = launch_observer.configure(original, proof, self.helper, sha(self.helper))
        config['images']['caller'] = dict(image=str(self.loader), sha256=sha(self.loader))
        config['release_path'] = str(directory / 'go')
        for role, symbol in [('bootstrap_lookup_return', 'fixture_lookup'),
                             ('fileport_stdout_return', 'fixture_stdout'),
                             ('fileport_stderr_return', 'fixture_stderr'),
                             ('bridge_spawn_return', 'fixture_bridge'),
                             ('mmap_return', 'fixture_mmap'),
                             ('mmap_error_return', 'fixture_mmap_error')]:
            config['stages'][role]['vm'] = self.symbols[symbol]
        if through_fault:
            config['stages']['outer_spawn_return']['finish'] = False
        return self.capture(child, directory, config, mode)

    def capture(self, child, directory, config, mode):
        script = directory / 'observer.gdb'
        script.write_text(launch_observer.render(config, source_root='/home/sal/dev/xsim-linux'))
        result = subprocess.run([shutil.which('gdb'), '-q', '-nx', '-batch', '-p',
                                 str(child.pid), '-x', str(script)], capture_output=True, text=True, timeout=20)
        (directory / 'gdb.stdout').write_text(result.stdout)
        (directory / 'gdb.stderr').write_text(result.stderr)
        (directory / 'gdb-invocation.json').write_text(json.dumps(dict(command=result.args, exit_code=result.returncode)))
        rows = [json.loads(line.removeprefix('XSIM_REGISTRATION_RESULT '))
                for line in result.stdout.splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')]
        self.assertEqual(len(rows), 1, result.stdout + result.stderr)
        record = rows[0]
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(record['error'], result.stdout + result.stderr)
        self.assertEqual(len(record['traps']), 1)
        self.assertTrue(record['scalar_reads'])
        self.assertTrue(all(r['width'] == r['requested'] == 4 for r in record['scalar_reads']))
        self.assertIn('detached', record['detach'].lower())
        self.assertEqual(record['fault_catchpoint_types'], [record['expected_fault_catchpoint_type']])
        self.assertTrue(all(n <= 4 for n in record['hardware_site_counts']))
        out, err = child.communicate(timeout=3)
        self.assertEqual(child.returncode, -signal.SIGSEGV)
        outer = {'default': (1, -1), 'raw1': (-1, -1), 'full': (0, 123),
                 'lookup': (1, -1), 'fileport': (5, -1), 'stderrfail': (6, -1), 'mmapfail': (12, -1)}
        expected = 'handled=2\n' if mode == 'boundary' else 'outer=%d pid=%d\nhandled=2\n' % outer[mode]
        self.assertEqual(out, expected)
        (directory / 'loader.stdout').write_text(out)
        (directory / 'loader.stderr').write_text(err)
        return record

    def test_exact_original_expressions_and_same_invocation_outer_return(self):
        expected = {
            'default': ['bootstrap_lookup_return', 'mmap_return', 'bridge_spawn_return', 'outer_spawn_return'],
            'raw1': ['bootstrap_lookup_return', 'mmap_return', 'bridge_spawn_return', 'outer_spawn_return'],
            'full': ['bootstrap_lookup_return', 'fileport_stdout_return', 'fileport_stderr_return', 'mmap_return', 'bridge_spawn_return', 'outer_spawn_return'],
            'lookup': ['bootstrap_lookup_return', 'outer_spawn_return'],
            'fileport': ['bootstrap_lookup_return', 'fileport_stdout_return', 'outer_spawn_return'],
            'stderrfail': ['bootstrap_lookup_return', 'fileport_stdout_return', 'fileport_stderr_return', 'outer_spawn_return'],
            'mmapfail': ['bootstrap_lookup_return', 'mmap_return', 'mmap_error_return', 'outer_spawn_return'],
        }
        results = {'default': 1, 'raw1': -1, 'full': 0, 'lookup': 1, 'fileport': 5, 'stderrfail': 6, 'mmapfail': 12}
        for mode, kinds in expected.items():
            with self.subTest(mode=mode):
                child, directory = self.start(mode)
                try:
                    record = self.observe(child, directory, mode)
                    self.assertEqual(record['outcome'], 'following-operation')
                    self.assertEqual([e['kind'] for e in record['events']], kinds)
                    events = {e['kind']: e for e in record['events']}
                    lookup = events['bootstrap_lookup_return']
                    self.assertEqual(lookup['endpoint'], 0 if mode == 'lookup' else 0x90203040)
                    self.assertEqual(lookup['executable'], '/original/launchctl')
                    self.assertEqual((lookup['stdout_fd'], lookup['stderr_fd']),
                                     (3, 4) if mode in ('full', 'stderrfail') else (3, -1) if mode == 'fileport' else (-1, -1))
                    outer = events['outer_spawn_return']
                    self.assertEqual(outer['result'], results[mode])
                    self.assertEqual(outer['output_pid'], 123 if mode == 'full' else -1)
                    self.assertEqual(outer['output_pid_address'], lookup['output_pid_address'])
                    self.assertEqual(outer['thread'], lookup['thread'])
                    self.assertEqual(outer['registers']['rsp'], lookup['registers']['rbp'] + 16)
                    self.assertTrue(any(v['role'] == 'outer_spawn_return' and str(self.loader) in v['mapping'] for v in record['validations']))
                    if 'bridge_spawn_return' in events:
                        bridge = events['bridge_spawn_return']
                        self.assertEqual(bridge['raw_result'], {'full': 0, 'raw1': 1, 'default': 0xc001}[mode])
                        self.assertEqual(bridge['output_pid_address'], lookup['output_pid_address'])
                        self.assertEqual(bridge['output_pid'], 123 if mode == 'full' else -1)
                        self.assertNotEqual(bridge['output_pid'], 0x76543210)
                        self.assertEqual((bridge['stdin_port'], bridge['stdout_port'], bridge['stderr_port']),
                                         (0x91111111, 0xa2222222, 0xb3333333) if mode == 'full' else (0x91111111, 0, 0))
                    if 'fileport_stdout_return' in events:
                        self.assertEqual(events['fileport_stdout_return']['fd'], 3)
                        self.assertEqual(events['fileport_stdout_return']['port'], 0 if mode == 'fileport' else 0xa2222222)
                    if 'fileport_stderr_return' in events:
                        self.assertEqual(events['fileport_stderr_return']['fd'], 4)
                        self.assertEqual(events['fileport_stderr_return']['port'], 0 if mode == 'stderrfail' else 0xb3333333)
                    if mode == 'mmapfail':
                        self.assertTrue(events['mmap_return']['failed'])
                        self.assertEqual(events['mmap_return']['raw_result'], 0xffffffffffffffff)
                        self.assertEqual(events['mmap_error_return']['errno_value'], 12)
                finally:
                    self.stop(child, directory)

    def test_exact_event_order_through_fault_without_filtering(self):
        child, directory = self.start('full')
        try:
            record = self.observe(child, directory, 'full', through_fault=True)
            self.assertEqual([e['kind'] for e in record['events']], [
                'bootstrap_lookup_return', 'fileport_stdout_return', 'fileport_stderr_return',
                'mmap_return', 'bridge_spawn_return', 'outer_spawn_return', 'fault_delivery'])
            self.assertEqual(record['events'][-1]['signal'], 'SIGSEGV')
            self.assertEqual(record['outcome'], 'fault')
            self.assertEqual(record['hardware_site_counts'][-1], 0)
        finally:
            self.stop(child, directory)

    def test_exact_original_pid_expression_next_to_unmapped_page(self):
        child, directory = self.start('boundary')
        try:
            proof = self.auth(child, directory, return_vms=(self.symbols['fixture_boundary'],))
            config = launch_observer.configure(json.loads((W / 'launch-trigger-config.json').read_text()), proof, self.helper, sha(self.helper))
            expression = config['stages']['bridge_spawn_return']['capture']['output_pid']
            config.update(initial=['boundary'], stages=dict(boundary=dict(vm=self.symbols['fixture_boundary'], capture=dict(output_pid=expression), finish=True)), release_path=str(directory / 'go'))
            record = self.capture(child, directory, config, 'boundary')
            self.assertEqual([e['kind'] for e in record['events']], ['boundary'])
            self.assertEqual(record['outcome'], 'following-operation')
            self.assertEqual(record['events'][0]['output_pid'], -1)
        finally:
            self.stop(child, directory)
