import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import observe_display_hid_parent as m

class Parent(unittest.TestCase):
    def test_mapping_independent_of_argv(self):
        line='1000-2000 r-xp 00004000 00:01 3 /original'+m.SUFFIX
        self.assertEqual(m.parent_mapping(line),line)
        self.assertIsNone(m.parent_mapping(line+'_trampoline'))
    def test_signals_trap_fault_and_exit(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text('#include <signal.h>\n#include <unistd.h>\n#include <stdio.h>\n#include <sys/prctl.h>\n#include <sys/resource.h>\n#include <pthread.h>\n#include <sys/wait.h>\nvoid *worker(void *x){return 0;} int spawn(int *p,char *s){*p=fork();if(!*p){sleep(1);_exit(0);}return 0;} void invoke(int*,char*); __asm__(".text\\n.global invoke\\ninvoke:\\npush %rbp\\nmov %rsp,%rbp\\n.global spawn_call\\nspawn_call:\\ncall spawn\\n.global spawn_return\\nspawn_return:\\nnop\\nleave\\nret\\n");\nvolatile sig_atomic_t rt=0,tr=0;void h(int x){if(x==SIGTRAP)tr++;else rt++;}\nint main(int c,char**v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);while(access(v[1],F_OK))usleep(1000);sleep(2);pthread_t thread;pthread_create(&thread,0,worker,0);pthread_join(thread,0);raise(SIGRTMIN+1);raise(SIGTRAP);dprintf(1,"HANDLERS %d %d\\n",rt,tr);int child;invoke(&child,"synthetic-child");waitpid(child,0,0);if(c>2)_exit(23);*(volatile int*)0=1;}')
            subprocess.run(['cc','-g','-pthread','-no-pie',str(src),'-o',str(exe)],check=True)
            for args,expected,status in [([], 'SIGSEGV',-11),(['exit'],'exit_group',23)]:
                t=subprocess.Popen([str(exe),str(p/'release'),*args],stdout=subprocess.PIPE)
                try:
                    import hashlib
                    address=int(next(line.split()[0] for line in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if line.endswith(' T h')),16)
                    command=m.gdb_command(t.pid,address)
                    symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if len(l.split())==3}
                    command=[x.split(';p.arm_spawn(')[0]+';p.arm_spawn('+str(symbols['spawn_call'])+','+str(symbols['spawn_return'])+')' if ';p.arm_spawn(' in x else x for x in command]
                    command=[x.replace('p.arm_main(', 'p.SUFFIX='+repr(str(exe))+';p.DIGEST='+repr(hashlib.sha256(exe.read_bytes()).hexdigest())+';p.arm_main(') for x in command]
                    idx=next(i for i,x in enumerate(command) if x.endswith('p.resume()'))-1
                    command[idx:idx]=['-ex',"python import observe_display_hid_parent as p;p.operation_snapshot()"]
                    import verify_display_backboardd_hid as controller,json,time
                    from unittest.mock import patch
                    attempt=p/'attempt1'
                    if attempt.exists():
                        for f in attempt.iterdir():f.unlink()
                    else:attempt.mkdir()
                    controller.reserve_original(attempt)
                    gate=attempt/'registration-gate.json'
                    with self.assertRaises(FileNotFoundError):m.guarded_command(gate,'attempt1',t.pid,'wrong',command)
                    receipt=dict(command=['register-parent','client','service'],exit_code=0,stdout='actual_managed_services_verified=1 original_endpoints_verified=1 mode=register-parent simulator_boot_verified=0\n')
                    (attempt/'register-parent.json').write_text(json.dumps(receipt))
                    controller.open_registration_gate(attempt,receipt['command'],'client','service',time.monotonic(),lambda:None)
                    (p/'release').touch()
                    birth=Path(f'/proc/{t.pid}/stat').read_text().rsplit(')',1)[1].split()[19]
                    captured=[]
                    def run(cmd):
                        captured.append(subprocess.run(cmd,capture_output=True,text=True,timeout=20));return captured[-1].returncode
                    with patch.object(m.subprocess,'call',side_effect=run):m.guarded_command(gate,'attempt1',t.pid,birth,command)
                    r=captured[0]
                    (p/'release').unlink()
                    self.assertIn(expected,r.stdout)
                    if status==-11:self.assertIn('PARENT_OPERATION ',r.stdout)
                    self.assertIn('PARENT_MAIN ',r.stdout)
                    import json
                    returned=json.loads(next(l.removeprefix('PARENT_SPAWN_RETURN ') for l in r.stdout.splitlines() if l.startswith('PARENT_SPAWN_RETURN ')))
                    self.assertEqual(returned['result'],0)
                    self.assertGreater(returned['child'],0)
                    self.assertEqual(returned['identity']['pid'],returned['child'])
                    self.assertEqual(returned['entry']['path'],'synthetic-child')
                    self.assertIn('exit_group', ' '.join(command))
                    self.assertNotIn('catch syscall exit exit_group',command)
                    print(r.stdout,r.stderr,flush=True)
                    self.assertIn('HANDLERS 1 1',t.stdout.read().decode())
                    self.assertIn('PARENT_USER_TRAP ',r.stdout,r.stderr)
                    self.assertEqual(r.returncode,0,r.stderr)
                    self.assertEqual(t.wait(timeout=5),status)
                finally:
                    if t.poll() is None:t.kill();t.wait()
                    t.stdout.close()

    def test_main_address_uses_load_command(self):
        from unittest.mock import patch
        import types,struct
        with tempfile.TemporaryDirectory() as d:
            image=Path(d)/'image';image.write_bytes(b'x')
            raw=bytearray(64);struct.pack_into('<Q',raw,16,0x123)
            with patch('xsim.macho.MachO',return_value=types.SimpleNamespace(commands=[(0x80000028,8,24)],data=raw)):
                self.assertEqual(m.main_address(image,0x1000),0x1123)
            with patch('xsim.macho.MachO',return_value=types.SimpleNamespace(commands=[],data=raw)):
                with self.assertRaises(ValueError):m.main_address(image,0)

    def test_proxy_exec_signals_fault_and_success(self):
        import json
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache',prefix='proxy-exec-r14-') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text(r'''#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <errno.h>
#include <fcntl.h>
long rd(int,char*,long,long);long other(void);
__asm__(".text\n.global rd\nrd:\nmov %rcx,%r10\nmov $17,%rax\n.global read_site\nread_site:\nsyscall\nret\n.global other\nother:\nxor %rdi,%rdi\nxor %rsi,%rsi\nxor %rdx,%rdx\nmov $39,%rax\njmp read_site\n");
volatile sig_atomic_t rt,tr;
void h(int s){if(s==SIGTRAP)tr++;else rt++;}
int main(int c,char**v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);
if(c>2){*(volatile int*)0=1;return 9;}
prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);sleep(2);
raise(SIGRTMIN+1);raise(SIGTRAP);dprintf(1,"HANDLERS %d %d\n",rt,tr);
other();char b[4];int fd=open(v[0],O_RDONLY);for(int i=0;i<4;i++)rd(fd,b,4,0);other();other();close(fd);
char *a[]={"fixture","exec","after",0};execv("/nonexistent-xsim-r14",a);
dprintf(1,"EXEC_ERROR %d\n",errno);
if(c>1)execv(v[0],a);
*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-g','-no-pie',str(src),'-o',str(exe)],check=True)
            for success in (False,True):
                child=subprocess.Popen([str(exe)]+(['exec'] if success else []),stdout=subprocess.PIPE)
                try:
                    address=int(next(l.split()[0] for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if l.endswith(' T read_site')),16)
                    r=subprocess.run(m.proxy_command(child.pid,address,post_read=True),capture_output=True,text=True,timeout=20)
                    print(r.stdout,r.stderr,flush=True)
                    self.assertEqual(r.returncode,0,r.stderr)
                    entries=[json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith('PROXY_EXEC_ENTRY ')]
                    returns=[json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith('PROXY_EXEC_RETURN ')]
                    self.assertEqual(entries[0]['path'],'/nonexistent-xsim-r14')
                    self.assertEqual(entries[0]['argv'],['fixture','exec','after'])
                    self.assertEqual(returns[0]['result'],-2)
                    self.assertEqual(returns[0]['entry']['thread'],entries[0]['thread'])
                    self.assertIn('PROXY_USER_TRAP ',r.stdout)
                    reads=[json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith('LOADER_READ_RETURN ')]
                    other=[json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith('LOADER_OTHER_RETURN ')]
                    self.assertEqual(len(other),1)
                    self.assertEqual(other[0]['entry']['syscall'],39)
                    self.assertEqual(other[0]['result'],child.pid)
                    self.assertEqual(len(reads),4)
                    self.assertEqual(reads[0]['result'],4)
                    self.assertEqual(reads[0]['buffer_hex'],exe.read_bytes()[:4].hex())
                    callers=[json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith('LOADER_CALLER_RETURN ')]
                    self.assertEqual(len(callers),4)
                    post=[json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith('LOADER_POST_RETURN ')]
                    self.assertEqual(len(post),1)
                    self.assertEqual(post[0]['entry']['syscall'],39)
                    self.assertEqual(post[0]['result'],child.pid)
                    self.assertEqual(post[0]['entry']['thread'],callers[-1]['entry']['thread'])
                    self.assertGreater(post[0]['monotonic'],callers[-1]['monotonic'])
                    self.assertIn('LOADER_POST_ARMED ',r.stdout)
                    self.assertIn('"post_done": true',r.stdout)
                    self.assertIn('PROXY_EXEC_SUCCESS ' if success else 'SIGSEGV',r.stdout)
                    output=child.stdout.read().decode()
                    self.assertIn('HANDLERS 1 1',output);self.assertIn('EXEC_ERROR 2',output)
                    self.assertEqual(child.wait(timeout=5),-11)
                finally:
                    if child.poll() is None:child.kill();child.wait()
                    child.stdout.close()

    def test_parent_operation_exact_command_four_slots_and_selected_pair(self):
        import hashlib,json
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache',prefix='parent-r16-') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            media=p/'RuntimeRoot/System/Library/Frameworks/MediaToolbox.framework/MediaToolbox'
            media.parent.mkdir(parents=True);media.write_bytes(bytes(7230720)+bytes(range(256)))
            src.write_text(r'''#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <pthread.h>
#include <sys/wait.h>
long rd(int,char*,long,long);void invoke(int*,char*);
int spawn(int *p,char *s){*p=fork();if(!*p){sleep(1);_exit(0);}return 0;}
__asm__(".text\n.global rd\nrd:\nmov %rcx,%r10\nmov $17,%rax\n.global read_site\nread_site:\nsyscall\nret\n.global invoke\ninvoke:\npush %rbp\nmov %rsp,%rbp\n.global spawn_call\nspawn_call:\ncall spawn\n.global spawn_return\nspawn_return:\nnop\nleave\nret\n");
volatile sig_atomic_t rt,tr;void h(int s){if(s==SIGTRAP)tr++;else rt++;}
void *worker(void*x){return 0;}
int main(int c,char**v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);
signal(SIGRTMIN+1,h);signal(SIGTRAP,h);sleep(2);pthread_t t;pthread_create(&t,0,worker,0);pthread_join(t,0);
raise(SIGRTMIN+1);raise(SIGTRAP);dprintf(1,"HANDLERS %d %d\n",rt,tr);
char b[256];int fd=open(v[1],O_RDONLY),wrong=open(v[0],O_RDONLY);
rd(wrong,b,256,7230720);rd(-1,b,256,7230720);rd(fd,b,255,7230720);rd(fd,b,256,0);
rd(fd,b,256,7230720);rd(fd,b,256,7230720);int child;invoke(&child,"synthetic-child");waitpid(child,0,0);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-g','-no-pie','-pthread',str(src),'-o',str(exe)],check=True)
            child=subprocess.Popen([str(exe),str(media)],stdout=subprocess.PIPE)
            try:
                syms={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if len(l.split())==3}
                command=m.parent_operation_command(child.pid,0,syms['read_site'])
                self.assertNotIn('p.arm_main(',str(command))
                command=[x.replace('p.arm_spawn(94596,94601)', 'p.arm_spawn('+str(syms['spawn_call'])+','+str(syms['spawn_return'])+')') for x in command]
                setup='p.SUFFIX='+repr(str(exe))+';p.DIGEST='+repr(hashlib.sha256(exe.read_bytes()).hexdigest())+';p.READ_SUFFIX=p.SUFFIX;p.READ_SHA=p.DIGEST;'
                command=[x.replace('p.arm_spawn(',setup+'p.arm_spawn(') for x in command]
                r=subprocess.run(command,capture_output=True,text=True,timeout=20)
                print(r.stdout,r.stderr,flush=True)
                self.assertEqual(r.returncode,0,r.stderr)
                def rows(kind):return [json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith(kind+' ')]
                self.assertEqual(len(rows('PARENT_READ_ENTRY')),1)
                returned=rows('PARENT_READ_RETURN');self.assertEqual(len(returned),1)
                self.assertEqual(returned[0]['result'],256);self.assertEqual(returned[0]['buffer_hex'],bytes(range(256)).hex())
                caller=rows('PARENT_CALLER_RETURN');self.assertEqual(len(caller),1)
                self.assertEqual(caller[0]['rsp'],returned[0]['entry']['rsp']+8)
                self.assertEqual(caller[0]['entry']['thread'],returned[0]['entry']['thread'])
                self.assertEqual(rows('PARENT_READ_ARMED')[0]['maximum'],4)
                self.assertEqual(rows('PARENT_SLOT_REUSE')[0]['active'],3)
                self.assertEqual(rows('PARENT_READ_REMOVED')[0]['active'],2)
                self.assertEqual(rows('PARENT_READ_FINAL')[0]['pending'],None)
                spawned=rows('PARENT_SPAWN_RETURN');self.assertEqual(len(spawned),1);self.assertEqual(spawned[0]['result'],0)
                self.assertGreater(spawned[0]['child'],0)
                self.assertIn('New Thread',r.stdout);self.assertIn('exited',r.stdout)
                self.assertIn('HANDLERS 1 1',child.stdout.read().decode())
                self.assertEqual(child.wait(timeout=5),-11)
            finally:
                if child.poll() is None:child.kill();child.wait()
                child.stdout.close()

    def test_selected_header_exact_initialization_command(self,refuse=False):
        import hashlib,json
        from observe_display_backboardd_hid import initialization_command,SELECTED_SAMPLE
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache',prefix='selected-r18-') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture';image=p/'RuntimeRoot/usr/lib/dyld_sim'
            image.parent.mkdir(parents=True);image.write_bytes(bytes(656340)+bytes.fromhex(SELECTED_SAMPLE))
            src.write_text(r'''#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <pthread.h>
long rd(int,char*,long,long);
__asm__(".text\n.global rd\nrd:\nmov %rcx,%r10\nmov $17,%rax\n.global read_site\nread_site:\nsyscall\nret\n.global selected\nselected:\nsub $8,%rsp\n.global selected_call\nselected_call:\ncall rd\n.global selected_return\nselected_return:\nadd $8,%rsp\nret\n");
long selected(int,char*,long,long);
volatile sig_atomic_t rt,tr;void h(int s){if(s==SIGTRAP)tr++;else rt++;}
void *worker(void*x){return 0;}
int main(int c,char**v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);
signal(SIGRTMIN+1,h);signal(SIGTRAP,h);while(access(v[2],F_OK))usleep(1000);sleep(2);pthread_t t;pthread_create(&t,0,worker,0);pthread_join(t,0);
raise(SIGRTMIN+1);raise(SIGTRAP);dprintf(1,"HANDLERS %d %d\n",rt,tr);
char b[64];int fd=open(v[1],O_RDONLY),wrong=open(v[0],O_RDONLY);
for(int i=0;i<4;i++)rd(fd,b,4,0);
selected(wrong,b,64,656340);selected(-1,b,64,656340);selected(fd,b,63,656340);selected(fd,b,64,0);
selected(fd,b,64,656340);selected(fd,b,64,656340);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-g','-no-pie','-pthread',str(src),'-o',str(exe)],check=True)
            child=subprocess.Popen([str(exe),str(image),str(p/'release')],stdout=subprocess.PIPE)
            try:
                syms={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if len(l.split())==3}
                command=initialization_command(child.pid,syms['worker'],syms['read_site'],selected_header=True)
                # Authenticate real fixture mappings using the production proof function.
                offset=lambda name:syms[name]-0x400000
                setup='h.SELECTED_SHA='+repr(hashlib.sha256(image.read_bytes()).hexdigest())+';h.SELECTED_HOST_SHA='+repr(hashlib.sha256(exe.read_bytes()).hexdigest())+';h.SELECTED_SITES='+repr(tuple(offset(n) for n in ('read_site','selected_call','selected_return')))+';h.SELECTED_STUB=bytes.fromhex("4989ca48c7c011000000");'
                command=[x.replace('h.arm_loader=functools.partial(',setup+'h.arm_loader=functools.partial(') for x in command]
                if refuse:command=[x.replace('h.arm_loader=functools.partial(',"h.SELECTED_SHA='wrong';h.arm_loader=functools.partial(") for x in command]
                (p/'release').touch()
                r=subprocess.run(command,capture_output=True,text=True,timeout=25)
                print(r.stdout,r.stderr,flush=True)
                if refuse:
                    self.assertNotEqual(r.returncode,0)
                    self.assertIn('selected original descriptor mismatch',r.stderr)
                    return
                self.assertEqual(r.returncode,0,r.stderr)
                def rows(kind):return [json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith(kind+' ')]
                self.assertEqual(len(rows('LOADER_CALLER_RETURN')),5)
                self.assertEqual(len(rows('LOADER_READ_RETURN')),4)
                self.assertEqual(rows('LOADER_SELECTED_ARMED')[0]['caller_returns'],4)
                self.assertEqual(rows('LOADER_SELECTED_ARMED')[0]['maximum'],4)
                self.assertEqual(len(rows('LOADER_SELECTED_ENTRY')),1)
                returned=rows('LOADER_SELECTED_RETURN')[0];caller=rows('LOADER_SELECTED_CALLER_RETURN')[0]
                self.assertEqual(returned['result'],64);self.assertEqual(returned['buffer_hex'],SELECTED_SAMPLE)
                self.assertEqual(returned['entry']['descriptor']['sha256'],hashlib.sha256(image.read_bytes()).hexdigest())
                self.assertEqual(caller['rsp'],returned['entry']['rsp']+8)
                self.assertEqual(caller['entry']['thread'],returned['entry']['thread'])
                self.assertLess(rows('LOADER_CALLER_RETURN')[3]['monotonic'],rows('LOADER_SELECTED_ENTRY')[0]['monotonic'])
                self.assertIn('New Thread',r.stdout);self.assertIn('exited',r.stdout)
                self.assertIn('HANDLERS 1 1',child.stdout.read().decode())
                self.assertEqual(child.wait(timeout=5),-11)
            finally:
                if child.poll() is None:child.kill();child.wait()
                child.stdout.close()

    def test_selected_header_wrong_image_refuses(self):
        self.test_selected_header_exact_initialization_command(refuse=True)

    def test_registration_guard_refuses_before_any_watcher_action(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            ready=Path(d)/'ready'
            with patch.object(m,'census') as census,patch.object(m.signal,'pidfd_send_signal') as signal,patch.object(m.subprocess,'call') as attach:
                with self.assertRaises(FileNotFoundError):m.watch(ready,registration_gate=Path(d)/'attempt1/registration-gate.json',attempt='attempt1')
                census.assert_not_called();signal.assert_not_called();attach.assert_not_called()
                self.assertFalse(ready.exists())

    def test_guarded_command_lifetime_refusal(self):
        from unittest.mock import patch
        with patch.object(m,'registration_guard'),patch.object(m.subprocess,'call') as attach:
            with self.assertRaises(RuntimeError):m.guarded_command(None,'attempt1',os.getpid(),'wrong',['gdb'])
            attach.assert_not_called()
