"""Portable synthetic qualification of the exact bounded capture module."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from tools import capture_launchctl_mach_header as capture

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>
static volatile sig_atomic_t rt, trap;
static void handler(int s) { if(s==SIGTRAP) trap++; else rt++; }
__attribute__((noinline)) void wait_for_capture(const char *go) {
 while(access(go,F_OK)) usleep(10000);
}
__attribute__((noinline)) void actual_fixture_caller(const char *go) {
 wait_for_capture(go);
}
int main(int argc,char **argv) {
 struct rlimit no_core={0,0};setrlimit(RLIMIT_CORE,&no_core);alarm(30);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 size_t page=sysconf(_SC_PAGESIZE);
 unsigned char *p=mmap(0,2*page,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 munmap(p+page,page);
 uint32_t *header=(uint32_t *)(p+page-24);
 uint32_t values[6]={0x13,24,0x1234,0x5678,0,0xfffffff7};
 for(int i=0;i<6;i++)header[i]=values[i];
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d %p\n",getpid(),header);fclose(f);
 actual_fixture_caller(argv[2]);
 printf("rt=%d trap=%d\n",rt,trap);fflush(stdout);
 *(volatile int *)0=1;
}
'''


class LaunchctlMachHeaderCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # These fixtures run on the host, including during guarded discovery.
        # No container exec or Darling process is used by this test module.
        if os.environ.get('XSIM_OBSERVER_TEST_CONTAINER') not in (None, '', 'xsim-bootstrap'):
            raise RuntimeError('only xsim-bootstrap synthetic fixtures are allowed')
        cls.gdb = shutil.which('gdb')
        if not cls.gdb or not shutil.which('gcc'):
            raise RuntimeError('GDB and gcc are required for signal qualification')

    def fixture(self, directory):
        source = directory/'fixture.c'; source.write_text(SOURCE)
        binary = directory/'fixture'
        command = ['gcc', '-static', '-g', '-O0', '-fno-omit-frame-pointer', '-o', str(binary), str(source)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=20)
        (directory/'build.json').write_text(json.dumps(dict(command=command, exit_code=result.returncode,
            stdout=result.stdout, stderr=result.stderr, source_sha256=capture.sha(source)), indent=2)+'\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        ready = directory/'ready'; go = directory/'go'
        out = (directory/'fixture.stdout').open('w'); err = (directory/'fixture.stderr').open('w')
        process = subprocess.Popen([str(binary), str(ready), str(go)], stdout=out, stderr=err)
        out.close(); err.close()
        self.addCleanup(lambda: self.stop(process))
        until = time.monotonic()+5
        while not ready.exists() and process.poll() is None and time.monotonic()<until:
            time.sleep(.01)
        self.assertTrue(ready.exists())
        pid, address = ready.read_text().split(); pid = int(pid)
        start = capture.identity(pid, Path('/proc',str(pid),'stat').read_text().rsplit(')',1)[1].split()[19])['start_ticks']
        maps = Path('/proc',str(pid),'maps').read_text()
        image = next(l.split(maxsplit=5)[5] for l in maps.splitlines() if 'x' in l.split()[1] and l.endswith(str(binary)))
        parent = dict(pid=os.getpid())
        config = dict(synthetic_only=True, child=dict(pid=pid, start=start, ppid=os.getpid(),
            argv=[str(binary),str(ready),str(go)], image=image, image_sha256=capture.sha(binary)),
            parent=parent, darwin_pid=73, tid=pid, darwin_tid=73, receiver_darwin_pid=19,
            run_started_unix_time=time.time()-1, source_sha256=capture.sha(capture.__file__))
        log = directory/'synthetic-server.log'
        first = f'[{time.time():.6f}](calls, Debug) Received call #38 (dserver_callnum_mach_msg_overwrite) from PID {pid} (73), TID {pid} (73)'
        tag = f'[P:{pid}(73)][T:{pid}(73)]'
        log.write_text(first+'\n'+f'{tag} Successfully read 24 byte(s) at {address} in process {pid} (73)\n'+
            f'{tag} Successfully read 0 byte(s) at {hex(int(address,16)+24)} in process {pid} (73)\n'+
            f'{tag} sending kmsg 0x123 to pid 19\n'+f'{tag} [KQ:81:[P:{os.getpid()}(19)]]: sending notification 0\n')
        st=log.stat();config.update(log=str(log), log_identity=[st.st_dev,st.st_ino],call_offset=0,call_sha256=capture.sha_line(first))
        path=directory/'config.json';path.write_text(json.dumps(config,indent=2)+'\n')
        return process, go, config, path

    @staticmethod
    def stop(process):
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)

    def directory(self):
        base=Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE',ROOT/'.cache/large')).resolve()
        directory=Path(tempfile.mkdtemp(prefix='mach-header-fixture-',dir=base))
        print('MACH_HEADER_FIXTURE '+str(directory),flush=True)
        return directory

    def argv(self, path, directory, gdb=None, seconds=8):
        gdb=gdb or self.gdb
        return [sys.executable,'-B',str(Path(capture.__file__).resolve()),'--config',str(path),
                '--output',str(directory/'capture'),'--gdb',gdb,'--gdb-sha256',capture.sha(gdb),'--seconds',str(seconds)]

    def test_exact_capture_header_caller_stack_signals_and_natural_fault(self):
        directory=self.directory();process,go,config,path=self.fixture(directory)
        # A 25-byte read crosses into an unmapped page; 24 is the exact extent.
        fd=os.open('/proc/%d/mem'%process.pid,os.O_RDONLY)
        try:self.assertEqual(len(os.pread(fd,25,capture.pending(config)['address'])),24)
        finally:os.close(fd)
        started=time.time();argv=self.argv(path,directory)
        result=subprocess.run(argv,capture_output=True,text=True,timeout=15)
        (directory/'invocation.json').write_text(json.dumps(dict(command=argv,config_sha256=capture.sha(path),
            exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr,elapsed_seconds=time.time()-started),indent=2)+'\n')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        snapshot=json.loads((directory/'capture/snapshot.json').read_text())
        self.assertEqual(snapshot['header']['hex'],'1300000018000000341200007856000000000000f7ffffff')
        self.assertEqual(snapshot['header']['length'],24)
        self.assertEqual(snapshot['pending_before']['address'],snapshot['header']['address'])
        self.assertIn('actual_fixture_caller',snapshot['backtrace'])
        self.assertIn('wait_for_capture',snapshot['backtrace'])
        self.assertTrue(snapshot['registers']);self.assertTrue(snapshot['register_values']['rip'])
        self.assertEqual(len(bytes.fromhex(snapshot['stack']['hex'])),snapshot['stack']['length'])
        stack_map_end = next(int(l.split()[0].split('-')[1],16)
            for l in snapshot['maps'].splitlines()
            if int(l.split()[0].split('-')[0],16) <= snapshot['stack']['address']
            < int(l.split()[0].split('-')[1],16))
        self.assertEqual(snapshot['stack']['length'],
                         min(4096,stack_map_end-snapshot['stack']['address']))
        self.assertIn('detached',snapshot['detach'].lower())
        self.assertFalse(snapshot['entry_bytes_captured'])
        self.assertIsNone(process.poll())
        go.touch();process.wait(timeout=5)
        self.assertEqual(process.returncode,-signal.SIGSEGV)
        self.assertIn('rt=1 trap=1',(directory/'fixture.stdout').read_text())

    def test_queued_signals_survive_detach_and_debugger_timeout_cleanup(self):
        self.timeout_cleanup(False)

    def test_debugger_kill_fallback_releases_target_and_preserves_signals(self):
        self.timeout_cleanup(True)

    def timeout_cleanup(self, ignore_interrupt):
        directory=self.directory();process,go,config,path=self.fixture(directory)
        # Fault injection only: a GDB Python event sleeps after attach and before
        # sourcing the unchanged capture file. SIGINT must bound and detach it.
        shim=directory/'slow-gdb'
        delay='python import time,signal; '+('signal.signal(signal.SIGINT,signal.SIG_IGN); ' if ignore_interrupt else '')+'time.sleep(20)'
        shim.write_text('#!'+sys.executable+'\nimport os,sys\na=sys.argv[1:]\nos.execv('+repr(self.gdb)+
            ',['+repr(self.gdb)+']+a[:-2]+["-ex",'+repr(delay)+']+a[-2:])\n')
        shim.chmod(0o755)
        argv=self.argv(path,directory,str(shim),seconds=1)
        tick=time.monotonic();runner=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            until=time.monotonic()+4
            while time.monotonic()<until:
                status=Path('/proc',str(process.pid),'status').read_text()
                if next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))!='0':break
                time.sleep(.005)
            else:self.fail('synthetic fixture was never attached')
            os.kill(process.pid,signal.SIGRTMIN+1);os.kill(process.pid,signal.SIGTRAP)
            stdout,stderr=runner.communicate(timeout=8)
            (directory/'timeout-invocation.json').write_text(json.dumps(dict(command=argv,exit_code=runner.returncode,
                stdout=stdout,stderr=stderr,elapsed_seconds=time.monotonic()-tick),indent=2)+'\n')
            self.assertEqual(runner.returncode,1,stdout+stderr)
            receipt=json.loads((directory/'capture/receipt.json').read_text())
            self.assertTrue(receipt['timed_out']);self.assertFalse(receipt['remaining_tracers'])
            self.assertEqual(receipt['debugger_killed'],ignore_interrupt)
            self.assertLess(time.monotonic()-tick,7)
            self.assertIsNone(process.poll(),'timeout killed the fixture')
            go.touch();process.wait(timeout=5)
            self.assertEqual(process.returncode,-signal.SIGSEGV)
            self.assertIn('rt=2 trap=2',(directory/'fixture.stdout').read_text())
        finally:
            if runner.poll() is None:runner.kill();runner.communicate(timeout=5)

    def test_refuse_completed_replaced_or_changed_call_without_attach(self):
        directory=self.directory();process,go,config,path=self.fixture(directory)
        log=Path(config['log']);original=log.read_text()
        for change in (
            original+f'[P:{process.pid}(73)][T:{process.pid}(73)] Replying to call #38 with result code 0\n',
            original+f'Received call #14 (dserver_callnum_interrupt_enter) from PID {process.pid} (73), TID {process.pid} (73)\n',
            original.replace('read 24 byte(s)','read 28 byte(s)'),
            original.replace('to pid 19','to pid 29'),
            original+'truncated'
        ):
            with self.subTest(log=change):
                log.write_text(change)
                with self.assertRaises(ValueError):capture.pending(config)
        log.write_text(original)
        config['child']['start']=str(int(config['child']['start'])+1)
        path.write_text(json.dumps(config))
        result=subprocess.run(self.argv(path,directory),capture_output=True,text=True,timeout=5)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse((directory/'capture').exists())
        self.assertIn('TracerPid:\t0',Path('/proc',str(process.pid),'status').read_text())

    def test_original_owner_contract_survives_retired_helper_but_rejects_foreign_owner(self):
        # Contract fixture only: mapped-process checks remain in the retained
        # authenticator. No original process or nested container is constructed.
        directory=self.directory();prefix=directory/'prefix';prefix.mkdir()
        (prefix/'.init.pid').write_text('101\n')
        view={n:os.readlink('/proc/self/ns/'+n) for n in ('pid','mnt')}
        nested=dict(view,pid='pid:[fixture-child]');root=dict(device=1,inode=2)
        specs={name:dict(pid=pid,start=str(pid),ppid=ppid,argv=[name])
               for name,pid,ppid in [('server',101,1),('init',102,101),('parent',103,102),('child',104,103)]}
        specs['parent']['image']='/fixture/RuntimeRoot/sbin/launchd_sim'
        specs['child'].update(image='/fixture/RuntimeRoot/bin/launchctl',argv=['launchctl','start','com.apple.lsd'])
        members={name:dict(spec,namespaces=view if name=='server' else nested,root=root,
                          nspid=[str(spec['pid'])]+([] if name=='server' else [str(spec['pid']-101)]),
                          image=dict(mapping='1000-2000 r-xp 0 00:9e 1 /fixture/image'))
                 for name,spec in specs.items()}
        # Actual retained layout: our init is on the prefix overlay (0:158),
        # while original Apple images resolve through symlinks to FUSE (0:142).
        for name in ('parent','child'):
            members[name]['image']['mapping']='1000-2000 r-xp 0 00:8e 2 '+specs[name]['image']
        owner=dict(schema='nested-helper-owner-v1',owner='xsim-bootstrap',prefix=str(prefix),root=root,
                   roles=dict(server=specs['server'],init=specs['init'],target=dict(pid=99999999)),
                   observer=dict(pid=100,start='100',namespaces=view),provider_snapshot_sha256='fixture-snapshot',
                   overlay=dict(mountpoint='/fixture',lowerdir='/lower',upperdir=str(prefix),workdir='/work'))
        receipt={k:owner[k] for k in ('owner','prefix','root','provider_snapshot_sha256')}
        receipt.update(server=specs['server'],namespaces=view)
        startup=directory/'startup.json';startup.write_text(json.dumps(receipt))
        owner.update(startup=str(startup),startup_sha256=capture.sha(startup))
        context=directory/'context.json';context.write_text(json.dumps(owner))
        binding=directory/'auth.py';binding.write_text('# deterministic owner contract fixture\n')
        config=dict(child=specs['child'],parent=specs['parent'],darwin_pid=3,receiver_darwin_pid=2,
                    owner_auth=dict(path=str(binding),sha256=capture.sha(binding)),
                    owner_context=dict(path=str(context),sha256=capture.sha(context)))
        calls=[]
        def stable(spec,tracer=0):
            calls.append(spec['pid'])
            return next(m for m in members.values() if m['pid']==spec['pid'])
        auth=SimpleNamespace(_stable_member=stable,process_identity=lambda pid,start:dict(state='S'),
                             _namespace_links=lambda pid,proc:view)
        spec=SimpleNamespace(loader=SimpleNamespace(exec_module=lambda module:None))
        read_text=Path.read_text
        mount=f'10 9 0:158 / /fixture rw - overlay overlay rw,lowerdir=/lower,upperdir={prefix},workdir=/work\n'
        def text(path,*args,**kwargs):
            if str(path).startswith('/proc/') and path.name=='mountinfo':return mount
            return read_text(path,*args,**kwargs)
        with mock.patch.object(capture.importlib.util,'spec_from_file_location',return_value=spec), \
             mock.patch.object(capture.importlib.util,'module_from_spec',return_value=auth), \
             mock.patch.object(Path,'read_text',text):
            result=capture.authenticate(config)
            self.assertEqual(calls,[101,102,103,104])
            self.assertFalse(result['owner']['retired_helper_required'])
            members['child']['root']=dict(device=99,inode=2)
            with self.assertRaisesRegex(ValueError,'foreign nested target view'):capture.authenticate(config)
            members['child']['root']=root
            members['parent']['namespaces']=view
            with self.assertRaisesRegex(ValueError,'foreign nested target view'):capture.authenticate(config)
            members['parent']['namespaces']=nested
            mapping=members['init']['image']['mapping']
            members['init']['image']['mapping']=mapping.replace('00:9e','00:8e')
            with self.assertRaisesRegex(ValueError,'mapped image outside prefix mount'):capture.authenticate(config)
            members['init']['image']['mapping']=mapping
            (prefix/'.init.pid').write_text('999\n')
            with self.assertRaisesRegex(ValueError,'wrong server/startup'):capture.authenticate(config)
