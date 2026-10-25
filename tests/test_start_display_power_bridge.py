from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import start_display_native as starter


class PowerBridgeSocketTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.large = Path(self.temp.name).resolve()
        patcher = mock.patch.object(starter, 'LARGE', self.large)
        patcher.start()
        self.addCleanup(patcher.stop)

    def listening(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(server.close)
        server.bind(str(path))
        server.listen(1)
        return path

    def test_display_evidence_socket_is_accepted(self):
        path = self.listening(self.large / 'evidence' / 'display-r' / 'p.sock')
        self.assertEqual(starter.power_bridge_socket(path), path)

    def test_display_cache_socket_is_accepted(self):
        path = self.listening(self.large / 'display-r' / 'p.sock')
        self.assertEqual(starter.power_bridge_socket(path), path)

    def test_other_owner_socket_is_rejected(self):
        path = self.listening(self.large / 'evidence' / 'bootstrap-r' / 'p.sock')
        with self.assertRaisesRegex(ValueError, 'display-owned'):
            starter.power_bridge_socket(path)

    def test_relative_path_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'absolute canonical'):
            starter.power_bridge_socket(Path('display-r/p.sock'))

    def test_regular_file_is_rejected(self):
        path = self.large / 'display-r' / 'p.sock'
        path.parent.mkdir()
        path.write_text('')
        with self.assertRaisesRegex(ValueError, 'not a socket'):
            starter.power_bridge_socket(path)

    def test_overlong_path_is_rejected(self):
        path = self.large / 'display-r' / ('p' * 120)
        with self.assertRaisesRegex(ValueError, 'sockaddr_un'):
            starter.power_bridge_socket(path)


if __name__ == '__main__':
    unittest.main()
