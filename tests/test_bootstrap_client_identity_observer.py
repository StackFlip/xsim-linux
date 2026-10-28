import os
from pathlib import Path
import subprocess
import sys
import threading
import tempfile
import unittest
from unittest.mock import patch
from tools import observe_bootstrap_client_identity as o

class ObserverTests(unittest.TestCase):
    def test_exact_isolated_invocation(self):
        args,env=o.invocation('/original')
        self.assertEqual(args[4:7],['-S','-B','-P'])
        self.assertEqual(args[-2:],['--representation','standalone-file'])
        self.assertEqual(args[args.index('--image')+1],'/original')
        self.assertNotIn('PATH',env)
        self.assertEqual(env['PYTHONHASHSEED'],'0')
    def test_passive_host_lifetime(self):
        p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(10)'])
        try:
            row=o.sample(p.pid)
            self.assertEqual(row['ppid'],os.getpid())
            self.assertIn(str(p.pid),row['tasks'])
            self.assertTrue(row['start'].isdigit())
        finally:p.terminate();p.wait()
    def test_no_capture_after_stop(self):
        with tempfile.TemporaryDirectory() as d:
            stop=threading.Event();stop.set();out=Path(d)/'out'
            o.watch(stop,out,123)
            self.assertEqual(out.read_text(),'')
    def test_bad_manifest_refuses_before_launch(self):
        with patch.object(o,'sha',return_value='wrong'),patch.object(o.subprocess,'Popen') as p:
            with self.assertRaises(AssertionError):o.replay('/original','unused')
            p.assert_not_called()
    def test_watcher_records_only_matching_parent_lifetime(self):
        with tempfile.TemporaryDirectory() as d:
            child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(10)',str(o.TC)])
            stop=threading.Event();out=Path(d)/'samples'
            thread=threading.Thread(target=o.watch,args=(stop,out,os.getpid()))
            thread.start()
            try:
                import time,json
                deadline=time.monotonic()+3
                while time.monotonic()<deadline:
                    if out.exists() and out.stat().st_size:break
                    time.sleep(.02)
                stop.set();thread.join(3)
                rows=[json.loads(x) for x in out.read_text().splitlines()]
                self.assertTrue(rows)
                self.assertTrue(all(r['pid']==child.pid and r['ppid']==os.getpid() for r in rows))
                self.assertTrue(rows[0]['executable_sha256'])
            finally:
                stop.set();thread.join(3);child.terminate();child.wait()
