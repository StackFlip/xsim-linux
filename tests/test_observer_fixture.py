"""Check host/container paths, environment and natural signal statuses."""
import os
from pathlib import Path
import unittest
import hashlib
import json
import shutil
import signal
import subprocess
import tempfile
import time
from unittest.mock import patch
from observer_fixture import disable_fixture_core_reports, observer_prefix, observer_path, signal_status

class ObserverFixtureSelectionTests(unittest.TestCase):
    def test_fault_status_without_host_core_report(self):
        pid = os.fork()
        if pid == 0:
            try:
                disable_fixture_core_reports()
                signal.signal(signal.SIGSEGV, signal.SIG_DFL)
                os.kill(os.getpid(), signal.SIGSEGV)
            finally:
                os._exit(99)  # Never let a failing child resume discovery.
        waited, status = os.waitpid(pid, 0)
        self.assertEqual(waited, pid)
        self.assertTrue(os.WIFSIGNALED(status))
        self.assertEqual(os.WTERMSIG(status), signal.SIGSEGV)
        self.assertFalse(os.WCOREDUMP(status))

    def test_real_host_env_signal_and_normal_exit_with_independent_waitpid(self):
        if not shutil.which('gdb'):
            self.skipTest('host route requires gdb')
        root = Path(__file__).resolve().parents[1]
        parent = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', root/'.cache/large'))
        parent.mkdir(parents=True, exist_ok=True)
        saved = Path(tempfile.mkdtemp(prefix='host-status-', dir=parent)).resolve()
        source = saved/'fixture.c'
        binary = saved/'fixture'
        source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/resource.h>
static volatile sig_atomic_t rt, trap;
static void handler(int s) { if(s==SIGTRAP)trap++;else rt++; }
int main(int argc,char **argv) {
 struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE *f=fopen(argv[2],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[3],F_OK))usleep(1000);
 raise(SIGRTMIN+1);asm volatile("int3");
 printf("pid=%d parent=%d sentinel=%s rt=%d trap=%d\n",getpid(),getppid(),getenv("XSIM_STATUS_SENTINEL"),rt,trap);fflush(stdout);
 if(argv[1][0]=='n')return 139;
 *(volatile int*)0=1;
}
''')
        def identity(pid):
            p=Path('/proc')/str(pid)
            return dict(pid=pid, starttime=(p/'stat').read_text().rsplit(')',1)[1].split()[19],
                        argv=(p/'cmdline').read_bytes().decode().split('\0'), exe=os.readlink(p/'exe'))
        built=subprocess.run(['cc','-g','-O0',str(source),'-o',str(binary)],capture_output=True,text=True)
        (saved/'build.json').write_text(json.dumps(dict(command=built.args,exit_code=built.returncode,stdout=built.stdout,stderr=built.stderr)))
        self.assertEqual(built.returncode,0,built.stderr)
        with patch.dict(os.environ, {'XSIM_OBSERVER_TEST_CONTAINER':''}):
            prefix=observer_prefix(environment={'XSIM_STATUS_SENTINEL':'host-exec-r13'})
            expected=signal_status(signal.SIGSEGV)
            self.assertTrue(prefix)
            self.assertEqual(prefix[0],'env')
            for reaper in ('popen','waitpid'):
                for mode in ('fault','normal139'):
                    label=reaper+'-'+mode;ready=saved/(label+'.ready');go=saved/(label+'.go')
                    cmd=prefix+[str(binary),mode,str(ready),str(go)]
                    start=time.time();launcher=identity(os.getpid())
                    if reaper=='popen':
                        process=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                        pid=process.pid
                    else:
                        outfd=os.open(saved/(label+'.stdout'),os.O_WRONLY|os.O_CREAT,0o600)
                        errfd=os.open(saved/(label+'.stderr'),os.O_WRONLY|os.O_CREAT,0o600)
                        pid=os.fork()
                        if pid==0:
                            os.dup2(outfd,1);os.dup2(errfd,2)
                            os.execvpe(cmd[0],cmd,os.environ)
                        os.close(outfd);os.close(errfd)
                    reaped=False
                    try:
                        deadline=time.monotonic()+5
                        while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                        self.assertTrue(ready.exists())
                        self.assertEqual(int(ready.read_text()),pid)
                        child=identity(pid)
                        self.assertEqual(child['exe'],str(binary))
                        go.touch()
                        if reaper=='popen':
                            out,err=process.communicate(timeout=5);code=process.returncode;raw=None
                        else:
                            waited,raw=os.waitpid(pid,0);self.assertEqual(waited,pid)
                            code=os.waitstatus_to_exitcode(raw)
                            out=(saved/(label+'.stdout')).read_text();err=(saved/(label+'.stderr')).read_text()
                        reaped=True
                        receipt=dict(command=cmd,cwd=os.getcwd(),backend='host',prefix=prefix,environment=dict(os.environ),
                                     launcher=launcher,child=child,popen_pid=pid if reaper=='popen' else None,
                                     ready_pid=int(ready.read_text()),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                                     image_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),stdout=out,stderr=err,
                                     start_unix=start,elapsed_seconds=time.time()-start,returncode=code,raw_wait_status=raw)
                        if raw is not None:
                            receipt.update(WIFSIGNALED=os.WIFSIGNALED(raw),WTERMSIG=os.WTERMSIG(raw) if os.WIFSIGNALED(raw) else None,
                                           WIFEXITED=os.WIFEXITED(raw),WEXITSTATUS=os.WEXITSTATUS(raw) if os.WIFEXITED(raw) else None)
                        (saved/(label+'.json')).write_text(json.dumps(receipt,indent=2))
                        self.assertIn(f'pid={pid} parent={os.getpid()} sentinel=host-exec-r13 rt=1 trap=1',out)
                        self.assertEqual(err,'')
                        self.assertEqual(code,expected if mode=='fault' else 139)
                        if mode=='normal139':self.assertNotEqual(code,expected)
                        if raw is not None:
                            self.assertEqual(os.WIFSIGNALED(raw),mode=='fault')
                            if mode=='fault':self.assertEqual(os.WTERMSIG(raw),signal.SIGSEGV)
                            else:self.assertEqual(os.WEXITSTATUS(raw),139)
                    finally:
                        if not reaped:
                            try:os.kill(pid,signal.SIGKILL)
                            except ProcessLookupError:pass
                            if reaper=='popen':process.communicate()
                            else:os.waitpid(pid,0)

    def test_explicit_owner_wins_even_with_host_gdb(self):
        with patch.dict(os.environ, {'XSIM_OBSERVER_TEST_CONTAINER':'xsim-bootstrap'}, clear=True), patch('observer_fixture.shutil.which', return_value='/usr/bin/gdb'):
            command=observer_prefix(environment={'TRACE':'1'})
            self.assertEqual(command[-1], 'xsim-bootstrap')
            self.assertIn('TRACE=1',command)
            self.assertIn('PYTHONPATH=/workspace:/workspace/tests:',command)
            self.assertEqual(observer_path('tools/a.py'), '/workspace/tools/a.py')
            self.assertEqual(signal_status(11),139)

    def test_host_carries_environment_and_imports(self):
        with patch.dict(os.environ, {}, clear=True), patch('observer_fixture.shutil.which', return_value='/usr/bin/gdb'):
            command=observer_prefix(environment={'TRACE':'1'})
            self.assertEqual(command[0],'env')
            self.assertIn('TRACE=1',command)
            self.assertTrue(Path(observer_path('tools/a.py')).is_absolute())
            self.assertIn(str(Path(__file__).resolve().parents[1]),command[1])
            self.assertEqual(signal_status(11),-11)

    def test_missing_gdb_retains_explicit_default(self):
        with patch.dict(os.environ, {}, clear=True), patch('observer_fixture.shutil.which', return_value=None):
            self.assertEqual(observer_prefix()[-1],'xsim-bootstrap')
