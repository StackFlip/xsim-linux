import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.copy_filesystem_build import copy_build

class BuildCopyTests(unittest.TestCase):
    def test_replaces_changed_file_without_changing_previous(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); old=root/'old';new=root/'new';out=root/'out'
            for p,value in ((old,b'old'),(new,b'new')):
                p.mkdir();(p/'file').write_bytes(value);(p/'link').symlink_to('file')
                (p/'receipt.json').write_text(json.dumps({'outputs':{'file':{'sha256':hashlib.sha256(value).hexdigest()},'link':{'symlink':'file'}}}))
            r=copy_build(old,new,out,hardlink=True)
            self.assertEqual((out/'link').read_bytes(),b'new')
            self.assertEqual((old/'file').read_bytes(),b'old')
            self.assertEqual(json.loads((old/'receipt.json').read_text())['outputs']['file']['sha256'],hashlib.sha256(b'old').hexdigest())
            self.assertEqual(r['changed'],['file'])
            with self.assertRaises(FileExistsError):copy_build(old,new,out)
