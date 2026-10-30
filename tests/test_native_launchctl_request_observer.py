import os
from pathlib import Path
import struct
import unittest
from tools import observe_native_launchctl_request as r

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
