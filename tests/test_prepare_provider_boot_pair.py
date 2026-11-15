import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import prepare_provider_boot_pair as p

class PairPreparationTests(unittest.TestCase):
    def test_inventory_does_not_follow_apple_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'adapter').write_bytes(b'adapter')
            (root/'apple').symlink_to('/missing/read-only-image')
            rows=p.inventory(root)
            self.assertEqual(rows['apple'],{'link':'/missing/read-only-image'})
            self.assertEqual(rows['adapter']['sha256'],p.sha(root/'adapter'))
    def test_root_is_owned_before_capture_outputs(self):
        source=Path(p.__file__).read_text()
        self.assertLess(source.index("os.chown(root,1000,1000)"),source.index("prefix = root/"))

    def test_mapping_from_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'handoff.json').write_text('{"host_install_mapping":{"c":"/lib/c"},"overlay_install_mapping":{"sim":"lib/sim"}}')
            self.assertEqual(p.mappings(root),({'c':'/lib/c'},{'sim':'lib/sim'}))
    def test_refuses_reusing_tree(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(p,'PAIR',Path(tmp)):
            (Path(tmp)/'b').mkdir()
            with self.assertRaises(FileExistsError):p.prepare(Path(tmp)/'provider')
