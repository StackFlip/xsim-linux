"""Compile the production-path probe and check its real host result contract."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class MountProbeTests(unittest.TestCase):
    def test_real_table_and_validation(self):
        with tempfile.TemporaryDirectory() as d:
            obj=Path(d)/'probe.o';exe=Path(d)/'probe'
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-c',str(ROOT/'tools/probe_display_mount_table.c'),'-o',str(obj)],check=True,capture_output=True)
            subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-pthread',str(ROOT/'tools/probe_display_mount_registry.cpp'),str(obj),'-o',str(exe)],check=True,capture_output=True)
            run=subprocess.run([exe],check=True,capture_output=True,text=True)
            result=json.loads(run.stdout)
            self.assertEqual(result['invalid'],-22)
            self.assertEqual(result['count'],result['fill'])
            if result['count']<0:self.assertIn('linux_errno=',run.stderr)
