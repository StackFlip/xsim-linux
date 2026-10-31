"""Pin the original SFB sites and the owned lifecycle selection."""
import unittest
from tools import observer_mapped_image
from tools.run_display_senddead import IMAGE, INIT, OVERLAY, PREFIX, SHA, SITES
from xsim.macho import MachO
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

class SendDeadControllerTests(unittest.TestCase):
    def test_original_named_sites(self):
        # This is the same read-only image used by the live observer.
        data=IMAGE.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),SHA)
        image=MachO(data)
        self.assertEqual([image.symbols[s['symbol']]+s.get('offset',0) for s in SITES],
                         [0xa93b,0xa9d8,0xaa00])
        self.assertEqual(image.symbols[INIT],0xa892)
        self.assertEqual(PREFIX.name,'display-ofd-r7-prefix')
        self.assertEqual(OVERLAY.name,'display-state-control-r3-overlay')

    def test_adopted_debugger_helper_is_reaped(self):
        # Isolate subreaper state from unittest and other observer fixtures.
        code = r"""
import os,time,json,sys,signal
from tools.run_display_senddead import reap_debugger_helpers
from tools.run_display_owned_server import enable_subreaper
enable_subreaper()
parent=os.fork()
if parent==0:
    helper=os.fork()
    if helper==0:
        time.sleep(60 if len(sys.argv)>1 else .1)
        os._exit(0)
    os._exit(0)
os.waitpid(parent,0)
rows=reap_debugger_helpers(timeout=.2 if len(sys.argv)>1 else 5)
assert len(rows)==1, rows
assert rows[0]['raw_wait_status']==(signal.SIGTERM if len(sys.argv)>1 else 0), rows
try:os.waitpid(-1,os.WNOHANG)
except ChildProcessError:pass
else:raise AssertionError('not ECHILD')
print(json.dumps(rows))
"""
        root=Path(__file__).resolve().parents[1]
        for extra in ([],['long-helper']):
            with self.subTest(extra=extra):
                r=subprocess.run([sys.executable,'-B','-c',code,*extra],env=dict(os.environ,PYTHONPATH=str(root)),capture_output=True,text=True,timeout=10)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(len(json.loads(r.stdout)),1)
