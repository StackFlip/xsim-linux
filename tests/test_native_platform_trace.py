from pathlib import Path
import tempfile
import unittest
from tools import run_native_platform_trace as r
class DeviceTransactionTests(unittest.TestCase):
    def test_preserves_inode_and_baseline_and_measured_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            device=Path(d)/'device';device.mkdir();f=device/'data';f.write_text('baseline');inode=f.stat().st_ino
            r.begin_device(device);f.write_text('changed')
            with self.assertRaises(ValueError):r.begin_device(device)
            r.end_device(device)
            self.assertEqual(f.stat().st_ino,inode);self.assertEqual(f.read_text(),'baseline')
            self.assertEqual((Path(d)/'device.measured/data').read_text(),'changed')
    def test_copy_failure_rolls_back_inode(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            device=Path(d)/'device';device.mkdir();inode=device.stat().st_ino
            with patch.object(r.shutil,'copytree',side_effect=OSError('full')):
                with self.assertRaises(OSError):r.begin_device(device)
            self.assertEqual(device.stat().st_ino,inode)
    def test_replay_uses_one_rename_transaction_without_copy_restoration(self):
        import inspect
        source=inspect.getsource(r.inner)
        self.assertEqual(source.count('begin_device(device)'),1)
        self.assertEqual(source.count('end_device(device)'),1)
        self.assertNotIn("shutil.rmtree(stage/'device')",source)
        self.assertNotIn("OUT/'baseline-device'",source)
