import json
import os
from pathlib import Path
import tempfile
import unittest
from tools.observe_helper_cpu import sample, monitor


class HelperCPUTests(unittest.TestCase):
    def test_stat_with_spaces_and_parentheses(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'42').mkdir()
            fields=['0']*50
            fields[0]='S';fields[11]='250';fields[12]='75';fields[19]='1234'
            (root/'42/stat').write_text('42 (a b) c) '+' '.join(fields))
            row=sample(42,root,hz=100)
            self.assertEqual(row['cpu_seconds'],3.25)
            self.assertEqual(row['start_ticks'],1234)

    def test_real_process_and_hash_guard(self):
        import hashlib
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'cpu.jsonl';stop=Path(temp)/'stop';stop.touch()
            with self.assertRaisesRegex(ValueError,'hash differs'):
                monitor(os.getpid(),out,stop,'bad')
            digest=hashlib.sha256(Path('/proc/self/exe').read_bytes()).hexdigest()
            monitor(os.getpid(),out,stop,digest)
            result=json.loads(Path(str(out)+'.summary.json').read_text())
            self.assertGreaterEqual(result['cpu_seconds'],0)
            self.assertEqual(result['last']['pid'],os.getpid())
