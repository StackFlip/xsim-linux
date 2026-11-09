"""Generated-path relocation must not modify persisted Apple data."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.prepare_display_secondboot import relocate_generated, data_inventory

class SecondBootTests(unittest.TestCase):
    def test_generated_paths_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'new'; old=Path(d)/'old'
            for name in ('configuration','ui-configuration','overlay','device/data'):
                (root/name).mkdir(parents=True)
            for name in ('configuration','ui-configuration'):
                p=root/name/'launch.sh'; p.write_text(str(old))
                (root/name/'manifest.json').write_text(json.dumps({'generated_files': {'launch.sh':'before'}}))
            (root/'overlay/link').symlink_to(old/'original')
            persisted=root/'device/data/preferences'; persisted.write_bytes(str(old).encode())
            before=data_inventory(root/'device',old)
            relocate_generated(root,old)
            self.assertEqual(before,data_inventory(root/'device',old))
            self.assertEqual(before['persisted_old_paths'],['data/preferences'])
            self.assertEqual((root/'overlay/link').readlink(),root/'original')
            manifest=json.loads((root/'configuration/manifest.json').read_text())
            self.assertEqual(manifest['generated_files']['launch.sh'],hashlib.sha256(str(root).encode()).hexdigest())
