"""Real futex handoffs with contended consumers and interrupted waits."""
import subprocess
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class HandoffTests(unittest.TestCase):
    def test_real_counting_primitive(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large') as td:
            binary=Path(td)/'handoff'
            subprocess.run(['cc','-Wall','-Wextra','-Werror','-I',str(ROOT/'native'),str(ROOT/'tests/workloop_handoff_fixture.c'),'-pthread','-o',str(binary)],check=True)
            p=subprocess.run([str(binary)],capture_output=True,text=True,timeout=10)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertIn('handoffs=80000',p.stdout)
