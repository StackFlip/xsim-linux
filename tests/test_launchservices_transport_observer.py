"""Exercise the exact rotating debugger script on a synthetic host program."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

from tools.observe_launchservices_transport import default_config, render_gdb


SOURCE = r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
typedef struct { uint64_t isa, forwarding, flags, value; } Byref;
typedef struct { uint64_t isa,flags; void *invoke,*descriptor; Byref *captures[6]; } Block;
uint8_t connection[256],xpc[256],serializer[64],message[256],reply[512],dictionary[32],service[32],proxy[128];
int mode,handled;
void handler(int s){handled++;}
extern void fixture_create(void*,void*);
extern void fixture_request(void*,void*,char*,void*,Block*);
extern void fixture_proxy_forward(void*,void*,char*,void*,Block*);
extern void fixture_completion(Block*,void*,void*,void*,uint64_t,void*);
extern void fixture_dealloc(void*);
uint32_t fixture_transport(void){return mode==2?0x10000003:0;}
uint32_t fixture_receive_transport(void){if(mode==1)while(1)pause();return mode==2?0x10004003:0;}
void *send_binding=fixture_transport,*receive_binding=fixture_receive_transport;
__asm__(".text\n.global fixture_create\nfixture_create:\npush %rbx\nmov %rdi,%rax\nmov %rsi,%rbx\n"
".global fixture_created\nfixture_created:\nnop\npop %rbx\nret\n"
".global fixture_proxy_forward\nfixture_proxy_forward:\npush %rbp\nmov %rsp,%rbp\nsub $32,%rsp\ncall fixture_request\n"
".global fixture_request_return\nfixture_request_return:\nnop\nleave\nret\n"
".global fixture_request\nfixture_request:\nnop\npush %rbp\nmov %rsp,%rbp\n"
"push %rbx\npush %r12\npush %r13\npush %r14\npush %r15\nsub $8,%rsp\n"
"mov %rdi,%r12\nmov %rcx,%r13\nlea dictionary(%rip),%r14\nmov 8(%rdi),%rdi\nmov %r14,%rsi\ncall fixture_invocation\n"
".global fixture_typed_return\nfixture_typed_return:\nnop\nadd $8,%rsp\npop %r15\npop %r14\npop %r13\npop %r12\npop %rbx\nleave\nret\n"
"fixture_invocation:\npush %rbp\nmov %rsp,%rbp\nsub $2528,%rsp\nmov %r14,-2400(%rbp)\n"
".global fixture_foundation_send\nfixture_foundation_send:\nnop\ncall fixture_wrapper\n"
".global fixture_foundation_return\nfixture_foundation_return:\nnop\nleave\nret\n"
"fixture_wrapper:\npush %rbp\nmov %rsp,%rbp\nsub $32,%rsp\ncall fixture_xpc\n"
".global fixture_wrapper_return\nfixture_wrapper_return:\nnop\nleave\nret\n"
"fixture_xpc:\npush %rbp\nmov %rsp,%rbp\nsub $96,%rsp\nmov %rdi,%r15\nmov %rsi,%rbx\nmov %rsi,-56(%rbp)\nlea serializer(%rip),%r14\nlea message+88(%rip),%rax\ncmpl $3,mode(%rip)\njne 1f\ninc %rbx\n1:\n"
".global fixture_serialized\nfixture_serialized:\nnop\nlea message(%rip),%r13\nmov 152(%r15),%rdi\nmov %r13,%rsi\nxor %edx,%edx\nxor %ecx,%ecx\nlea -64(%rbp),%r8\nlea -44(%rbp),%r9\nmovq $10,(%r8)\nmovl $0,(%r9)\n"
".global fixture_dispatch_before\nfixture_dispatch_before:\nnop\ncall fixture_dispatch\n"
".global fixture_xpc_return\nfixture_xpc_return:\nnop\nleave\nret\n"
"fixture_dispatch:\npush %rbp\nmov %rsp,%rbp\nsub $32,%rsp\ncall fixture_wait\n"
".global fixture_dispatch_return\nfixture_dispatch_return:\nnop\nleave\nret\n"
"fixture_wait:\npush %rbp\nmov %rsp,%rbp\nsub $128,%rsp\nmov %rdi,-88(%rbp)\ncall fixture_send_enter\nlea reply(%rip),%r12\nmov $512,%r14d\nmov %r12,%rdi\nmov $0x102,%esi\nxor %edx,%edx\nmov $512,%ecx\nmov $0x703,%r8d\nxor %r9d,%r9d\nmovq $0,(%rsp)\n"
".global fixture_receive_call\nfixture_receive_call:\ncall fixture_receive_transport\n"
".global fixture_receive_return\nfixture_receive_return:\nnop\nxor %eax,%eax\nleave\nret\n"
".global fixture_send_enter\nfixture_send_enter:\nnop\npush %rbp\nmov %rsp,%rbp\nsub $256,%rsp\nlea message(%rip),%r14\nlea message+88(%rip),%rbx\nlea -96(%rbp),%rdi\nmov %rbx,(%rdi)\nmovq $24,16(%rdi)\n"
".global fixture_send_call\nfixture_send_call:\ncall fixture_transport\n"
".global fixture_send_return\nfixture_send_return:\nnop\nleave\nret\n"
".global fixture_completion\nfixture_completion:\nnop\nret\n"
".global fixture_dealloc\nfixture_dealloc:\nnop\nret\n");
int main(int argc,char**argv){
 alarm(25);struct rlimit no_core={0,0};setrlimit(RLIMIT_CORE,&no_core);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 mode=atoi(argv[3]);void *p=xpc;memcpy(connection+8,&p,8);p=connection;memcpy(proxy+8,&p,8);p=message;memcpy(serializer+24,&p,8);
 if(mode==4)send_binding=(void*)1;
 uint64_t length=128,channel=0x123456;memcpy(message+80,&length,8);memcpy(xpc+152,&channel,8);
 uint32_t header[6]={0x1513,24,0x503,0x703,0,0x10000000};memcpy(message+88,header,24);
 header[0]=0x13;header[2]=0;header[3]=0x703;memcpy(reply,header,24);
 uint32_t trailer[2]={0,8};memcpy(reply+24,trailer,8);
 Byref refs[6];Block b={.invoke=fixture_completion};
 for(int i=0;i<6;i++){refs[i]=(Byref){.forwarding=(uint64_t)&refs[i]};b.captures[i]=&refs[i];}
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);raise(SIGRTMIN+1);__asm__ volatile("int3");
 fixture_create(connection,service);
 fixture_proxy_forward(connection,0,"getServerStoreNonBlockingWithCompletionHandler:",proxy,&b);
 __asm__ volatile(".global fixture_store_return\nfixture_store_return:");
 Block copied=b;fixture_completion(&copied,(void*)1,0,0,0,0);fixture_dealloc(connection);
 printf("handled=%d\n",handled);fflush(stdout);__asm__ volatile("movl $1,0");return 0;
}
'''


class LaunchServicesTransportTests(unittest.TestCase):
    def test_reply_fault_and_detach(self):
        self.qualify(0)

    def test_pending_interrupt_and_detach(self):
        self.qualify(1)

    def test_failed_receive_is_not_reply(self):
        self.qualify(2)

    def test_unrelated_dictionary_does_not_join_by_timing(self):
        self.qualify(3)

    def test_wrong_import_binding_detaches_without_claiming_send(self):
        self.qualify(4)

    def test_forwarding_caller_is_distinct_from_typed_return(self):
        self.qualify(5)

    def qualify(self, mode):
        gdb = os.environ.get('XSIM_LS_GDB') or shutil.which('gdb')
        if not gdb:
            self.skipTest('host GDB unavailable')
        root = Path(os.environ.get('XSIM_TRANSPORT_TEST_ROOT', '/mnt/DATA/xsim-linux-cache/bootstrap-launchservices-transport-20261024-r30/qualification'))
        root.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix='transport-'+str(mode)+'-', dir=root))
        source, binary, script, ready, go = [directory/n for n in ('fixture.c','fixture','selected.gdb','ready','go')]
        source.write_text(SOURCE)
        commands = []

        def run(label, argv, **kwargs):
            start = time.monotonic()
            result = subprocess.run(argv, capture_output=True, text=True, **kwargs)
            (directory/(label+'.stdout')).write_text(result.stdout)
            (directory/(label+'.stderr')).write_text(result.stderr)
            commands.append(dict(command=argv, exit_code=result.returncode, elapsed_seconds=time.monotonic()-start))
            return result

        built = run('compile', ['gcc','-static','-g','-O0','-fno-omit-frame-pointer','-o',str(binary),str(source)], timeout=30)
        self.assertEqual(built.returncode, 0, built.stderr)
        symbols = run('symbols', ['nm',str(binary)], timeout=10)
        syms = {line.split()[-1]:int(line.split()[0],16) for line in symbols.stdout.splitlines() if len(line.split())==3}
        sha = lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        config = dict(images={str(binary):dict(path=str(binary),sha256=sha(binary),text_vm=0x400000,fat_offset=0)},
            original_image=str(binary), sites={n:[str(binary),syms[s]] for n,s in dict(
                connection_created='fixture_created',request='fixture_request',completion='fixture_completion',connection_dealloc='fixture_dealloc').items()},
            transport_sites={n:[str(binary),syms['fixture_'+n]] for n in default_config()['transport_sites']},
            typed_call_return=[str(binary),syms['fixture_typed_return']],callback=[str(binary),syms['fixture_completion']],
            typed_entry_return=[str(binary),syms['fixture_request_return']],
            proxy_forward_return=[str(binary),syms['fixture_store_return'] if mode!=5 else syms['fixture_transport']],
            xpc_call_return=[str(binary),syms['fixture_wrapper_return']],
            foundation_call_return=[str(binary),syms['fixture_foundation_return']],
            receive_frame_return=[str(binary),syms['fixture_dispatch_return']],
            receive_wrapper_return=[str(binary),syms['fixture_xpc_return']],
            layout_guards=[[str(binary),syms['fixture_transport']]],
            bindings=dict(send=dict(slot=[str(binary),syms['send_binding']],target=[str(binary),syms['fixture_transport']]),
                receive=dict(slot=[str(binary),syms['receive_binding']],target=[str(binary),syms['fixture_receive_transport']])),
            service_constants={str(syms['service']):'com.apple.lsd.mapdb'}, selectors=store_selectors(),
            qualification_only=True,max_events=96)
        external = os.environ.get('XSIM_TRANSPORT_SELECTED_SCRIPT')
        script.write_bytes(Path(external).read_bytes() if external else render_gdb().encode())
        env = dict(os.environ,XSIM_LS_FIXTURE_CONFIG=json.dumps(config),PYTHONDONTWRITEBYTECODE='1')
        process = subprocess.Popen([str(binary),str(ready),str(go),str(mode)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not ready.exists() and time.monotonic()<deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            bound=['timeout','--signal=INT','--kill-after=3','3'] if mode==1 else []
            result=run('gdb',bound+[gdb,'-q','-nx','-batch','-iex','set non-stop off','-p',ready.read_text(),'-ex','shell touch '+str(go),'-x',str(script)],env=env,timeout=20)
            if mode==1:
                self.assertIsNone(process.poll())
                status=Path('/proc')/str(process.pid)/'status'
                self.assertIn('TracerPid:\t0',status.read_text())
                process.kill()
            out,err=process.communicate(timeout=5)
            (directory/'fixture.stdout').write_text(out);(directory/'fixture.stderr').write_text(err)
            finals=[json.loads(l.removeprefix('XSIM_LOGGER_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_LOGGER_RESULT ')]
            self.assertEqual(len(finals),1,result.stdout+result.stderr)
            final=finals[0]
            if mode==5:
                self.assertIn('Original forwarding frame does not return',final['observer_error'])
                self.assertIn('detached',final['detach'].lower())
                self.assertEqual(final['launchservices_store_summary']['sends'],[])
                self.assertEqual(process.returncode,-signal.SIGSEGV)
                return
            if mode==4:
                self.assertIn('Current imported transport binding differs',final['observer_error'])
                self.assertIn('detached',final['detach'].lower())
                summary=final['launchservices_store_summary']
                self.assertEqual(summary['sends'],[])
                self.assertFalse(summary['binding_validations'][0]['equal'])
                self.assertEqual(process.returncode,-signal.SIGSEGV)
                return
            self.assertNotIn('observer_error',final,result.stdout+result.stderr)
            self.assertNotIn('arm_errors',final)
            self.assertIn('detached',final['detach'].lower())
            self.assertEqual(len(final['trap_observations']),1)
            self.assertTrue(all(len(x['sites'])<=4 for x in final['rotations']))
            summary=final['launchservices_store_summary']
            if mode==3:
                self.assertEqual(summary['sends'],[])
                self.assertEqual(summary['receives'],[])
                self.assertFalse(any(x['site']=='serialized' for x in final['sites']))
                self.assertIn('handled=3',out)
                self.assertEqual(process.returncode,-signal.SIGSEGV)
                return
            self.assertEqual(len(summary['sends']),1)
            self.assertEqual(summary['sends'][0]['raw_transport_result'],0x10000003 if mode==2 else 0)
            self.assertEqual(summary['sends'][0]['header']['remote_port'],0x503)
            self.assertEqual(len(summary['receives']),1)
            receive=summary['receives'][0]
            if mode==1:
                self.assertNotIn('raw_receive_result',receive)
                self.assertEqual(summary['phase'],'receive-pending')
            else:
                self.assertEqual(receive['raw_receive_result'],0x10004003 if mode==2 else 0)
                self.assertEqual('reply_header' in receive,mode==0)
                self.assertIn('handled=3',out)
                self.assertEqual(process.returncode,-signal.SIGSEGV)
                self.assertTrue(any(x.get('store',{}).get('match')=='six-forwarded-byref-captures' for x in final['sites']))
            self.assertEqual(result.returncode,124 if mode==1 else 0,result.stderr)
        finally:
            if process.poll() is None:process.kill()
            process.communicate()
            (directory/'qualification.json').write_text(json.dumps(dict(commands=commands,mode=mode,
                script_sha256=sha(script),fixture_sha256=sha(binary),fixture_config=config,fixture_exit=process.returncode),indent=2)+'\n')


def store_selectors():
    return ['getServerStoreNonBlockingWithCompletionHandler:']
