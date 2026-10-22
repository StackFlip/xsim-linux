from pathlib import Path
import socket
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import start_bootstrap_native as starter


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
