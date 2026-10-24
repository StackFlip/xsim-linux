"""DATA-only fixtures for actual file types and managed socket closure."""
import os
from pathlib import Path
import socket
import tempfile
import unittest

from tools.aux_signal_route_lifecycle import capture, restore


class AuxSignalRouteLifecycleTests(unittest.TestCase):
    def setUp(self):
        root = Path(os.environ.get('XSIM_AUX_ROUTE_LIFECYCLE_TEST_ROOT',
                    '/mnt/DATA/xsim-linux-cache/native-signal-source-route-20261024-r4/lifecycle-fixtures'))
        root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_regular_and_symlink_metadata_restore_with_same_inodes(self):
        target = self.root / 'marker'
        target.write_bytes(b'actual marker')
        link = self.root / 'link'
        link.symlink_to(target)
        saved = capture([target, link, self.root])
        os.utime(target, ns=(1000000000, 2000000000))
        result = restore(saved, self.root / 'socket')
        self.assertTrue(result['all_saved_restorable_fields_restored'])
        self.assertEqual(result['rebuilt_inodes'], [])
        self.assertEqual(capture([target])[str(target)]['inode'], saved[str(target)]['inode'])

    def test_rebuilt_managed_socket_reports_actual_inode_and_restores_times(self):
        path = self.root / 's'
        first = socket.socket(socket.AF_UNIX)
        self.addCleanup(first.close)
        first.bind(str(path))
        saved = capture([path])
        path.rename(self.root / 'old-socket')
        second = socket.socket(socket.AF_UNIX)
        self.addCleanup(second.close)
        second.bind(str(path))
        self.assertNotEqual(path.stat().st_ino, saved[str(path)]['inode'])
        result = restore(saved, path)
        self.assertEqual(len(result['rebuilt_inodes']), 1)
        self.assertFalse(result['rebuilt_inodes'][0]['original_inode_restored'])
        self.assertFalse(result['ctime_restorable'])
        self.assertEqual(path.stat().st_mtime_ns, saved[str(path)]['mtime_ns'])

    def test_socket_replaced_by_directory_refuses_before_timestamp_mutation(self):
        path = self.root / 's'
        sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        sock.bind(str(path))
        marker = self.root / 'marker'
        marker.write_bytes(b'stable')
        saved = capture([marker, path])
        os.utime(marker, ns=(1000000000, 2000000000))
        path.unlink()
        path.mkdir()
        with self.assertRaisesRegex(ValueError, 'changed file_type'):
            restore(saved, path)
        self.assertEqual(marker.stat().st_mtime_ns, 2000000000)

    def test_regular_replacement_and_modified_bytes_refuse(self):
        path = self.root / 'marker'
        path.write_bytes(b'stable')
        saved = capture([path])
        path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed sha256'):
            restore(saved, self.root / 'socket')
        path.write_bytes(b'stable')
        path.rename(self.root / 'old-marker')
        path.write_bytes(b'stable')
        with self.assertRaisesRegex(ValueError, 'changed inode'):
            restore(saved, self.root / 'socket')
