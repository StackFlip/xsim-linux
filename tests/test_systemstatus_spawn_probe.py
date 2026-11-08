import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class SystemStatusSpawnProbeTests(unittest.TestCase):
    def test_app_watch_reaches_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = directory + '/fixture'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-DXSIM_WATCHPORTS_ENABLED', '-I', str(ROOT / 'native'),
                            str(ROOT / 'tests/systemstatus_spawn_gate_fixture.c'),
                            str(ROOT / 'native/spawnattr.c'), str(ROOT / 'native/spawn_ports.c'),
                            '-o', binary], check=True)
            result = subprocess.run([binary], check=True, capture_output=True, text=True)
            self.assertIn('app_watch_reaches_rpc=1', result.stdout)

    def test_probe_compiles_for_both_darwin_platforms(self):
        with tempfile.TemporaryDirectory() as directory:
            for target in ('x86_64-apple-macos11.0', 'x86_64-apple-ios26.5-simulator'):
                subprocess.run(['clang-19', '--target=' + target, '-ffreestanding',
                                '-Wall', '-Wextra', '-Werror', '-c',
                                str(ROOT / 'tools/systemstatus_spawn_probe.c'),
                                '-o', directory + '/probe.o'], check=True)

    def test_supported_watch_transaction_and_rejection_diagnostics(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = directory + '/app-watch'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-DXSIM_WATCHPORTS_ENABLED', '-I', str(ROOT / 'native'),
                            str(ROOT / 'tests/app_watch_fixture.c'),
                            str(ROOT / 'native/spawnattr.c'), str(ROOT / 'native/spawn_ports.c'),
                            '-o', binary], check=True)
            result = subprocess.run([binary], check=True, capture_output=True, text=True)
            lines = result.stderr.splitlines()
            self.assertEqual(len(lines), 7)
            self.assertTrue(all('apptype=0x100 flags=0x' in line and
                                'watch_ports=' in line and 'file_actions=0 port_actions=1 check=' in line
                                for line in lines))
            self.assertIn('darwin_role=2', lines[0])
            self.assertIn('check=spawnattr', lines[1])
            self.assertIn('check=watched_subcpuprefs', lines[4])
            self.assertIn('check=watched_action_type', lines[6])
            subprocess.run([binary, 'closed-pipe'], check=True, capture_output=True)
