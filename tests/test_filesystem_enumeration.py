"""R42 exact bridge ABI and real signal/trap/fault/detach observer controls."""
import hashlib,json,subprocess,tempfile,time,unittest
from pathlib import Path
from tools.observe_filesystem_enumeration import render,stages,fault_stages
ROOT=Path(__file__).resolve().parents[1]
class EnumerationTests(unittest.TestCase):
 def test_bridge_abi_and_error_preservation(self):
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
   d=Path(tmp);source=d/'fixture.c'
   source.write_text('''#include <stddef.h>
static int error=71;int *__error(void){return &error;}
static long result=2;static int calls;
long xsim_identity_getfsstat(void*b,size_t n,int f,int abi){calls++;if(abi!=1||f!=2)return -22;if(b&&n>=4336){((unsigned char*)b)[48]=3;((unsigned char*)b)[2168+48]=3;}return result;}
extern int getfsstat(void*,int,int);
int main(){unsigned char b[4336]={0};if(getfsstat(0,0,2)!=2||error!=71)return 1;if(getfsstat(b,4336,2)!=2||b[48]!=3||b[2216]!=3||error!=71)return 2;result=-70;if(getfsstat(b,4336,2)!=-1||error!=70)return 3;return calls!=3;}
''')
   subprocess.run(['cc',str(source),str(ROOT/'native/filesystem_enumeration_bridge.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
   subprocess.run([str(d/'fixture')],check=True,capture_output=True)
 def test_real_count_fill_signal_trap_fault_detach(self):
  self.capture_path(False)
 def test_real_personality_stop_before_indirect_call(self):
  self.capture_path(True)
 def capture_path(self,stop_before_call):
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
   d=Path(tmp);source=d/'fixture.c';binary=d/'fixture'
   source.write_text(r'''
#define _GNU_SOURCE
#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <sys/prctl.h>
static volatile int handled;void handler(int n){handled++;}
__attribute__((noinline)) void exception(void*p){__asm__ volatile(""::"r"(p));}
__attribute__((noinline)) void personality(void){__asm__ volatile("");}
__attribute__((noinline)) long producer(void*b,int n,int f,int abi){if(b){((unsigned char*)b)[48]=3;}return 1;}
__attribute__((noinline)) int enumeration(void*b,int n,int f){return producer(b,n,f,1);}
int main(int argc,char**argv){alarm(25);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");char b[2168]={0};void*o[3]={0,b,b};exception(o);personality();enumeration(0,0,2);enumeration(b,2168,2);printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
''')
   subprocess.run(['cc','-static','-O0','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
   symbols={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
   image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
   config=dict(**image,images=dict(bridge=image,adapter=image),initial=['enum_entry'],stages=stages(symbols['enumeration'],symbols['producer']),release_path=str(d/'go'))
   config['images'].update(objc=image,unwind=image)
   probes=fault_stages(symbols['exception'],symbols['personality']);probes['personality']['finish']=stop_before_call;config['stages'].update(probes);config['initial']+=['exception','personality']
   script=d/'observer.gdb';script.write_text(render(config,ROOT))
   child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   try:
    deadline=time.monotonic()+5
    while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
    self.assertTrue((d/'ready').exists())
    p=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=20)
    self.assertEqual(p.returncode,0,p.stderr)
    result=json.loads(next(l.split(' ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
    self.assertIsNone(result['error'],p.stdout);self.assertEqual(result['outcome'],'following-operation' if stop_before_call else 'fault');self.assertTrue(result['detach']);self.assertEqual(len(result['traps']),1)
    self.assertEqual([e['kind'] for e in result['events']][:2],['exception','personality'])
    if not stop_before_call:
     fault=result['events'][-1];self.assertIn('registers',fault);self.assertIn(str(binary),fault['maps']);self.assertIn('bytes',fault['instruction'])
    returns=[e for e in result['events'] if e['kind']=='enum_return'];self.assertEqual(len(returns),0 if stop_before_call else 2)
    if not stop_before_call:self.assertEqual([e['result'] for e in returns],[1,1]);self.assertEqual(returns[1]['table']['bytes'][96:98],'03')
    self.assertIn('handled=2',child.communicate(timeout=5)[0])
   finally:
    if child.poll() is None:child.kill();child.wait()

class FirstLowerTests(unittest.TestCase):
 def test_frozen_sites(self):
  from tools.observe_filesystem_enumeration import pinned_lower_stages
  s=pinned_lower_stages(Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot'))
  self.assertEqual(s['count_linux']['vm'],0x80ae)
 def test_composed_positive_refusals_and_fault(self):
  from tools.observe_filesystem_enumeration import first_lower_stages
  for mode in ['ok','missing','identity','guard','fault']:
   with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
    d=Path(tmp);source=d/'fixture.c';binary=d/'fixture'
    source.write_text(r'''
#define _GNU_SOURCE
#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <errno.h>
#include <stdint.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
static int handled,mode,error_cell=71;
static char *path;
static struct {uint64_t id;char path[4096];} row;
void handler(int n){handled++;}
int *geterror(void){return &error_cell;}
__attribute__((noinline)) long lower(long n,long a,long b,long c,long d,long e,long f){long r=syscall(n,a,b,c,d,e,f);return r==-1?-errno:r;}
__attribute__((noinline)) int identity(int fd,unsigned *pair){if(mode==2)return -45;pair[0]=3;pair[1]=9;return 0;}
__attribute__((noinline)) int fs(int fd,void *r,void *out){unsigned char sx[256]={0};long rc=lower(332,fd,(long)"",0x1100,0x1fff,(long)sx,0);if(rc)return rc;if(mode==3)return -70;unsigned pair[2];rc=identity(fd,pair);if(!rc&&out)memcpy((char*)out+48,pair,8);return rc;}
__attribute__((noinline)) long producer(void *b,long n,int f,int abi){if(mode==4)*(volatile int*)0=1;long fd=lower(257,-100,(long)path,0x280000,0,0,0);if(fd<0)return fd;int rc=fs(fd,&row,b);close(fd);return rc?rc:1;}
extern int enumeration(void*,int,int);
__asm__(".text\n.global enumeration\nenumeration:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %rax\nmovslq %esi,%rsi\nmov $1,%ecx\ncall producer\ntest %rax,%rax\njns 1f\nneg %eax\nmov %rax,%rbx\ncall geterror\nmov %ebx,(%rax)\nmov $-1,%eax\n1: add $8,%rsp\npop %rbx\npop %rbp\nret\n");
int main(int argc,char **argv){alarm(25);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);mode=atoi(argv[3]);path=argv[4];strcpy(row.path,path);row.id=7;FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");char b[2168]={0};enumeration(0,0,2);if(!mode)enumeration(b,sizeof(b),2);printf("handled=%d errno=%d\n",handled,error_cell);fflush(stdout);*(volatile int*)0=1;}
'''.replace('#include <errno.h>','#include <errno.h>\n#include <stdlib.h>'))
    subprocess.run(['cc','-static','-O0','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
    syms={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
    image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
    stages1=first_lower_stages(*[syms[k] for k in ['enumeration','producer','lower','identity','fs']])
    cfg=dict(**image,images=dict(bridge=image,adapter=image),initial=['enum_entry'],stages=stages1,release_path=str(d/'go'),max_events=128)
    script=d/'observer.gdb';script.write_text(render(cfg,ROOT))
    target=d/'object';target.write_text('object')
    child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),str(['ok','missing','identity','guard','fault'].index(mode)),str(target if mode!='missing' else d/'absent')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
     deadline=time.monotonic()+5
     while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
     self.assertTrue((d/'ready').exists())
     p=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=20)
     self.assertEqual(p.returncode,0,p.stderr)
     a=json.loads(next(l.split(' ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
     self.assertIsNone(a['error'],p.stdout+p.stderr);self.assertTrue(a['detach']);self.assertEqual(len(a['traps']),1)
     self.assertLess(len(a['events']),128)
     events={x['kind']:x for x in a['events']}
     if mode=='fault':self.assertEqual(a['outcome'],'fault');self.assertIn('fault_delivery',events)
     else:
      self.assertEqual(a['outcome'],'following-operation')
      expected=dict(ok=1,missing=-2,identity=-45,guard=-70)[mode]
      self.assertEqual(events['count_result']['signed_result'],expected)
      self.assertEqual(events['producer']['args'][:4],[0,0,2,1])
      self.assertEqual(events['enum_return']['signed_result'],1 if mode=='ok' else -1)
      if mode=='ok':
       self.assertEqual(events['fill_return']['result'],1)
       self.assertEqual(events['fill_return']['table']['bytes'][96:112],'0300000009000000')
       self.assertNotIn('errno_store',events)
      else:
       self.assertEqual(events['errno_store']['value'],-expected)
       self.assertEqual(int.from_bytes(bytes.fromhex(events['errno_written']['after']['bytes']),'little'),-expected)
       self.assertEqual(events['count_result']['first_lower_failure']['result'],expected)
       if mode=='missing':self.assertEqual(events['count_result']['first_lower_failure']['entry']['path'],str(d/'absent'))
     out=child.communicate(timeout=5)[0]
     if mode!='fault':self.assertIn('handled=2',out)
    finally:
     if child.poll() is None:child.kill();child.wait()
