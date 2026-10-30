"""Qualify exact R43 call/return selection with real RT/trap/fault/detach."""
import hashlib,json,subprocess,tempfile,time,unittest
from pathlib import Path
from tools.observe_system_container_result import stages,render
ROOT=Path(__file__).resolve().parents[1]
class ResultTests(unittest.TestCase):
 def test_identity_return_and_detach(self):self.capture(True)
 def test_fault_and_detach(self):self.capture(False)
 def capture(self,selected):
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
   d=Path(tmp);source=d/'f.c';binary=d/'f'
   source.write_text(r'''
#define _GNU_SOURCE
#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <sys/prctl.h>
static volatile int handled;void handler(int n){handled++;}
__attribute__((noinline)) long identity(int p,int op,void*b,long n,void*a){return -22;}
int main(int argc,char**argv){alarm(25);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");char b[1032]={0};int a[8]={0,1,2,3,4,3,6,7};register const char *id __asm__("r12")="com.apple.lsd";register const char *path __asm__("r15")="/system/container";__asm__ volatile(""::"r"(id),"r"(path));identity(1,11,b,1032,a);if(argc>3)identity(3,11,b,1032,a);printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
''')
   subprocess.run(['cc','-static','-O0','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
   symbols={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
   image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
   config=dict(**image,images=dict(adapter=image),self_guest_pid=1,initial=['identity_entry'],stages=stages(symbols['identity']),release_path=str(d/'go'))
   config['initial']=['system_result'];config['stages']['system_result']['finish']=selected
   if not selected:
    config['stages']['system_result'].update(next_address='word(rsp)',add=['result_return'])
    config['stages']['result_return']=dict(vm=0,capture=dict(raw='rax'),static_add=['system_result'])
   script=d/'observer.gdb';script.write_text(render(config,ROOT))
   child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go')]+(['selected'] if selected else []),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   try:
    deadline=time.monotonic()+5
    while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
    self.assertTrue((d/'ready').exists())
    p=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=20)
    self.assertEqual(p.returncode,0,p.stderr)
    result=json.loads(next(l.split(' ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
    self.assertIsNone(result['error'],p.stdout);self.assertTrue(result.get('detach'),p.stdout+p.stderr);self.assertEqual(len(result['traps']),1)
    self.assertEqual(result['outcome'],'following-operation' if selected else 'fault')
    self.assertEqual(result['events'][0]['kind'],'system_result');self.assertEqual(result['events'][0]['identifier'],'com.apple.lsd');self.assertEqual(result['events'][0]['path'],'/system/container')
    self.assertIn('handled=2',child.communicate(timeout=5)[0]);self.assertEqual(child.returncode,-11)
   finally:
    if child.poll() is None:child.kill();child.wait()
