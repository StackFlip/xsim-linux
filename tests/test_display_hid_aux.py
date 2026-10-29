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
