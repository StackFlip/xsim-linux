import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


class DetachTests(unittest.TestCase):
    def test_controller_and_child_survive_launcher_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            worker = root / 'worker.py'
            child_code = f"import os,time;from pathlib import Path;time.sleep(.2);Path({str(root/'child')!r}).write_text(str(os.getsid(0)))"
            worker.write_text(
                "import json,os,subprocess,sys\nfrom pathlib import Path\n"
                "p=Path(sys.argv[1])\n"
                f"subprocess.run([sys.executable,'-c',{child_code!r}],check=True)\n"
                "p.joinpath('done').write_text(json.dumps(dict(pid=os.getpid(),sid=os.getsid(0),stdin=os.read(0,1).hex())))\n")
            launcher = 'from tools.run_display_fixedroot import detach;import sys;detach(sys.argv[1], [sys.executable, sys.argv[2], sys.argv[1]])'
            subprocess.run([sys.executable, '-c', launcher, directory, str(worker)], check=True)
            deadline = time.monotonic() + 5
            while not (root/'done').exists() and time.monotonic() < deadline:
                time.sleep(.02)
            row = json.loads((root/'done').read_text())
            self.assertEqual(row['pid'], row['sid'])
            self.assertNotEqual(row['sid'], os.getsid(0))
            self.assertEqual(row['stdin'], '')
            self.assertEqual(int((root/'child').read_text()), row['sid'])
            while True:
                try:
                    os.waitpid(row['pid'], 0)
                    break
                except InterruptedError:
                    continue
                except ChildProcessError:
                    break
