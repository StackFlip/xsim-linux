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
    def test_ready_event_keeps_original_nested_task_membership(self):
        from tools.observe_native_exec_path import SelectedOpenStop
        with tempfile.TemporaryDirectory() as directory:
            control=SelectedOpenStop([{'pid':1,'birth':'original'}],Path(directory)/'trace',b'/selected')
            control.live={1:{'pid':1,'birth':'original'}}
            control.emit('ready',targets=control.targets,tasks=control.live)
            control.live[2]={'pid':2,'birth':'later'}
            control.live[1]['birth']='changed'
            control.targets[0]['birth']='changed'
            control.emit('descendant',tid=2)
            record=json.loads((control.out/'events.json').read_text())[0]
            self.assertEqual(set(record['tasks']),{'1'})
            self.assertEqual(record['tasks']['1']['birth'],'original')
            self.assertEqual(record['targets'][0]['birth'],'original')
            control.live.clear()
            self.assertEqual(control.events[0]['tasks'][1]['birth'],'original')

    def test_event_publication_keeps_previous_snapshot_during_write(self):
        from unittest.mock import patch
        from tools.observe_native_exec_path import SelectedOpenStop
        with tempfile.TemporaryDirectory() as directory:
            control=SelectedOpenStop([],Path(directory)/'trace',b'/selected')
            control.emit('ready')
            published=control.out/'events.json'
            previous=published.read_text()
            write_text=Path.write_text
            def delayed_write(path, content, *args, **kwargs):
                # Expose the truncate/write window without scheduler timing.
                write_text(path,'')
                self.assertEqual(published.read_text(),previous)
                self.assertEqual(json.loads(published.read_text())[0]['kind'],'ready')
                return write_text(path,content,*args,**kwargs)
            with patch.object(Path,'write_text',delayed_write):
                control.emit('detached',tasks=[])
            self.assertEqual([e['kind'] for e in json.loads(published.read_text())],
                ['ready','detached'])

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
            code='''import ctypes,os,signal,sys,mmap
ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0)
signal.signal(signal.SIGRTMIN+1,lambda *a:None)
signal.signal(signal.SIGTRAP,lambda *a:None)
print('ready',flush=True)
sys.stdin.readline()
os.kill(os.getpid(),signal.SIGRTMIN+1)
trap=mmap.mmap(-1,2,prot=mmap.PROT_READ|mmap.PROT_WRITE|mmap.PROT_EXEC);trap.write(bytes.fromhex('ccc3'));ctypes.CFUNCTYPE(None)(ctypes.addressof(ctypes.c_char.from_buffer(trap)))()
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

class SyscallArgumentControls(unittest.TestCase):
    def test_syscall_info_extents_before_decoding(self):
        import struct
        from tools.observe_native_exec_path import decode_syscall_info
        raw=bytearray(128);struct.pack_into('<B3xIQQ',raw,0,1,0xc000003e,0x1234,0x5678)
        struct.pack_into('<7Q',raw,24,257,0xffffffffffffff9c,0x1000,0,0,0,0)
        info=decode_syscall_info(raw,80)
        self.assertEqual(info['args'],[0xffffffffffffff9c,0x1000,0,0,0,0])
        self.assertEqual(info['number'],257);self.assertEqual(len(bytes.fromhex(info['raw_hex'])),80)
        for size in (0,23,24,79,129):
            with self.subTest(size=size),self.assertRaisesRegex(RuntimeError,'extent'):decode_syscall_info(raw,size)
        with self.assertRaisesRegex(RuntimeError,'extent'):decode_syscall_info(raw[:79],80)
        raw[0]=2;struct.pack_into('<q',raw,24,-2);raw[32]=1
        with self.assertRaisesRegex(RuntimeError,'extent'):decode_syscall_info(raw,32)
        self.assertEqual(decode_syscall_info(raw,33)['result'],-2)
        self.assertEqual(decode_syscall_info(raw,33)['is_error'],1)

    def test_pathname_requires_actual_bounded_nul(self):
        from tools.observe_native_exec_path import bounded_pathname
        expected=b'/selected/path'
        storage=ctypes.create_string_buffer(expected+b'\0')
        with Path('/proc/self/mem').open('rb',buffering=0) as stream:
            row=bounded_pathname(lambda address,size:os.pread(stream.fileno(),size,address),ctypes.addressof(storage),64)
        self.assertEqual(bytes.fromhex(row['path_hex']),expected)
        self.assertEqual(bytes.fromhex(row['raw_hex']),expected+b'\0')
        self.assertEqual(row['pointer'],ctypes.addressof(storage))
        for raw in (b'',expected,b'x'*64):
            with self.subTest(raw=raw),self.assertRaisesRegex(RuntimeError,'unterminated|short'):
                bounded_pathname(lambda address,size:raw,1,64)
        with self.assertRaisesRegex(RuntimeError,'pointer'):bounded_pathname(lambda a,n:b'\0',0,64)


class DirectStopControls(unittest.TestCase):
    def test_selected_missing_open_signals_fork_exec_fault_order_and_live_detach(self):
        from tools.observe_native_exec_path import DirectTrace
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory);visible=d/'visible';visible.mkdir();(visible/'link').symlink_to('/missing-xsim-r32/leaf')
            selected=os.fsencode(visible/'link')
            code='''import ctypes,os,signal,sys,mmap
ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0)
signal.signal(signal.SIGRTMIN+1,lambda *a:None)
signal.signal(signal.SIGTRAP,lambda *a:None)
print('ready',flush=True);sys.stdin.readline()
os.kill(os.getpid(),signal.SIGRTMIN+1);trap=mmap.mmap(-1,2,prot=mmap.PROT_READ|mmap.PROT_WRITE|mmap.PROT_EXEC);trap.write(bytes.fromhex('ccc3'));ctypes.CFUNCTYPE(None)(ctypes.addressof(ctypes.c_char.from_buffer(trap)))()
pid=os.fork()
if pid==0:os.execv('/bin/true',['/bin/true'])
os.waitpid(pid,0)
try:os.open(sys.argv[1],os.O_RDONLY)
except OSError as e:print('errno',e.errno,flush=True)
sys.stdin.readline()
ctypes.string_at(0)
'''
            child=subprocess.Popen([sys.executable,'-u','-c',code,os.fsdecode(selected)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            trace=None
            try:
                self.assertEqual(child.stdout.readline(),'ready\n');target=identity(child.pid)
                trace=DirectTrace([child.pid],d/'direct',selected,5)
                child.stdin.write('\n');child.stdin.flush()
                self.assertEqual(child.stdout.readline(),'errno 2\n')
                trace.child.wait(timeout=10);trace.finish()
                events=json.loads((d/'direct/events.json').read_text())
                kinds=[e['kind'] for e in events]
                self.assertLess(kinds.index('selected-entry'),kinds.index('selected-return'))
                self.assertIn('exec',kinds);self.assertIn('descendant',kinds)
                self.assertEqual([e['signal'] for e in events if e['kind']=='signal' and e['signal']!=signal.SIGCHLD],[signal.SIGRTMIN+1,signal.SIGTRAP])
                event=next(e for e in events if e['kind']=='selected-return')
                entry=next(e for e in events if e['kind']=='selected-entry')
                self.assertEqual(len(entry['args']),6)
                self.assertEqual(entry['path_pointer'],entry['args'][0 if entry['number']==2 else 1])
                self.assertEqual(bytes.fromhex(entry['pathname']['raw_hex']),selected+b'\0')
                self.assertGreaterEqual(entry['syscall_info']['returned_size'],80)
                self.assertGreaterEqual(event['syscall_info']['returned_size'],33)
                self.assertEqual(event['errno'],2)
                self.assertEqual(event['context']['identity'],target)
                self.assertEqual(event['context']['components'][-1]['errno'],2)
                self.assertTrue(any('symlink_hex' in row for row in event['context']['components']))
                self.assertIn('sha256',event['context']['issuing_mapping'])
                self.assertEqual(tasks_untraced(target)['tasks'],{str(child.pid):0})
                child.stdin.write('\n');child.stdin.flush();self.assertEqual(child.wait(timeout=5),-signal.SIGSEGV)
            finally:
                if trace and not trace.finished:trace.finish()
                if child.poll() is None:child.kill();child.wait()
                for stream in (child.stdin,child.stdout,child.stderr):stream.close()

    def test_real_timeout_detaches_same_birth(self):
        from tools.observe_native_exec_path import DirectTrace
        with tempfile.TemporaryDirectory() as directory:
            child=subprocess.Popen([sys.executable,'-u','-c',"import ctypes,time,threading;threading.Thread(target=lambda:time.sleep(20),daemon=True).start();ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0);print('ready',flush=True);time.sleep(20)"],stdout=subprocess.PIPE)
            try:
                self.assertEqual(child.stdout.readline(),b'ready\n');target=identity(child.pid)
                trace=DirectTrace([child.pid],Path(directory)/'timeout',b'/missing-selected-r32',.2)
                trace.child.wait(timeout=5)
                with self.assertRaisesRegex(RuntimeError,'observer failed'):trace.finish()
                self.assertIsNone(child.poll());self.assertEqual(len(tasks_untraced(target)['tasks']),2);self.assertFalse(any(tasks_untraced(target)['tasks'].values()))
            finally:child.kill();child.wait();child.stdout.close()

    def test_actual_fault_and_attach_birth_and_busy_refusals(self):
        from tools.observe_native_exec_path import DirectTrace, SelectedOpenStop
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory)
            child=subprocess.Popen([sys.executable,'-u','-c',"import ctypes,sys;ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0);print('ready',flush=True);sys.stdin.readline();ctypes.string_at(0)"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            try:
                self.assertEqual(child.stdout.readline(),'ready\n');target=identity(child.pid)
                bad=SelectedOpenStop([dict(target,birth='0')],d/'bad',b'/missing-r32')
                with self.assertRaisesRegex(RuntimeError,'attach lifetime'):bad.run()
                trace=DirectTrace([child.pid],d/'fault',b'/missing-r32',3)
                with self.assertRaisesRegex(RuntimeError,'remains attached'):
                    DirectTrace([child.pid],d/'busy',b'/missing-r32')
                child.stdin.write('\n');child.stdin.flush();trace.child.wait(timeout=5);trace.finish()
                self.assertEqual(child.wait(timeout=5),-signal.SIGSEGV)
                events=json.loads((d/'fault/events.json').read_text())
                self.assertIn(signal.SIGSEGV,[e['signal'] for e in events if e['kind']=='signal'])
                self.assertIn('terminal',[e['kind'] for e in events])
            finally:
                if child.poll() is None:child.kill();child.wait()
                child.stdin.close();child.stdout.close()

    def test_actual_private_user_mount_pid_namespaces(self):
        # Execute the exact production stop + fork/exec/root traversal fixture in
        # independently created namespaces, rather than simulating proc records.
        env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parent)+os.pathsep+str(Path(__file__).resolve().parents[1]))
        result=subprocess.run(['unshare','-Urmpf','--mount-proc',sys.executable,'-B','-m','unittest',
            'test_native_exec_path.DirectStopControls.test_selected_missing_open_signals_fork_exec_fault_order_and_live_detach'],
            env=env,capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_real_attach_deadline_detaches(self):
        from tools.observe_native_exec_path import SelectedOpenStop
        with tempfile.TemporaryDirectory() as directory:
            child=subprocess.Popen([sys.executable,'-u','-c',"import ctypes,time;ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0);print('ready',flush=True);time.sleep(20)"],stdout=subprocess.PIPE)
            try:
                self.assertEqual(child.stdout.readline(),b'ready\n');target=identity(child.pid)
                control=SelectedOpenStop([target],Path(directory)/'late',b'/missing-r32',.000001)
                with self.assertRaises(TimeoutError):control.run()
                self.assertEqual(tasks_untraced(target)['tasks'],{str(child.pid):0})
            finally:child.kill();child.wait();child.stdout.close()

    def test_selected_visible_file_actual_return(self):
        from tools.observe_native_exec_path import DirectTrace
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory);path=d/'visible';path.write_bytes(b'known authored fixture')
            child=subprocess.Popen([sys.executable,'-u','-c',"import ctypes,sys,os;ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0);print('ready',flush=True);sys.stdin.readline();fd=os.open(sys.argv[1],os.O_RDONLY);print(os.read(fd,99),flush=True);sys.stdin.readline()",str(path)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            trace=None
            try:
                self.assertEqual(child.stdout.readline(),'ready\n');trace=DirectTrace([child.pid],d/'trace',os.fsencode(path),5)
                child.stdin.write('\n');child.stdin.flush();self.assertEqual(child.stdout.readline(),"b'known authored fixture'\n")
                trace.child.wait(timeout=5);trace.finish()
                events=json.loads((d/'trace/events.json').read_text());result=next(e for e in events if e['kind']=='selected-return')
                self.assertGreaterEqual(result['result'],0);self.assertEqual(result['errno'],0)
                self.assertEqual(result['context']['components'][-1]['inode'],path.stat().st_ino)
                self.assertEqual(tasks_untraced(identity(child.pid))['tasks'],{str(child.pid):0})
            finally:
                if trace and not trace.finished:trace.finish()
                if child.poll() is None:child.kill();child.wait()
                child.stdin.close();child.stdout.close()

    def test_actual_stopped_attach_refusal_preserves_stop(self):
        from tools.observe_native_exec_path import SelectedOpenStop
        with tempfile.TemporaryDirectory() as directory:
            child=subprocess.Popen([sys.executable,'-u','-c',"import ctypes,time;ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0);print('ready',flush=True);time.sleep(20)"],stdout=subprocess.PIPE)
            try:
                self.assertEqual(child.stdout.readline(),b'ready\n');target=identity(child.pid)
                os.kill(child.pid,signal.SIGSTOP);os.waitpid(child.pid,os.WUNTRACED)
                control=SelectedOpenStop([target],Path(directory)/'stopped',b'/missing-r32')
                with self.assertRaisesRegex(RuntimeError,'attach-time target already stopped'):control.run()
                self.assertIn('State:\tT',Path('/proc',str(child.pid),'status').read_text())
                self.assertEqual(tasks_untraced(target)['tasks'],{str(child.pid):0})
            finally:child.kill();child.wait();child.stdout.close()


class ChildOnlyControls(unittest.TestCase):
    def test_parent_client_worker_progress_during_selected_child_hold(self):
        for variant in ('visible','missing','symlink'):
            with self.subTest(variant=variant):self.run_fixture(variant)

    def run_fixture(self,variant,refusal=None):
        import select,time
        from tools.observe_native_exec_path import DirectTrace
        from tools.run_native_fullpath_receiving import consume_child_selection
        # Small authored fixtures belong on the host temp filesystem, away from
        # live cache-disk I/O. Remove them after copying any requested evidence.
        with tempfile.TemporaryDirectory(prefix='child-only-') as directory:
            d=Path(directory);visible=d/'visible';visible.write_bytes(b'authored bytes')
            path=visible if variant=='visible' else d/'absent'/'leaf'
            if variant=='symlink':
                path=d/'link';path.symlink_to(d/'absent'/'leaf')
            intermediate='''import os,sys,ctypes,signal,mmap,time,json
pid=os.fork()
if pid==0:
 signal.signal(signal.SIGRTMIN+1,lambda *a:None)
 signal.signal(signal.SIGTRAP,lambda *a:None)
 os.kill(os.getpid(),signal.SIGRTMIN+1)
 trap=mmap.mmap(-1,2,prot=7);trap.write(bytes.fromhex('ccc3'));ctypes.CFUNCTYPE(None)(ctypes.addressof(ctypes.c_char.from_buffer(trap)))()
 try:fd=os.open(sys.argv[1],os.O_RDONLY);os.close(fd)
 except OSError:pass
 ctypes.string_at(0)
waited,status=os.waitpid(pid,0)
print(json.dumps(dict(kind="post-detach-wait",pid=waited,status=status,ns=time.monotonic_ns())),flush=True)
'''
            if refusal=='exec-migration':intermediate="import threading,os; t=threading.Thread(target=lambda:os.execv('/bin/true',['/bin/true']));t.start();t.join()"
            if refusal=='early-exit':intermediate=intermediate.replace(' try:fd=os.open',' os._exit(9)\n try:fd=os.open')
            if refusal=='group-stop':intermediate=intermediate.replace(' try:fd=os.open',' os.kill(os.getpid(),signal.SIGSTOP)\n try:fd=os.open')
            parent='''import os,sys,ctypes,threading,queue,time,json
ctypes.CDLL(None).prctl(0x59616d61,-1,0,0,0)
requests=queue.Queue();acks=queue.Queue()
def worker():
 count=0
 while True:
  token=requests.get()
  if token is None:return
  count+=1;acks.put((token,count,time.monotonic_ns(),threading.get_native_id()))
t=threading.Thread(target=worker);t.start()
print(json.dumps(dict(kind='ready',pid=os.getpid(),ns=time.monotonic_ns())),flush=True)
for line in sys.stdin:
 if line.strip()=='load':
  pid=os.fork()
  if pid==0:os.execv(sys.executable,[sys.executable,'-u','-c',sys.argv[1],sys.argv[2]])
  print(json.dumps(dict(kind='forked',pid=pid,ns=time.monotonic_ns())),flush=True)
 elif line.strip()=='progress':
  requests.put('counted');token,count,ns,tid=acks.get()
  print(json.dumps(dict(kind='worker-ack',job_accepted=True,job_pid=pid,token=token,count=count,ns=ns,tid=tid,ack_ns=time.monotonic_ns())),flush=True)
 elif line.strip()=='quit':break
requests.put(None);t.join();os.waitpid(pid,0)
'''
            child=subprocess.Popen([sys.executable,'-u','-c',parent,intermediate,str(path)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            trace=None;records=[]
            def receive():
                self.assertTrue(select.select([child.stdout],[],[],5)[0],'parent/client progress deadline')
                row=json.loads(child.stdout.readline());records.append(row);return row
            def milestone(file):
                deadline=time.monotonic()+5
                while not file.exists():
                    if trace.child.poll() is not None:
                        self.fail(Path(str(trace.out)+'.stderr').read_text())
                    if time.monotonic()>deadline:self.fail('fixture milestone deadline '+file.name)
                    time.sleep(.001)
            try:
                self.assertEqual(receive()['kind'],'ready')
                deadline=time.monotonic()+(2 if refusal=='missing-handshake' else 10)
                cmd=[sys.executable,'-u','-c',intermediate,str(path)]
                contract=dict(parent=identity(child.pid),path_hex=os.fsencode(path).hex(),deadline=deadline,
                    exe_sha256=digest('/proc/%d/exe'%child.pid),cmdline_hex=b''.join(os.fsencode(a)+b'\0' for a in cmd).hex(),
                    mount_namespace=os.readlink('/proc/%d/ns/mnt'%child.pid),hold_entry=True,
                    mapped_files={str(Path(sys.executable).resolve()):digest('/proc/%d/exe'%child.pid)})
                if refusal in ('exe_sha256','cmdline_hex','mount_namespace'):contract[refusal]='incorrect'
                if refusal=='mapped_files':contract['mapped_files']={str(Path(sys.executable).resolve()):'0'*64}
                trace=DirectTrace([child.pid],d/'trace',os.fsencode(path),contract=contract,deadline=deadline)
                request_ns=time.monotonic_ns();child.stdin.write('load\n');child.stdin.flush()
                accepted=receive();self.assertEqual(accepted['kind'],'forked')
                if refusal in ('exe_sha256','cmdline_hex','mount_namespace','mapped_files','early-exit','group-stop','exec-migration'):
                    if refusal in ('early-exit','group-stop'):
                        milestone(trace.out/'selection-ready');consume_child_selection(trace,contract)
                    trace.child.wait(timeout=5)
                    with self.assertRaisesRegex(RuntimeError,'observer failed'):trace.finish()
                    error=Path(str(trace.out)+'.stderr').read_text()
                    expected_error={'exe_sha256':'exe_sha256 mismatch','cmdline_hex':'cmdline_hex mismatch',
                        'mount_namespace':'mount_namespace mismatch','mapped_files':'mapping hash mismatch',
                        'early-exit':'exited before open return','group-stop':'group stop refused',
                        'exec-migration':'exec TID migration requires separate qualification'}
                    if refusal in expected_error:self.assertIn(expected_error[refusal],error)
                    self.assertFalse(any(tasks_untraced(identity(child.pid))['tasks'].values()))
                    if refusal=='group-stop':
                        events=json.loads((trace.out/'events.json').read_text())
                        selected=next(e['child'] for e in events if e['kind']=='selection')
                        self.assertEqual(identity(selected['tid']),selected['identity'])
                        os.kill(selected['tid'],signal.SIGCONT)
                    child.stdin.write('quit\n');child.stdin.flush();self.assertEqual(child.wait(timeout=5),0)
                    return
                milestone(trace.out/'selection-ready')
                if refusal=='missing-handshake':
                    trace.child.wait(timeout=5)
                    with self.assertRaisesRegex(RuntimeError,'observer failed'):trace.finish()
                    self.assertFalse(any(tasks_untraced(identity(child.pid))['tasks'].values()))
                    child.stdin.write('quit\n');child.stdin.flush();self.assertEqual(child.wait(timeout=5),0)
                    return
                if refusal in ('wrong-child','wrong-birth','wrong-order','consumer-backing'):
                    original=(trace.out/'events.json').read_text();events=json.loads(original)
                    selection=next(e for e in events if e['kind']=='selection')
                    if refusal=='wrong-child':selection['child']['tid']+=1000000
                    if refusal=='wrong-birth':selection['child']['identity']['birth']='0'
                    if refusal=='wrong-order':events.reverse()
                    if refusal=='consumer-backing':next(iter(selection['mapped_files'].values()))['sha256']='0'*64
                    (trace.out/'events.json').write_text(json.dumps(events))
                    try:
                        with self.assertRaises(RuntimeError):consume_child_selection(trace,contract)
                        self.assertFalse((trace.out/'selection-consumed').exists())
                        refused=[json.loads(p.read_text()) for p in trace.out.glob('consumer-attempt-*.json')]
                        self.assertEqual(len(refused),1)
                        self.assertEqual(refused[0]['outcome'],'rejected')
                        self.assertEqual(json.loads(refused[0]['events_raw']),events)
                        self.assertFalse(refused[0]['acknowledged'])
                        self.assertTrue(refused[0]['error'])
                    finally:(trace.out/'events.json').write_text(original)
                selected=consume_child_selection(trace,contract)
                milestone(trace.out/'entry-held')
                self.assertEqual(tasks_untraced(identity(child.pid))['tasks'][str(child.pid)],0)
                child.stdin.write('progress\n');child.stdin.flush();ack=receive()
                self.assertEqual((ack['kind'],ack['count']),('worker-ack',1))
                self.assertTrue(ack['job_accepted']);self.assertEqual(ack['job_pid'],accepted['pid'])
                (trace.out/'entry-consumed').touch()
                trace.child.wait(timeout=5);trace.finish()
                events=json.loads((trace.out/'events.json').read_text());kinds=[e['kind'] for e in events]
                entry=next(e for e in events if e['kind']=='selected-entry')
                result=next(e for e in events if e['kind']=='selected-return')
                self.assertLess(request_ns,accepted['ns']);self.assertLess(accepted['ns'],ack['ns'])
                self.assertLess(entry['monotonic_ns'],ack['ns']);self.assertLess(ack['ack_ns'],result['monotonic_ns'])
                self.assertEqual(result['errno'],0 if variant=='visible' else 2)
                self.assertEqual(entry['tid'],selected['child']['tid'])
                self.assertIn('sha256',result['context']['issuing_mapping'])
                self.assertEqual(kinds.count('exec'),1)
                signals=[e['signal'] for e in events if e['kind']=='signal']
                self.assertIn(signal.SIGRTMIN+1,signals);self.assertIn(signal.SIGTRAP,signals)
                self.assertLess(kinds.index('selection-ready'),kinds.index('selection-consumed'))
                self.assertFalse(any(tasks_untraced(identity(child.pid))['tasks'].values()))
                if variant=='symlink':self.assertTrue(any('symlink_hex' in r for r in result['context']['components']))
                child.stdin.write('quit\n');child.stdin.flush();self.assertEqual(child.wait(timeout=5),0)
                waited=receive();self.assertEqual(waited['kind'],'post-detach-wait')
                self.assertTrue(os.WIFSIGNALED(waited['status']))
                self.assertEqual(os.WTERMSIG(waited['status']),signal.SIGSEGV)
                self.assertGreater(waited['ns'],result['monotonic_ns'])
                retain=os.environ.get('XSIM_CHILD_FIXTURE_EVIDENCE')
                if retain and not refusal:
                    import shutil
                    target=Path(retain)/variant;target.mkdir(parents=True,exist_ok=False)
                    shutil.copytree(trace.out,target/'trace')
                    (target/'progress.json').write_text(json.dumps(dict(request_ns=request_ns,records=records,contract=contract,selection=selected),indent=2)+'\n')
            finally:
                if trace and not trace.finished:
                    try:trace.finish()
                    except RuntimeError:pass
                if trace:
                    (d/'fixture-location.json').write_text(json.dumps(dict(trace=str(trace.out),refusal=refusal,variant=variant)))
                if trace and (trace.out/'events.json').exists():
                    events=json.loads((trace.out/'events.json').read_text())
                    for event in events:
                        if event['kind']=='selection':
                            selected=event['child']
                            try:
                                if identity(selected['tid'])==selected['identity']:os.kill(selected['tid'],signal.SIGCONT)
                            except (ProcessLookupError,FileNotFoundError):pass
                    retain=os.environ.get('XSIM_CHILD_FIXTURE_EVIDENCE')
                    if retain and refusal:
                        import shutil
                        target=Path(retain)/('negative-'+refusal);target.mkdir(parents=True,exist_ok=False)
                        shutil.copytree(trace.out,target/'trace')
                        (target/'observer.stderr').write_bytes(Path(str(trace.out)+'.stderr').read_bytes())
                if child.poll() is None:child.kill();child.wait()
                for stream in (child.stdin,child.stdout,child.stderr):stream.close()

    def test_live_mapping_namespace_and_missing_handshake_refusals(self):
        for refusal in ('exe_sha256','cmdline_hex','mount_namespace','mapped_files','missing-handshake','early-exit','group-stop','exec-migration','wrong-child','wrong-birth','wrong-order','consumer-backing'):
            with self.subTest(refusal=refusal):self.run_fixture('visible',refusal)

    def test_contract_refusals_before_attach(self):
        import time
        from tools.observe_native_exec_path import ChildOnlyOpenStop
        with tempfile.TemporaryDirectory() as directory:
            target=identity(os.getpid());deadline=time.monotonic()+5
            valid=dict(parent=target,path_hex=b'/selected'.hex(),deadline=deadline)
            for index,(field,value,pattern) in enumerate((('parent',dict(target,birth='0'),'parent'),('path_hex','00','path'),('deadline',deadline+1,'deadline'))):
                with self.assertRaisesRegex(ValueError,pattern):
                    ChildOnlyOpenStop([target],Path(directory)/str(index),b'/selected',dict(valid,**{field:value}),deadline)
            with self.assertRaisesRegex(ValueError,'exhausted'):
                ChildOnlyOpenStop([target],Path(directory)/'expired',b'/selected',valid,time.monotonic()-1)


class ChildOnlyNamespaces(unittest.TestCase):
    def test_child_transfer_in_private_user_mount_pid_namespaces(self):
        env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parent)+os.pathsep+str(Path(__file__).resolve().parents[1]))
        env.pop('XSIM_CHILD_FIXTURE_EVIDENCE',None)
        result=subprocess.run(['unshare','-Urmpf','--mount-proc',sys.executable,'-B','-m','unittest',
            'test_native_exec_path.ChildOnlyControls'],env=env,capture_output=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stderr.decode())


class ExactVmaDiagnosticTests(unittest.TestCase):
    def test_proc_eof_bound_and_inherited_deadline(self):
        import time
        from tools.observe_native_exec_path import read_bounded_proc
        fd=os.open('/proc/self',os.O_RDONLY|os.O_DIRECTORY)
        try:
            expected=Path('/proc/self/mountinfo').read_text()
            self.assertEqual(read_bounded_proc(fd,'mountinfo',time.monotonic()+2),expected)
            with self.assertRaisesRegex(RuntimeError,'bound exceeded'):
                read_bounded_proc(fd,'mountinfo',time.monotonic()+2,limit=8)
            with self.assertRaisesRegex(TimeoutError,'deadline'):
                read_bounded_proc(fd,'mountinfo',time.monotonic()-1)
        finally:os.close(fd)

    def test_held_exact_descriptor_or_exact_refusal_then_signal_fault_reap(self):
        from tools.observe_native_exec_path import measure_exact_vma_backing
        code='''import ctypes,os,signal,sys,mmap
signal.signal(signal.SIGRTMIN+1,lambda *a:None)
signal.signal(signal.SIGTRAP,lambda *a:None)
print('ready',flush=True)
sys.stdin.readline()
os.kill(os.getpid(),signal.SIGRTMIN+1)
trap=mmap.mmap(-1,2,prot=7);trap.write(bytes.fromhex('ccc3'))
ctypes.CFUNCTYPE(None)(ctypes.addressof(ctypes.c_char.from_buffer(trap)))()
ctypes.string_at(0)
'''
        with tempfile.TemporaryDirectory() as directory:
            child=subprocess.Popen([sys.executable,'-u','-c',code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                self.assertEqual(child.stdout.readline(),b'ready\n')
                maps=Path('/proc',str(child.pid),'maps').read_text()
                path=next(l.split(None,5)[5] for l in maps.splitlines() if 'r-xp' in l and l.endswith(os.path.realpath(sys.executable)))
                vma=next(l.split()[0] for l in maps.splitlines() if 'r-xp' in l and l.endswith(path))
                result=measure_exact_vma_backing(child.pid,path,digest(path),Path(directory)/'hold',vma=vma)
                export=os.environ.get('XSIM_BACKING_CONTROL_EXPORT')
                if export:
                    Path(export).mkdir(parents=True,exist_ok=True)
                    Path(export,'preassert-exact-vma.json').write_text(json.dumps(result,indent=2)+'\n')
                self.assertFalse(result['authenticated']);self.assertFalse(result['acknowledged'])
                self.assertTrue(result['descriptors_closed'])
                self.assertIn('mountinfo',result['before']['self'])
                self.assertIn('maps',result['before'][str(child.pid)])
                if result['result']=='refused':
                    self.assertIn('failed_context',result)
                    self.assertIsNotNone(result['errno'])
                    self.assertEqual(result['descriptors'][0]['errno'],result['errno'])
                else:
                    self.assertTrue(result['exact_map_files_reopened'])
                    self.assertEqual(len(result['descriptors']),2)
                    self.assertTrue(result['held_through_validation'])
                    self.assertEqual(result['helper_wait_status'],0)
                    if result['interfaces'][0].get('target_descriptor'):
                        helper=json.loads(Path(result['target_view_context_path']).read_text())
                        self.assertEqual(helper['target_maps'],result['before'][str(child.pid)]['maps'])
                        self.assertEqual(helper['target_mountinfo'],result['before'][str(child.pid)]['mountinfo'])
                        if export:
                            Path(export,'target-view-context.json').write_text(json.dumps(helper,indent=2)+'\n')
                self.assertEqual(tasks_untraced(identity(child.pid))['tasks'],{str(child.pid):0})
                events=json.loads((Path(directory)/'hold/events.json').read_text())
                self.assertIn('detached',[e['kind'] for e in events])
                child.stdin.write(b'\n');child.stdin.flush()
                self.assertEqual(child.wait(timeout=5),-signal.SIGSEGV)
                export=os.environ.get('XSIM_BACKING_CONTROL_EXPORT')
                if export:
                    Path(export).mkdir(parents=True,exist_ok=True)
                    Path(export,'exact-vma.json').write_text(json.dumps(dict(result=result,events=events,child_returncode=child.returncode),indent=2)+'\n')
            finally:
                if child.poll() is None:child.kill();child.wait()
                for stream in (child.stdin,child.stdout,child.stderr):stream.close()

    def test_real_independent_consumer_object_digest_deadline_and_lifetime(self):
        import time
        from tools.observe_native_exec_path import BackingHold, child_identity, consume_exact_vma_backing
        with tempfile.TemporaryDirectory() as directory:
            image=Path(directory)/'mapped';other=Path(directory)/'same-content'
            image.write_bytes(b'x'*4096);other.write_bytes(image.read_bytes());image_pin=digest(image)
            code="import mmap,sys;f=open(sys.argv[1],'rb');m=mmap.mmap(f.fileno(),0,prot=5);print('ready',flush=True);sys.stdin.readline()"
            child=subprocess.Popen([sys.executable,'-u','-c',code,str(image)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            results=[];hold=None
            try:
                self.assertEqual(child.stdout.readline(),b'ready\n')
                hold=BackingHold([identity(child.pid)],Path(directory)/'hold',b'/unused',15)
                hold.attach();root=Path('/proc',str(child.pid))
                def context():
                    return dict(target=child_identity(child.pid),maps=(root/'maps').read_text(),
                        mountinfo=(root/'mountinfo').read_text(),
                        links={n:os.readlink(root/n) for n in ('ns/pid','ns/user','ns/mnt','root','cwd')},
                        tasks={p.name:(p/'status').read_text() for p in (root/'task').iterdir()})
                expected=context();row=next(l for l in expected['maps'].splitlines() if l.endswith(str(image)))
                try:fd=os.open(root/'map_files'/row.split()[0],os.O_RDONLY)
                except OSError as error:
                    results.append(dict(interface='exact map_files',errno=error.errno))
                    self.assertIn(error.errno,(1,13))
                else:
                    try:
                        def metadata(fd):
                            st=os.fstat(fd)
                            return dict(device=st.st_dev,inode=st.st_ino,size=st.st_size,mode=st.st_mode,
                                mtime_ns=st.st_mtime_ns,ctime_ns=st.st_ctime_ns)
                        def check(name,descriptor=fd,pin=None,deadline=None,baseline=None):
                            r=consume_exact_vma_backing(child.pid,row,pin or image_pin,descriptor,
                                metadata(descriptor),baseline or expected,
                                hold.deadline if deadline is None else deadline,lambda *a,**k:None)
                            results.append(dict(control=name,result=r));return r
                        self.assertTrue(check('positive')['relation_validated'])
                        with other.open('rb') as different:
                            r=check('same-content-distinct-object',different.fileno())
                            self.assertFalse(r['relation_validated']);self.assertIn('distinct backing',r['error'])
                        self.assertFalse(check('wrong-digest',pin='0'*64)['relation_validated'])
                        self.assertFalse(check('expired',deadline=time.monotonic()-1)['relation_validated'])
                        # Real metadata/lifetime change, while the VMA and fd remain held.
                        image.unlink()
                        self.assertFalse(check('unlinked-object')['relation_validated'])
                        self.assertFalse(check('prior-lifetime',baseline={**expected,'target':{}})['relation_validated'])
                    finally:os.close(fd)
            finally:
                if hold:hold.finish()
                child.stdin.write(b'\n');child.stdin.flush()
                self.assertEqual(child.wait(timeout=5),0)
                for stream in (child.stdin,child.stdout,child.stderr):stream.close()
                export=os.environ.get('XSIM_BACKING_CONTROL_EXPORT')
                if export:
                    Path(export).mkdir(parents=True,exist_ok=True)
                    Path(export,'consumer-controls.json').write_text(json.dumps(dict(results=results,
                        detached=tasks_untraced(identity(os.getpid())),child_returncode=child.returncode),indent=2)+'\n')

    def test_deadline_refuses_before_attach(self):
        from tools.observe_native_exec_path import measure_exact_vma_backing
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError,'deadline'):
                measure_exact_vma_backing(os.getpid(),'/valid','a'*64,Path(directory)/'never',0)
            self.assertFalse((Path(directory)/'never').exists())
