import importlib.util
from pathlib import Path
import tempfile
import json
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import run_display_hid_aux as m
class Isolation(unittest.TestCase):
    def test_protected_container(self):
        with self.assertRaises(ValueError):m.record('forbidden',['docker','exec','xsim-display','true'])
    def test_frozen_hash_and_mode(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'payload').write_text('x');(p/'payload').chmod(0o444)
            (p/'snapshot.json').write_text(json.dumps({'files':{'payload':m.sha(p/'payload')}}));(p/'snapshot.json').chmod(0o444)
            self.assertIn('payload',m.frozen(p)['files'])
            (p/'payload').chmod(0o644)
            with self.assertRaises(ValueError):m.frozen(p)
    def test_explicit_prefix(self):
        self.assertIn('DPREFIX='+str(m.P),m.G);self.assertIn('xsim-display-aux',m.G)

    def test_installed_verification_rejects_drift(self):
        self.assertEqual(m.compare_installed({'/a':'123'},'123  /a\n'),{'/a':'123'})
        with self.assertRaises(ValueError):m.compare_installed({'/a':'123'},'456  /a\n')

    def test_alias_refuses_mismatch_and_preserves_original(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);image=root/'ios-mount-root'/m.SUFFIX/'usr/lib/system/libsystem_sim_kernel.dylib'
            image.parent.mkdir(parents=True);image.write_bytes(b'original')
            digest=m.sha(image)
            result=m.ensure_alias(root,digest)
            self.assertTrue(result['created']);self.assertEqual(m.sha(image),digest)
            self.assertFalse(m.ensure_alias(root,digest)['created'])
            (root/'ios-mount').unlink();(root/'ios-mount').symlink_to('/wrong')
            with self.assertRaisesRegex(ValueError,'mismatching'):m.ensure_alias(root,digest)
            with self.assertRaisesRegex(ValueError,'hash mismatch'):m.ensure_alias(root,'bad')

    def test_replace_only_receipted_absolute_alias(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);alias=root/'ios-mount';alias.symlink_to('/ios-mount-root')
            receipt=root/'receipt.json';receipt.write_text(json.dumps(dict(exit_code=0,stdout=json.dumps(dict(alias=dict(created=True,target='/ios-mount-root'))))))
            m.replace_owned_absolute(root,receipt);self.assertFalse(alias.is_symlink())
            alias.symlink_to('/other')
            with self.assertRaisesRegex(ValueError,'changed'):m.replace_owned_absolute(root,receipt)
