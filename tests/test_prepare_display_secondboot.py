"""Generated-path relocation must not modify persisted Apple data."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import os
import subprocess
import sys
from tools.prepare_display_secondboot import relocate_generated, data_inventory, fix_overlay_root
from tools.measure_display_mapdb import fixed_overlay_commands, BASE

class SecondBootTests(unittest.TestCase):
    def test_saved_shutdown_source_keeps_the_fixed_overlay(self):
        result = subprocess.run([sys.executable, '-c',
            'from tools.prepare_display_secondboot import OLD,FIXED_OVERLAY;'
            'print(OLD);print(FIXED_OVERLAY)'],
            env=dict(os.environ, XSIM_SECOND_BOOT_SOURCE='/saved/lifetime-a'),
            capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.splitlines(), ['/saved/lifetime-a',
            '/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r8/overlay'])

    def test_fixed_root_rewrites_only_generated_configuration(self):
        from tools.prepare_display_secondboot import FIXED_OVERLAY
        with tempfile.TemporaryDirectory(dir='/tmp') as d:
            root=Path(d)
            for dirname in ('configuration','ui-configuration'):
                p=root/dirname;p.mkdir()
                (p/'environment.json').write_text(json.dumps({'root':str(root/'overlay')}))
                (p/'manifest.json').write_text(json.dumps({'generated_files':{'environment.json':'before'}}))
            fix_overlay_root(root)
            self.assertEqual(json.loads((root/'configuration/environment.json').read_text())['root'],str(FIXED_OVERLAY))
            m=json.loads((root/'configuration/manifest.json').read_text())
            self.assertEqual(m['fixed_overlay'],{'source':str(root/'overlay'),'target':str(FIXED_OVERLAY)})
            self.assertEqual(m['generated_files']['environment.json'],hashlib.sha256((root/'configuration/environment.json').read_bytes()).hexdigest())
            with self.assertRaises(ValueError):fixed_overlay_commands(root/'configuration')
            m['fixed_overlay']['source']=str(BASE/'new/overlay')
            (root/'configuration/manifest.json').write_text(json.dumps(m))
            self.assertEqual(len(fixed_overlay_commands(root/'configuration')),2)
            m['fixed_overlay']['target']=str(BASE/'other/overlay')
            (root/'configuration/manifest.json').write_text(json.dumps(m))
            with self.assertRaises(ValueError):fixed_overlay_commands(root/'configuration')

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
