from pathlib import Path
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import start_bootstrap_native as starter


class InitPidStartupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.large = Path(self.temp.name)
        self.prefix = self.large / 'bootstrap-synthetic-prefix'
        self.prefix.mkdir()
        self.pid_file = self.prefix / '.init.pid'

    def process(self, zombie=False, name='darlingserver'):
        code = (
            'import ctypes,sys; '
            'assert ctypes.CDLL(None).prctl(15, sys.argv[1].encode(), 0, 0, 0) == 0; '
            "print('ready', flush=True); "
            + ('sys.exit(0)' if zombie else 'sys.stdin.read(1)'))
        process = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', code, name],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def cleanup():
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=3)
            for stream in (process.stdin, process.stdout, process.stderr):
                stream.close()

        self.addCleanup(cleanup)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            fields = Path('/proc/%d/stat' % process.pid).read_text().rsplit(')', 1)[1].split()
            if zombie and fields[0] == 'Z':
                break
            if not zombie and Path('/proc/%d/comm' % process.pid).read_text().strip() == name:
                break
            time.sleep(0.005)
        else:
            self.fail('synthetic process did not reach its required state')
        return process, fields[19]

    def test_zombie_pid_file_stops_before_start(self):
        process, start = self.process(zombie=True)
        self.pid_file.write_text(str(process.pid))
        before = self.pid_file.stat()
        provider = self.large / 'bootstrap-fixture-provider'
        provider.mkdir()
        (provider / 'snapshot.json').write_text('{}')
        import hashlib
        state = self.large / 'state.json'
        state.write_text(json.dumps(dict(
            names=dict(prefix=str(self.prefix), overlay=str(self.large / 'bootstrap-synthetic-overlay')),
            source_snapshot=str(provider),
            source_snapshot_sha256=hashlib.sha256(b'{}').hexdigest())))
        evidence = self.large / 'bootstrap-output'
        log = self.large / 'bootstrap-output/server.log'
        attempted = []
        real_run = subprocess.run

        def run(command, **kwargs):
            if 'darling shell ' in command[-1]:
                attempted.append(command)
                return subprocess.CompletedProcess(command, 1, '', 'synthetic start sentinel')
            tail = command[len(starter.DOCKER):]
            if tail[0] == 'sha256sum':
                stdout = '0' * 64 + '  /fixture-provider\n'
            elif tail[0] == 'ps':
                stdout = '%d Z [darlingserver] <defunct>\n' % process.pid
            elif tail[0] == 'python3':
                return real_run([sys.executable, *tail[1:]], **kwargs)
            elif tail[0] == 'cat':
                stdout = '1 0 0:1 / /ios-mount-root ro - fuse fixture ro\n'
            elif tail[0] == 'timeout':
                stdout = ''
            else:
                self.fail('unexpected synthetic command: %r' % command)
            return subprocess.CompletedProcess(command, 0, stdout, '')

        argv = ['start_bootstrap_native.py', '--state', str(state), '--evidence', str(evidence), '--log', str(log)]
        with mock.patch.object(starter, 'LARGE', self.large), \
                mock.patch.object(starter, 'owned', lambda p: p.is_relative_to(self.large)), \
                mock.patch.object(starter, 'verify_snapshot', return_value={'files': {}}), \
                mock.patch.object(starter, 'expected_installed_hashes', return_value={'/fixture-provider': '0' * 64}), \
                mock.patch.object(starter.subprocess, 'run', side_effect=run), \
                mock.patch.object(sys, 'argv', argv), mock.patch('builtins.print'):
            self.assertEqual(starter.main(), 1)
        self.assertEqual(attempted, [], 'the zombie .init.pid was ignored and Darling start was attempted')
        report = json.loads((evidence / 'verification.json').read_text())
        self.assertEqual(report['init_pid_preflight']['classification'], 'stale_zombie')
        self.assertEqual(report['init_pid_preflight']['process']['start_ticks'], start)
        self.assertEqual(self.pid_file.read_text(), str(process.pid))
        after = self.pid_file.stat()
        self.assertEqual((after.st_ino, after.st_mode, after.st_mtime_ns),
                         (before.st_ino, before.st_mode, before.st_mtime_ns))

    def inspect(self):
        command = starter.init_pid_preflight_command(self.prefix)
        self.assertEqual(command[:len(starter.DOCKER)], starter.DOCKER)
        result = subprocess.run([sys.executable, *command[len(starter.DOCKER) + 1:]],
                                capture_output=True, text=True, timeout=3)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        return json.loads(result.stdout)

    def test_missing_pid_file_allows_the_separate_live_server_check(self):
        result = self.inspect()
        self.assertEqual(result['classification'], 'absent')
        self.assertTrue(result['startup_allowed'])
        self.assertFalse(self.pid_file.exists())

    def test_real_live_server_identity_is_preserved(self):
        process, start = self.process()
        self.pid_file.write_text(str(process.pid))
        result = self.inspect()
        self.assertEqual(result['classification'], 'live')
        self.assertFalse(result['startup_allowed'])
        self.assertFalse(result['identity_authenticated'])
        self.assertEqual(result['process']['pid'], process.pid)
        self.assertEqual(result['process']['start_ticks'], start)
        self.assertEqual(self.pid_file.read_text(), str(process.pid))
        self.assertIsNone(process.poll())

    def test_real_zombie_records_start_ticks_without_treating_its_name_as_authentication(self):
        process, start = self.process(zombie=True)
        self.pid_file.write_text(str(process.pid))
        result = self.inspect()
        self.assertEqual(result['classification'], 'stale_zombie')
        self.assertFalse(result['startup_allowed'])
        self.assertFalse(result['identity_authenticated'])
        self.assertEqual(result['process']['state'], 'Z')
        self.assertEqual(result['process']['start_ticks'], start)
        self.assertEqual(self.pid_file.read_text(), str(process.pid))
        self.assertTrue(Path('/proc/%d/stat' % process.pid).exists())

    def test_absent_pid_preserves_the_stale_file(self):
        process, _ = self.process(zombie=True)
        process.wait(timeout=3)
        self.pid_file.write_text(str(process.pid))
        result = self.inspect()
        self.assertEqual(result['classification'], 'stale_absent')
        self.assertFalse(result['startup_allowed'])
        self.assertEqual(self.pid_file.read_text(), str(process.pid))

    def test_untrusted_live_or_zombie_process_is_preserved(self):
        for zombie in (False, True):
            with self.subTest(zombie=zombie):
                process, start = self.process(zombie=zombie, name='host-fixture')
                self.pid_file.write_text(str(process.pid))
                result = self.inspect()
                self.assertEqual(result['classification'], 'untrusted_process')
                self.assertFalse(result['startup_allowed'])
                self.assertEqual(result['process']['start_ticks'], start)
                self.assertEqual(self.pid_file.read_text(), str(process.pid))
                self.assertTrue(Path('/proc/%d/stat' % process.pid).exists())

    def test_malformed_pid_files_are_preserved(self):
        for value in ('', '0', '-1', '1 2', 'abc', '9' * 65):
            with self.subTest(value=value):
                self.pid_file.write_text(value)
                result = self.inspect()
                self.assertEqual(result['classification'], 'untrusted')
                self.assertFalse(result['startup_allowed'])
                self.assertEqual(self.pid_file.read_text(), value)

    def test_symlink_directory_and_fifo_are_refused_without_reading_or_removing_them(self):
        target = self.large / 'untrusted-pid'
        target.write_text(str(os.getpid()))
        self.pid_file.symlink_to(target)
        self.assertEqual(self.inspect()['classification'], 'untrusted')
        self.assertTrue(self.pid_file.is_symlink())
        self.pid_file.unlink()
        self.pid_file.mkdir()
        self.assertEqual(self.inspect()['classification'], 'untrusted')
        self.assertTrue(self.pid_file.is_dir())
        self.pid_file.rmdir()
        os.mkfifo(self.pid_file)
        self.assertEqual(self.inspect()['classification'], 'untrusted')
        self.assertTrue(self.pid_file.exists())


class ServerStartCommandTests(unittest.TestCase):
    def test_default_command_is_the_proven_persistent_sink_start(self):
        self.assertEqual(starter.server_start_command('/mnt/DATA/xsim-linux-cache/bootstrap-p', '/mnt/DATA/xsim-linux-cache/bootstrap-r/server.log'), [
            'docker', 'exec', '--user', 'root', '--env', 'DPREFIX=/mnt/DATA/xsim-linux-cache/bootstrap-p', 'xsim-bootstrap', 'sh', '-c',
            'exec timeout --kill-after=5 90 darling shell /usr/bin/id >> /mnt/DATA/xsim-linux-cache/bootstrap-r/server.log 2>&1'])

    def test_power_bridge_and_log_level_go_only_on_the_server_starting_exec(self):
        command = starter.server_start_command('/c/bootstrap-p', '/c/bootstrap-r/log', '/c/bootstrap-r/power.sock', 'info')
        container = command.index('xsim-bootstrap')
        self.assertEqual(command[4:container], ['--env', 'DPREFIX=/c/bootstrap-p', '--env', 'XSIM_IOKIT_POWER_BRIDGE=/c/bootstrap-r/power.sock',
                                                '--env', 'DSERVER_LOG_LEVEL=info'])
        self.assertNotIn('XSIM_IOKIT_POWER_BRIDGE', ' '.join(command[container:]))
        with self.assertRaisesRegex(ValueError, 'log level'):
            starter.server_start_command('/c/bootstrap-p', '/c/bootstrap-r/log', None, 'verbose')


class PowerBridgeSocketTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.large = Path(self.temp.name).resolve()
        (self.large / 'bootstrap-round' / 'power-bridge').mkdir(parents=True)
        (self.large / 'native-aux-round').mkdir()

    def listen(self, path):
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(server.close)
        server.bind(str(path))
        server.listen(1)
        return path

    def test_accepts_a_live_socket_in_a_bootstrap_owned_directory(self):
        path = self.listen(self.large / 'bootstrap-round' / 'power-bridge' / 'power.sock')
        self.assertEqual(starter.power_bridge_socket(path, self.large), path)

    def test_refuses_another_owners_socket_a_plain_file_and_a_missing_bridge(self):
        aux = self.listen(self.large / 'native-aux-round' / 'power.sock')
        with self.assertRaisesRegex(ValueError, 'bootstrap-owned'):
            starter.power_bridge_socket(aux, self.large)
        plain = self.large / 'bootstrap-round' / 'power-bridge' / 'power.sock'
        plain.write_text('')
        with self.assertRaisesRegex(ValueError, 'not a listening socket'):
            starter.power_bridge_socket(plain, self.large)
        plain.unlink()
        with self.assertRaises(FileNotFoundError):
            starter.power_bridge_socket(plain, self.large)
        with self.assertRaisesRegex(ValueError, 'absolute'):
            starter.power_bridge_socket(Path('bootstrap-round/power.sock'), self.large)

    def test_refuses_a_path_that_does_not_fit_sockaddr_un(self):
        deep = self.large / 'bootstrap-round' / ('d' * 110) / 'power.sock'
        with self.assertRaisesRegex(ValueError, 'sockaddr_un'):
            starter.power_bridge_socket(deep, self.large)


if __name__ == '__main__':
    unittest.main()
