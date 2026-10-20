"""Qualify the manager's target/requestor distinction and actual status reads."""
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

from observer_fixture import observer_prefix

from test_startup_trap_observer import SOURCE as SIGNAL_SOURCE, stop_fixture

ROOT = Path(__file__).resolve().parents[1]
EXTRA = r'''
#include <stdint.h>
typedef struct { int pid,mode; } Request;
extern void fixture_dispatch(void *,uint32_t *,Request *,uint64_t *);
extern int fixture_public(int,unsigned,uint32_t *,uint64_t,uint32_t *);
extern int fixture_backend(int,unsigned,uint32_t *,uint64_t,uint32_t *);
static const char pidkey[]="pid",errorkey[]="error";
static int mode_value,error_value;
static int *get_error(void) { return &error_value; }
static int64_t get_pid(Request *p,const char *key) { return p->pid; }
static int backend_status(int pid,unsigned op,uint32_t *out,uint64_t size,uint32_t *audit) {
    if(mode_value==5) {
        Request child={93,0}; uint64_t reply=0; mode_value=0;
        fixture_dispatch((void *)0x111,audit,&child,&reply); mode_value=5;
    }
    *out=mode_value==1?0x04000001:mode_value==2?0:1;
    return mode_value==2?-3:0;
}
__asm__(
".text\n.global fixture_dispatch\nfixture_dispatch:\npush %rbp\nmov %rsp,%rbp\ncall fixture_handler\n"
".global fixture_dispatch_return\nfixture_dispatch_return:\nnop\nleave\nret\n"
".global fixture_handler\nfixture_handler:\npush %rbp\nmov %rsp,%rbp\n"
"push %rbx\npush %r12\npush %r14\npush %r15\nsub $0x20,%rsp\n"
"mov %rdi,%r15\nmov %rsi,%r12\nmov %rdx,%r14\nmov %rcx,%rbx\n"
"mov 4(%r14),%eax\nmov %eax,mode_value(%rip)\nmov %r14,%rdi\nlea pidkey(%rip),%rsi\n"
".global fixture_handler_pid_call\nfixture_handler_pid_call:\nnop\ncall get_pid\n"
".global fixture_handler_pid_result\nfixture_handler_pid_result:\nnop\n"
"cmpl $3,4(%r14)\nje 1f\nmov %r12,%rdi\nmov $0x04000000,%esi\n"
".global fixture_helper_call\nfixture_helper_call:\nnop\ncall fixture_helper\n"
".global fixture_helper_result\nfixture_helper_result:\nnop\ntest %al,%al\njnz 1f\n"
".global fixture_denial\nfixture_denial:\nnop\nmov $0x888,%edi\nlea errorkey(%rip),%rsi\nmov $144,%edx\n"
".global fixture_serialize\nfixture_serialize:\nnop\nmovq $0x888,(%rbx)\njmp 2f\n"
"1:\n.global fixture_success\nfixture_success:\nnop\nmovq $0x777,(%rbx)\n2:\nxor %eax,%eax\n"
".global fixture_handler_close\nfixture_handler_close:\nnop\n"
"add $0x20,%rsp\npop %r15\npop %r14\npop %r12\npop %rbx\nleave\nret\n"
".global fixture_helper\nfixture_helper:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %rax\n"
"mov %esi,%ebx\nmov %rdi,%r8\nlea -0xc(%rbp),%rdx\nmovl $0,(%rdx)\nmov 20(%rdi),%edi\nmov $4,%ecx\nxor %esi,%esi\n"
".global fixture_csops_call\nfixture_csops_call:\nnop\ncall fixture_public\n"
".global fixture_csops_result\nfixture_csops_result:\nnop\ntest %eax,%eax\njz 3f\ncall get_error\n"
".global fixture_errno\nfixture_errno:\nnop\nxor %eax,%eax\njmp 4f\n"
"3:\n.global fixture_success_mask\nfixture_success_mask:\nnop\nmov -0xc(%rbp),%eax\nnot %eax\ntest %eax,%ebx\nsete %al\n"
"4:\nadd $8,%rsp\npop %rbx\nleave\nret\n"
".global fixture_public\nfixture_public:\nsub $8,%rsp\nmov $170,%eax\ncall fixture_backend\n"
".global fixture_public_raw\nfixture_public_raw:\nnop\nadd $8,%rsp\ntest %eax,%eax\njns 5f\n"
"neg %eax\nmov %eax,error_value(%rip)\nmov $-1,%rax\n5:\nret\n"
".global fixture_backend\nfixture_backend:\npush %rbp\nmov %rsp,%rbp\nsub $0x30,%rsp\ncall backend_status\ncltq\n"
".global fixture_backend_result\nfixture_backend_result:\nnop\nleave\nret\n");
static void exercise(void) {
    uint32_t audit[8]={0,1000,1000,1000,1000,77,0,99};
    for(int mode=0;mode<7;mode++) {
        Request request={mode==4?94:93,mode}; uint64_t reply=0;
        audit[5]=mode==6?78:77;
        fixture_dispatch((void *)0x111,audit,&request,&reply);
        printf("manager mode=%d reply=%llx\n",mode,(unsigned long long)reply);
    }
    fflush(stdout);
}
'''
SOURCE = SIGNAL_SOURCE.replace('int main(',EXTRA+'\nint main(').replace(
    'fixture_exit_entry(78);','exercise(); fixture_exit_entry(78);')
DEFINITIONS = {
    'handler_entry':('fixture_handler','handler-entry'),
    'handler_pid_call':('fixture_handler_pid_call','handler-pid-call'),
    'handler_pid_result':('fixture_handler_pid_result','handler-pid-result'),
    'helper_call':('fixture_helper_call','helper-call'),
    'helper_entry':('fixture_helper','helper-entry'),
    'csops_call':('fixture_csops_call','csops-call'),
    'csops_result':('fixture_csops_result','csops-result'),
    'csops_errno_pointer':('fixture_errno','csops-errno-pointer'),
    'csops_success_mask':('fixture_success_mask','csops-success-mask'),
    'helper_result':('fixture_helper_result','helper-result'),
    'handler_success':('fixture_success','handler-success'),
    'denial_branch':('fixture_denial','denial-branch'),
    'error_serialize_call':('fixture_serialize','error-serialize-call'),
    'handler_close':('fixture_handler_close','handler-close'),
    'backend_entry':('fixture_backend','backend-entry'),
    'backend_result':('fixture_backend_result','backend-result'),
    'public_raw_result':('fixture_public_raw','public-raw-result'),
}


class ManagerPropertiesObserverTests(unittest.TestCase):
    def fixture(self, **limits):
        from tools.manager_properties_capture import ManagerPropertiesCapture
        reads=[];token=[0,1000,1000,1000,1000,77,0,99]
        memory_values={0x1008:struct.pack('<Q',0x9000),0xe08:struct.pack('<Q',0x9100),
                       0x8fe0:b'A'*48,0x90e0:b'B'*48,0x2000:struct.pack('<8I',*token),
                       0xdf4:struct.pack('<I',0),0x5000:struct.pack('<Q',0x777),
                       0x4000:b'pid\0',0x4010:b'error\0'}
        def memory(address,size):
            reads.append((address,size))
            for base,data in memory_values.items():
                if base<=address and address+size<=base+len(data):return data[address-base:address-base+size]
            raise ValueError('unavailable fixture address '+hex(address))
        metadata=dict(requestor_namespace_pid=77,target_namespace_pid=93,**limits)
        for name,offset,byte in [('handler_caller',0x1000,b'A'),('helper_caller',0x1100,b'B')]:
            metadata[name]=dict(image_suffix='/fixture',file_offset=offset,bytes_before_return=(byte*48).hex())
        capture=ManagerPropertiesCapture(metadata,memory,lambda:'8000-a000 r-xp 00000000 00:00 1 /fixture')
        regs=dict(rdi=0x111,rsi=0x2000,rdx=0x3000,rcx=0x5000,r8=0,rsp=0x1008,
                  rbp=0x1200,rax=0,rbx=0x4000000,eflags=0x202)
        return capture,regs,reads,memory_values

    def enter_selected(self,capture,regs):
        self.assertIsNotNone(capture.capture('handler-entry',regs,(1,2,0)))
        regs.update(rbp=0x1000,rdi=0x3000,rsi=0x4000)
        capture.capture('handler-pid-call',regs,(1,2,0))
        self.assertTrue(capture.capture('handler-pid-result',dict(regs,rax=93),(1,2,0))['target_matches'])
        regs.update(rdi=0x2000,rsi=0x4000000)
        capture.capture('helper-call',regs,(1,2,0))
        regs['rsp']=0xe08
        self.assertIsNotNone(capture.capture('helper-entry',regs,(1,2,0)))
        regs.update(rbp=0xe00,rdi=77,rsi=0,rdx=0xdf4,rcx=4,r8=0x2000)

    def test_requestor_target_and_output_provenance_through_raw_public_returns(self):
        capture,regs,reads,values=self.fixture();self.enter_selected(capture,regs)
        call=capture.capture('csops-call',regs,(1,2,0))
        self.assertEqual(call['target_pid'],93);self.assertEqual(call['pid'],77)
        self.assertEqual(call['before_call_output']['value'],0)
        self.assertTrue(call['audit_matches_handler'])
        capture.capture('backend-entry',dict(regs,rsp=0xc08),(1,2,0))
        values[0xdf4]=struct.pack('<I',0x4000001)
        backend=capture.capture('backend-result',dict(regs,rbp=0xc00,rax=0),(1,2,0))
        self.assertEqual(backend['output_after_boundary']['value'],0x4000001)
        raw=capture.capture('public-raw-result',dict(regs,rax=0),(1,2,0))
        self.assertEqual(raw['signed_result'],0);self.assertEqual(raw['observed_eflags'],0x202)
        public=capture.capture('csops-result',dict(regs,rax=0),(1,2,0))
        self.assertEqual(public['public_status_signed32'],0)
        self.assertEqual(capture.capture('csops-success-mask',regs,(1,2,0))['actual_mask'],0x4000000)
        helper=capture.capture('helper-result',dict(regs,rbp=0x1000,rax=0x4501),(1,2,0))
        self.assertEqual(helper['helper_al'],1)
        close=capture.capture('handler-close',dict(regs,rbp=0x1000,rax=0),(1,2,0))
        self.assertEqual(close['reply_output']['value'],0x777)
        self.assertFalse(close['helper_active_at_close']);self.assertEqual(capture.summary()['remaining_scopes'],{})

    def test_wrong_arguments_audit_and_worker_stop_before_output_reads(self):
        capture,regs,reads,values=self.fixture();self.enter_selected(capture,regs)
        for key in ('rdi','rsi','rdx','rcx','r8'):
            wrong=dict(regs);wrong[key]+=1;reads.clear()
            self.assertFalse(capture.capture('csops-call',wrong,(1,2,0))['csops_call_selected'])
            self.assertEqual(reads,[])
            self.assertIsNone(capture.capture('public-raw-result',regs,(1,2,0)))
            self.assertEqual(reads,[])
        reads.clear();self.assertIsNone(capture.capture('csops-call',regs,(1,3,0)));self.assertEqual(reads,[])
        values[0x2000]=struct.pack('<8I',0,1000,1000,1000,1000,78,0,99)
        selected=capture.capture('csops-call',regs,(1,2,0))
        self.assertFalse(selected['csops_call_selected']);self.assertFalse(selected['audit_matches_handler'])
        self.assertNotIn((0xdf4,4),reads)

    def test_error_pointer_only_after_actual_failure_and_mask_only_after_success(self):
        capture,regs,reads,values=self.fixture();self.enter_selected(capture,regs)
        capture.capture('csops-call',regs,(1,2,0));reads.clear()
        self.assertIsNone(capture.capture('csops-errno-pointer',dict(regs,rax=1),(1,2,0)))
        self.assertIsNone(capture.capture('csops-success-mask',regs,(1,2,0)));self.assertEqual(reads,[])
        raw=capture.capture('public-raw-result',dict(regs,rax=(1<<64)-3),(1,2,0));self.assertEqual(raw['signed_result'],-3)
        capture.capture('csops-result',dict(regs,rax=(1<<64)-1),(1,2,0))
        values[0x6000]=struct.pack('<I',3);reads.clear()
        error=capture.capture('csops-errno-pointer',dict(regs,rax=0x6000),(1,2,0))
        self.assertEqual(error['actual_error_pointer_read']['value'],3)
        reads.clear();self.assertIsNone(capture.capture('csops-success-mask',regs,(1,2,0)));self.assertEqual(reads,[])
        unavailable=capture.capture('csops-errno-pointer',dict(regs,rax=1),(1,2,0))
        self.assertIn('unavailable',unavailable['actual_error_pointer_read'])

    def test_handler_bypass_wrong_target_caps_and_reuse(self):
        capture,regs,reads,values=self.fixture()
        capture.capture('handler-entry',regs,(1,2,0));reads.clear()
        close=capture.capture('handler-close',dict(regs,rbp=0x1000),(1,2,0))
        self.assertTrue(close['target_pid_not_read']);self.assertFalse(close['helper_observed']);self.assertEqual(reads,[])
        capture,regs,reads,values=self.fixture();capture.capture('handler-entry',regs,(1,2,0))
        regs.update(rbp=0x1000,rdi=0x3000,rsi=0x4000)
        capture.capture('handler-pid-call',regs,(1,2,0))
        self.assertFalse(capture.capture('handler-pid-result',dict(regs,rax=94),(1,2,0))['target_matches'])
        reads.clear();self.assertIsNone(capture.capture('helper-call',regs,(1,2,0)));self.assertEqual(reads,[])
        self.assertNotIn('reply_output',capture.capture('handler-close',regs,(1,2,0)))
        capture,regs,reads,values=self.fixture(maximum_scopes=0)
        self.assertIsNone(capture.capture('handler-entry',regs,(1,2,0)));self.assertEqual(reads,[])
        capture,regs,reads,values=self.fixture();capture.capture('handler-entry',regs,(1,2,0))
        values[0x1008]=struct.pack('<Q',0x9999);reads.clear()
        self.assertIsNone(capture.capture('handler-entry',regs,(1,2,0)))
        self.assertEqual(capture.summary()['remaining_scopes'],{})
        self.assertNotIn((0x2000,32),reads)

    def test_reused_backend_frame_and_nested_scope_limits(self):
        capture,regs,reads,values=self.fixture();self.enter_selected(capture,regs)
        capture.capture('csops-call',regs,(1,2,0))
        self.assertIsNotNone(capture.capture('backend-entry',dict(regs,rsp=0xc08),(1,2,0)))
        reads.clear()
        self.assertIsNone(capture.capture('backend-entry',dict(regs,rsp=0xc08,rdi=78),(1,2,0)))
        self.assertIsNone(capture.capture('backend-result',dict(regs,rbp=0xc00),(1,2,0)))
        self.assertEqual(reads,[])
        self.assertIsNone(capture.capture('backend-result',dict(regs,rbp=0xc00),(1,3,0)))
        capture,regs,reads,values=self.fixture(maximum_nested_scopes=1)
        capture.capture('handler-entry',regs,(1,2,0));reads.clear()
        self.assertIsNone(capture.capture('handler-entry',dict(regs,rsp=0xf08),(1,2,0)))
        self.assertEqual(reads,[])
        self.assertEqual(capture.summary()['counts']['handler-limit'],1)

    def test_parent_main_and_provider_images_use_distinct_text_bases(self):
        from tools.observe_original_bootstrap_ports import manager_site_specs, MANAGER_DEFINITIONS, PARENT, HOST_KERNEL
        sites=manager_site_specs(MANAGER_DEFINITIONS)
        self.assertEqual(len(sites),16)
        for name,(spec,_)in sites.items():
            self.assertEqual(spec[3],0x100000000 if spec[1]==PARENT else 0)
            self.assertEqual(spec[4],16384 if spec[1]==PARENT else 0)
            self.assertIn(spec[1],(PARENT,HOST_KERNEL))

    def test_real_manager_status_branches_nested_signals_trap_fault_and_detach(self):
        self.exercise_real_manager(False)

    def test_real_tail_dispatch_status_branches_signals_trap_fault_and_detach(self):
        self.exercise_real_manager(True)

    def exercise_real_manager(self, tail_dispatch):
        from tools.observe_logger_reader import render_script
        prefix = observer_prefix()
        source_text = SOURCE
        definitions = dict(DEFINITIONS)
        if tail_dispatch:
            source_text = source_text.replace('static int backend_status(', 'static int64_t backend_status(')
            source_text = source_text.replace('fixture_backend:\\npush %rbp\\nmov %rsp,%rbp\\nsub $0x30,%rsp\\ncall backend_status\\ncltq\\n',
                                              'fixture_backend:\\njmp backend_status\\n')
            del definitions['backend_result']
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='manager-observer-')as temporary:
            directory=Path(temporary).resolve()
            source,binary,observer,ready,go,live=[directory/n for n in('fixture.c','fixture','observe.gdb','ready','go','observer-live.log')]
            source.write_text(source_text)
            compiled=subprocess.run(['gcc','-static','-pthread','-g','-O0','-fno-omit-frame-pointer','-o',str(binary),str(source)],capture_output=True,text=True)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            output=subprocess.run(['nm',str(binary)],capture_output=True,text=True,check=True)
            symbols={line.split()[-1]:int(line.split()[0],16)for line in output.stdout.splitlines()if len(line.split())==3}
            data=binary.read_bytes();digest=hashlib.sha256(data).hexdigest()
            metadata=dict(requestor_namespace_pid=77,target_namespace_pid=93,
                          backend_entry_kind='tail-dispatch' if tail_dispatch else 'frame',
                          site_actions={name:action for name,(_,action)in definitions.items()})
            for name,symbol in [('handler_caller','fixture_dispatch_return'),('helper_caller','fixture_helper_result')]:
                offset=symbols[symbol]-0x400000
                metadata[name]=dict(image_suffix=str(binary),file_offset=offset,
                                    bytes_before_return=data[offset-32:offset+16].hex())
            from tools.observe_original_bootstrap_ports import manager_site_specs, PARENT_TEXT_VM
            full_vms={name:(str(binary),PARENT_TEXT_VM+symbols[symbol]-0x400000,action)
                      for name,(symbol,action)in definitions.items()}
            sites=manager_site_specs(full_vms,parent_image=str(binary),parent_fat_offset=0)
            target=dict(original_path=str(binary),original_sha256=digest,text_vm=0,text_file_offset=0,fat_offset=0,
                        preserve_sigtrap=True,selected_thread_only=True,
                        checked_mapped_images={str(binary):dict(sha256=digest)},manager_properties=metadata)
            render_script(observer,sites,{},target)
            process=subprocess.Popen(prefix+[str(binary),str(ready),str(go),'handled-fault-churn'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+10
                while not ready.exists()and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                command=prefix+['gdb','-q','-nx','-batch','-p',ready.read_text(),'-ex','set logging file '+str(live),'-ex','set logging overwrite on','-ex','set logging enabled on','-ex','shell touch '+str(go),'-x',str(observer)]
                started=time.monotonic();result=subprocess.run(command,capture_output=True,text=True,timeout=40)
                stdout,stderr=process.communicate(timeout=10)
                if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                    saved=Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE'])/('manager-properties-tail' if tail_dispatch else 'manager-properties');saved.mkdir(parents=True,exist_ok=True)
                    for name,value in [('fixture.c',source_text),('gdb.stdout',result.stdout),('gdb.stderr',result.stderr),('fixture.stdout',stdout),('fixture.stderr',stderr),('observer-live.log',live.read_text()),('observe.gdb',observer.read_text())]:(saved/name).write_text(value)
                    (saved/'command.json').write_text(json.dumps(dict(command=command,exit_code=result.returncode,elapsed_seconds=time.monotonic()-started,fixture_exit_code=process.returncode,fixture_sha256=digest),indent=2)+'\n')
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                records=[json.loads(line.removeprefix('XSIM_LOGGER_RESULT '))for line in result.stdout.splitlines()if line.startswith('XSIM_LOGGER_RESULT ')]
                self.assertEqual(len(records),1,result.stdout);record=records[0]
                self.assertEqual(record['outcome'],'fault-observed');self.assertEqual(record['signal'],'SIGSEGV')
                self.assertEqual(record['armed_breakpoint_count'],len(definitions));self.assertNotIn('arm_errors',record)
                self.assertEqual(len(record['trap_observations']),1);self.assertIn('after-trap handled=3',stdout)
                self.assertIn('detached',record['detach'].lower())
                self.assertEqual(process.returncode,128+signal.SIGSEGV if prefix else-signal.SIGSEGV)
                captures=record['sites'];self.assertFalse([r for r in captures if any(k.startswith('capture_error')for k in r)])
                values=[r['manager_properties_capture']for r in captures]
                self.assertEqual([x['public_status_signed32']for x in values if'public_status_signed32'in x],[0,0,-1,0,0])
                self.assertEqual([x['actual_error_pointer_read']['value']for x in values if'actual_error_pointer_read'in x],[3])
                self.assertEqual([x['helper_al']for x in values if'matched_helper_interval'in x],[0,1,0,0,0])
                self.assertTrue(all(x['matched_helper_interval']for x in values if'matched_helper_interval'in x))
                successes=[x for x in values if x.get('boundary')=='actual handler platform-status success continuation']
                self.assertEqual(len(successes),2)
                self.assertEqual([x['matched_positive_helper']for x in successes],[True,False])
                if tail_dispatch:
                    backends=[x for x in values if x.get('backend_entry_kind')=='tail-dispatch']
                    self.assertEqual(len(backends),5)
                    self.assertTrue(all('backend_frame'not in x and 'backend_frame'not in x['actual_arguments']for x in backends))
                self.assertTrue(all(x['requestor_audit'][5]==77 for x in values))
                self.assertTrue(any(x.get('target_pid')==94 and not x['target_matches']for x in values))
                summary=record['manager_properties_summary']
                self.assertEqual(summary['remaining_scopes'],{})
                self.assertEqual(summary['counts']['begun'],7);self.assertEqual(summary['counts']['closed'],7)
                self.assertEqual(summary['budget']['record_drops'],0);self.assertEqual(summary['budget']['byte_drops'],0)
            finally:
                stop_fixture(process,ready,binary,prefix);process.communicate()
