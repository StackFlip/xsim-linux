import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import display_data_snapshots as subject

class SnapshotTests(unittest.TestCase):
    def test_preserves_source_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'device').mkdir(); (root/'device/a').write_text('kept')
            with patch.object(subject,'command') as run:
                subject.snapshot(root,'shutdown')
            self.assertEqual(run.call_args_list[1].args[2][-4:],['-a','--reflink=auto',root/'device',root/'data-snapshots/shutdown/device'])
            self.assertEqual((root/'device/a').read_text(),'kept')
            self.assertEqual(run.call_args_list[2].args[2][-2:], [root/'ui-device', root/'data-snapshots/shutdown/ui-device'])
            (root/'data-snapshots/shutdown').mkdir(parents=True)
            with self.assertRaises(FileExistsError): subject.snapshot(root,'shutdown')

    def test_preparer_sha(self):
        from tools.prepare_display_minutetimer_r7 import sha
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'file';p.write_bytes(b'abc')
            self.assertEqual(sha(p),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')

    def test_real_copy_without_reflink_preserves_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('device', 'ui-device'):
                (root/name).mkdir()
                (root/name/'data').write_bytes(b'original data')
            with patch('tools.display_data_snapshots.Path.exists', autospec=True, side_effect=lambda p: True if str(p) == '/.dockerenv' else __import__('os').path.exists(p)):
                subject.snapshot(root, 'shutdown')
            for name in ('device', 'ui-device'):
                target = root/'data-snapshots/shutdown'/name/'data'
                self.assertEqual(target.read_bytes(), b'original data')
                target.write_bytes(b'changed')
                self.assertEqual((root/name/'data').read_bytes(), b'original data')
