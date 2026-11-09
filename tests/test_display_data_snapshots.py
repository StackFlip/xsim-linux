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
            self.assertEqual(run.call_args_list[0].args[2][-4:],['-a','--reflink=always',root/'device',root/'data-snapshots/shutdown'])
            self.assertEqual((root/'device/a').read_text(),'kept')
            (root/'data-snapshots/shutdown').mkdir()
            with self.assertRaises(FileExistsError): subject.snapshot(root,'shutdown')

    def test_preparer_sha(self):
        from tools.prepare_display_minutetimer_r7 import sha
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'file';p.write_bytes(b'abc')
            self.assertEqual(sha(p),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
