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
long xsim_identity_fstat(int f,void*b,int abi){return -45;}
long xsim_identity_statat(int f,const char*p,void*b,int flags,int abi){return -45;}
long xsim_sys_getattrlistbulk(int f,const void*a,void*b,size_t n,unsigned long long o){return -45;}
extern int getfsstat(void*,int,int);
int main(){unsigned char b[4336]={0};if(getfsstat(0,0,2)!=2||error!=71)return 1;if(getfsstat(b,4336,2)!=2||b[48]!=3||b[2216]!=3||error!=71)return 2;result=-70;if(getfsstat(b,4336,2)!=-1||error!=70)return 3;return calls!=3;}
''')
   subprocess.run(['cc',str(source),str(ROOT/'native/filesystem_enumeration_bridge.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
   subprocess.run([str(d/'fixture')],check=True,capture_output=True)
 def test_real_count_fill_signal_trap_fault_detach(self):
  self.capture_path(False)
 def test_real_personality_stop_before_indirect_call(self):
  self.capture_path(True)
 def test_real_migration_caller_signal_trap_fault_detach(self):
  self.capture_path(False,True)
 def test_real_pending_mach_signal_trap_fault_detach(self):
  self.capture_path(False,pending=True)
 def capture_path(self,stop_before_call,migration=False,pending=False):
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
__attribute__((noinline)) void recovery(void){__asm__ volatile("");}
__attribute__((noinline)) void dispatch(void){__asm__ volatile("");}
__attribute__((noinline)) void personality(void){__asm__ volatile("");}
__attribute__((noinline)) long producer(void*b,int n,int f,int abi){if(b){((unsigned char*)b)[48]=3;}return 1;}
__attribute__((noinline)) int enumeration(void*b,int n,int f){return producer(b,n,f,1);}
__attribute__((noinline)) void pre_receive(int fd,void*p){__asm__ volatile("");}
__attribute__((noinline)) long explicit_rpc(int fd,void*msg,unsigned opt,unsigned size,unsigned cap,unsigned name,unsigned timeout,unsigned notify,void*rcv){pre_receive(fd,msg);return 0;}
__attribute__((noinline)) long public_mach(void*msg,unsigned opt,unsigned size,unsigned cap,unsigned name,unsigned timeout,unsigned notify){return explicit_rpc(1023,msg,opt,size,cap,name,timeout,notify,0);}
int main(int argc,char**argv){alarm(25);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");unsigned h[6]={0x13,24,71,72,0,1234};public_mach(h,3,24,4096,72,0,0);recovery();dispatch();char b[2168]={0};void*o[3]={0,b,b};exception(o);personality();enumeration(0,0,2);enumeration(b,2168,2);printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
''')
   subprocess.run(['cc','-static','-O0','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
   symbols={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
   image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
   config=dict(**image,images=dict(bridge=image,adapter=image),initial=['enum_entry'],stages=stages(symbols['enumeration'],symbols['producer']),release_path=str(d/'go'))
   config['images'].update(objc=image,unwind=image)
   probes=fault_stages(symbols['exception'],symbols['personality']);probes['personality']['finish']=stop_before_call;config['stages'].update(probes);config['initial']+=['exception','personality']
   if migration:
    config['migration_contract']=True
    from tools.observe_filesystem_enumeration import migration_stages
    config['images']['sbf']=image
    config['stages'].update(migration_stages(symbols['recovery'],symbols['dispatch']))
    config['initial']=['exception','personality','migration_recovery','migration_dispatch']
    config['stages']['migration_dispatch'].update(remove=['migration_recovery','migration_dispatch'],static_add=['enum_entry'])
   if pending:
    from tools.observe_filesystem_enumeration import pending_mach_stages
    config.update(pending_mach=True,migration_contract=True)
    config['images']['kernel']=image
    config['stages']=pending_mach_stages()
    for key,symbol in [('mach_public','public_mach'),('mach_overwrite','recovery'),('mach_rpc','explicit_rpc'),('mach_pre_receive','pre_receive')]:config['stages'][key]['vm']=symbols[symbol]
    # Retain real instruction sites; both result roles are harmless fixture sites.
    import re
    dump=subprocess.check_output(['objdump','-d',str(binary)],text=True)
    def ret(symbol):
     block=dump.split('<'+symbol+'>:',1)[1].split('\n\n',1)[0]
     return int(re.search(r'\n\s*([0-9a-f]+):[^\n]*\bret',block)[1],16)
    config['stages']['mach_public_return']['vm']=ret('public_mach')
    config['stages']['mach_overwrite_return']['vm']=ret('recovery')
    config['stages']['mach_receive_result']['vm']=ret('explicit_rpc')
    config['initial']=list(config['stages'])[:4]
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
    if pending:
     events=result['events'];self.assertEqual([e['kind'] for e in events][:3],['mach_public','mach_rpc','mach_pre_receive'])
     self.assertEqual(events[0]['mach']['header']['id'],1234);self.assertEqual(events[1]['mach']['fd'],1023)
     self.assertEqual(events[1]['mach']['public_candidates'],[0]);self.assertEqual(events[1]['mach']['options'],3)
     returned=next(e for e in events if e['kind']=='mach_public_return');self.assertEqual(returned['mach']['matching_entries'],[0]);self.assertEqual(returned['mach']['eax'],0)
    else:self.assertEqual([e['kind'] for e in result['events']][:2],['migration_recovery','migration_dispatch'] if migration else ['exception','personality'])
    if not stop_before_call and not pending:
     fault=result['events'][-1];self.assertIn('registers',fault);self.assertIn(str(binary),fault['maps']);self.assertIn('bytes',fault['instruction'])
    if migration:
     for phase in ['migration_initial','migration_terminal']:
      self.assertIn('backtrace',result[phase]);self.assertIn(str(binary),result[phase]['maps']);self.assertIn('rax',result[phase]['registers'])
    returns=[e for e in result['events'] if e['kind']=='enum_return'];self.assertEqual(len(returns),0 if stop_before_call or pending else 2)
    if not stop_before_call and not pending:self.assertEqual([e['result'] for e in returns],[1,1]);self.assertEqual(returns[1]['table']['bytes'][96:98],'03')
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
     child.communicate()

class ConsumptionTests(unittest.TestCase):
 def test_composed_budget(self):
  from tools.observe_filesystem_enumeration import consumption_stages
  from tests.test_bootstrap_volume_attributes_observer import GetterStageTests
  s=consumption_stages(0x7b0)
  path=['call','resource_entry','url_entry','preparation_path','preparation_path_return','preparation_attributes','preparation_attributes_return','preparation_parse','preparation_prepare','preparation_table','enum_entry','enum_return','enum_entry','enum_return','preparation_table_return','preparation_table_decision','preparation_mount_attributes','preparation_mount_attributes_return','preparation_prepare_return','preparation_mount','volume_getter','preparation_mount_return','preparation_mount_written','volume_producer','number_call','number_return','volume_producer_return','url_return','resource_return']
  from copy import deepcopy
  t=deepcopy(s);t['enum_return']['static_add']=['enum_entry']
  # The second return is retired by the actual selected CSI table return.
  peak,_=GetterStageTests().simulate(t,[(n,'preparation_mount' if n=='preparation_prepare_return' else None) for n in path],['call','exception','personality'])
  self.assertEqual(peak,4)
 def test_composed_property_success_refusal_fault(self):
  from tools.observe_filesystem_enumeration import consumption_stages
  for mode in [0,1,2,3]:
   with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
    d=Path(tmp);binary=d/'fixture';source=d/'fixture.c'
    asm=r'''
.text
.global sequence
sequence:
push %rbp
mov %rsp,%rbp
sub $2048,%rsp
lea node(%rip),%rdi
lea selector(%rip),%rsi
lea output(%rip),%rdx
lea key(%rip),%rcx
xor %r8,%r8
lea error_cell(%rip),%r9
.global call_stage
call_stage:
nop
call registration_body
.global returned
returned:
nop
leave
ret
registration_body:
push %rbp
mov %rsp,%rbp
call resource_entry
cmpl $3,mode(%rip)
jne body_done
movl $1,pass_number(%rip)
lea name_key(%rip),%rax
mov %rax,key+16(%rip)
lea node(%rip),%rdi
lea selector(%rip),%rsi
lea output(%rip),%rdx
lea key(%rip),%rcx
xor %r8,%r8
lea error_cell(%rip),%r9
call resource_entry
movl $2,pass_number(%rip)
lea volume_key(%rip),%rax
mov %rax,key+16(%rip)
lea node(%rip),%rdi
lea selector(%rip),%rsi
lea output(%rip),%rdx
lea key(%rip),%rcx
xor %r8,%r8
lea error_cell(%rip),%r9
call resource_entry
body_done:
leave
ret
.global resource_entry
resource_entry:
push %rbp
mov %rsp,%rbp
sub $2048,%rsp
lea path(%rip),%rdi
lea key(%rip),%rsi
lea output(%rip),%rdx
lea error_cell(%rip),%rcx
.global url_entry
url_entry:
nop
call csi_sequence
.global url_return
url_return:
nop
leave
ret
csi_sequence:
push %rbp
mov %rsp,%rbp
sub $2048,%rsp
push %rbx
push %r15
lea attrs(%rip),%rbx
cmpl $0,pass_number(%rip)
je full_preparation
lea volume_key(%rip),%rax
cmp %rax,key+16(%rip)
je creator_only
mov $1,%eax
jmp done
full_preparation:
lea path(%rip),%rdi
mov %rdi,%rdx
mov $1024,%rcx
mov $1,%rsi
.global preparation_path
preparation_path:
nop
mov $1,%eax
.global preparation_path_return
preparation_path_return:
nop
lea path(%rip),%rdi
lea masks(%rip),%rsi
lea raw(%rip),%rdx
mov $512,%rcx
xor %r8,%r8
.global preparation_attributes
preparation_attributes:
nop
xor %eax,%eax
.global preparation_attributes_return
preparation_attributes_return:
nop
lea path(%rip),%rsi
lea masks(%rip),%rdx
lea raw(%rip),%rcx
lea attrs(%rip),%r9
lea mount_data(%rip),%r8
.global preparation_parse
preparation_parse:
nop
cmpl $2,mode(%rip)
jne 1f
xor %rax,%rax
movq $1,(%rax)
1:
lea slot(%rip),%rdi
xor %rsi,%rsi
mov $37,%rdx
lea mount_data(%rip),%rcx
xor %r8,%r8
lea path(%rip),%r9
.global preparation_prepare
preparation_prepare:
nop
lea table_slot(%rip),%rdi
mov $2,%rsi
mov $37,%r15
.global preparation_table
preparation_table:
nop
xor %rdi,%rdi
xor %rsi,%rsi
mov $2,%rdx
call enumeration
lea table(%rip),%rdi
mov $2168,%rsi
mov $2,%rdx
call enumeration
mov $1,%rax
.global preparation_table_return
preparation_table_return:
nop
xor %r12,%r12
lea table(%rip),%rsi
.global preparation_table_decision
preparation_table_decision:
nop
lea path(%rip),%rdi
lea masks(%rip),%rsi
lea raw(%rip),%rdx
mov $512,%rcx
xor %r8,%r8
.global preparation_mount_attributes
preparation_mount_attributes:
nop
xor %eax,%eax
cmpl $1,mode(%rip)
jne 2f
mov $-45,%rax
2:
.global preparation_mount_attributes_return
preparation_mount_attributes_return:
nop
lea mount_data(%rip),%rax
mov %rax,slot(%rip)
mov $1,%eax
cmpl $1,mode(%rip)
jne 3f
xor %eax,%eax
3:
.global preparation_prepare_return
preparation_prepare_return:
nop
cmpl $1,mode(%rip)
je failed
lea mount_data(%rip),%rdi
mov %rdi,-0x88(%rbp)
.global preparation_mount
preparation_mount:
nop
call volume_getter
.global preparation_mount_return
preparation_mount_return:
nop
mov %eax,0x70(%rbx)
.global preparation_mount_written
preparation_mount_written:
nop
cmpl $3,mode(%rip)
jne creator_only
cmpl $0,pass_number(%rip)
jne creator_only
mov $1,%eax
jmp done
creator_only:
lea path(%rip),%rdi
lea attrs(%rip),%rsi
lea output(%rip),%rdx
call volume_producer
jmp done
failed:
xor %eax,%eax
done:
pop %r15
pop %rbx
leave
ret
.global volume_getter
volume_getter:
mov 0x30(%rdi),%eax
ret
.global volume_producer
volume_producer:
push %rbx
mov %rdx,%rbx
lea 0x70(%rsi),%rdx
xor %rdi,%rdi
mov $3,%rsi
.global number_call
number_call:
nop
movabs $0x81b54b3600000013,%rax
.global number_return
number_return:
nop
mov %rax,(%rbx)
mov $1,%eax
pop %rbx
ret
.global enumeration
enumeration:
mov $1,%eax
ret
'''
    c=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
char path[4096]="/selected/current",selector[128]="getResourceValue",node[128],attrs[4096],raw[4096],mount_data[4096],table[2168];long slot,output,error_cell;long table_slot=(long)table;char key[32];char key_name[]="_NSURLVolumeIDKey";int mode,handled,pass_number;char directory_key[]="NSURLIsDirectoryKey";char name_key[]="NSURLNameKey";char volume_key[]="_NSURLVolumeIDKey";
struct {unsigned short count,reserved;unsigned common,volume,directory,file,fork;} masks={5,0,0x80000004,0,0,0,0};
void handler(int n){handled++;}extern void sequence(void);
int main(int argc,char**argv){mode=atoi(argv[3]);alarm(25);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);*(char**)(key+16)=mode==3?directory_key:key_name;*(unsigned*)(raw)=32;*(unsigned*)(raw+4)=0x80000004;*(unsigned*)(raw+24)=37;*(unsigned*)(raw+28)=71;*(unsigned*)(table+48)=37;*(unsigned*)(table+52)=71;strcpy(table+88,"/selected/mount");memcpy(mount_data,table,2168);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",handled);fflush(stdout);sequence();*(volatile int*)0=1;}
'''
    if mode==17:asm=asm.replace('call entry_stat','call fixture_public_fstat')
    source.write_text(c+'\n__asm__('+json.dumps(asm)+');\n')
    subprocess.run(['cc','-static','-O0','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
    syms={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
    s=consumption_stages(syms['enumeration'])
    dynamic={'resource_return','volume_producer_return','enum_return'}
    for name,v in s.items():
     if name not in dynamic:v['vm']=syms['call_stage' if name=='call' else 'enumeration' if name=='enum_entry' else name]
    image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
    cfg=dict(**image,images={n:image for n in ['cs','csi','bridge']},initial=['call'],stages=s,identity_consumption=True,release_path=str(d/'go'),max_events=128)
    script=d/'observer.gdb';script.write_text(render(cfg,ROOT))
    child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),str(mode)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
     end=time.monotonic()+5
     while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
     self.assertTrue((d/'ready').exists())
     p=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=20)
     a=json.loads(next(l.split(' ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
     self.assertEqual(p.returncode,0,p.stderr);self.assertIsNone(a['error'],p.stdout+p.stderr);self.assertTrue(a['detach']);self.assertEqual(len(a['traps']),1)
     ev={x['kind']:x for x in a['events']}
     if mode==2:self.assertEqual(a['outcome'],'fault')
     else:
      self.assertEqual(a['outcome'],'following-operation')
      self.assertEqual(ev['preparation_path_return']['path'],'/selected/current')
      fill=next(x for x in a['events'] if x['kind']=='enum_return' and x['entry']['buffer'])
      self.assertEqual(fill['table']['bytes'],ev['preparation_table_return']['table']['bytes'])
      self.assertEqual(fill['table']['address'],ev['preparation_table_return']['table_address'])
      self.assertEqual(ev['resource_return']['result_bool'],0 if mode==1 else 1)
      if mode==3:
       self.assertEqual(len([x for x in a['events'] if x['kind']=='resource_entry']),3)
       self.assertEqual(len([x for x in a['events'] if x['kind']=='enum_return']),2)
      if mode in (0,3):
       self.assertEqual(ev['volume_getter']['statfs_fsid']['bytes'],'2500000047000000')
       self.assertEqual(ev['preparation_mount_written']['field_after'],37)
       self.assertEqual(ev['number_call']['input_bytes']['bytes'],'25000000')
       self.assertEqual(ev['number_return']['value'],0x81b54b3600000013)
       self.assertEqual(ev['volume_producer_return']['output_pointer_value'],0x81b54b3600000013)
       self.assertEqual(ev['url_return']['value']['address'],0x81b54b3600000013)
       self.assertEqual(ev['resource_return']['value']['address'],0x81b54b3600000013)
      else:self.assertEqual(ev['preparation_mount_attributes_return']['response']['raw_result_signed64'],-45)
     self.assertIn('handled=2',child.communicate(timeout=5)[0])
    finally:
     if child.poll() is None:child.kill();child.wait()
     child.communicate()

class DirectoryTests(unittest.TestCase):
 def test_pinned_directory_sites_and_budget(self):
  from tools.observe_filesystem_enumeration import pinned_directory_stages
  from tests.test_bootstrap_volume_attributes_observer import GetterStageTests
  s=pinned_directory_stages(Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot'))
  self.assertEqual(s['enumeration_dispatch']['vm'],0x5002c)
  for kind in ['bulk','dirents']:
   path=['system_result','directory_call_path','directory_open','directory_open_return','public_'+kind,'enumeration_dispatch','enumeration_producer_'+kind,'enumeration_producer_return','enumeration_raw','enumeration_errno','enumeration_errno_written','enumeration_return','directory_return']
   peak,_=GetterStageTests().simulate(s,[(n,'enumeration_errno' if n=='enumeration_producer_return' else None) for n in path],['system_result','exception','personality'])
   self.assertEqual(peak,4)
  from tools.observe_filesystem_enumeration import pinned_directory_initialization
  s=pinned_directory_initialization(Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot'))
  prefix=['system_result','directory_call_url','directory_initialize','preparation_attributes','file_adapter','directory_options_guard']
  path=prefix+['directory_options_rejected','file_adapter_return','file_errno','file_errno_written','preparation_attributes_return','directory_init_failed','directory_init_errno_read','directory_init_errno_used','directory_initialize_return','directory_return']
  peak,_=GetterStageTests().simulate(s,[(n,'file_errno' if n=='file_adapter_return' else None) for n in path],['system_result','exception','personality'])
  self.assertEqual(peak,4)
  from tools.observe_filesystem_enumeration import pinned_packed_directory
  s=pinned_packed_directory(Path('/mnt/DATA/xsim-linux-cache/kernel-fullpath-packed-invalid-repair-20261030-r49/snapshot'))
  path=['system_result','directory_call_url','directory_initialize','preparation_attributes','file_adapter','packed_linux','packed_linux_return','packed_linux','packed_linux_return','file_adapter_return','preparation_attributes_return','directory_init_succeeded','directory_packet_consumer','directory_path_consumer','directory_device_decision','directory_device_nonzero','public_bulk','enumeration_dispatch','enumeration_producer_bulk','enumeration_producer_return','enumeration_raw','enumeration_errno','enumeration_errno_written','enumeration_return','directory_return']
  peak,_=GetterStageTests().simulate(s,[(n,'enumeration_errno' if n=='enumeration_producer_return' else None) for n in path],['system_result','exception','personality'])
  self.assertEqual(peak,4)
  from tools.observe_filesystem_enumeration import pinned_guest_device
  s=pinned_guest_device(Path('/mnt/DATA/xsim-linux-cache/kernel-truthful-device-identity-20261030-r50/snapshot'))
  s['packed_linux_return']['static_add']=[]
  path=['system_result','directory_call_url','directory_initialize','preparation_attributes','file_adapter','packed_linux','packed_linux_return','guest_identity','guest_rpc','guest_rpc_return','guest_identity_return','file_adapter_return','preparation_attributes_return','directory_init_succeeded','directory_packet_consumer','directory_path_consumer','directory_device_decision','directory_device_nonzero','directory_enum_open','root_attributes','root_adapter','root_adapter_return','root_errno','root_errno_written','root_attributes_return','directory_enum_open_return','root_enum_errno_read','root_enum_error_call','directory_return']
  peak,_=GetterStageTests().simulate(s,[(n,'root_errno' if n=='root_adapter_return' else None) for n in path],['system_result','exception','personality'])
  self.assertEqual(peak,4)
 def test_composed_directory_call_and_producer(self):
  from tools.observe_filesystem_enumeration import directory_stages,directory_initialization_stages,preboot_stages,packed_directory_stages,directory_device_gate,guest_device_stages,directory_root_stages,entry_device_stages,bulk_stages
  from tools.build_device_identity_repair import source_contract,MIXED_SOURCE_PIN,MIXED_OUT
  # Pin the historical observer input; compile today's producer below so
  # later supported contracts do not invalidate the frozen R54 source seal.
  source_contract(MIXED_OUT/'snapshot/mixed-fullpath-build/source/filesystem.c',MIXED_SOURCE_PIN)
  self.assertIn(b'#include "../native/filesystem.c"',(ROOT/'tests/fullpath_extended_fixture.c').read_bytes())
  for n in ['tests/device_identity_fixture.c','tests/device_identity_registry.cpp','native/filesystem_identity.c','native/filesystem_private_dispatch.c','native/darlingserver/filesystem-identity.hpp','native/filesystem_enumeration_bridge.c']:
   self.assertTrue((ROOT/n).read_bytes())
  for mode in [0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22]:
   with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
    d=Path(tmp);selected=d/'empty' if mode==20 else d
    if mode==20:selected.mkdir()
    if mode==21:
     selected=d/'nonempty';selected.mkdir();(selected/'real-file').write_bytes(b'real entry');(selected/'real-directory').mkdir()
    if mode==22:selected=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/System/Library/CoreServices/SystemIntents.app')
    source=d/'fixture.c';binary=d/'fixture'
    asm=r'''
.text
.global sequence
sequence:
push %rbp
mov %rsp,%rbp
sub $64,%rsp
push %r12
push %r15
lea identifier(%rip),%r12
lea path(%rip),%r15
.global system_stage
system_stage:
nop
call unrelated_property
call make_directory_call
cmpl $1,mode(%rip)
jne seq_done
movl $0,mode(%rip)
call make_directory_call
seq_done:
pop %r15
pop %r12
leave
ret
make_directory_call:
push %rbp
mov %rsp,%rbp
lea node(%rip),%rdi
lea selector(%rip),%rsi
lea path(%rip),%rdx
lea error_out(%rip),%rcx
call call_path
leave
ret
.global call_path
call_path:
push %rbp
mov %rsp,%rbp
call unrelated_property
cmpl $5,mode(%rip)
jl old_directory
call directory_initialize
cmpl $6,mode(%rip)
je old_directory
cmpl $8,mode(%rip)
je old_directory
cmpl $12,mode(%rip)
je old_directory
cmpl $14,mode(%rip)
je old_directory
cmpl $16,mode(%rip)
je old_directory
cmpl $17,mode(%rip)
je old_directory
jmp dir_failed
old_directory:
cmpl $4,mode(%rip)
je dir_failed
cmpl $14,mode(%rip)
je new_entry_open
cmpl $16,mode(%rip)
je new_entry_open
cmpl $17,mode(%rip)
je new_entry_open
lea path(%rip),%rdi
call open_stage
jmp entry_ready
new_entry_open:
lea path(%rip),%rdi
mov $0x1100000,%esi
.global entry_open
entry_open:
call entry_open_function
mov %eax,fd(%rip)
mov %eax,%edi
lea rootstat(%rip),%rsi
.global entry_fstat
entry_fstat:
call entry_stat
.global entry_fstat_return
entry_fstat_return:
mov rootstat(%rip),%eax
lea rootcontext(%rip),%rbx
mov root_device(%rip),%edx
mov %edx,0x700(%rbx)
.global entry_device_compare
entry_device_compare:
cmp 0x700(%rbx),%eax
jne entry_device_mismatch
.global entry_device_match
entry_device_match:
nop
jmp entry_ready
.global entry_device_mismatch
entry_device_mismatch:
mov $18,%eax
.global entry_mismatch_code
entry_mismatch_code:
nop
lea node(%rip),%r13
.global entry_error_store
entry_error_store:
mov %eax,0x28(%r13)
jmp dir_failed
entry_ready:
mov fd(%rip),%edi
cmpl $3,mode(%rip)
je dirent_call
lea attrs(%rip),%rsi
lea buffer(%rip),%rdx
mov $512,%ecx
mov $0x69,%r8d
call public_bulk
jmp after_enumeration
dirent_call:
lea buffer(%rip),%rsi
mov $512,%edx
lea basep(%rip),%rcx
call public_dirents
after_enumeration:
test %rax,%rax
js dir_failed
mov $0x12345000,%rax
leave
ret
dir_failed:
movq $0x12346000,error_out(%rip)
xor %eax,%eax
leave
ret
.global call_url
call_url:
ret
.global public_bulk
public_bulk:
mov $461,%eax
call dispatch_stage
jmp public_raw
.global public_dirents
public_dirents:
mov $344,%eax
call dispatch_stage
public_raw:
test %rax,%rax
jns public_done
neg %eax
mov %eax,%ecx
lea errcell(%rip),%rax
.global errno_stage
errno_stage:
mov %ecx,(%rax)
mov $-1,%rax
public_done:
ret
.global dispatch_stage
dispatch_stage:
push %rbp
mov %rsp,%rbp
sub $8,%rsp
cmp $461,%eax
jne dispatch_dirents
call producer_bulk
leave
ret
dispatch_dirents:
call producer_dirents
leave
ret
.global directory_initialize
directory_initialize:
push %rbp
mov %rsp,%rbp
sub $256,%rsp
lea path(%rip),%rdi
lea attrs(%rip),%rsi
lea buffer(%rip),%rdx
mov $1084,%ecx
mov $0x29,%r8d
cmpl $6,mode(%rip)
jne init_request
mov $0x21,%r8d
init_request:
.global preparation_attributes
preparation_attributes:
nop
call public_attr
.global preparation_attributes_return
preparation_attributes_return:
test %eax,%eax
jz directory_init_succeeded
.global directory_init_failed
directory_init_failed:
nop
lea errcell(%rip),%rax
.global directory_init_errno_read
directory_init_errno_read:
mov (%rax),%eax
.global directory_init_errno_used
directory_init_errno_used:
nop
leave
ret
.global directory_init_succeeded
directory_init_succeeded:
nop
cmpl $8,mode(%rip)
jl init_done
mov buffer+24(%rip),%r15d
mov buffer+28(%rip),%eax
.global directory_packet_consumer
directory_packet_consumer:
nop
lea buffer+40(%rip),%rsi
lea path_copy(%rip),%rdi
mov $4096,%edx
.global directory_path_consumer
directory_path_consumer:
nop
call strcpy
cmpl $11,mode(%rip)
jl init_done
xor %r14d,%r14d
mov $1,%r13d
cmpl $12,mode(%rip)
jne decide_device
mov $1,%r14d
decide_device:
cmpl $13,mode(%rip)
jl synthetic_device
mov buffer+24(%rip),%r14d
synthetic_device:
.global directory_device_decision
directory_device_decision:
test %r14d,%r14d
jnz directory_device_nonzero
.global directory_device_zero
directory_device_zero:
nop
lea error_domain(%rip),%rsi
mov $2,%edx
xor %ecx,%ecx
lea path(%rip),%r8
xor %r9d,%r9d
.global directory_error_call
directory_error_call:
call make_directory_error
mov %rax,error_out(%rip)
lea node(%rip),%rbx
mov %rax,0x70(%rbx)
.global directory_error_stored
directory_error_stored:
nop
jmp init_done
.global directory_device_nonzero
directory_device_nonzero:
nop
cmpl $13,mode(%rip)
jl init_done
lea path(%rip),%rdi
lea rootattrs(%rip),%rsi
call root_enum_open
test %rax,%rax
jnz init_done
lea errcell(%rip),%rax
.global root_enum_errno_read
root_enum_errno_read:
nop
mov (%rax),%esi
lea path(%rip),%rdx
.global root_enum_error_call
root_enum_error_call:
nop
init_done:
leave
ret
.global root_enum_open
root_enum_open:
push %rbp
mov %rsp,%rbp
call root_prepare
lea path(%rip),%rdi
lea rootattrs(%rip),%rsi
lea rootbuffer(%rip),%rdx
mov $822,%ecx
mov $0x25,%r8d
.global root_attributes
root_attributes:
call public_attr
.global root_attributes_return
root_attributes_return:
test %eax,%eax
jnz root_failed
cmpl $15,mode(%rip)
je root_failed
lea rootbuffer(%rip),%rdi
lea root_error(%rip),%rsi
lea root_name(%rip),%rdx
lea root_length(%rip),%rcx
lea root_device(%rip),%r8
lea root_type(%rip),%r9
sub $8,%rsp
lea rootstatus+2(%rip),%rax
push %rax
lea rootstatus+1(%rip),%rax
push %rax
lea rootstatus(%rip),%rax
push %rax
call root_parser
add $32,%rsp
lea node(%rip),%rax
leave
ret
root_failed:
xor %eax,%eax
leave
ret
public_attr:
push %rbp
mov %rsp,%rbp
push %rbx
push %rax
mov %r8,%r9
mov %rcx,%r8
mov %rdx,%rcx
mov %rsi,%rdx
mov %rdi,%rsi
mov $-2,%edi
call file_adapter
test %rax,%rax
jns attr_done
neg %eax
mov %rax,%rbx
lea errcell(%rip),%rax
.global file_errno
file_errno:
mov %ebx,(%rax)
mov $-1,%eax
attr_done:
add $8,%rsp
pop %rbx
leave
ret
.global stat_legacy_wrapper
stat_legacy_wrapper:
push %rbp
mov %rsp,%rbp
mov $189,%eax
.global fstat_dispatch
fstat_dispatch:
nop
call legacy_stat
leave
ret
.global file_adapter
file_adapter:
push %rbp
mov %rsp,%rbp
push %rbx
push %r14
cmpl $8,mode(%rip)
jl old_adapter
cmpl $10,mode(%rip)
jne packed_adapter
movl $1,0
packed_adapter:
call fixture_call
jmp adapter_done
old_adapter:
cmpl $7,mode(%rip)
jne adapter_check
movl $1,0
adapter_check:
mov %r9,%rbx
mov $-45,%r14
.global directory_options_guard
directory_options_guard:
test $-38,%rbx
jne directory_options_rejected
.global directory_options_allowed
directory_options_allowed:
xor %eax,%eax
jmp adapter_done
.global directory_options_rejected
directory_options_rejected:
mov %r14,%rax
adapter_done:
pop %r14
pop %rbx
leave
ret
'''
    c=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/syscall.h>
#include <sys/prctl.h>
int mode,fd,handled,errcell=71;long error_out,basep;char node[128],error_domain[32],domain_text[]="NSPOSIXErrorDomain",path[4096],path_copy[4096],buffer[2048],selector[]="contentsOfDirectoryAtPath:error:",identifier[]="com.apple.lsd";
struct {unsigned short count,pad;unsigned common,volume,directory,file,fork;} attrs={5,0,0x80000001,0,2,0,0};
struct {unsigned short count,pad;unsigned common,volume,directory,file,fork;} rootattrs={5,0,0xa004000d,0,0,4,0};
char rootbuffer[2048],rootstat[2168],rootstatus[3],rootcontext[0x748];
unsigned root_error,root_device,root_type;char *root_name;long root_length;
void fixture_fail(int,int);
void root_prepare(void){if(mode==15)fixture_fail(16,5);}
long xsim_identity_fstat(int,void*,int) __attribute__((weak));
int entry_open_function(char*p,int flags){(void)flags;return open(p,O_RDONLY|O_DIRECTORY);}
long stat_legacy_wrapper(int,void*);
long entry_stat(int f,void*b){if(mode==16)return stat_legacy_wrapper(f,b);return xsim_identity_fstat?xsim_identity_fstat(f,b,1):-45;}
__attribute__((noinline)) long legacy_stat(int f,void*b){unsigned long long raw[18]={0};if(syscall(SYS_fstat,f,raw))return -errno;if(raw[0]>0xffffffffULL)return -84;*(unsigned*)b=(unsigned)raw[0];return 0;}
__attribute__((noinline)) int root_parser(unsigned char*b,unsigned*error,char**name,long*length,unsigned*device,unsigned*type,char*s1,char*s2,char*s3){
unsigned mask=*(unsigned*)(b+4);*error=0;if(mask&0x20000000)return 0;*name=(char*)b+24+*(int*)(b+24);*length=*(unsigned*)(b+28)-1;*device=*(unsigned*)(b+32);*type=*(unsigned*)(b+40);unsigned flags=(mask&0x40000)?*(unsigned*)(b+44):0;unsigned mount=*(unsigned*)(b+44+((mask&0x40000)?4:0));*s1=mount&1;*s2=!!(mount&2);*s3=!!(flags&0x800000);return 1;}

void handler(int n){handled++;}
__attribute__((noinline)) void unrelated_property(void){volatile int n=0;n++;}
__attribute__((noinline)) long open_stage(char*p){return (long)p;}
__attribute__((noinline)) long producer_bulk(int f,void*a,void*b,long cap,long opts){if(mode==2)*(volatile int*)0=1;if(mode!=1)return -45;long r=syscall(SYS_getdents64,f,b,cap);return r==-1?-errno:r;}
__attribute__((noinline)) long producer_dirents(int f,void*b,long cap,void*base){return -45;}
extern void sequence(void);
long make_directory_error(void*a,void*b,long code){return code==2?0x12346000:0;}
int main(int argc,char**argv){mode=atoi(argv[3]);snprintf(path,sizeof(path),"%s",argv[4]);fd=open(path,O_DIRECTORY|O_RDONLY);if(fd<0)return 3;if(mode>=8){attrs.common=0x8800000a;attrs.directory=0;}if(mode==9)strcat(path,"/missing");alarm(25);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",handled);fflush(stdout);sequence();*(volatile int*)0=1;}
'''
    c=c.replace('mode=atoi(argv[3]);','mode=atoi(argv[3]);*(char**)(error_domain+16)=domain_text;')
    c=c.replace('alarm(25);', 'if(mode>=14){rootattrs.directory=4;rootattrs.file=0;}alarm(25);')
    c+='\n#include '+json.dumps(str(ROOT/('tests/device_identity_fixture.c' if mode>=13 else 'tests/fullpath_extended_fixture.c')))+'\n'
    if mode>=17:asm=asm.replace('call entry_stat','call fixture_public_fstat')
    if mode>=18:
     asm=asm.replace('cmpl $17,mode(%rip)\nje old_directory','cmpl $17,mode(%rip)\nje old_directory\ncmpl $18,mode(%rip)\nje old_directory\ncmpl $19,mode(%rip)\nje old_directory\ncmpl $20,mode(%rip)\nje old_directory\ncmpl $21,mode(%rip)\nje old_directory\ncmpl $22,mode(%rip)\nje old_directory')
     asm=asm.replace('cmpl $17,mode(%rip)\nje new_entry_open','cmpl $17,mode(%rip)\nje new_entry_open\ncmpl $18,mode(%rip)\nje new_entry_open\ncmpl $19,mode(%rip)\nje new_entry_open\ncmpl $20,mode(%rip)\nje new_entry_open\ncmpl $21,mode(%rip)\nje new_entry_open\ncmpl $22,mode(%rip)\nje new_entry_open')
     asm=asm.replace('lea attrs(%rip),%rsi\nlea buffer(%rip),%rdx\nmov $512,%ecx\nmov $0x69,%r8d\ncall public_bulk','lea rootattrs(%rip),%rsi\nlea buffer(%rip),%rdx\nmov $512,%ecx\nmov $0x20,%r8d\n.global bulk_call_fixture\nbulk_call_fixture:\ncall getattrlistbulk')
     asm=asm.replace('after_enumeration:\ntest %rax,%rax\njs dir_failed','''after_enumeration:
test %eax,%eax
js bulk_failed_fixture
jz bulk_eof_fixture
.global bulk_positive_fixture
bulk_positive_fixture:
call consume_first
jmp bulk_read_fixture
.global bulk_eof_fixture
bulk_eof_fixture:
mov $2,%eax
jmp bulk_read_fixture
.global bulk_failed_fixture
bulk_failed_fixture:
mov $3,%eax
.global bulk_read_fixture
bulk_read_fixture:
nop
cmp $3,%eax
je dir_failed''')
     c=c.replace('if(mode==15)fixture_fail(16,5);','if(mode==15)fixture_fail(16,5);if(mode==19)fixture_fail(217,5);')
     c+='\nlong consume_first(void){unsigned error=0,device=0,type=0;char *name=0,s1,s2,s3;long length=0;return root_parser((unsigned char*)buffer,&error,&name,&length,&device,&type,&s1,&s2,&s3)?1:0;}\n'
    if mode in [21,22]:
     from tools.observe_filesystem_enumeration import nonempty_bulk_stages
     c=c.replace('long consume_first(void){','unsigned bulk_left;unsigned char *bulk_cursor;long consume_first(void){').replace('root_parser((unsigned char*)buffer,&error,','root_parser(bulk_cursor,&error,').replace('return root_parser(bulk_cursor,&error,&name,&length,&device,&type,&s1,&s2,&s3)?1:0;','int ok=root_parser(bulk_cursor,&error,&name,&length,&device,&type,&s1,&s2,&s3);bulk_cursor+=*(unsigned*)bulk_cursor;return ok?1:0;')
     asm=asm.replace('.global bulk_positive_fixture','mov %eax,bulk_left(%rip)\nlea buffer(%rip),%rax\nmov %rax,bulk_cursor(%rip)\n.global bulk_positive_fixture',1)
     asm=asm.replace('cmp $3,%eax\nje dir_failed','cmp $3,%eax\nje dir_failed\ncmp $1,%eax\njne nonempty_done\nsubl $1,bulk_left(%rip)\njne bulk_positive_fixture\njmp entry_ready\nnonempty_done:',1)
    source.write_text(c+'\n__asm__('+json.dumps(asm)+');\n')
    if mode>=13:
     subprocess.run(['cc','-O0','-g','-c',str(source),'-o',str(d/'fixture.o')],check=True,capture_output=True)
     subprocess.run(['c++','-static','-std=c++17','-O0','-g','-pthread',str(ROOT/'tests/device_identity_registry.cpp'),str(d/'fixture.o'),'-o',str(binary)],check=True,capture_output=True)
    else:subprocess.run(['cc','-static','-O0','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
    syms={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
    names=dict(system='system_stage',call_path='call_path',call_url='call_url',open='open_stage',public_bulk='public_bulk',public_dirents='public_dirents',producer_bulk='producer_bulk',producer_dirents='producer_dirents',dispatch='dispatch_stage',errno='errno_stage')
    s=directory_stages({n:syms[v] for n,v in names.items()})
    if 5<=mode<8:
     names=dict(initialize='directory_initialize',request='preparation_attributes',public_return='preparation_attributes_return',failed='directory_init_failed',errno_read='directory_init_errno_read',errno_used='directory_init_errno_used',succeeded='directory_init_succeeded',guard='directory_options_guard',rejected='directory_options_rejected',allowed='directory_options_allowed')
     s=directory_initialization_stages(s,preboot_stages(Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot')),{n:syms[v] for n,v in names.items()})
     for n in ['file_adapter','file_errno']:s[n]['vm']=syms[n]
    if mode>=8:
     s=packed_directory_stages(s,syms['file_adapter'],syms['file_errno'],syms['linux_raw'])
     for n in ['directory_initialize','preparation_attributes','preparation_attributes_return','directory_init_failed','directory_init_succeeded','directory_init_errno_read','directory_init_errno_used','directory_packet_consumer','directory_path_consumer']:s[n]['vm']=syms[n]
     s['directory_packet_consumer']['capture']['buffer']='opaque('+str(syms['buffer'])+',1084)'
     if mode>=11:
      s=directory_device_gate(s)
      for n in ['directory_device_decision','directory_device_zero','directory_device_nonzero','directory_error_call','directory_error_stored']:s[n]['vm']=syms[n]
     if mode>=13:
      s=guest_device_stages(s,syms['xsim_filesystem_identity'],syms['xsim_filesystem_identity_rpc'])
      s=directory_root_stages(s,dict(open=syms['root_enum_open'],request=syms['root_attributes'],public_return=syms['root_attributes_return'],errno_read=syms['root_enum_errno_read'],error_call=syms['root_enum_error_call'],parser=syms['root_parser'],entry_open=syms['entry_open'],fstat=syms['entry_fstat']),mode>=14)
      if mode>=14:s=entry_device_stages(s,dict(binding=str(syms['fixture_public_fstat'] if mode>=17 else syms['entry_stat']),returned=syms['entry_fstat_return'],dispatch=syms['fstat_dispatch'],legacy32=syms['legacy_stat'],legacy64=syms['legacy_stat'],mapped=syms['xsim_identity_fstat'],compare=syms['entry_device_compare'],match=syms['entry_device_match'],mismatch=syms['entry_device_mismatch'],code=syms['entry_mismatch_code'],store=syms['entry_error_store']))
    if mode>=18:
     s=bulk_stages(s,dict(public=syms['getattrlistbulk'],producer=syms['xsim_sys_getattrlistbulk'],linux=syms['linux_raw'],errno=0,positive=syms['bulk_positive_fixture'],eof=syms['bulk_eof_fixture'],failed=syms['bulk_failed_fixture'],parser=syms['root_parser'],read_result=syms['bulk_read_fixture'],binding_call=syms['bulk_call_fixture'],binding=str(syms['getattrlistbulk'])))
     # Authenticate the actual compiled wrapper's errno store, never call errno.
     code=subprocess.check_output(['objdump','-d',str(binary)],text=True).split('<getattrlistbulk>:',1)[1].split('\n\n',1)[0]
     import re
     stores=[int(x.split(':',1)[0],16) for x in code.splitlines() if re.search(r'mov\s+%edx,\(%rax\)',x)]
     if not stores:raise AssertionError('actual compiled errno store absent')
     s['enumeration_errno']['vm']=stores[0];s['enumeration_errno']['capture']['value']='rdx & 0xffffffff'
     s['bulk_read_result']['capture']['status']='rax & 0xffffffff'
     s['bulk_linux_return']['capture']['result']='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    if mode in [21,22]:s=nonempty_bulk_stages(s)
    image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
    cfg=dict(**image,images={n:image for n in ['mcm','foundation','libc','provider','csi','adapter','bridge']},directory_contract=True,fullpath_repair=mode>=8,guest_device=mode>=13,root_consumption=mode>=14,nonempty_bulk=mode in [21,22],initial=['system_result'],stages=s,release_path=str(d/'go'),max_events=128)
    script=d/'observer.gdb';script.write_text(render(cfg,ROOT));child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),str(mode),str(selected)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
     end=time.monotonic()+5
     while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
     self.assertTrue((d/'ready').exists());p=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=20)
     a=json.loads(next(l.split(' ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
     self.assertEqual(p.returncode,0,p.stderr);self.assertIsNone(a['error'],p.stdout+p.stderr);self.assertTrue(a['detach']);self.assertEqual(len(a['traps']),1)
     es=a['events'];E={e['kind']:e for e in es};self.assertEqual(es[0]['kind'],'system_result')
     if mode in [2,7,10]:self.assertEqual(a['outcome'],'fault')
     else:
      self.assertEqual(a['outcome'],'following-operation');self.assertEqual(E['directory_return']['result'],0x12345000 if mode in [18,20,21,22] else 0)
      if mode not in [18,20,21,22]:self.assertEqual(E['directory_return']['error_slot']['bytes'],'0060341200000000')
      if mode>=8:
       self.assertEqual(E['file_adapter_return']['result'],-2 if mode==9 else 0)
       self.assertEqual(E['preparation_attributes_return']['public_result'],-1 if mode==9 else 0)
       if mode!=9:
        packet=bytes.fromhex(E['file_adapter_return']['response']['buffer_after']['bytes'])
        device=int.from_bytes(packet[24:28],'little')
        self.assertEqual(int.from_bytes(packet[4:8],'little'),0x8800000a if mode>=13 else 0x88000008)
        self.assertEqual(E['directory_packet_consumer']['device_read'],device);self.assertEqual(E['directory_packet_consumer']['type_read'],2)
        if mode>=13:
         self.assertGreater(device,0)
         if mode not in [21,22]:
          self.assertEqual(E['guest_rpc_return']['result'],0);self.assertEqual(E['guest_rpc_return']['low'],device)
          self.assertEqual(E['guest_identity_return']['result'],0)
          self.assertEqual(int.from_bytes(bytes.fromhex(E['guest_identity_return']['pair']['bytes'])[:4],'little'),device)
         self.assertEqual(E['directory_device_decision']['device'],device);self.assertIn('directory_device_nonzero',E)
        else:self.assertEqual(device,0)
        self.assertEqual(E['directory_path_consumer']['path'],str(selected))
        if mode==11:
         self.assertEqual(E['directory_device_decision']['device'],0)
         self.assertEqual(E['directory_error_call']['code'],2)
         self.assertEqual(E['directory_error_stored']['slot'],0x12346000)
         self.assertNotIn('enumeration_dispatch',E)
        elif mode in [13,15]:
         self.assertEqual(E['root_attributes']['request']['options'],0x25)
         self.assertEqual(E['root_adapter']['request']['attributes']['common'],0xa004000d)
         self.assertEqual(E['root_adapter_return']['result'],-5 if mode==15 else -45)
         self.assertEqual(E['root_errno']['value'],5 if mode==15 else 45)
         self.assertEqual(E['root_errno_written']['after']['bytes'],'05000000' if mode==15 else '2d000000')
         self.assertEqual(E['root_attributes_return']['public_result'],-1)
         self.assertEqual(E['directory_enum_open_return']['result'],0)
         self.assertEqual(E['root_enum_errno_read']['bytes']['bytes'],'05000000' if mode==15 else '2d000000')
         self.assertEqual(E['root_enum_error_call']['code'],5 if mode==15 else 45)
         self.assertNotIn('enumeration_dispatch',E)
        elif mode in [14,16,17,18,19,20,21,22]:
         self.assertEqual(E['root_adapter_return']['result'],0);self.assertEqual(E['root_attributes_return']['public_result'],0)
         self.assertEqual(E['root_parser_return']['result'],1);self.assertEqual(E['root_parser_return']['device'],device);self.assertEqual(E['root_parser_return']['type'],2)
         self.assertEqual(E['root_parser_return']['name'],selected.name);self.assertNotEqual(E['directory_enum_open_return']['result'],0)
         self.assertGreaterEqual(E['entry_open_return']['result'],0);self.assertEqual(E['entry_fstat_return']['result'],0)
         stat_device=int.from_bytes(bytes.fromhex(E['entry_fstat_return']['stat']['bytes'])[:4],'little')
         if mode in [14,17,18,19,20,21,22]:
          self.assertEqual(stat_device,device);self.assertIn('entry_device_match',E);self.assertIn('mapped_fstat',E)
          self.assertEqual(E['mapped_fstat_return']['result'],0);self.assertEqual(E['mapped_fstat_return']['stat']['bytes'],E['entry_fstat_return']['stat']['bytes'])
         else:
          self.assertNotEqual(stat_device,device);self.assertIn('legacy_fstat32',E);self.assertNotIn('mapped_fstat',E)
          self.assertEqual(E['fstat_dispatch']['number'],189);self.assertEqual(E['legacy_fstat_return']['result'],0)
          self.assertEqual(E['entry_device_compare']['actual'],stat_device);self.assertEqual(E['entry_device_compare']['expected'],device)
          self.assertEqual(E['entry_mismatch_code']['code'],18);self.assertEqual(E['entry_error_stored']['code'],18)
          self.assertNotIn('enumeration_dispatch',E)
        else:self.assertEqual(E['enumeration_producer_return']['result'],-45)
       else:self.assertEqual(E['file_errno']['value'],2);self.assertEqual(E['directory_init_errno_used']['value'],2)
      if 5<=mode<8:
       self.assertEqual(E['preparation_attributes']['request']['options'],0x21 if mode==6 else 0x29)
       self.assertEqual(E['file_adapter']['request']['dirfd'],-2)
       self.assertEqual(E['file_adapter_return']['result'],0 if mode==6 else -45)
       if mode==5:
        self.assertIn('directory_options_rejected',E);self.assertNotIn('directory_options_allowed',E)
        self.assertEqual(E['file_errno']['value'],45);self.assertEqual(E['file_errno_written']['after']['bytes'],'2d000000')
        self.assertEqual(E['preparation_attributes_return']['public_result'],-1)
        self.assertEqual(E['directory_init_errno_used']['value'],45)
        self.assertNotIn('enumeration_dispatch',E)
       else:self.assertIn('directory_options_allowed',E)
      if mode>=18:
       self.assertNotIn('enumeration_dispatch',E);self.assertIn('bulk_adapter',E)
       self.assertEqual(E['public_bulk']['attributes']['common'],0xa004000d);self.assertEqual(E['public_bulk']['options'],32)
       self.assertEqual(E['bulk_linux']['number'],217)
       if mode in [21,22]:
        expected={p.name for p in selected.iterdir()};parsed=[e for e in es if e['kind']=='bulk_entry_parser_return'];self.assertEqual({e['name'] for e in parsed},expected);self.assertTrue(all(e['result']==1 for e in parsed))
        self.assertEqual([e['result'] for e in es if e['kind']=='enumeration_return'],[len(expected),0]);self.assertEqual([e['status'] for e in es if e['kind']=='bulk_read_result'],[1]*len(expected)+[2])
        first=next(e for e in es if e['kind']=='enumeration_producer_return');pub=next(e for e in es if e['kind']=='enumeration_return');self.assertEqual(first['buffer_after']['bytes'],pub['buffer_after']['bytes'])
        self.assertTrue(any(e['kind']=='bulk_linux' and e['number']==257 for e in es));self.assertTrue(any(e['kind']=='bulk_linux_return' and e['entry']['number']==332 and e['result']==0 for e in es))
       elif mode==18:
        self.assertGreater(E['enumeration_producer_return']['result'],0);self.assertEqual(E['enumeration_return']['result'],E['enumeration_producer_return']['result'])
        self.assertIn('bulk_positive',E);self.assertEqual(E['bulk_entry_parser_return']['result'],1);self.assertEqual(E['bulk_read_result']['status'],1)
       elif mode==20:
        self.assertEqual(E['enumeration_producer_return']['result'],0);self.assertEqual(E['enumeration_return']['result'],0);self.assertIn('bulk_eof',E);self.assertEqual(E['bulk_read_result']['status'],2)
        self.assertEqual(E['bulk_linux_return']['result'],0);self.assertNotIn('bulk_entry_parser',E)
       else:
        self.assertEqual(E['enumeration_producer_return']['result'],-5);self.assertEqual(E['enumeration_return']['result'],-1)
        self.assertEqual(E['enumeration_errno']['value'],5);self.assertEqual(E['enumeration_errno_written']['after']['bytes'],'05000000');self.assertIn('bulk_failed',E)
      elif mode in [4,5,9,11,13,15,16]:self.assertNotIn('enumeration_dispatch',E)
      else:
       kind='dirents' if mode==3 else 'bulk'
       self.assertEqual(E['public_'+kind]['descriptor']['path'],str(selected))
       self.assertEqual(E['enumeration_dispatch']['number'],344 if mode==3 else 461)
       self.assertEqual(E['enumeration_producer_return']['result'],-45);self.assertEqual(E['enumeration_raw']['result'],-45)
       self.assertEqual(E['enumeration_errno']['value'],45);self.assertEqual(E['enumeration_errno_written']['after']['bytes'],'2d000000');self.assertEqual(E['enumeration_return']['result'],-1)
       if kind=='bulk':self.assertEqual(E['public_bulk']['options'],0x69);self.assertEqual(E['public_bulk']['attributes']['common'],0x8800000a if mode>=8 else 0x80000001)
       if mode==1:
        returns=[e['result'] for e in es if e['kind']=='directory_return'];self.assertEqual(returns,[0x12345000,0])
        self.assertGreater(next(e['result'] for e in es if e['kind']=='enumeration_producer_return'),0)
     self.assertIn('handled=2',child.communicate(timeout=5)[0])
    finally:
     if child.poll() is None:child.kill();child.wait()
     child.communicate()

 def test_root_consumption_sequential_site_budget(self):
  from tools.observe_filesystem_enumeration import pinned_root_consumption
  from tests.test_bootstrap_volume_attributes_observer import GetterStageTests
  s=pinned_root_consumption(Path('/mnt/DATA/xsim-linux-cache/kernel-directory-root-attributes-20261030-r51/snapshot'))
  s['packed_linux_return']['static_add']=[]
  s['directory_enum_open_return']['static_add']=['entry_open','public_bulk','public_dirents']
  path=['system_result','directory_call_url','directory_initialize','preparation_attributes','file_adapter','packed_linux','packed_linux_return','guest_identity','guest_rpc','guest_rpc_return','guest_identity_return','file_adapter_return','preparation_attributes_return','directory_init_succeeded','directory_packet_consumer','directory_path_consumer','directory_device_decision','directory_device_nonzero','directory_enum_open','root_attributes','root_adapter','root_adapter_return','root_attributes_return','root_parser','root_parser_return','directory_enum_open_return','entry_open','entry_open_return','entry_fstat','fstat_bound_entry','mapped_fstat','mapped_fstat_return','entry_fstat_return','entry_device_compare','entry_device_match','public_bulk','enumeration_dispatch','enumeration_producer_bulk','enumeration_producer_return','enumeration_raw','enumeration_errno','enumeration_errno_written','enumeration_return','directory_return']
  peak,_=GetterStageTests().simulate(s,[(n,'enumeration_errno' if n=='enumeration_producer_return' else None) for n in path],['system_result','exception','personality'])
  self.assertEqual(peak,4)

  if 'fstat_bound_entry' in s:
   refused=path[:path.index('fstat_bound_entry')+1]+['fstat_dispatch','legacy_fstat32','legacy_fstat_return','entry_fstat_return','entry_device_compare','entry_device_mismatch','entry_mismatch_code','entry_error_store','entry_error_stored','directory_return']
   peak,_=GetterStageTests().simulate(s,[(n,'legacy_fstat32' if n=='fstat_dispatch' else None) for n in refused],['system_result','exception','personality'])
   self.assertEqual(peak,4)

 def test_bulk_composed_sequential_site_budget(self):
  from tests.test_bootstrap_volume_attributes_observer import GetterStageTests
  from tools.observe_filesystem_enumeration import pinned_root_consumption
  s=pinned_root_consumption(Path('/mnt/DATA/xsim-linux-cache/kernel-bulk-directory-enumeration-20261030-r53/snapshot'))
  s['packed_linux_return']['static_add']=[]
  s['directory_enum_open_return']['static_add']=['entry_open','public_bulk','public_dirents']
  prefix=['system_result','directory_call_url','directory_initialize','preparation_attributes','file_adapter','packed_linux','packed_linux_return','guest_identity','guest_rpc','guest_rpc_return','guest_identity_return','file_adapter_return','preparation_attributes_return','directory_init_succeeded','directory_packet_consumer','directory_path_consumer','directory_device_decision','directory_device_nonzero','directory_enum_open','root_attributes','root_adapter','root_adapter_return','root_attributes_return','root_parser','root_parser_return','directory_enum_open_return','entry_open','entry_open_return','entry_fstat','fstat_bound_entry','mapped_fstat','mapped_fstat_return','entry_fstat_return','entry_device_compare','entry_device_match','bulk_call_binding','public_bulk','bulk_adapter','bulk_linux','bulk_linux_return','enumeration_producer_return']
  for tail in [['enumeration_return','bulk_positive','bulk_entry_parser','bulk_entry_parser_return','bulk_read_result','directory_return'],['enumeration_return','bulk_eof','bulk_read_result','directory_return'],['enumeration_errno','enumeration_errno_written','enumeration_return','bulk_failed','bulk_read_result','directory_return']]:
   path=prefix+tail
   peak,_=GetterStageTests().simulate(s,[(n,'enumeration_errno' if n=='enumeration_producer_return' and tail[0]=='enumeration_errno' else None) for n in path],['system_result','exception','personality'])
   self.assertLessEqual(peak,4)

class NonemptyBudgetTests(unittest.TestCase):
 def test_r54_two_cached_rows_then_real_eof_and_refusal_site_budget(self):
  from copy import deepcopy
  from tools.observe_filesystem_enumeration import nonempty_bulk_stages,pinned_root_consumption
  from tests.test_bootstrap_volume_attributes_observer import GetterStageTests
  s=nonempty_bulk_stages(pinned_root_consumption(Path('/mnt/DATA/xsim-linux-cache/kernel-mixed-fullpath-repair-20261030-r54/snapshot')))
  s['packed_linux_return']['static_add']=[]
  s['directory_enum_open_return']['static_add']=['entry_open','public_bulk','public_dirents']
  before=['system_result','directory_call_url','directory_initialize','preparation_attributes','file_adapter','file_adapter_return','preparation_attributes_return','directory_init_succeeded','directory_packet_consumer','directory_path_consumer','directory_device_decision','directory_device_nonzero','directory_enum_open','root_attributes','root_adapter','root_adapter_return','root_attributes_return','root_parser','root_parser_return','directory_enum_open_return','entry_open','entry_open_return','entry_fstat','fstat_bound_entry','mapped_fstat','mapped_fstat_return','entry_fstat_return','entry_device_compare','entry_device_match']
  bulk=['bulk_call_binding','public_bulk','bulk_adapter','bulk_linux','bulk_linux_return','enumeration_producer_return','enumeration_return']
  # The render-time status branch re-arms these three sites only for status1.
  s['bulk_read_result']['static_add']=['bulk_entry_parser','public_bulk','bulk_call_binding']
  row=['bulk_entry_parser','bulk_entry_parser_return','bulk_read_result']
  path=before+bulk+['bulk_positive']+row*4+bulk+['bulk_eof']
  # Stop before the EOF read to avoid modeling a positive-status re-arm there.
  peak,active=GetterStageTests().simulate(s,[(n,None) for n in path],['system_result','exception','personality'])
  self.assertLessEqual(peak,4);self.assertIn('bulk_read_result',active[-1][1])

class PrebootTests(unittest.TestCase):
 def test_component_walk_matches_normal_link_and_nofollow_resolution(self):
  import os,stat,errno
  from tools.observe_filesystem_enumeration import preboot_components
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
   d=Path(tmp);(d/'real').mkdir();(d/'real/sub').mkdir();(d/'real/file').write_text('x');(d/'relative').symlink_to('real');(d/'absolute').symlink_to(d/'real');(d/'dangling').symlink_to('missing_target/child')
   for name,flags in [('relative/sub',0x2a0000),('absolute/sub',0x2a0000),('relative/../absolute/sub',0x2a0000),('dangling',0x2a0000),('dangling',0x280000),('dangling/sub',0x2a0000),('real/file/sub',0x2a0000),('absolute/sub/',0x2a0000),('real/file/',0x2a0000),('real/absent',0x2a0000)]:
    path=str(d)+'/'+name;actual=preboot_components(os.getpid(),path,flags)
    try:
     fd=os.open(path,flags)
     try:
      st=os.fstat(fd);self.assertTrue(actual['resolved'],actual);self.assertEqual((actual['object']['device'],actual['object']['inode']),(st.st_dev,st.st_ino))
     finally:os.close(fd)
    except OSError as e:
     self.assertFalse(actual['resolved'],actual);self.assertEqual(actual['first_failure']['error']['errno'],e.errno)
   missing=preboot_components(os.getpid(),str(d/'dangling/sub'),0x2a0000)
   self.assertEqual(missing['first_failure']['component'],'missing_target')
 def test_same_call_open_path_refusal_success_fault(self):
  import os
  from tools.observe_filesystem_enumeration import preboot_stages
  for mode in [0,1,2]:
   with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
    d=Path(tmp);prefix=d/'prefix';(prefix/'private').mkdir(parents=True)
    if mode==1:(prefix/'private/preboot').mkdir()
    binary=d/'fixture';source=d/'fixture.c'
    asm=r'''
.text
.global sequence
sequence:
push %rbp
mov %rsp,%rbp
lea node(%rip),%rdi
lea selector(%rip),%rsi
lea output(%rip),%rdx
lea key(%rip),%rcx
xor %r8,%r8
xor %r9,%r9
call resource_entry
.global resource_done
resource_done:
leave
ret
.global resource_entry
resource_entry:
push %rbp
mov %rsp,%rbp
sub $256,%rsp
lea darwin(%rip),%rdi
lea key(%rip),%rsi
lea output(%rip),%rdx
xor %rcx,%rcx
.global url_entry
url_entry:
nop
call csi
.global url_return
url_return:
nop
leave
ret
csi:
push %rbp
mov %rsp,%rbp
sub $256,%rsp
lea darwin(%rip),%rdi
mov %rdi,%rdx
mov $4096,%rcx
mov $1,%rsi
.global preparation_path
preparation_path:
nop
mov $1,%eax
.global preparation_path_return
preparation_path_return:
nop
lea darwin(%rip),%rdi
lea attrs(%rip),%rsi
lea buffer(%rip),%rdx
mov $954,%rcx
mov $0x25,%r8
.global preparation_attributes
preparation_attributes:
nop
call public_attr
.global preparation_attributes_return
preparation_attributes_return:
nop
test %eax,%eax
sete %al
movzbl %al,%eax
leave
ret
public_attr:
push %rbp
mov %rsp,%rbp
push %rbx
sub $8,%rsp
mov %r8,%r9
mov %rcx,%r8
mov %rdx,%rcx
mov %rsi,%rdx
mov %rdi,%rsi
mov $-2,%rdi
call file_adapter
test %rax,%rax
jns public_done
neg %eax
mov %rax,%rbx
call geterror
.global file_errno
file_errno:
mov %ebx,(%rax)
.global file_errno_written
file_errno_written:
mov $-1,%eax
public_done:
add $8,%rsp
pop %rbx
leave
ret
'''
    c=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <errno.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <sys/prctl.h>
char node[128],selector[128]="getResourceValue",key[32],name[]="NSURLFileResourceIdentifierKey",darwin[4096]="/private/preboot",buffer[1024],*expanded;long output;int mode,handled,errcell;
struct {unsigned short count,pad;unsigned common,volume,directory,file,fork;} attrs={5,0,0xd61f9e0d,0,5,1,0x350};
void handler(int n){handled++;}int*geterror(void){return &errcell;}
__attribute__((noinline)) long file_open(long n,long a,long b,long c,long d,long e,long f){long r=syscall(n,a,b,c,d,e,f);return r==-1?-errno:r;}
__attribute__((noinline)) long file_adapter(int dir,const char *p,void*a,void*b,long cap,long opts){if(mode==2)*(volatile int*)0=1;long r=file_open(257,-100,(long)expanded,0x2a0000,0,0,0);if(r<0)return r;close(r);output=0x12345000;return 0;}
extern void sequence(void);
int main(int argc,char**argv){mode=atoi(argv[3]);expanded=argv[4];*(char**)(key+16)=name;alarm(25);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",handled);fflush(stdout);sequence();*(volatile int*)0=1;}
'''
    if mode==17:asm=asm.replace('call entry_stat','call fixture_public_fstat')
    source.write_text(c+'\n__asm__('+json.dumps(asm)+');\n');subprocess.run(['cc','-static','-O0','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
    syms={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
    s=preboot_stages(Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot'))
    for n,v in s.items():
     if n not in ['resource_return','file_open_return','file_adapter_return']:v['vm']=syms[n]
    image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
    cfg=dict(**image,images={n:image for n in ['cs','csi','adapter']},initial=['resource_entry'],preboot_contract=True,preboot_caller=syms['resource_done'],stages=s,release_path=str(d/'go'),max_events=128)
    script=d/'observer.gdb';script.write_text(render(cfg,ROOT));child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),str(mode),str(prefix/'private/preboot')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
     end=time.monotonic()+5
     while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
     self.assertTrue((d/'ready').exists());p=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=20)
     a=json.loads(next(l.split(' ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
     self.assertEqual(p.returncode,0,p.stderr);self.assertIsNone(a['error'],p.stdout+p.stderr);self.assertTrue(a['detach']);self.assertEqual(len(a['traps']),1)
     E={e['kind']:e for e in a['events']}
     if mode==2:self.assertEqual(a['outcome'],'fault')
     else:
      self.assertEqual(a['outcome'],'following-operation');opening=E['file_open_return'];self.assertEqual(opening['entry']['args'][2],0x2a0000)
      self.assertEqual(E['file_adapter']['request']['path'],'/private/preboot')
      diag=opening['diagnosis']['expanded'];self.assertEqual(diag['resolved'],mode==1)
      if mode==0:
       self.assertEqual(opening['result'],-2);self.assertEqual(diag['first_failure']['component'],'preboot');self.assertEqual(diag['first_failure']['error']['errno'],2)
       self.assertEqual(E['file_errno']['value'],2);self.assertEqual(E['file_errno_written']['after']['bytes'],'02000000');self.assertEqual(E['preparation_attributes_return']['public_result'],-1)
      else:self.assertNotIn('file_errno',E)
     self.assertIn('handled=2',child.communicate(timeout=5)[0])
    finally:
     if child.poll() is None:child.kill();child.wait()
     child.communicate()
 def test_same_call_budget(self):
  from tools.observe_filesystem_enumeration import preboot_stages
  from tests.test_bootstrap_volume_attributes_observer import GetterStageTests
  s=preboot_stages(Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot'))
  path=['resource_entry','url_entry','preparation_path','preparation_path_return','preparation_attributes','file_adapter','file_open','file_open_return','file_adapter_return','file_errno','file_errno_written','preparation_attributes_return','url_return','resource_return']
  peak,_=GetterStageTests().simulate(s,[(n,'file_errno' if n=='file_adapter_return' else None) for n in path],['resource_entry','exception','personality'])
  self.assertEqual(peak,4)

class MixedFullpathObserverTests(unittest.TestCase):
 def test_pinned_mixed_site_composition(self):
  from tools.observe_filesystem_enumeration import pinned_mixed_stages
  from tests.test_bootstrap_volume_attributes_observer import GetterStageTests
  s=pinned_mixed_stages(Path('/mnt/DATA/xsim-linux-cache/kernel-mixed-fullpath-repair-20261030-r54/snapshot'))
  prefix=['mixed_attributes','mixed_adapter','mixed_linux','mixed_linux_return','mixed_adapter_return']
  for error in [False,True]:
   tail=(['mixed_errno','mixed_errno_written'] if error else [])+['mixed_public_return']
   if not error:tail+=['mixed_parse','mixed_parse_return','mixed_creator','mixed_creator_return']
   peak,_=GetterStageTests().simulate(s,[(n,'mixed_errno' if n=='mixed_adapter_return' and error else None) for n in prefix+tail],['mixed_attributes','exception','personality'])
   self.assertLessEqual(peak,4)
 def test_real_mixed_packet_public_parser_signals_fault_refusal_detach(self):
  from tools.observe_filesystem_enumeration import mixed_stages
  for mode in [0,1,2,3,4,5,6]:
   with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as temp:
    d=Path(temp);bundle=d/'Fixture.bundle';bundle.mkdir();ordinary=d/'ordinary';ordinary.mkdir();binary=d/'fixture';source=d/'fixture.c'
    c=r'''#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>
#include <sys/prctl.h>
int mode,handled;char path[4096],pathbuf[4096],ordinary[4096],key[32],other[32],name[]="NSURLCanonicalPathKey",othername[]="UnrelatedKey",buffer[4096],parsed[256];void*value,*error;
struct {unsigned short count,reserved;unsigned common,volume,dir,file,fork;} attrs={5,0,0xd81f9e0d,0,5,1,0x240};
int xsim_identity_public_getattrlist(const char*,const void*,void*,size_t,unsigned long);
void fixture_unexpand_error(int);void fixture_fail(int,int);
int path_copy(void*u,int follow,char*b,size_t n){(void)follow;snprintf(b,n,"%s",(char*)u);return 1;}
__attribute__((noinline)) int parse_packet(void*c,const char*p,void*a,unsigned char*b,void*unused,void*out){
 (void)c;(void)p;(void)a;(void)unused;unsigned total=*(unsigned*)b,mask=*(unsigned*)(b+4);size_t off=24;char*full=0;
 struct {unsigned bit,width;} w[]={{1,8},{4,8},{8,4},{0x200,16},{0x400,16},{0x800,16},{0x1000,16},{0x8000,4},{0x10000,4},{0x20000,4},{0x40000,4},{0x80000,4},{0x100000,4},{0x8000000,8},{0x10000000,16},{0x40000000,4}};
 if(total<180 || !(mask&0x8000000) || mask&(0x180000|0x50000000))return 0;
 for(unsigned i=0;i<sizeof(w)/sizeof(w[0]);i++)if(mask&w[i].bit){if(w[i].bit==0x8000000){int delta=*(int*)(b+off);unsigned n=*(unsigned*)(b+off+4);if(off+delta+n>total||!n||b[off+delta+n-1])return 0;full=(char*)b+off+delta;}off+=w[i].width;}
 if(!full)return 0;memset(out,0,256);*(char**)((char*)out+0xe8)=full;return 1;
}
__attribute__((noinline)) int creator(void*u,void*a,void**out){(void)u;char*p=*(char**)((char*)a+0xe8);if(!p||strcmp(p,pathbuf))return 0;*out=p;return 1;}
void handler(int n){(void)n;handled++;}
extern int cf_fixture(void*,void*,void**,void**);
int main(int argc,char**argv){mode=atoi(argv[3]);snprintf(path,sizeof(path),"%s",argv[4]);snprintf(ordinary,sizeof(ordinary),"%s",argv[5]);*(char**)(key+16)=name;*(char**)(other+16)=othername;alarm(30);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",handled);fflush(stdout);cf_fixture(ordinary,other,&value,&error);if(mode==3)cf_fixture(ordinary,key,&value,&error);if(mode==1||mode==5)fixture_unexpand_error(-13);if(mode==2||mode==6)fixture_fail(332,-1);int r=cf_fixture(path,key,&value,&error);printf("handled=%d result=%d value=%p errno=%d\n",handled,r,value,*__error());fflush(stdout);*(volatile int*)0=1;}
'''
    # Actual production C/client/registry and public wrapper are separate TUs,
    # retaining the real public/private ABI instead of a manufactured errno.
    c=c.replace('int mode,handled;', 'int *__error(void);int mode,handled;')
    asm=r'''
.text
.global cf_fixture
cf_fixture:
push %rbp
mov %rsp,%rbp
sub $64,%rsp
mov %rdx,-8(%rbp)
mov $1,%esi
lea pathbuf(%rip),%rdx
mov $4096,%ecx
.global mixed_path
mixed_path:
call path_copy
lea pathbuf(%rip),%rdi
lea attrs(%rip),%rsi
lea buffer(%rip),%rdx
mov $1962,%ecx
mov $0x25,%r8d
.global mixed_attributes
mixed_attributes:
call xsim_identity_public_getattrlist
.global mixed_public_return
mixed_public_return:
test %eax,%eax
jne mixed_failed
xor %edi,%edi
lea pathbuf(%rip),%rsi
lea attrs(%rip),%rdx
lea buffer(%rip),%rcx
xor %r8d,%r8d
lea parsed(%rip),%r9
call parse_packet
test %eax,%eax
jz mixed_failed
lea pathbuf(%rip),%rdi
lea parsed(%rip),%rsi
mov -8(%rbp),%rdx
call creator
leave
ret
mixed_failed:
xor %eax,%eax
leave
ret
'''
    source.write_text(c+'\n#include '+json.dumps(str(ROOT/'tests/device_identity_fixture.c'))+'\n__asm__('+json.dumps(asm)+');\n')
    for path in ['native/filesystem_api_interpose.c','native/filesystem_private_dispatch.h']:self.assertTrue((ROOT/path).read_bytes())
    subprocess.run(['cc','-O0','-g','-c',str(source),'-o',str(d/'fixture.o')],capture_output=True,check=True)
    subprocess.run(['clang-19','-O2','-g','-DXSIM_SIMULATOR_PUBLIC','-DXSIM_DISABLE_PUBLIC_INTERPOSE','-c',str(ROOT/'native/filesystem_api_interpose.c'),'-o',str(d/'public.o')],capture_output=True,check=True)
    subprocess.run(['c++','-static','-std=c++17','-pthread',str(ROOT/'tests/device_identity_registry.cpp'),str(d/'fixture.o'),str(d/'public.o'),'-o',str(binary)],capture_output=True,check=True)
    syms={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
    code=subprocess.check_output(['objdump','-d',str(binary)],text=True).split('<xsim_identity_public_getattrlist>:',1)[1].split('\n\n',1)[0]
    import re
    stores=[int(l.split(':',1)[0],16) for l in code.splitlines() if re.search(r'mov\s+%ebx,\(%rax\)',l)];self.assertTrue(stores,code)
    a=dict(cf=syms['cf_fixture'],path=syms['mixed_path'],attributes=syms['mixed_attributes'],adapter=syms['xsim_sys_getattrlistat'],linux=syms['linux_raw'],errno=stores[0],public_return=syms['mixed_public_return'],parse=syms['parse_packet'],creator=syms['creator'])
    s=mixed_stages(a,direct=mode>=4);s['mixed_creator_return']['capture']['value_pointer']="word(saved['mixed_creator']['output'])"
    image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
    cfg=dict(**image,images={n:image for n in ['cf','csi','adapter']},initial=['mixed_attributes'] if mode>=4 else ['mixed_cf'],mixed_contract=True,mixed_direct=mode>=4,stages=s,release_path=str(d/'go'),max_events=128)
    script=d/'observer.gdb';script.write_text(render(cfg,ROOT));child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),str(mode),str(bundle),str(ordinary)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
     end=time.monotonic()+5
     while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
     self.assertTrue((d/'ready').exists());p=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=25)
     result=json.loads(next(l.split(' ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
     self.assertEqual(p.returncode,0,p.stderr);self.assertIsNone(result['error'],p.stdout+p.stderr);self.assertTrue(result['detach']);self.assertEqual(len(result['traps']),1)
     if mode in [2,6]:self.assertEqual(result['outcome'],'fault')
     else:
      es={e['kind']:e for e in result['events']};self.assertEqual(result['outcome'],'following-operation')
      self.assertEqual(es['mixed_adapter']['request']['attributes']['common'],0xd81f9e0d);self.assertEqual(es['mixed_adapter']['request']['options'],0x25);self.assertEqual(es['mixed_adapter']['request']['capacity'],1962)
      if mode in [1,5]:
       self.assertEqual(es['mixed_adapter_return']['result'],-13);self.assertEqual(es['mixed_public_return']['result'],-1);self.assertEqual(es['mixed_errno']['value'],13);self.assertEqual(es['mixed_errno_written']['after']['bytes'],'0d000000')
       if mode<4:self.assertEqual(es['mixed_cf_return']['result'],0)
      else:
       self.assertEqual(es['mixed_adapter_return']['result'],0);self.assertEqual(es['mixed_public_return']['result'],0)
       if mode<4:self.assertEqual(es['mixed_cf_return']['result'],1)
       if mode<4:self.assertNotEqual(es['mixed_cf_return']['value_pointer'],0)
       self.assertNotEqual(es['mixed_creator_return']['value_pointer'],0)
       self.assertEqual(es['mixed_parse']['raw']['bytes'],es['mixed_public_return']['response']['buffer_after']['bytes'][:len(es['mixed_parse']['raw']['bytes'])])
     self.assertIn('handled=2',child.communicate(timeout=5)[0])
    finally:
     if child.poll() is None:child.kill();child.wait()
     child.communicate()

class UnprojectedCatalogTests(unittest.TestCase):
 def test_query_return_branch_and_unprojected_selection_signals_fault_detach(self):
  from tools.observe_filesystem_enumeration import catalog_stages,pinned_root_consumption
  baseline=Path('/mnt/DATA/xsim-linux-cache/kernel-mixed-fullpath-repair-20261030-r54/snapshot')
  for mode in [0,1,2,3]:
   with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
    d=Path(tmp);source=d/'fixture.c';binary=d/'fixture'
    source.write_text(r'''
#define _GNU_SOURCE
#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
static int mode,handled;static char *db="/owned/device/data/var/db/lsd",*runtime="/System/Library/CoreServices/Real.app";
void handler(int n){handled++;}
__attribute__((noinline)) void unused(void){}
__attribute__((noinline)) void query_abort(void){}
__attribute__((noinline)) void *query_error(void){return "query failed";}
__attribute__((noinline)) void *query_target(void *q){if(mode==2)*(volatile int*)0=1;return mode?(void*)runtime:0;}
void *binding=query_target;
extern void query(void),system_stage(void),directory_call(void*),preparation(void*);
__asm__(".text\n.global query_stub\nquery_stub: jmp *binding(%rip)\n.global query\nquery: push %rbp\nmov %rsp,%rbp\nmov %rbx,%rdi\n.global query_call\nquery_call: call query_stub\n.global query_return\nquery_return: test %rax,%rax\njz query_nil\npop %rbp\nret\n.global query_nil\nquery_nil: mov %rbx,%r12\ncall query_error\n.global query_error_return\nquery_error_return: mov %rax,%r14\n.global query_abort_call\nquery_abort_call: call query_abort\npop %rbp\nret\n.global system_stage\nsystem_stage: ret\n.global directory_call\ndirectory_call: push %rbp\nmov %rsp,%rbp\ncall preparation\npop %rbp\nret\n.global preparation\npreparation: ret\n");
__attribute__((noinline)) void pre_receive(int fd,void*p){__asm__ volatile("");}
__attribute__((noinline)) long explicit_rpc(int fd,void*msg,unsigned opt,unsigned size,unsigned cap,unsigned name,unsigned timeout,unsigned notify,void*rcv){pre_receive(fd,msg);return 0;}
__attribute__((noinline)) long public_mach(void*msg,unsigned opt,unsigned size,unsigned cap,unsigned name,unsigned timeout,unsigned notify){return explicit_rpc(1023,msg,opt,size,cap,name,timeout,notify,0);}
int main(int argc,char**argv){alarm(25);mode=atoi(argv[3]);if(mode==3){db="/Volumes/SystemRoot/owned/device/data/var/db/lsd";mode=1;}prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");system_stage();directory_call(db);printf("handled=%d\n",handled);fflush(stdout);query();if(mode)directory_call(runtime);*(volatile int*)0=1;}
''')
    subprocess.run(['cc','-static','-O0','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
    sy={x.split()[2]:int(x.split()[0],16) for x in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(x.split())==3}
    s=catalog_stages(pinned_root_consumption(baseline),dict(stub=sy['query_stub'],query=sy['query_call'],returned=sy['query_return'],nil=sy['query_nil'],error=sy['query_error_return'],abort=sy['query_abort_call'],catalog=sy['unused']))
    # ELF fixture uses its real linked virtual addresses; image slide is zero.
    for name,spec in s.items():
     if spec.get('vm') and spec['vm']<0x400000:spec['vm']=sy['unused']
    s['system_result'].update(vm=sy['system_stage'],capture={})
    s['directory_call_path'].update(vm=sy['directory_call'],capture={})
    s['directory_call_url']['vm']=sy['unused']
    s['directory_initialize'].update(vm=sy['preparation'],capture={},static_add=['preparation_attributes'],next_address='word(rsp)',add=[])
    # Put the selection at the actual executed CString argument. Non-DB
    # requests finish in this control; production retains the full root/bulk.
    s['directory_call_path']['static_add']=['preparation_attributes']
    s['preparation_attributes'].update(vm=sy['preparation'],capture=dict(request="attr_request('getattrlist',r)"),remove=['directory_return'],static_add=[],finish=True)
    s['preparation_attributes']['add']=[];s['preparation_attributes'].pop('next_address',None)
    image=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
    cfg=dict(**image,images={k:image for k in ['cs','csi','foundation','mcm','objc','unwind','adapter','bridge','provider','libc']},stages=s,initial=['system_result','catalog_query_call','exception','personality'],directory_contract=True,fullpath_repair=True,root_consumption=True,nonempty_bulk=True,unprojected_catalog=True,excluded_database_path='/owned/device/data/var/db/lsd',release_path=str(d/'go'))
    cfg['stages'].update(fault_stages(sy['unused'],sy['unused']+1))
    script=d/'observer.gdb';script.write_text(render(cfg,ROOT))
    child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),str(mode)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
     deadline=time.monotonic()+5
     while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
     result=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=20)
     self.assertEqual(result.returncode,0,result.stderr)
     v=json.loads(next(l.split(' ',1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
     self.assertIsNone(v['error'],result.stdout+result.stderr);self.assertTrue(v['detach']);self.assertEqual(len(v['traps']),1)
     kinds=[e['kind'] for e in v['events']]
     self.assertIn('preparation_attributes',kinds)
     if mode==0:
      self.assertEqual(v['outcome'],'following-operation');self.assertIn('catalog_query_nil',kinds);self.assertEqual(kinds[-1],'catalog_abort')
      self.assertEqual(next(e['result'] for e in v['events'] if e['kind']=='catalog_query_return'),0)
     elif mode in [1,3]:
      self.assertEqual(v['outcome'],'following-operation');self.assertNotIn('catalog_query_nil',kinds)
      self.assertEqual([e['request']['path'] for e in v['events'] if e['kind']=='preparation_attributes'],[('/Volumes/SystemRoot' if mode==3 else '')+'/owned/device/data/var/db/lsd','/System/Library/CoreServices/Real.app'])
     else:self.assertEqual(v['outcome'],'fault')
     self.assertIn('handled=2',child.communicate(timeout=5)[0])
    finally:
     if child.poll() is None:child.kill();child.wait()
     child.communicate()
