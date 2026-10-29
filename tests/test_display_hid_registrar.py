import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import observe_display_hid_registrar as m

class Registrar(unittest.TestCase):
    def test_pointed_payload_and_bounds(self):
        payload=struct.pack('<IIIIII',19,24,1,2,0,456)
        wire=struct.pack('<IIIIQIIIIIIQ',38,1,1,2,0x1234,3,24,48,1543,0,0,0x1234)
        row=m.envelope(lambda a,n:payload[:n],wire)
        self.assertEqual(row['mach_header'][-1],456)
        self.assertEqual(row['payload_sha256'],hashlib.sha256(payload).hexdigest())
        self.assertIsNone(m.envelope(lambda a,n:b'',b'wrong'))
        malformed=bytearray(wire);struct.pack_into('<I',malformed,28,65537)
        with self.assertRaises(ValueError):m.envelope(lambda a,n:b'',malformed)

    def test_restart_has_no_reply_bytes(self):
        def forbidden(a,n):raise AssertionError('no read for interrupted receive')
        self.assertEqual(m.reply_buffers(forbidden,[(1,48)],-512),[])
        self.assertEqual(m.reply_buffers(forbidden,[(1,48)],0),[])
        self.assertEqual(m.reply_buffers(lambda a,n:b'x'*n,[(1,2),(2,8)],3),['7878','78'])

    def test_frame_chain_stops_on_cycle(self):
        memory={16:struct.pack('<QQ',32,100),32:struct.pack('<QQ',16,200)}
        self.assertEqual([x['return_address'] for x in m.frame_chain(lambda a,n:memory[a],16)],[100,200])

    def test_real_transport_signals_and_fault(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text('''#include <signal.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <stdint.h>
void h(int x){}
int main(){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);write(1,"ready\\n",6);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);int f[2];socketpair(AF_UNIX,SOCK_DGRAM,0,f);uint32_t payload[6]={19,24,1,2,0,456};struct {uint32_t a,b,c,d;uint64_t ptr;uint32_t opt,send,recv,name,time,pri;uint64_t reply;} v={38,1,1,2,(uintptr_t)payload,3,24,48,1543,0,0,(uintptr_t)payload};struct iovec i={&v,sizeof(v)};struct msghdr msg={0};msg.msg_iov=&i;msg.msg_iovlen=1;sendmsg(f[0],&msg,0);recvmsg(f[1],&msg,0);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-g','-no-pie',str(src),'-o',str(exe)],check=True)
            target=subprocess.Popen([str(exe)],stdout=subprocess.PIPE)
            try:
                self.assertEqual(target.stdout.readline(),b'ready\n')
                birth=Path(f'/proc/{target.pid}/stat').read_text().rsplit(')',1)[1].split()[19]
                output=p/'trace';self.assertEqual(m.attach(target.pid,birth,output),0)
                text=output.read_text();self.assertIn('SIGSEGV',text)
                rows=[json.loads(l.split(' ',1)[1]) for l in text.splitlines() if l.startswith('RPC_ENTRY ')]
                mach=next(r for r in rows if 'mach' in r)
                self.assertEqual(mach['mach']['mach_header'][-1],456)
                self.assertTrue(mach['sites']);self.assertTrue(mach['chain_sites']);self.assertIn('RPC_RETURN ',text)
                self.assertEqual(target.wait(timeout=5),-11)
            finally:
                if target.poll() is None:target.kill();target.wait()
                target.stdout.close()

    def test_selection_hardware_signals_fault_exit_alarm(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text('''#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
volatile sig_atomic_t rt=0,tr=0,al=0;
void h(int s){if(s==SIGTRAP)tr++;else if(s==SIGALRM)al++;else rt++;}
__attribute__((noinline)) int selection(int uid){return uid+7;}
int main(int c,char**v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);signal(SIGALRM,h);puts("ready");fflush(stdout);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);int x=selection(1000);asm volatile(".global selected_return\\nselected_return:" : "+a"(x));raise(SIGALRM);printf("HANDLERS %d %d %d result%d\\n",rt,tr,al,x);fflush(stdout);if(c>1 && (v[1][0]=='e'||strcmp(v[1],"initialization-exit")==0))_exit(23);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-O0','-g','-no-pie',str(src),'-o',str(exe)],check=True)
            symbols={l.split()[-1]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if len(l.split())==3}
            sites=[(symbols['selection'],'fixture_call'),(symbols['selected_return'],'fixture_return')]
            for args,status in [([],-11),(['exit'],23),(['initialization'],-11),(['initialization-exit'],23)]:
                target=subprocess.Popen([str(exe),*args],stdout=subprocess.PIPE)
                try:
                    self.assertEqual(target.stdout.readline(),b'ready\n')
                    command=m.gdb_command(target.pid,True)
                    if bool(args and args[0].startswith('initialization')):
                        from observe_display_backboardd_hid import initialization_command
                        command=initialization_command(target.pid,symbols['selection'])
                    command=[x.replace('r.selection_trace()', 'r.selection_trace('+repr(sites)+')') for x in command]
                    result=subprocess.run(command,capture_output=True,text=True,timeout=20)
                    print(result.stdout,result.stderr)
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertNotIn('Traceback',result.stderr)
                    rows=[json.loads(l.split(' ',1)[1]) for l in result.stdout.splitlines() if l.startswith('SELECTION_BOUNDARY ')]
                    self.assertEqual([r['name'] for r in rows],['backboardd_main'] if bool(args and args[0].startswith('initialization')) else ['fixture_call','fixture_return'])
                    if bool(args and args[0].startswith('initialization')):self.assertIn('INITIALIZATION_ATTACH ',result.stdout)
                    self.assertEqual(rows[0]['registers']['rdi'],1000)
                    if not (args and args[0].startswith('initialization')):self.assertEqual(rows[1]['registers']['rax'],1007)
                    self.assertIn('SELECTION_SIGNAL ',result.stdout)
                    self.assertIn('SIGALRM',result.stdout)
                    self.assertIn('SELECTION_ENDED',result.stdout)
                    self.assertIn('HANDLERS 1 1 1 result1007',target.stdout.read().decode())
                    self.assertEqual(target.wait(timeout=5),status)
                finally:
                    if target.poll() is None:target.kill();target.wait()
                    target.stdout.close()

    def test_lower_lookup_entry_return_and_output(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-hid-aux-r1',prefix='loader-identity-r12-fixture-') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text(r'''#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
int lower(int port,const char *name,int *out){*out=123;return 17;}
void *lookup_ptr=lower;
asm(".text\n.global lookup_stub\nlookup_stub: jmp *lookup_ptr(%rip)\n");
extern int lookup_stub(int,const char*,int*);
void h(int s){}
int main(){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);signal(SIGALRM,h);puts("ready");fflush(stdout);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);int out=0,x;
asm volatile(".global lookup_call\nlookup_call: call lookup_stub\n.global lookup_return\nlookup_return:" : "=a"(x):"D"(9),"S"("fixture.service"),"d"(&out):"memory","rcx","r8","r9","r10","r11");
raise(SIGALRM);printf("RESULT %d %d\n",x,out);return 0;}
''')
            subprocess.run(['cc','-O0','-g','-no-pie',str(src),'-o',str(exe)],check=True)
            symbols={l.split()[-1]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if len(l.split())==3}
            sites=[(symbols['lookup_call'],'lower_lookup_call'),(symbols['lookup_return'],'lower_lookup_return')]
            target=subprocess.Popen([str(exe)],stdout=subprocess.PIPE)
            try:
                self.assertEqual(target.stdout.readline(),b'ready\n')
                command=[x.replace('r.selection_trace()', 'r.selection_trace('+repr(sites)+')') for x in m.gdb_command(target.pid,True)]
                result=subprocess.run(command,capture_output=True,text=True,timeout=20)
                print(result.stdout,result.stderr)
                self.assertEqual(result.returncode,0,result.stderr);self.assertNotIn('Traceback',result.stderr)
                rows=[json.loads(l.split(' ',1)[1]) for l in result.stdout.splitlines() if l.startswith('SELECTION_BOUNDARY ')]
                self.assertEqual([r['name'] for r in rows],['lower_lookup_call','lower_lookup_entry','lower_lookup_return'])
                self.assertEqual(rows[0]['name_bytes'],b'fixture.service'.hex())
                self.assertEqual(rows[0]['output_before'],'00000000')
                self.assertEqual(rows[2]['output_after'],'7b000000')
                self.assertEqual(rows[2]['abi_status'],17)
                self.assertEqual(target.wait(timeout=5),0)
            finally:
                if target.poll() is None:target.kill();target.wait()
                target.stdout.close()

    def test_bounded_loader_read_descriptor_caller_and_signals(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-hid-aux-r1',prefix='loader-identity-r12-fixture-') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text(r'''#include <signal.h>
#include <unistd.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <sys/resource.h>
volatile int rt,tr;void h(int s){if(s==SIGTRAP)tr++;else rt++;}
asm(".text\n.global bounded_read\nbounded_read: mov %rcx,%r10;mov $17,%rax;\n.global read_site\nread_site: syscall;ret\n");
extern long bounded_read(int,void*,long,long);
__attribute__((noinline)) void marker(){}
int main(int c,char**v){struct rlimit z={0,0};setrlimit(RLIMIT_CORE,&z);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);puts("ready");fflush(stdout);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);marker();int f=open(v[1],O_RDONLY);char b[8];for(int i=0;i<6;i++)bounded_read(f,b,4,3);printf("HANDLERS %d %d\n",rt,tr);fflush(stdout);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-O0','-g','-no-pie',str(src),'-o',str(exe)],check=True)
            data=p/'data';data.write_bytes(b'0123456789')
            symbols={l.split()[-1]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if len(l.split())==3}
            target=subprocess.Popen([str(exe),str(data)],stdout=subprocess.PIPE)
            try:
                self.assertEqual(target.stdout.readline(),b'ready\n')
                from observe_display_backboardd_hid import initialization_command
                result=subprocess.run(initialization_command(target.pid,symbols['marker'],symbols['read_site']),capture_output=True,text=True,timeout=20)
                print(result.stdout,result.stderr)
                self.assertEqual(result.returncode,0);self.assertNotIn('Traceback',result.stderr)
                rows=lambda kind:[json.loads(l.split(' ',1)[1]) for l in result.stdout.splitlines() if l.startswith(kind+' ')]
                self.assertEqual(len(rows('LOADER_READ_ENTRY')),4)
                self.assertEqual(len(rows('LOADER_READ_RETURN')),4)
                self.assertEqual(len(rows('LOADER_CALLER_RETURN')),4)
                for row in rows('LOADER_READ_RETURN'):
                    self.assertEqual(row['result'],4);self.assertEqual(row['buffer_hex'],b'3456'.hex())
                    self.assertEqual(row['entry']['descriptor']['sha256'],hashlib.sha256(data.read_bytes()).hexdigest())
                    self.assertEqual(row['entry']['direct_target'],symbols['bounded_read'])
                self.assertIn('HANDLERS 1 1',target.stdout.read().decode());self.assertEqual(target.wait(timeout=5),-11)
            finally:
                if target.poll() is None:target.kill();target.wait()
                target.stdout.close()
