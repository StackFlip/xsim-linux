import importlib.util
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('aux_run',ROOT/'tools/run_native_lsd_resource_identifier.py')
r=importlib.util.module_from_spec(s);s.loader.exec_module(r)
class AuxControllerTests(unittest.TestCase):
    def test_generated_staging_replaces_only_aux_paths(self):
        value={'argv':[str(r.OLD/'overlay/bin/launchctl'),str(r.DATA/'gc2p')], 'RunAtLoad':False,'unrelated':'/apple/original'}
        result=r.replace(value)
        self.assertEqual(result['argv'],[str(r.OUT/'overlay/bin/launchctl'),str(r.PREFIX)])
        self.assertFalse(result['RunAtLoad'])
        self.assertEqual(result['unrelated'],'/apple/original')
        self.assertIn('revision-2',value['argv'][0])

    def test_suite_rejects_other_owner_before_exec(self):
        import sys
        from unittest.mock import patch
        with patch.object(sys,'argv',['docker','exec','xsim-display','true']):
            with self.assertRaises(AssertionError):r.suite_mode()
