import os
from pathlib import Path
import tempfile
import unittest
from tools.compare_darling_trees import inventory
class TreeInventoryTests(unittest.TestCase):
    def test_metadata_and_links(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'file';p.write_bytes(b'abc');p.chmod(0o4755)
            q=Path(d)/'link';q.symlink_to('file')
            r=inventory([d])
            self.assertEqual(r[str(p)]['mode'],'0o4755')
            self.assertEqual(r[str(q)]['link'],'file')
            self.assertEqual(r[str(p)]['uid'],os.getuid())
            self.assertIn('sha256',r[str(p)])
