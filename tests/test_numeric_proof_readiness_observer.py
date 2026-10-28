import json
from pathlib import Path
import sys
import tempfile
import unittest

from tools.observe_numeric_proof_readiness import observe, process


class ReadinessObserverTests(unittest.TestCase):
    def test_process_identity_and_missing_process(self):
        import os
        row = process(os.getpid())
        self.assertEqual(row['pid'], os.getpid())
        self.assertEqual(row['ppid'], os.getppid())
        self.assertTrue(row['start'].isdigit())
        self.assertIn('pid', row['namespaces'])
        self.assertIsNone(process(999999999))

    def test_real_publication_descendant_and_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gate = root/'case/caller/prelookup'
            gate.mkdir(parents=True)
            code = ('import os,time; from pathlib import Path; '
                    'p=os.fork(); '
                    'time.sleep(.15); '
                    "Path('"+str(gate/ 'ready')+"').write_text('ready') if p==0 else None; "
                    'time.sleep(.15); os._exit(0)')
            self.assertEqual(observe([sys.executable, '-c', code], root/'out', root), 0)
            events = [json.loads(line) for line in (root/'out/events.jsonl').read_text().splitlines()]
            self.assertTrue(any(str(gate/'ready') in e['gates'] for e in events))
            receipt = json.loads((root/'out/receipt.json').read_text())
            self.assertGreaterEqual(len(receipt['observed_lifetimes']), 2)
            self.assertEqual(receipt['remaining_live'], [])

    def test_ordinary_signals_then_fault_preserves_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = ('import signal,os,time,resource; resource.setrlimit(resource.RLIMIT_CORE,(0,0)); '
                    'signal.signal(signal.SIGRTMIN+1,lambda *a:None); '
                    'signal.signal(signal.SIGTRAP,lambda *a:None); '
                    'os.kill(os.getpid(),signal.SIGRTMIN+1); '
                    'os.kill(os.getpid(),signal.SIGTRAP); time.sleep(.1); '
                    'os.kill(os.getpid(),signal.SIGSEGV)')
            self.assertEqual(observe([sys.executable, '-c', code], root/'out', root), -11)
            self.assertEqual(json.loads((root/'out/receipt.json').read_text())['exit_code'], -11)


if __name__ == '__main__':
    unittest.main()
