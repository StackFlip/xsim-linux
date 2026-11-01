"""Outer namespace process creation must not inflate the measured inner counter."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from tools.bootstrap_pid_counter import READ_COUNTER


class BootstrapPidCounterTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER'),
                         'nested PID namespace qualification requires XSIM_OBSERVER_TEST_CONTAINER')
    def test_outer_churn_and_identity_guard(self):
        prefix = ['docker','exec','--user','root',os.environ.get('XSIM_OBSERVER_TEST_CONTAINER','xsim-bootstrap')]
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.cache/large') as tmp:
            ready = Path(tmp).resolve()/'ready'
            source = "from pathlib import Path;import os,time;p=Path('/proc/self/stat').read_text();Path(%r).write_text(str(os.getpid())+' '+p[p.rindex(')')+2:].split()[19]);time.sleep(15)" % str(ready)
            process = subprocess.Popen(prefix+['unshare','--pid','--fork','python3','-c',source])
            try:
                until=time.monotonic()+5
                while not ready.exists() and time.monotonic()<until:time.sleep(.02)
                self.assertTrue(ready.exists())
                # The PID printed inside is 1. Find its outer identity by the
                # unique fixture filename in argv, then verify namespace depth.
                find="""from pathlib import Path
import sys,json
out=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  c=(p/'cmdline').read_bytes().split(b'\\0')
  if c[0]==b'python3' and sys.argv[1].encode()in b' '.join(c) and b'time.sleep(15)'in b' '.join(c):
   st=(p/'status').read_text();ns=next(l.split()[1:]for l in st.splitlines()if l.startswith('NSpid:'))
   if len(ns)>1 and ns[-1]=='1':out.append(int(p.name))
 except OSError:pass
print(json.dumps(out))"""
                rows=json.loads(subprocess.check_output(prefix+['python3','-c',find,str(ready)],text=True))
                self.assertEqual(len(rows),1)
                pid=rows[0];start=ready.read_text().split()[1]
                def read(expected=start):
                    return subprocess.run(prefix+['python3','-B','-c',READ_COUNTER,str(pid),expected],capture_output=True,text=True,timeout=15)
                first=read();self.assertEqual(first.returncode,0,first.stderr)
                for _ in range(32):subprocess.run(prefix+['true'],check=True,timeout=5)
                second=read();self.assertEqual(second.returncode,0,second.stderr)
                a,b=json.loads(first.stdout),json.loads(second.stdout)
                self.assertEqual(b['ns_last_pid']-a['ns_last_pid'],1)
                self.assertLess(b['ns_last_pid'],10)
                self.assertNotEqual(read('0').returncode,0)
            finally:
                if 'pid' in locals():subprocess.run(prefix+['kill','-KILL',str(pid)],capture_output=True,timeout=5)
                process.wait(timeout=5)
