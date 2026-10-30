"""Real production strace route: normal signals, fork/exec and final fault."""
import ctypes
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from tools.observe_native_exec_path import Trace, digest, identity, tasks_untraced


class ExecPathControls(unittest.TestCase):
    def test_prefix_mapped_provider_is_hashed_through_process_root(self):
        from tools.observe_native_exec_path import mapped_provider_files
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            actual='/mnt/DATA/private prefix/usr/lib/dyld'
            target=root/actual.lstrip('/');target.parent.mkdir(parents=True)
            target.write_bytes(b'actual mapped provider')
            maps='1000-2000 r-xp 00000000 00:01 1 '+actual+'\n2000-3000 r-xp 00000000 00:01 2 /unrelated/library\n'
            files=mapped_provider_files(root,maps,{'dyld':'/usr/libexec/darling/usr/lib/dyld'})
            self.assertEqual(files,{actual:digest(target)})
            target.write_bytes(b'different bytes with the same name')
            self.assertNotEqual(mapped_provider_files(root,maps,{'dyld':'/usr/lib/dyld'}),files)

    def test_signals_error_success_exec_fault_detach_reap(self):
        with tempfile.TemporaryDirectory() as d:
            code='''import ctypes,os,signal,sys
ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0)
signal.signal(signal.SIGRTMIN+1,lambda *a:None)
signal.signal(signal.SIGTRAP,lambda *a:None)
print('ready',flush=True)
sys.stdin.readline()
os.kill(os.getpid(),signal.SIGRTMIN+1)
os.kill(os.getpid(),signal.SIGTRAP)
for executable in ('/missing-xsim-exec-control','/bin/true'):
 pid=os.fork()
 if pid==0:
  try:os.execv(executable,[executable,'exec-control'])
  except OSError:os._exit(7)
 os.waitpid(pid,0)
ctypes.string_at(0)
'''
            child=subprocess.Popen([sys.executable,'-u','-c',code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                self.assertEqual(child.stdout.readline(),'ready\n')
                trace=Trace([child.pid],Path(d)/'trace',pin=digest('/usr/bin/strace'))
                child.stdin.write('\n');child.stdin.flush()
                self.assertEqual(child.wait(timeout=10),-signal.SIGSEGV)
                trace.finish()
                log=(Path(d)/'trace/syscalls.log').read_text()
                for token in ('SIGRT_3','SIGTRAP','SIGSEGV','/missing-xsim-exec-control','ENOENT','execve("/bin/true"'):
                    self.assertIn(token,log)
                receipt=json.loads((Path(d)/'trace/receipt.json').read_text())
                self.assertTrue(receipt['reaped']);self.assertEqual(receipt['exit_code'],0)
                trace.finish()
            finally:
                if child.poll() is None:child.kill();child.wait()
                for stream in (child.stdin,child.stdout,child.stderr):stream.close()

    def test_detach_from_same_live_birth_and_refuse_wrong_pin(self):
        code="import ctypes,time;ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0);print('ready',flush=True);time.sleep(20)"
        with tempfile.TemporaryDirectory() as d:
            child=subprocess.Popen([sys.executable,'-u','-c',code],stdout=subprocess.PIPE)
            try:
                self.assertEqual(child.stdout.readline(),b'ready\n')
                target=identity(child.pid)
                with self.assertRaisesRegex(ValueError,'executable differs'):Trace([child.pid],Path(d)/'bad',pin='0'*64)
                trace=Trace([child.pid],Path(d)/'good',pin=digest('/usr/bin/strace'))
                trace.finish();self.assertIsNone(child.poll())
                self.assertEqual(tasks_untraced(target)['tasks'],{str(child.pid):0})
                with self.assertRaisesRegex(RuntimeError,'lifetime'):tasks_untraced(dict(target,birth='0'))
            finally:
                child.kill();child.wait();child.stdout.close()

    def test_controller_access_uses_host_dyld_and_reaches_explicit_target_refusal(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools import run_native_fullpath_receiving as r
        from tools.observe_native_exec_path import start_capture
        with tempfile.TemporaryDirectory() as d:
            records={}
            controller=SimpleNamespace(OUT=Path(d),DATA=r.DATA,RT=r.RUNTIME,
                PREPARED=r.DATA/'native-fullpath-private-runtime-20261030-r29/attempt2/prepared',
                save=lambda name,value:records.update({name:value}),processes=lambda:[])
            with patch.dict(os.environ,XSIM_EXEC_STRACE_SHA256=digest('/usr/bin/strace')):
                with self.assertRaisesRegex(ValueError,'no authenticated parent trace targets'):
                    start_capture(controller,{name:str(r.PROVIDER/name) for name in ('mldr','dyld')})
            self.assertIn('dyld',records['exec-installed-host'])
            self.assertEqual(set(records['exec-live-access']),{'sbin/launchd_sim','sbin/launchd_sim_trampoline'})

    def test_actual_controller_route_when_output_is_already_on_large_filesystem(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools import run_native_fullpath_receiving as r
        from tools.observe_native_exec_path import start_capture
        code="import ctypes,time;ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0);print('ready',flush=True);time.sleep(20)"
        with tempfile.TemporaryDirectory() as d:
            data=Path(d);out=data/'native-parent-exec-path-20261030-r30/control';out.mkdir(parents=True)
            records={}
            child=subprocess.Popen([sys.executable,'-u','-c',code],stdout=subprocess.PIPE)
            controller=SimpleNamespace(OUT=out,DATA=data,RT=r.RUNTIME,
                PREPARED=r.DATA/'native-fullpath-private-runtime-20261030-r29/attempt2/prepared',
                save=lambda name,value:records.update({name:value}),processes=lambda:[dict(pid=child.pid,comm='mldr')])
            try:
                self.assertEqual(child.stdout.readline(),b'ready\n')
                with patch.dict(os.environ,XSIM_EXEC_STRACE_SHA256=digest('/usr/bin/strace')):
                    start_capture(controller,{name:str(r.PROVIDER/name) for name in ('mldr','dyld')})
                self.assertIn('exec-trace-ready',records)
                self.assertTrue((out/'exec-trace').is_dir())
                self.assertFalse((out/'exec-trace').is_symlink())
            finally:
                if hasattr(controller,'EXEC_TRACE'):controller.EXEC_TRACE.finish()
                child.kill();child.wait();child.stdout.close()
