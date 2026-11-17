"""Exercise the exact Linux wait primitive independently of Darwin."""
import subprocess
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
class EventWaitTests(unittest.TestCase):
    def test_real_readiness_and_local_wakes(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            binary = Path(tmp) / 'wait'
            subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT/'native'), str(ROOT/'tests/workloop_event_wait_fixture.c'), '-pthread', '-o', str(binary)], check=True)
            p = subprocess.run([str(binary)], capture_output=True, text=True, timeout=5)
            self.assertEqual(p.returncode, 0, p.stdout+p.stderr)
            self.assertIn('new_note_alongside_unread_level=1', p.stdout)
