import os,subprocess,tempfile,unittest
from pathlib import Path
class LauncherTest(unittest.TestCase):
 def test_requires_program(self):
  root=Path(__file__).resolve().parents[1]
  with tempfile.TemporaryDirectory() as d:
   exe=Path(d)/'launcher'
   subprocess.run(['cc','-Wall','-Werror',str(root/'tools/source_probe_launcher.c'),'-o',str(exe)],check=True)
   self.assertEqual(subprocess.run([str(exe)]).returncode,2)
