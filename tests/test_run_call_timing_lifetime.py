import tempfile, struct, unittest
from pathlib import Path
from tools.run_call_timing_lifetime import complete
class TimingLifetimeTests(unittest.TestCase):
    def test_complete_requires_full_header_and_records(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'record'
            self.assertFalse(complete(p))
            p.write_bytes(struct.pack('<9Q',0x31544d49534d4958,1,13,1,2,1,0,0,3))
            self.assertFalse(complete(p))
            p.write_bytes(p.read_bytes()+bytes(104))
            self.assertTrue(complete(p))
            p.write_bytes(p.read_bytes()+b'x')
            self.assertFalse(complete(p))

    def test_wrapper_imports_with_packaged_pythonpath(self):
        import os, subprocess, sys
        script=Path(__file__).resolve().parents[1]/'tools/run_call_timing_lifetime.py'
        with tempfile.TemporaryDirectory() as td:
            env=dict(os.environ,PYTHONPATH=td)
            result=subprocess.run([sys.executable,'-c','import runpy; runpy.run_path('+repr(str(script))+')'],cwd=td,env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_budget_excludes_disk_floor_receipt(self):
        import json
        from tools.run_call_timing_lifetime import controller_starts
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'a-launch.json').write_text(json.dumps({'command':['python','wrapper','controller','a']}))
            (p/'a-floor-launch.json').write_text(json.dumps({'command':['python','tools/disk_floor.py']}))
            self.assertEqual(controller_starts(p),1)
