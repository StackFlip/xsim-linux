"""Run the production FULLPATH packer on real Linux objects and option masks."""
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class FullpathExtendedTests(unittest.TestCase):
    def test_zero_extended_word_uses_identical_fullpath_record(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='fullpath-extended-test-') as work:
            binary=Path(work)/'fixture'
            compile_result=subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',str(ROOT/'tests/fullpath_extended_fixture.c'),'-o',str(binary)],capture_output=True,text=True)
            self.assertEqual(compile_result.returncode,0,compile_result.stdout+compile_result.stderr)
            result=subprocess.run([str(binary),work],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('extended FULLPATH matches plain',result.stdout)
