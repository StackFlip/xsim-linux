"""Qualify modern bootstrap scopes, original ABI slots and Mach audit reads."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import tempfile
import time
import unittest

from test_startup_trap_observer import SOURCE as SIGNAL_SOURCE, stop_fixture

ROOT = Path(__file__).resolve().parents[1]
EXTRA = r'''
#include <stdint.h>
typedef struct { uint32_t bits,size,remote,local,voucher; int32_t id; } Header;
extern int fixture_lookup(const char *,int,uint64_t,uint64_t,void *,uint64_t,void *,uint32_t *,void *);
extern int fixture_checkin(uint32_t,const char *,uint32_t *,void *,uint64_t);
extern int fixture_interface(uint32_t,void *,void *,uint64_t,int);
extern int fixture_mach(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,void *,uint32_t);
static void fixture_fill(void *p) {
    unsigned char *b=p; Header h={0,32,404,101,0,1234}; memcpy(b,&h,24);
    memcpy(b+24,"payload!",8);
    uint32_t trailer[13]={0,52,17,1000,1000,1000,1000,1000,1000,1000,77,88,99};
    memcpy(b+32,trailer,sizeof(trailer));
}
static void fixture_exchange(int error) {
    unsigned char packet[128]={0}; Header h={0,32,101,404,0,1234}; memcpy(packet,&h,24);
    fixture_mach(packet,3,32,sizeof(packet),101,0,0,packet,0);
    fixture_interface(0x324,packet,packet,2,error);
}
__asm__(
".text\n.global fixture_lookup\nfixture_lookup:\npush %rbp\nmov %rsp,%rbp\n"
"push %r15\npush %r14\npush %r12\npush %rbx\nsub $16,%rsp\n"
"mov 24(%rbp),%r12\nmov 16(%rbp),%r15\nmov %r15d,%edi\ncall fixture_exchange\n"
"test %r15d,%r15d\njnz 1f\nmovl $202,(%r12)\nmov $202,%eax\n"
".global fixture_lookup_port\nfixture_lookup_port:\nnop\n"
"1:\n.global fixture_lookup_result\nfixture_lookup_result:\nnop\n"
"mov %r15d,%eax\nadd $16,%rsp\npop %rbx\npop %r12\npop %r14\npop %r15\nleave\nret\n"
".global fixture_checkin\nfixture_checkin:\npush %rbp\nmov %rsp,%rbp\n"
"push %r15\npush %r14\npush %r12\npush %rbx\nmov %rdx,%r15\n"
"xor %edi,%edi\ncall fixture_exchange\nmovl $101,(%r15)\nmov $101,%eax\n"
".global fixture_checkin_port\nfixture_checkin_port:\nnop\nxor %r12d,%r12d\n"
".global fixture_checkin_result\nfixture_checkin_result:\nnop\n"
"mov %r12d,%eax\npop %rbx\npop %r12\npop %r14\npop %r15\nleave\nret\n"
".global fixture_interface\nfixture_interface:\npush %rbp\nmov %rsp,%rbp\npush %r14\npush %rbx\n"
"mov %r8d,%r14d\nmov $0x111,%edi\nmov $0x324,%esi\nmov $0x222,%edx\nmov $0x333,%ecx\nmov $2,%r8d\n"
".global fixture_pipe_call\nfixture_pipe_call:\nnop\nxor %eax,%eax\n"
".global fixture_pipe_result\nfixture_pipe_result:\nnop\nmov %r14,%rax\n"
".global fixture_error_result\nfixture_error_result:\nnop\n"
".global fixture_interface_result\nfixture_interface_result:\nnop\n"
"mov %r14d,%eax\npop %rbx\npop %r14\nleave\nret\n"
".global fixture_mach\nfixture_mach:\npush %rbp\nmov %rsp,%rbp\n"
"mov 24(%rbp),%rdi\ncall fixture_fill\nxor %eax,%eax\n"
".global fixture_mach_result\nfixture_mach_result:\nnop\nleave\nret\n");
static void exercise(void) {
    uint32_t receive=0,send=0; unsigned char nonlaunch=0;
    fixture_lookup("com.example.unrelated",7,0,0,0,8,(void *)1100,(uint32_t *)1,&nonlaunch);
    fixture_checkin(17,"com.apple.runningboard",&receive,0,4);
    fixture_lookup("com.apple.runningboard",7,0,0,0,8,(void *)1100,(uint32_t *)1,&nonlaunch);
    fixture_lookup("com.apple.runningboard",7,0,0,0,8,0,&send,&nonlaunch);
    printf("bootstrap receive=%u send=%u\n",receive,send); fflush(stdout);
}
'''
SOURCE = SIGNAL_SOURCE.replace('int main(', EXTRA+'\nint main(').replace(
    'fixture_exit_entry(78);', 'exercise(); fixture_exit_entry(78);')


class BootstrapPortObserverTests(unittest.TestCase):
    def test_listener_and_returned_name_traffic_after_bootstrap_scope_closes(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        data=bytearray(4096);reads=[]
        data[:len(b'com.apple.runningboard\0')]=b'com.apple.runningboard\0'
        struct.pack_into('<I',data,0x80,101)
        struct.pack_into('<Q',data,0x100,0x1800)
        struct.pack_into('<Q',data,0x110,0x1400)
        struct.pack_into('<5Ii',data,0x300,0,32,101,404,0,1234)
        struct.pack_into('<5Ii',data,0x400,0,32,404,101,0,1234)
        struct.pack_into('<13I',data,0x420,0,52,9,1,2,3,4,5,6,7,8,9,10)
        def memory(address,size):
            reads.append((address,size));offset=address-0x1000
            self.assertGreaterEqual(offset,0);self.assertLessEqual(offset+size,len(data))
            return bytes(data[offset:offset+size])
        capture=BootstrapPortCapture(dict(service_names=['com.apple.runningboard'],observe_listener_receives=True),
            memory,lambda:'1000-2000 rwxp 00000000 00:01 1 fixture')
        regs=dict.fromkeys(('rdi','rsi','rdx','rcx','r8','r9','rax','rbx','rbp','rsp','r12','r13','r14','r15'),0)
        regs.update(rdi=17,rsi=0x1000,rdx=0x1080,rsp=0x1100)
        capture.capture('checkin-entry',regs,(1,2,0))
        self.assertEqual(capture.capture('checkin-result',regs,(1,2,0))['port'],101)
        self.assertEqual(capture.summary()['remaining_calls'],{})
        regs.update(rdi=0x1300,rsi=1,rdx=32,rcx=128,r8=101)
        sent=capture.capture('mach-entry',regs,(1,2,0))
        self.assertIsNone(sent['call_id']);self.assertTrue(sent['matches_returned_local_send_name'])
        capture.capture('mach-result',regs,(1,2,0))
        regs.update(rdi=0,rsi=2,rdx=0,r8=303)
        self.assertIsNone(capture.capture('mach-entry',regs,(1,2,0)))
        received=capture.capture('mach-result',regs,(1,2,0))
        self.assertIsNone(received['call_id']);self.assertTrue(received['matches_returned_local_receive_name'])
        self.assertEqual(received['packet']['trailer']['audit_token'],[3,4,5,6,7,8,9,10])
        struct.pack_into('<I',data,0x40c,999)
        self.assertIsNone(capture.capture('mach-entry',regs,(1,2,0)))
        self.assertIsNone(capture.capture('mach-result',regs,(1,2,0)))
        struct.pack_into('<Q',data,0x110,1);reads.clear()
        self.assertIsNone(capture.capture('mach-entry',regs,(1,2,0)))
        regs['rax']=0x10004003
        self.assertIsNone(capture.capture('mach-result',regs,(1,2,0)))
        self.assertTrue(all(address!=1 for address,_ in reads))

    def test_trailer_reads_stay_within_the_supplied_receive_capacity(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        data=bytearray(128)
        struct.pack_into('<5Ii',data,0,0,32,11,22,0,1234)
        struct.pack_into('<13I',data,32,0,52,9,1,2,3,4,5,6,7,8,9,10)
        reads=[]
        def memory(address,size):
            offset=address-0x1000
            self.assertGreaterEqual(offset,0);self.assertLessEqual(offset+size,128)
            reads.append((offset,size));return bytes(data[offset:offset+size])
        capture=BootstrapPortCapture(dict(service_names=[],maximum_packet_bytes=24),memory,lambda:'')
        packet=capture.packet(0x1000,84,True)
        self.assertTrue(packet['truncated']);self.assertEqual(packet['trailer']['audit_token'],[3,4,5,6,7,8,9,10])
        reads.clear();struct.pack_into('<I',data,36,53)
        packet=capture.packet(0x1000,84,True)
        self.assertIn('unavailable',packet['trailer']);self.assertNotIn('audit_token',packet['trailer'])
        self.assertTrue(all(size<=24 for _,size in reads))
        reads.clear();struct.pack_into('<I',data,36,52)
        packet=capture.packet(0x1000,83,True)
        self.assertIn('unavailable',packet['trailer']);self.assertNotIn('audit_token',packet['trailer'])
        reads.clear();packet=capture.packet(0x1000,32,True)
        self.assertNotIn('trailer',packet);self.assertTrue(all(offset+size<=32 for offset,size in reads))
        reads.clear();struct.pack_into('<I',data,4,200)
        self.assertIn('unavailable',capture.packet(0x1000,128,True));self.assertEqual(reads,[(0,24)])
        reads.clear();self.assertIn('unavailable',capture.packet(0,128,True));self.assertEqual(reads,[])

    def test_modern_bootstrap_and_mach_audit_with_signals_trap_and_fault(self):
        from tools.observe_logger_reader import render_script
        prefix = [] if shutil.which('gdb') else ['docker','exec','--user','root','xsim-bootstrap']
        definitions = {
            'checkin_entry': ('fixture_checkin','checkin-entry'),
            'checkin_port': ('fixture_checkin_port','port-extracted'),
            'checkin_result': ('fixture_checkin_result','checkin-result'),
            'lookup_entry': ('fixture_lookup','lookup-entry'),
            'lookup_port': ('fixture_lookup_port','port-extracted'),
            'lookup_result': ('fixture_lookup_result','lookup-result'),
            'interface_entry': ('fixture_interface','interface-entry'),
            'pipe_call': ('fixture_pipe_call','interface-pipe-call'),
            'pipe_result': ('fixture_pipe_result','interface-pipe-result'),
            'error_result': ('fixture_error_result','interface-error-result'),
            'interface_result': ('fixture_interface_result','interface-result'),
            'mach_entry': ('fixture_mach','mach-entry'),
            'mach_result': ('fixture_mach_result','mach-result'),
        }
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='bootstrap-port-observer-') as temporary:
            directory=Path(temporary).resolve()
            source,binary,observer,ready,go,live=[directory/n for n in ('fixture.c','fixture','observe.gdb','ready','go','observer-live.log')]
            source.write_text(SOURCE)
            compiled=subprocess.run(['gcc','-static','-pthread','-g','-O0','-fno-omit-frame-pointer','-o',str(binary),str(source)],capture_output=True,text=True)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            nm=subprocess.run(['nm',str(binary)],capture_output=True,text=True,check=True)
            symbols={line.split()[-1]:int(line.split()[0],16) for line in nm.stdout.splitlines() if len(line.split())==3}
            digest=hashlib.sha256(binary.read_bytes()).hexdigest()
            sites={name:[['image',str(binary),symbols[symbol],0x400000,0],[]] for name,(symbol,_) in definitions.items()}
            target=dict(original_path=str(binary),original_sha256=digest,text_vm=0,text_file_offset=0,fat_offset=0,
                preserve_sigtrap=True,selected_thread_only=True,
                checked_mapped_images={str(binary):dict(sha256=digest)},
                bootstrap_ports=dict(service_names=['com.apple.runningboard'],
                    site_actions={name:action for name,(_,action) in definitions.items()}))
            render_script(observer,sites,{},target)
            process=subprocess.Popen(prefix+[str(binary),str(ready),str(go),'handled-fault-churn'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+10
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                command=prefix+['gdb','-q','-nx','-batch','-p',ready.read_text(),'-ex','set logging file '+str(live),'-ex','set logging overwrite on','-ex','set logging enabled on','-ex','shell touch '+str(go),'-x',str(observer)]
                start=time.monotonic();result=subprocess.run(command,capture_output=True,text=True,timeout=40)
                output,error=process.communicate(timeout=10)
                if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                    saved=Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE'])/'bootstrap-ports';saved.mkdir(parents=True,exist_ok=True)
                    for name,value in [('gdb.stdout',result.stdout),('gdb.stderr',result.stderr),('fixture.stdout',output),('fixture.stderr',error),('observer-live.log',live.read_text()),('fixture.c',SOURCE)]:
                        (saved/name).write_text(value)
                    (saved/'command.json').write_text(json.dumps(dict(command=command,exit_code=result.returncode,elapsed_seconds=time.monotonic()-start,fixture_sha256=digest,fixture_exit_code=process.returncode),indent=2)+'\n')
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                records=[json.loads(line.removeprefix('XSIM_LOGGER_RESULT '))for line in result.stdout.splitlines()if line.startswith('XSIM_LOGGER_RESULT ')]
                self.assertEqual(len(records),1,result.stdout);record=records[0]
                self.assertEqual(record['outcome'],'fault-observed');self.assertEqual(record['signal'],'SIGSEGV')
                self.assertEqual(record['armed_breakpoint_count'],len(definitions));self.assertNotIn('arm_errors',record)
                self.assertEqual(len(record['trap_observations']),1);self.assertIn('after-trap handled=3',output)
                self.assertIn('bootstrap receive=101 send=202',output);self.assertIn('detached',record['detach'].lower())
                self.assertEqual(process.returncode,128+signal.SIGSEGV if prefix else -signal.SIGSEGV)
                captures=record['sites'];self.assertFalse([r for r in captures if any(k.startswith('capture_error')for k in r)])
                values=[r['bootstrap_port_capture']for r in captures]
                calls=[x['call']for x in values if 'call'in x]
                self.assertEqual([(x['kind'],x['name'],x['flags'])for x in calls],
                    [('checkin','com.apple.runningboard',4),('lookup','com.apple.runningboard',8),('lookup','com.apple.runningboard',8)])
                self.assertTrue(all(x['caller']['return_pc'] for x in calls))
                outcomes=[x for x in values if 'port_read'in x]
                self.assertEqual([(x['result'],x['port_read'],x.get('port'))for x in outcomes],[(0,True,101),(1100,False,None),(0,True,202)])
                receives=[x for x in values if (x.get('packet') or {}).get('trailer')]
                self.assertEqual(len(receives),3)
                for x in receives:
                    self.assertEqual(x['packet']['header']['id'],1234)
                    self.assertEqual(x['packet']['trailer']['audit_token'],[1000,1000,1000,1000,1000,77,88,99])
                pipes=[x for x in values if 'pipe'in x]
                self.assertEqual([(x['pipe'],x['routine'],x['request'],x['response_slot'],x['flags'])for x in pipes],
                                 [(0x111,0x324,0x222,0x333,2)]*3)
                self.assertEqual(record['bootstrap_ports_summary']['observed_returned_local_ports'],[101,202])
                self.assertEqual(record['bootstrap_ports_summary']['remaining_calls'],{})
            finally:
                stop_fixture(process,ready,binary,prefix);process.communicate()
