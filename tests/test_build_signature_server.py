import unittest
from tools import build_signature_server as b

class BuildSignatureServerTests(unittest.TestCase):
    def test_rejects_unknown_variant_before_mutation(self):
        with self.assertRaises(ValueError):
            b.build('general-publication')

    def test_repackage_copies_frozen_helper_directories(self):
        import hashlib
        import json
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);old=root/'b-shadow2';old.mkdir()
            for name in ('helpers','provider'):
                folder=old/name;folder.mkdir()
                (folder/'payload').write_bytes(b'unchanged')
                (folder/'snapshot.json').write_text(json.dumps({'files':{'payload':hashlib.sha256(b'unchanged').hexdigest()}}))
            (old/'support').mkdir()
            (old/'support'/'asset').write_text('same')
            with patch.object(b,'ROOT',root):
                new=b.repackage('shadow2','shadow3')
            self.assertFalse((new/'support').readlink().is_absolute())
            self.assertEqual((new/'support'/'asset').read_text(),'same')
            for name in ('helpers','provider'):
                self.assertFalse((new/name).is_symlink())
                self.assertEqual((new/name/'payload').read_bytes(),b'unchanged')
