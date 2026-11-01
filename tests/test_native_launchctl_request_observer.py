import os
from pathlib import Path
import struct
import unittest
from tools import observe_native_launchctl_request as r

class HardwareSiteTests(unittest.TestCase):
    def test_hardware_pins_refuse_before_attach(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            for pins in ({},{0:b'x'},{1:b''},{True:b'x'},{1:b'x'*17},{i:b'x' for i in range(1,6)}):
                with self.assertRaises(ValueError):
                    r.HardwareSites([],Path(directory)/'unused',pins)
            self.assertFalse((Path(directory)/'unused').exists())

    def test_live_site_mismatch_detaches_without_resuming_target(self):
        import subprocess,sys,tempfile
        with tempfile.TemporaryDirectory() as directory:
            child=subprocess.Popen([sys.executable,'-u','-c',
                "import ctypes,time; print(ctypes.cast(ctypes.CDLL(None).getpid,ctypes.c_void_p).value,flush=True); time.sleep(20)"],stdout=subprocess.PIPE)
            try:
                address=int(child.stdout.readline())
                target=r.exec_path.identity(child.pid)
                bad=bytes([r.memory(child.pid,address,1)[0]^255])
                trace=r.HardwareSites([target],Path(directory)/'trace',{address:bad})
                with self.assertRaisesRegex(ValueError,'site bytes mismatch'):trace.run()
                self.assertTrue(all(v==0 for v in r.exec_path.tasks_untraced(target)['tasks'].values()))
                self.assertIsNone(child.poll())
            finally:
                child.kill();child.wait();child.stdout.close()

    def test_real_hardware_signals_trap_fault_and_detach(self):
        import json,signal,subprocess,sys,tempfile,threading,time
        code='''import ctypes,mmap,os,signal,sys
signal.signal(signal.SIGRTMIN+1,lambda *a:None)
signal.signal(signal.SIGTRAP,lambda *a:None)
m=mmap.mmap(-1,4,prot=mmap.PROT_READ|mmap.PROT_WRITE|mmap.PROT_EXEC)
m.write(bytes.fromhex('90c3ccc3'))
a=ctypes.addressof(ctypes.c_char.from_buffer(m))
print(a,flush=True)
sys.stdin.readline()
os.kill(os.getpid(),signal.SIGRTMIN+1)
ctypes.CFUNCTYPE(None)(a+2)()
ctypes.CFUNCTYPE(None)(a)()
ctypes.string_at(0)
'''
        with tempfile.TemporaryDirectory() as directory:
            child=subprocess.Popen([sys.executable,'-u','-c',code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            release=None
            try:
                address=int(child.stdout.readline())
                target=r.exec_path.identity(child.pid)
                trace=r.HardwareSites([target],Path(directory)/'trace',{address:b'\x90\xc3'})
                def release_when_ready():
                    deadline=time.monotonic()+5
                    while time.monotonic()<deadline and not (trace.out/'ready').exists():time.sleep(.001)
                    child.stdin.write('\n');child.stdin.flush()
                release=threading.Thread(target=release_when_ready);release.start()
                trace.run();release.join(timeout=6)
                self.assertFalse(release.is_alive())
                self.assertEqual(child.wait(timeout=5),-signal.SIGSEGV)
                events=json.loads((trace.out/'events.json').read_text())
                sites=[e for e in events if e['kind']=='executed-site']
                self.assertEqual(len(sites),1)
                self.assertEqual(sites[0]['address'],address)
                self.assertFalse(sites[0]['production_ready'])
                self.assertEqual([e['signal'] for e in events if e['kind']=='signal'],[signal.SIGRTMIN+1,signal.SIGTRAP,signal.SIGSEGV])
                self.assertEqual(events[-1]['kind'],'detached')
                restored=[e for e in events if e['kind']=='debug-restored']
                self.assertEqual(len(restored),1)
                self.assertTrue(restored[0]['exact'])
                self.assertTrue(all(not v for row in events[-1]['tasks'] for v in row.get('tasks',{}).values()))
            finally:
                if child.poll() is None:child.kill();child.wait()
                if release:release.join(timeout=6)
                for stream in (child.stdin,child.stdout,child.stderr):stream.close()

    def test_real_fork_and_thread_refuse_restore_and_detach(self):
        import json,subprocess,sys,tempfile,threading,time
        for operation in ('fork','thread'):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as directory:
                code = """import ctypes,mmap,os,sys,time,threading
m=mmap.mmap(-1,2,prot=7);m.write(bytes.fromhex('90c3'))
a=ctypes.addressof(ctypes.c_char.from_buffer(m));print(a,flush=True)
sys.stdin.readline()
if sys.argv[1]=='fork':
    p=os.fork()
    if p==0:time.sleep(.5);os._exit(0)
    os.waitpid(p,0)
else:
    t=threading.Thread(target=lambda:time.sleep(.5));t.start();t.join()
print('reaped',flush=True)
time.sleep(10)
"""
                child=subprocess.Popen([sys.executable,'-u','-c',code,operation],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                release=None
                try:
                    address=int(child.stdout.readline())
                    target=r.exec_path.identity(child.pid)
                    class DormantBaseline(r.HardwareSites):
                        def resume(self,tid,signo=0):
                            if tid not in self.debug:
                                r.exec_path._ptrace(6,tid,848,0x1234)
                            super().resume(tid,signo)
                    trace=DormantBaseline([target],Path(directory)/'trace',{address:b'\x90\xc3'})
                    def ready():
                        deadline=time.monotonic()+5
                        while not (trace.out/'ready').exists() and time.monotonic()<deadline:time.sleep(.001)
                        child.stdin.write('\n');child.stdin.flush()
                    release=threading.Thread(target=ready);release.start()
                    with self.assertRaisesRegex(RuntimeError,'topology'):trace.run()
                    release.join(6)
                    self.assertFalse(release.is_alive())
                    events=json.loads((trace.out/'events.json').read_text())
                    topology=[e for e in events if e['kind']=='topology-refused']
                    self.assertEqual(len(topology),1)
                    restored=[e for e in events if e['kind']=='debug-restored']
                    self.assertEqual({e['tid'] for e in restored},{child.pid,topology[0]['child']})
                    self.assertTrue(all(e['exact'] and e['expected']==e['observed'] for e in restored))
                    parent=next(e for e in restored if e['tid']==child.pid)
                    descendant=next(e for e in restored if e['tid']!=child.pid)
                    self.assertEqual(parent['before'][0],address)
                    self.assertEqual(parent['expected'][0],0x1234)
                    self.assertEqual(descendant['before'][7]&255,1)
                    self.assertEqual(descendant['expected'],parent['expected'])
                    self.assertEqual(events[-1]['kind'],'detached')
                    self.assertTrue(all(not v for row in events[-1]['tasks'] for v in row.get('tasks',{}).values()))
                    self.assertEqual(child.stdout.readline().strip(),'reaped')
                    self.assertIsNone(child.poll())
                    if os.environ.get('XSIM_CONTROL_EXPORT'):
                        destination=Path(os.environ['XSIM_CONTROL_EXPORT'])
                        destination.mkdir(parents=True,exist_ok=True)
                        (destination/(operation+'.json')).write_text(json.dumps(events,indent=2)+'\n')
                finally:
                    if child.poll() is None:child.kill();child.wait()
                    if release:release.join(6)
                    for stream in (child.stdin,child.stdout,child.stderr):stream.close()


class LaunchWireTests(unittest.TestCase):
    @staticmethod
    def packed(value):
        # Independent reference-layout encoder: pack leaves pointer slots unused.
        def node(v):
            if type(v) is dict:
                values = [x for pair in v.items() for x in pair]
                kind = 1
            elif type(v) is list:
                values, kind = v, 2
            elif type(v) is str:
                raw = v.encode()
                return struct.pack('<QQQ',7,0xdeadbeef,len(raw)) + (raw+b'\0').ljust((len(raw)+8)//8*8,b'\0')
            elif type(v) is bool:
                return struct.pack('<QQQ',6,int(v),0xdeadbeef)
            elif type(v) is int:
                return struct.pack('<QqQ',4,v,0xdeadbeef)
            else:
                raise TypeError(v)
            return (struct.pack('<QQQ',kind,0xdeadbeef,len(values)) +
                    bytes(len(values)*8) + b''.join(node(x) for x in values))
        body = node(value)
        return struct.pack('<QQ',0xd2fea02366b39a41,len(body)+16)+body

    def test_reference_wire_selected_batch_exact_material(self):
        import plistlib
        selected = {'Label':'wire-control','ProgramArguments':['/bin/true'],'RunAtLoad':False}
        message = {'SubmitJob':[{'Label':'other'},selected]}
        wire = self.packed(message)
        decoded = r.decode_launch_wire(wire)
        self.assertEqual(decoded,message)
        receipt = r.select_submit_item(decoded,1,selected,plistlib.dumps(selected))
        self.assertFalse(receipt['production_ready'])
        self.assertFalse(receipt['acknowledged'])

    def test_wire_bad_header_extent_types_termination_bounds(self):
        good = self.packed('abc')
        cases = [b'',good[:-1],b'x'+good[1:],good+bytes(8),
                 good[:16]+struct.pack('<QQQ',9,0,0)+good[40:],
                 good[:16]+struct.pack('<QQQ',7,0,65536),
                 good[:16]+struct.pack('<QQQ',2,0,129),
                 good[:16]+struct.pack('<QQQ',6,2,0)+good[40:],
                 good[:43]+b'x'+good[44:]]
        for value in cases:
            with self.subTest(raw=value.hex()[:100]), self.assertRaises(ValueError):
                r.decode_launch_wire(value)
        # Correct frame header, but a container with a missing child.
        body=struct.pack('<QQQ',2,0,1)+bytes(8)
        with self.assertRaisesRegex(ValueError,'truncated'):
            r.decode_launch_wire(struct.pack('<QQ',0xd2fea02366b39a41,16+len(body))+body)

    def test_wire_depth_and_duplicate_keys(self):
        value=0
        for _ in range(18):value=[value]
        with self.assertRaisesRegex(ValueError,'depth'):
            r.decode_launch_wire(self.packed(value))
        wire=self.packed({'aa':1,'bb':2}).replace(b'bb\0',b'aa\0')
        with self.assertRaisesRegex(ValueError,'duplicate'):
            r.decode_launch_wire(wire)

    def test_real_memory_darwin_header_and_iovecs(self):
        import ctypes
        parts=[ctypes.create_string_buffer(b'first'),ctypes.create_string_buffer(b'second')]
        vectors=ctypes.create_string_buffer(b''.join(struct.pack('<QQ',ctypes.addressof(p),len(p.value)) for p in parts))
        header=ctypes.create_string_buffer(struct.pack('<QI4xQi4xQIi',0,0,ctypes.addressof(vectors),2,0,0,0))
        read=lambda a,n:r.memory(os.getpid(),a,n)
        self.assertEqual(r.read_darwin_sendmsg(read,ctypes.addressof(header)),b'firstsecond')
        with self.assertRaisesRegex(ValueError,'short read'):
            r.read_darwin_sendmsg(lambda a,n:read(a,n)[:-1],ctypes.addressof(header))
        for count,control in [(0,0),(17,0),(-1,0),(2,1)]:
            bad=ctypes.create_string_buffer(struct.pack('<QI4xQi4xQIi',0,0,ctypes.addressof(vectors),count,control,0,0))
            with self.assertRaises(ValueError):r.read_darwin_sendmsg(read,ctypes.addressof(bad))

    def test_partial_send_retry_two_frames_and_sequence(self):
        connection={'birth':'123','fd':7,'socket_inode':456}
        stream=r.LaunchWireSequence(connection)
        wire=self.packed({'SubmitJob':[{'Label':'one'}]})
        # A retry after -1 contributes no bytes; a positive short return only
        # contributes the accepted prefix, including splits inside the header.
        stream.entry(connection,wire)
        self.assertEqual(stream.returned(connection,-1),[])
        stream.entry(connection,wire)
        self.assertEqual(stream.returned(connection,7),[])
        with self.assertRaisesRegex(ValueError,'incomplete'):stream.finish()
        stream.entry(connection,wire[7:]+wire)
        frames=stream.returned(connection,len(wire)*2-7)
        self.assertEqual([f['sequence'] for f in frames],[1,2])
        self.assertTrue(all(bytes.fromhex(f['wire_hex'])==wire for f in frames))
        self.assertTrue(all(not f['connection_associated'] and not f['production_ready'] for f in frames))
        stream.finish()

    def test_connection_lifetime_order_and_return_refusals_are_sticky(self):
        connection={'birth':'123','fd':7,'socket_inode':456}
        wire=self.packed(1)
        for action in ('mismatch','double-entry','missing-entry','zero','oversize','negative','bool'):
            with self.subTest(action=action):
                stream=r.LaunchWireSequence(connection)
                if action!='missing-entry':stream.entry(connection,wire)
                with self.assertRaises(ValueError):
                    if action=='mismatch':stream.returned({**connection,'birth':'124'},len(wire))
                    elif action=='double-entry':stream.entry(connection,wire)
                    else:stream.returned(connection,{'missing-entry':1,'zero':0,'oversize':len(wire)+1,'negative':-2,'bool':True}[action])
                with self.assertRaises(ValueError):stream.entry(connection,wire)
                with self.assertRaises(ValueError):stream.finish()
        with self.assertRaises(ValueError):r.LaunchWireSequence({})


class PassiveTests(unittest.TestCase):
    def test_decode_send_and_receive_only(self):
        for option,send in [(0x314003,24),(0x314002,0)]:
            raw=struct.pack('<IIIIQiIIIIIQ',38,42,42,2,0x1234,option,send,56,77,0,0,0)+bytes(16)
            rows=r.frames(raw,0x1000)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['option'],option)
            self.assertEqual(rows[0]['send_size'],send)
            self.assertEqual(rows[0]['rcv_name'],77)
            self.assertEqual(r.frames(raw[:56],0x1000),rows)
    def test_bad_frame_rejected(self):
        self.assertEqual(r.frames(bytes(128),1),[])
    def test_read_bounds(self):
        for address,size in [(0,4),(1,0),(1,65537)]:
            with self.assertRaises(ValueError):r.memory(os.getpid(),address,size)
    def test_identity_is_current_lifetime(self):
        row=r.identity(os.getpid())
        self.assertEqual(row['pid'],os.getpid())
        self.assertEqual(row['ppid'],os.getppid())
    def test_current_call_ends_on_reply_or_next_call(self):
        pending={}
        line='Received call #38 (mach) from PID 119 (42), TID 119 (42)'
        r.update_calls([line,'[P:119(42)][T:119(42)] Successfully read 24 byte(s) at 0x1234'],pending)
        self.assertEqual(pending[(119,119)]['reads'],[dict(size=24,address=0x1234)])
        r.update_calls(['[P:119(42)][T:119(42)] Replying to call #38'],pending)
        self.assertFalse(pending)
        r.update_calls([line,'Received call #60 (sem) from PID 119 (42), TID 119 (42)'],pending)
        self.assertEqual(pending[(119,119)]['number'],60)

    def test_passive_readiness_and_stop_are_finite(self):
        import tempfile,threading
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);stop=threading.Event();ready=threading.Event()
            stop.set()
            r.observe(root/'capture',root/'absent-log',stop,ready)
            self.assertTrue(ready.is_set())
            self.assertEqual(__import__('json').loads((root/'capture/pending.json').read_text()),[])
            self.assertTrue((root/'capture/receipt.json').exists())

    def test_current_sample_authenticates_namespaces_and_fds(self):
        sample=r.capture(os.getpid())
        self.assertEqual(sample['namespaces']['mnt'],os.readlink('/proc/self/ns/mnt'))
        self.assertIn('1',sample['fds'])
        self.assertEqual(sample['pid'],os.getpid())

    def test_linux_pathname_arguments_and_nested_s2c(self):
        self.assertEqual(r.pathname_argument('6 0x1234 0x4567'.split()),0x1234)
        self.assertEqual(r.pathname_argument('257 0xffffff9c 0x5678'.split()),0x5678)
        self.assertIsNone(r.pathname_argument(['running']))
        pending={}
        r.update_calls(['Received call #38 (mach) from PID 67 (21), TID 67 (21)',
                        'Received call #86821393 (dserver_callnum_s2c) from PID 67 (21), TID 67 (21)'],pending)
        self.assertEqual(pending[(67,67)]['number'],38)

    def test_finite_samples_retain_disappearance(self):
        import tempfile,json
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d,patch.object(r,'capture',side_effect=FileNotFoundError),patch.object(r.time,'sleep'):
            r.sample_current(123,Path(d)/'samples',2)
            self.assertEqual(len(list((Path(d)/'samples').glob('*.json'))),2)
        with self.assertRaises(ValueError):r.sample_current(1,'unused',101)

class StartupTraceTests(unittest.TestCase):
    def test_trace_signals_trap_fault_and_read_result(self):
        import subprocess,tempfile,time,threading,signal,json
        root=Path('/mnt/DATA/xsim-linux-cache/startup-trace-qualification');root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir='/tmp') as directory:
            d=Path(directory)
            (d/'fixture.c').write_text(r'''#define _GNU_SOURCE
#include <signal.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <fcntl.h>
#include <stdio.h>
static void handler(int s){}
int main(int argc,char**argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);alarm(10);
FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");int fd=open("/dev/zero",O_RDONLY);char b[4];for(int i=0;i<4;i++)pread(fd,b,4,i*4);close(fd);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')])
            stop=threading.Event();ready=threading.Event();errors=[]
            def run():
                try:r.trace_startup(child.pid,d/'trace',stop,ready,duration=5)
                except BaseException as error:errors.append(error)
            worker=threading.Thread(target=run)
            try:
                deadline=time.monotonic()+3
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                milestone=r.authenticated_milestone(child.pid,r.identity(child.pid)['birth'],d/'fixture')
                self.assertIsNotNone(milestone)
                self.assertTrue(milestone['executable_rows'])
                self.assertIsNone(r.authenticated_milestone(child.pid,r.identity(child.pid)['birth'],d/'fixture.c'))
                with self.assertRaises(ValueError):r.authenticated_milestone(child.pid,'wrong-birth',d/'fixture')
                worker.start();self.assertTrue(ready.wait(3))
                deadline=time.monotonic()+3
                while not (d/'trace/stderr').stat().st_size and time.monotonic()<deadline:time.sleep(.01)
                (d/'go').touch();child.wait(timeout=7);worker.join(6)
                self.assertFalse(worker.is_alive());self.assertFalse(errors)
                import gzip
                text=gzip.decompress((d/'trace/stderr').read_bytes()).decode()
                self.assertEqual(text.count('pread64('),4)
                for token in ('SIGRT_3','SIGTRAP','SIGSEGV','pread64','0x4, 0) = 0x4'):
                    self.assertIn(token,text)
                self.assertEqual(child.returncode,-signal.SIGSEGV)
                receipt=json.loads((d/'trace/receipt.json').read_text())
                self.assertIn('raw=read,pread64',receipt['command'])
                self.assertIsNotNone(receipt['attached_unix'])
                self.assertTrue((d/'trace/attached.json').exists())
                self.assertTrue((d/'trace/after-detach.json').exists())
                self.assertIn('/dev/zero',text)
                self.assertIn('close(',text)
                self.assertEqual(receipt['byte_limit'],16*1024*1024)
                self.assertEqual(receipt['birth'],json.loads((d/'trace/identity.json').read_text())['birth'])
            finally:
                stop.set()
                if child.poll() is None:child.kill();child.wait()
                if worker.ident:worker.join(6)
    def test_trace_refuses_unbounded_parameters(self):
        import threading
        for duration,limit in [(131,1),(1,16777217),(0,1)]:
            with self.assertRaises(ValueError):r.trace_startup(1,'unused',threading.Event(),duration=duration,limit=limit)

    def test_parent_image_requires_exact_executable_mapping(self):
        for name in ('launchd_sim','launchd_sim_trampoline'):
            self.assertEqual(r.parent_startup_image('1000-2000 r-xp 0 00:01 1 /RuntimeRoot/sbin/'+name),name)
        self.assertIsNone(r.parent_startup_image('1000-2000 r--p 0 00:01 1 /RuntimeRoot/sbin/launchd_sim'))
        self.assertIsNone(r.parent_startup_image('1000-2000 r-xp 0 00:01 1 /RuntimeRoot/sbin/launchd_sim_trampoline_tank'))

    def test_watcher_readiness_does_not_wait_for_attachment(self):
        import tempfile,threading,json
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'original-launchd-identities.json').write_text('[]')
            stop=threading.Event();stop.set();ready=threading.Event()
            r.trace_current_parent(SimpleNamespace(OUT=root,RT=root),stop,ready)
            self.assertTrue(ready.is_set())
            self.assertFalse(json.loads((root/'startup-watcher-ready.json').read_text())['ptrace_attached'])
            self.assertTrue((root/'startup-not-attached.json').exists())
            self.assertFalse((root/'startup-trace').exists())

    def test_attachment_marker_survives_large_first_chunk_and_split(self):
        carry,found=r.attachment_marker(42,b'',b'strace: Process 42 attached\n'+b'x'*65536)
        self.assertTrue(found)
        self.assertEqual(len(carry),4096)
        carry,found=r.attachment_marker(42,b'',b'strace: Process 42 att')
        self.assertFalse(found)
        carry,found=r.attachment_marker(42,carry,b'ached\n')
        self.assertTrue(found)
        self.assertFalse(r.attachment_marker(43,b'',b'strace: Process 42 attached\n')[1])

class StaticRequestPreflightTests(unittest.TestCase):
    """These qualify static refusals only; no semantic producer is claimed."""
    def test_cli_preserves_existing_refusal_receipt(self):
        import subprocess,sys,tempfile
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/'receipt.json'
            prior=b'{"production_ready":false,"generation":"retained"}\n';output.write_bytes(prior)
            result=subprocess.run([sys.executable,str(Path(r.__file__).resolve()),
                '--semantic-preflight','--output',str(output)],capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(output.read_bytes(),prior)
            self.assertIn(b'FileExistsError',result.stderr)

    def fixture(self):
        header=struct.pack('<8I',0xfeedfacf,0x1000007,3,2,1,72,0,0)
        segment=struct.pack('<II16s4Q4I',0x19,72,b'__TEXT',0x100000000,4096,0,112,7,5,0,0)
        return header+segment+bytes.fromhex('e800000000c39090')

    def check(self, raw=None, digest=None, symbols=None, sites=None):
        import hashlib
        original=self.fixture()
        return r.authenticate_static_request_image(
            original if raw is None else raw,
            hashlib.sha256(original).hexdigest() if digest is None else digest,
            {} if symbols is None else symbols,
            [(0x100000068,'e800000000','synthetic call')] if sites is None else sites)

    def test_real_mapped_slide_and_live_byte_refusal(self):
        import hashlib,mmap,tempfile
        from unittest.mock import patch
        raw=self.fixture()
        contract=(hashlib.sha256(raw).hexdigest(),{},[(0x100000068,'e800000000','synthetic call')])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'image';path.write_bytes(raw)
            with path.open('r+b') as stream, mmap.mmap(stream.fileno(),0,flags=mmap.MAP_PRIVATE,prot=7) as mapped:
                with patch.dict(r.INSTALLED_REQUEST_IMAGES,{'fixture':contract}):
                    row=r.authenticate_mapped_request(os.getpid(),'fixture',path)
                    self.assertTrue(row['mapped_authenticated'])
                    self.assertFalse(row['dynamic_abi_authenticated'])
                    self.assertEqual(row['sites'][0]['unslid'],0x100000068)
                    mapped[104]=0x90
                    with self.assertRaisesRegex(ValueError,'mapped instruction bytes mismatch'):
                        r.authenticate_mapped_request(os.getpid(),'fixture',path)
            with patch.dict(r.INSTALLED_REQUEST_IMAGES,{'fixture':contract}):
                path.write_bytes(raw)
                with self.assertRaisesRegex(RuntimeError,'mapping absent'):
                    r.authenticate_mapped_request(os.getpid(),'fixture',path)

    def test_exact_backing_never_claims_execution(self):
        row=self.check()
        self.assertFalse(row['executed'])
        self.assertFalse(row['dynamic_abi_authenticated'])
        self.assertIsNone(row['mapped_slide'])
        self.assertEqual(row['sites'][0]['slice_file_offset'],104)

    def test_changed_image_and_instruction_refuse_separately(self):
        import hashlib
        altered=self.fixture()[:-8]+b'\xcc'+self.fixture()[-7:]
        with self.assertRaisesRegex(ValueError,'image hash mismatch'):self.check(raw=altered)
        with self.assertRaisesRegex(ValueError,'instruction site mismatch'):
            self.check(raw=altered,digest=hashlib.sha256(altered).hexdigest())

    def test_wrong_symbol_address_and_unbacked_site_refuse(self):
        with self.assertRaisesRegex(ValueError,'symbol site mismatch'):
            self.check(symbols={'_job_start':0x100000068})
        with self.assertRaisesRegex(ValueError,'not backed'):
            self.check(sites=[(0x200000000,'90','wrong image location')])
        with self.assertRaisesRegex(ValueError,'site extent'):
            self.check(sites=[(0x100000068,'','absent bytes')])

    def test_wrong_architecture_refuses_even_with_matching_digest(self):
        import hashlib
        raw=bytearray(self.fixture());struct.pack_into('<I',raw,4,0x100000c)
        with self.assertRaisesRegex(ValueError,'architecture'):
            self.check(raw=raw,digest=hashlib.sha256(raw).hexdigest())

    def test_preflight_keeps_material_guard_closed(self):
        import tempfile,hashlib
        from unittest.mock import patch
        raw=self.fixture()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'client').write_bytes(raw)
            profile={'client':(hashlib.sha256(raw).hexdigest(),{},[(0x100000068,'e800000000','synthetic')])}
            with patch.object(r,'INSTALLED_REQUEST_IMAGES',profile):
                row=r.semantic_request_preflight(root)
            self.assertTrue(row['static_authenticated'])
            for field in ('production_ready','armed','acknowledged','ptrace_attached'):
                self.assertFalse(row[field])
            self.assertEqual(row['original_loads'],0)
            self.assertIn('connection_message_sequence',row['unsupported_field'])

class SemanticMaterialDecoderTests(unittest.TestCase):
    """Actual process memory, not a mocked reader or production association."""
    def material(self, value):
        import ctypes
        storage=[]
        def keep(raw):
            b=ctypes.create_string_buffer(raw);storage.append(b)
            return ctypes.addressof(b)
        def node(v):
            if isinstance(v, str):
                raw=v.encode();kind,payload,count=7,keep(raw+b'\0'),len(raw)
            elif isinstance(v, bool):kind,payload,count=6,int(v),0
            elif isinstance(v, int):kind,payload,count=4,v & ((1<<64)-1),0
            else:
                children=[x for pair in v.items() for x in pair] if isinstance(v,dict) else v
                pointers=[node(x) for x in children]
                kind,payload,count=1 if isinstance(v,dict) else 2,keep(struct.pack('<'+'Q'*len(pointers),*pointers)),len(pointers)
            return keep(struct.pack('<QQQ',kind,payload,count))
        address=node(value)
        return storage,address

    def test_actual_memory_multibatch_and_exact_plist(self):
        import plistlib
        item={'Label':'org.xsim.edge.authored','ProgramArguments':['/bin/true','λ'],'RunAtLoad':False}
        other={'Label':'other','ProgramArguments':['/bin/true']}
        storage,pointer=self.material({'SubmitJob':[other,item]})
        decoded=r.decode_launch_data(lambda a,n:r.memory(os.getpid(),a,n),pointer)
        receipt=r.select_submit_item(decoded,1,item,plistlib.dumps(item))
        self.assertEqual(decoded,{'SubmitJob':[other,item]})
        self.assertEqual(receipt['batch_index'],1)
        self.assertFalse(receipt['association_proved'])
        self.assertFalse(receipt['production_ready'])
        self.assertFalse(receipt['acknowledged'])
        for message,index,selected,raw in [
            (decoded,0,item,plistlib.dumps(item)),
            ({'SubmitJob':[item,item]},1,item,plistlib.dumps(item)),
            (decoded,2,item,plistlib.dumps(item)),
            (decoded,True,item,plistlib.dumps(item)),
            (decoded,1,item,plistlib.dumps(other)),
            (decoded,1,item,b''),
            ({},0,item,plistlib.dumps(item)),
        ]:
            with self.subTest(index=index,message=message),self.assertRaises(ValueError):
                r.select_submit_item(message,index,selected,raw)

    def test_real_memory_cycles_alias_bounds_and_short_reads(self):
        import ctypes
        for kind,value,count in [(1,0,3),(2,0,129),(7,0,4097),(6,2,0),(3,0,0)]:
            storage=ctypes.create_string_buffer(struct.pack('<QQQ',kind,value,count))
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                r.decode_launch_data(lambda a,n:r.memory(os.getpid(),a,n),ctypes.addressof(storage))
        storage=ctypes.create_string_buffer(32)
        a=ctypes.addressof(storage)
        ctypes.memmove(a,struct.pack('<QQQQ',2,a+24,1,a),32)
        with self.assertRaisesRegex(ValueError,'cycle'):
            r.decode_launch_data(lambda a,n:r.memory(os.getpid(),a,n),a)
        with self.assertRaisesRegex(ValueError,'short read'):
            r.decode_launch_data(lambda a,n:bytes(n-1),a)
        for pointer in (0,-1,True):
            with self.assertRaises(ValueError):r.decode_launch_data(lambda a,n:bytes(n),pointer)

    def test_duplicate_keys_and_string_termination(self):
        import ctypes
        storage,pointer=self.material(['same',1,'same',2])
        ctypes.memmove(pointer,struct.pack('<Q',1),8)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            r.decode_launch_data(lambda a,n:r.memory(os.getpid(),a,n),pointer)
        storage,pointer=self.material('abc')
        raw=r.memory(os.getpid(),pointer,24);_,payload,count=struct.unpack('<QQQ',raw)
        ctypes.memmove(payload+count,b'x',1)
        with self.assertRaisesRegex(ValueError,'termination'):
            r.decode_launch_data(lambda a,n:r.memory(os.getpid(),a,n),pointer)

    def test_bool_integer_plist_mismatch_refuses(self):
        import plistlib
        item={'Label':'typed','ProgramArguments':['/bin/true'],'RunAtLoad':False}
        altered={**item,'RunAtLoad':0}
        with self.assertRaisesRegex(ValueError,'exact plist mismatch'):
            r.select_submit_item({'SubmitJob':[item]},0,item,plistlib.dumps(altered))
        with self.assertRaisesRegex(ValueError,'item mismatch'):
            r.select_submit_item({'SubmitJob':[altered]},0,item,plistlib.dumps(item))
