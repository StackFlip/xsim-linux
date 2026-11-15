import json
import tempfile
import unittest
from pathlib import Path
from tools.freeze_source_provider import freeze

class FreezeTests(unittest.TestCase):
    def test_refuses_unresolved_comparison(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);draft=root/'draft';draft.mkdir();comparison=root/'comparison.json'
            comparison.write_text(json.dumps({'differences':{'1':'missing'}}))
            with self.assertRaises(ValueError):freeze(draft,root/'target',comparison)
            self.assertTrue(draft.exists())
    def test_frozen_files_match_manifest(self):
        import hashlib
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);draft=root/'draft';draft.mkdir();target=root/'target'
            (draft/'libsystem_c.dylib').write_bytes(b'fixture')
            comparison=root/'comparison.json';comparison.write_text(json.dumps({'differences':{},'probe_server_differences':{'probe':{}},'probe_output_differences':{},'probe_exit_differences':{}}))
            freeze(draft,target,comparison)
            manifest=json.loads((target/'snapshot.json').read_text())
            self.assertEqual(manifest['files']['libsystem_c.dylib'],hashlib.sha256(b'fixture').hexdigest())
            self.assertEqual((target/'libsystem_c.dylib').stat().st_mode&0o222,0)

    def test_requires_all_comparison_categories(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);draft=root/'draft';draft.mkdir();comparison=root/'comparison.json'
            comparison.write_text(json.dumps({'probe_server_differences':{'probe':{}}}))
            with self.assertRaises(ValueError):freeze(draft,root/'target',comparison)
