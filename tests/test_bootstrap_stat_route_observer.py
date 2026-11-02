"""Qualify filtered private stat routing with the exact used renderer."""
import copy,hashlib,json,shutil,subprocess,tempfile,time,unittest
from pathlib import Path
from tools.observe_bootstrap_stat_route import configure,render
from tests import test_bootstrap_volume_attributes_observer as previous
from tests.test_lsd_registration_observer import HELPER

class StatRouteTests(unittest.TestCase):
    def config(self):
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        return configure(original,Path('/mnt/DATA/xsim-linux-cache/bootstrap-volume-attributes-receiving-20261028-r1/prepared'))

    def test_four_hardware_sites(self):
        s=self.config()['stages']
        seq=[('stat_dispatch',None),('stat_private',None),('stat_linux',None),('stat_linux_return',None),('stat_private_return',None),('stat_public_return',None),('preparation_attributes_return',None)]
        peak,_=previous.GetterStageTests().simulate(s,seq,['resource_return','preparation_attributes_return','stat_dispatch'])
        self.assertEqual(peak,4)

    def test_capture_installed_configuration_and_renderer(self):
        from unittest.mock import patch
        from tools import observe_bootstrap_stat_route as route
        original=route.volume.configure
        renderer=route.volume.render
        try:
            def captured(output):
                config=self.config()
                self.assertIn('stat_dispatch',config['stages'])
                self.assertIn("self.role=='stat_dispatch'",route.volume.render(config))
            with patch.object(route.volume,'capture',side_effect=captured):route.capture('/unused')
        finally:
            route.volume.configure=original;route.volume.render=renderer

    def test_initial_attribute_producer_window(self):
        s=self.config()['stages']
        sequence=['url_entry','preparation_path','preparation_path_return','preparation_attributes','lower_adapter','lower_linux','lower_linux_return','lower_raw','preparation_attributes_return']
        peak,armed=previous.GetterStageTests().simulate(s,[(k,None) for k in sequence],['url_entry','resource_return'])
        self.assertEqual(peak,4)
        self.assertEqual(dict(armed)['preparation_attributes_return'],['preparation_parse','resource_return','volume_producer'])

    def test_exact_expressions_signal_trap_fault(self):
        d=Path(tempfile.mkdtemp(prefix='stat-route-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile int handled;
static void handler(int s){handled++;}
extern long wrapper(char*,void*);
static char buffer[256];
__asm__(".text\n.global wrapper\nwrapper:\npush %rbp\nmov %rsp,%rbp\nmov $338,%eax\ncall dispatch\n.global public_result\npublic_result:\npop %rbp\nret\n.global dispatch\ndispatch:\nsub $16,%rsp\ncall private_impl\n.global private_result\nprivate_result:\nadd $16,%rsp\nret\n.global private_impl\nprivate_impl:\npush %rbp\nmov %rsp,%rbp\npush %rsi\nmov $332,%edi\ncall linux_entry\npop %rsi\nmovl $126,(%rsi)\nxor %eax,%eax\npop %rbp\nret\n.global linux_entry\nlinux_entry:\nxor %eax,%eax\nret\n.org dispatch+0x49ff4\n.rept 471\n.quad private_impl\n.endr\n");
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");wrapper("/selected/runtime",buffer);
 printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;
}
'''
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-O0','-g','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        stages={k:copy.deepcopy(v) for k,v in self.config()['stages'].items() if k.startswith('stat_')}
        for name,spec in stages.items():
            spec.pop('image',None);spec['selected_only']=False
        stages['stat_dispatch']['vm']=symbols['dispatch'];stages['stat_linux']['vm']=symbols['linux_entry']
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['stat_dispatch'],stages=stages,release_path=str(d/'go'),helper_directory=str(HELPER.parent))
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            p=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(p.stdout);(d/'gdb.stderr').write_text(p.stderr)
            self.assertEqual(p.returncode,0,p.stderr)
            r=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(r['error'],p.stdout+p.stderr);self.assertEqual(r['outcome'],'fault');self.assertEqual(len(r['traps']),1)
            events=r['events'];self.assertEqual([e['kind'] for e in events][:6],['stat_dispatch','stat_private','stat_linux','stat_linux_return','stat_private_return','stat_public_return'])
            self.assertEqual(events[5]['device'],126);self.assertEqual(events[0]['path'],'/selected/runtime')
            self.assertTrue(r['detach']);self.assertIn('handled=2',child.communicate(timeout=5)[0])
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_table_count_fill_binding_signals(self):
        from tools.observe_bootstrap_stat_route import table_producer
        d=Path(tempfile.mkdtemp(prefix='enum-route-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        source=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled;
static void handler(int s){handled++;}
char table[2168*2];
extern long stub(void*,long,int);
__asm__(".text\n.global stub\nstub: jmp *binding(%rip)\n.data\nbinding: .quad forward\nbinding2: .quad impl\n.text\n.global forward\nforward: jmp *binding2(%rip)\n.global impl\nimpl: mov $2,%eax\nret\n");
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");stub(0,0,2);stub(table,sizeof(table),2);printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
'''
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-O0','-g','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        cfg=self.config();table_producer(cfg)
        stages={k:copy.deepcopy(v) for k,v in cfg['stages'].items() if k in ('enum_stub','enum_bound','enum_return')}
        for spec in stages.values():spec.pop('image',None);spec['selected_only']=False
        stages['enum_stub']['vm']=symbols['stub']
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['enum_stub'],stages=stages,release_path=str(d/'go'),helper_directory=str(HELPER.parent))
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            p=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(p.stdout);(d/'gdb.stderr').write_text(p.stderr)
            self.assertEqual(p.returncode,0,p.stderr)
            r=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(r['error'],p.stdout+p.stderr);self.assertEqual(r['outcome'],'fault');self.assertEqual(len(r['traps']),1)
            rows=[e for e in r['events'] if e['kind']=='enum_return']
            self.assertEqual(len(rows),2);self.assertEqual(rows[0]['entry']['buffer'],0)
            self.assertEqual(rows[1]['entry']['capacity'],4336);self.assertEqual(len(bytes.fromhex(rows[1]['table']['bytes'])),4336)
            self.assertEqual(rows[1]['entry']['binding'],symbols['forward'])
            self.assertEqual(rows[1]['executed']['registers']['rip'],symbols['impl'])
            self.assertTrue(r['detach']);self.assertIn('handled=2',child.communicate(timeout=5)[0])
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_table_window_four_sites(self):
        from tools.observe_bootstrap_stat_route import table_producer
        cfg=self.config();table_producer(cfg)
        seq=['preparation_table','enum_entry','enum_stub','enum_bound','enum_return','enum_stub','enum_bound','enum_return','preparation_table_return']
        peak,_=previous.GetterStageTests().simulate(cfg['stages'],[(k,None) for k in seq],['resource_return','preparation_prepare_return','preparation_table'])
        self.assertLessEqual(peak,4)

    def test_count_error_real_store_signals_detach(self, mismatch=False, covered=None):
        from tools.observe_bootstrap_stat_route import count_error
        d=Path(tempfile.mkdtemp(prefix='count-error-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        source=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled;
static void handler(int s){handled++;}
extern long stub(void*,long,int);
int error_cell;
__asm__(".text\n.global stub\nstub: jmp *binding(%rip)\n.data\nbinding: .quad bridge\nbinding2: .quad producer\n.text\n.global bridge\nbridge: push %rbp\nmov %rsp,%rbp\npush %rbx\npush %rax\nmovslq %esi,%rsi\nmov $1,%ecx\ncall producer_stub\n.global producer_result\nproducer_result: test %rax,%rax\njns success\nneg %eax\nmov %rax,%rbx\ncall error_fn\n.global errno_store\nerrno_store: mov %ebx,(%rax)\nmov $-1,%eax\nsuccess: add $8,%rsp\npop %rbx\npop %rbp\nret\n.org bridge+0x42\nproducer_stub: jmp *binding2(%rip)\n.global producer\nproducer: push %rbp\nmov %rsp,%rbp\nmov $257,%edi\nmov $-100,%rsi\nlea path(%rip),%rdx\nmov $0x280000,%ecx\nxor %r8d,%r8d\nxor %r9d,%r9d\npush $0\ncall linux_stub\nadd $8,%rsp\nmov $-70,%rax\npop %rbp\nret\n.global linux_stub\nlinux_stub: mov $-2,%eax\nret\nerror_fn: lea error_cell(%rip),%rax\nret\npath: .asciz \"/fixture/inaccessible\"\n");
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");long result=stub(0,0,2);printf("handled=%d result=%ld errno=%d\n",handled,result,error_cell);fflush(stdout);*(volatile int*)0=1;}
'''
        if mismatch:
            # Execute the frozen producer's real fs_fd check for the measured
            # covered-row case; the synthetic statx succeeds with another ID.
            frozen=Path('/mnt/DATA/xsim-linux-cache/kernel-bootstrap-filesystem-enumeration-20261030-r42/snapshot/identity-build/source/filesystem_private_dispatch.c')
            self.assertEqual(hashlib.sha256(frozen.read_bytes()).hexdigest(),'6cc46d65919259b7c3571d0d0f58adbb61e986f19a3191ff8d4f33faf4664aae')
            start=source.index(r'\n.global producer\nproducer:')
            end=source.index(r'\nerror_fn:',start)
            source=source[:start]+source[end:]
            source += '\n#define __linux_syscall linux_stub\n#define XSIM_UNEXPAND_POINTER_DELTA 0\n#define XSIM_ERRNO_POINTER_DELTA 0\n#define XSIM_ATFD_POINTER_DELTA 0\n#define XSIM_VCHROOT_POINTER_DELTA 0\n#include "'+str(frozen)+'"\n'
            source += r'''
int linux_stub(int nr,long a,long b,long c,long d,long e,long f) {
 if(nr!=332 || a!=14 || c!=0x1100 || d!=0x1fff)return -38;
 struct sx *st=(void *)e;st->mask=0x17ff;st->mount_id=1455;return 0;
}
int xsim_filesystem_identity(int fd,uint32_t pair[2]) {return -5;}
long producer(void *out,size_t bytes,int flags,int abi) {
 struct mount_row r={.id=1451};struct fs64_record packed;
 return fs_fd(14,&r,&packed);
}
'''
        if covered:
            source=source.replace('mov $-2,%eax','mov $-13,%eax').replace('mov $-70,%rax','mov $-13,%rax')
            if covered=='positive':
                source=source.replace('mov $-13,%eax','mov $0,%eax').replace('mov $-13,%rax','mov $2,%rax')
                source=source.replace('int error_cell;','int error_cell; char table[4336];')
                source=source.replace('long result=stub(0,0,2);','long result=stub(0,0,2);stub(table,sizeof(table),2);')
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-O0','-g','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        cfg=self.config()
        from tools.observe_bootstrap_stat_route import table_producer
        table_producer(cfg);count_error(cfg)
        if covered:
            from unittest.mock import patch
            from tools import receive_bootstrap_volume_attributes as receiver
            from tools.observe_bootstrap_stat_route import covered_mounts
            root=Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot')
            with patch.object(receiver,'DESCRIPTOR_HANDOFF',root):covered_mounts(cfg)
        names=['enum_stub','enum_bound','enum_return']+[k for k in cfg['stages'] if k.startswith('count_')]
        stages={k:copy.deepcopy(cfg['stages'][k]) for k in names}
        for spec in stages.values():spec.pop('image',None);spec['selected_only']=False
        stages['enum_stub']['vm']=symbols['stub'];stages['count_linux']['vm']=symbols['linux_stub']
        if covered:
            stages['volume_producer']=dict(vm=symbols['error_fn'],capture={})
            stages['parent1']=dict(vm=symbols['main'],capture={})
            stages['parent2']=dict(vm=symbols['main']+1,capture={})
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['enum_stub'],stages=stages,release_path=str(d/'go'),helper_directory=str(HELPER.parent))
        if covered:
            config['covered_mounts']=True
            config['initial']+=['volume_producer','parent1','parent2']
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            p=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(p.stdout);(d/'gdb.stderr').write_text(p.stderr)
            self.assertEqual(p.returncode,0,p.stderr)
            r=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(r['error'],p.stdout+p.stderr)
            rows={e['kind']:e for e in r['events']}
            self.assertEqual(next(x for x in r['events'] if x['kind']=='count_entry')['args'][:4],[0,0,2,1])
            if covered=='positive':
                results=[x for x in r['events'] if x['kind']=='enum_return']
                self.assertEqual([x['signed_result'] for x in results],[2,2])
                self.assertEqual(len(bytes.fromhex(results[1]['table']['bytes'])),4336)
                self.assertNotIn('count_errno_store',rows)
                self.assertEqual(r['outcome'],'fault')
            elif covered:
                self.assertEqual(rows['count_result']['signed_result'],-13)
                self.assertEqual(rows['count_linux_result']['result'],-13)
                self.assertEqual(rows['count_errno_written']['after']['bytes'],'0d000000')
                self.assertEqual(rows['enum_return']['signed_result'],-1)
            else:
                self.assertEqual(rows['count_result']['signed_result'],-70)
                if mismatch:
                    self.assertEqual(rows['count_linux']['number'],332)
                    self.assertEqual(rows['count_linux']['args'][0],14)
                    self.assertEqual(rows['count_linux_result']['result'],0)
                    raw=bytes.fromhex(rows['count_linux_result']['statx']['bytes'])
                    self.assertEqual(int.from_bytes(raw[144:152],'little'),1455)
                else:
                    self.assertEqual(rows['count_linux']['path'],'/fixture/inaccessible')
                    self.assertEqual(rows['count_linux_result']['result'],-2)
                self.assertEqual(rows['count_errno_store']['value'],70)
                self.assertEqual(rows['count_errno_written']['after']['bytes'],'46000000')
                self.assertEqual(rows['enum_return']['signed_result'],-1)
            self.assertTrue(r['detach']);self.assertEqual(len(r['traps']),1)
            self.assertIn('handled=2',child.communicate(timeout=5)[0])
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_count_error_frozen_mount_mismatch(self):
        self.test_count_error_real_store_signals_detach(mismatch=True)

    def test_covered_mount_attribute_return_retires_lower_scope(self):
        from unittest.mock import patch
        from tools import receive_bootstrap_volume_attributes as receiver
        from tools.observe_bootstrap_stat_route import table_producer,covered_mounts
        cfg=self.config();table_producer(cfg)
        root=Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot')
        with patch.object(receiver,'DESCRIPTOR_HANDOFF',root):covered_mounts(cfg)
        peak,armed=previous.GetterStageTests().simulate(cfg['stages'],[('preparation_mount_attributes_return',None)],['preparation_prepare_return','preparation_mount_attributes_return','lower_raw','lower_linux'])
        self.assertLessEqual(peak,4)
        self.assertNotIn('lower_linux',dict(armed)['preparation_mount_attributes_return'])
        self.assertNotIn('lower_raw',dict(armed)['preparation_mount_attributes_return'])

    def test_covered_count_failure(self):
        self.test_count_error_real_store_signals_detach(covered='negative')

    def test_covered_count_fill(self):
        self.test_count_error_real_store_signals_detach(covered='positive')

    def test_count_error_four_sites(self):
        from tools.observe_bootstrap_stat_route import table_producer,count_error
        cfg=self.config();table_producer(cfg);count_error(cfg)
        seq=['preparation_table','enum_entry','enum_stub','enum_bound','count_entry','count_linux','count_linux_result','count_linux','count_linux_result','count_result','count_errno_store','count_errno_written','enum_return']
        peak,_=previous.GetterStageTests().simulate(cfg['stages'],[(k,None) for k in seq],['resource_return','volume_producer','preparation_prepare_return','preparation_table'])
        self.assertLessEqual(peak,4)

class Qualification(previous.Qualification):
    def setUp(self):
        super().setUp()
        from unittest.mock import patch
        p=patch("tests.test_lsd_registration_observer.render",render)
        p.start();self.addCleanup(p.stop)

class FileResourceTests(unittest.TestCase):
    def test_property_producer_caller_and_scope_signals(self, raw_failure=False):
        from tools.observe_bootstrap_stat_route import file_resource
        d=Path(tempfile.mkdtemp(prefix='file-resource-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        source=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled;
static void handler(int s){handled++;}
char node[512],selector[128]="getResourceValue:forKey:options:error:";
struct key {long a,b;const char *text;} key={0,0,"NSURLFileResourceIdentifierKey"}, other={0,0,"UnrelatedKey"};
struct attrs {uint16_t count,pad;uint32_t common,vol,dir,file,fork;} masks={5,0,0x80000220,0,0,0,0};
struct state {uint64_t flags;char pad[120];uint64_t word80;char rest[128];} attributes={.flags=0,.word80=123};
int selected_round; char packed[1024],path[128]="/fixture/file";
extern int path_probe(void*,int,char*,long);
extern int attr_probe(char*,void*,void*,long,int);
extern int fileid_create(void*,void*,void*);
extern int registration(void*,void*,void*,void*,long,void*);
volatile long raw_status; int error_cell=2;
__attribute__((noinline)) long open_probe(long nr,long fd,char *p,long flags,long mode,long a,long b){return raw_status?-95:14;}
__attribute__((noinline)) long adapter(long fd,char*p,void*a,void*out,long n,int opts){open_probe(257,-100,p,0x280000,0,0,0);uint32_t *v=out;v[0]=32;v[1]=0x80000200;v[2]=v[3]=v[4]=v[5]=0;v[6]=13;v[7]=99;return raw_status;}
__attribute__((noinline)) void parse_probe(void*a,char*p,void*m,void*b,void*c,void*d){__asm__ volatile("");}
__attribute__((noinline)) int cf_api(void*url,void*k,void**out,void**error){
 if(k==&key){selected_round++;snprintf(path,sizeof(path),"%s",selected_round==1?"/fixture/other":"/fixture/file");}
 path_probe(url,1,path,sizeof(path));attr_probe(path,&masks,packed,32,0);
 parse_probe(0,path,&masks,packed,0,&attributes);
 void *v=0;int made=fileid_create(url,&attributes,&v);*out=v;return raw_status?0:1;
}
__asm__(".text\n.global registration\nregistration: push %rbp\nmov %rsp,%rbp\nsub $48,%rsp\nmov %rdi,-8(%rbp)\nmov %rsi,-16(%rbp)\nmov %rdx,-24(%rbp)\nmov %rcx,-32(%rbp)\nmov %r8,-40(%rbp)\nmov %r9,-48(%rbp)\nlea other(%rip),%rcx\ncall resource\nrepeat_target: mov -8(%rbp),%rdi\nmov -16(%rbp),%rsi\nmov -24(%rbp),%rdx\nmov -32(%rbp),%rcx\nmov -40(%rbp),%r8\nmov -48(%rbp),%r9\ncall resource\n.global target_return\ntarget_return: cmpl $2,selected_round(%rip)\njl repeat_target\nnop\n.global registration_result\nregistration_result: leave\nret\n.global resource\nresource: push %rbp\nmov %rsp,%rbp\npush %rbx\npush %r15\nsub $128,%rsp\nmov %rdx,-0x70(%rbp)\nmov %r9,-0x50(%rbp)\nmov %r8d,%r15d\nmovq $0,-0x58(%rbp)\nmovq $0,-0x60(%rbp)\nmov %rcx,%rsi\nlea -0x58(%rbp),%rdx\nmov %r9,%rcx\n.global cf_call\ncf_call: call cf_api\n.global cf_result\ncf_result: mov %al,%bl\n.global cf_failed_decision\ncf_failed_decision: test %bl,%bl\nje resource_false\n.global value_check\nvalue_check: mov -0x58(%rbp),%rax\ntest %rax,%rax\njne success\n.global error_decision\nerror_decision: cmpq $0,-0x50(%rbp)\nje resource_false\n.global resource_false\nresource_false: xor %eax,%eax\njmp done\nsuccess: mov -0x70(%rbp),%rdx\nmov %rax,(%rdx)\nmov $1,%eax\ndone: add $128,%rsp\npop %r15\npop %rbx\npop %rbp\nret\n.global path_probe\npath_probe: mov $1,%eax\n.global path_result\npath_result: ret\n.global attr_probe\nattr_probe: push %rbp\nmov %rsp,%rbp\npush %rbx\nsub $8,%rsp\nmov %r8,%r9\nmov %rcx,%r8\nmov %rdx,%rcx\nmov %rsi,%rdx\nmov %rdi,%rsi\nmov $-2,%rdi\ncall adapter\ntest %rax,%rax\njns attr_ok\nneg %eax\nmov %rax,%rbx\ncall error_fn\nmov %ebx,(%rax)\nmov $-1,%eax\nattr_ok: nop\n.global attr_result\nattr_result: add $8,%rsp\npop %rbx\npop %rbp\nret\n.global fileid_create\nfileid_create: xor %eax,%eax\ntestb $4,(%rsi)\nje create_end\nmovq $0,(%rdx)\nmov $1,%eax\ncreate_end: ret\nerror_fn: lea error_cell(%rip),%rax\nret\n.global unused_error\nunused_error: ret\n.global cerror_stub\ncerror_stub: ret\n");
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");void *out=0;int value=registration(node,selector,&out,&key,1,0);attr_probe(path,&masks,packed,32,0);printf("handled=%d result=%d out=%p\n",handled,value,out);fflush(stdout);*(volatile int*)0=1;}
'''
        if raw_failure:source=source.replace('volatile long raw_status;','volatile long raw_status=-45;')
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-O0','-g','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        sym={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        cfg=StatRouteTests().config();file_resource(cfg,Path('/mnt/DATA/xsim-linux-cache/bootstrap-covered-mount-repair-receiving-20261030-r5/prepared'))
        mapping=dict(call='registration',resource_entry='resource',returned='registration_result',file_cf_call='cf_call',file_cf_return='cf_result',file_cf_failed_decision='cf_failed_decision',file_creator='fileid_create',preparation_path='path_probe',preparation_path_return='path_result',preparation_attributes='attr_probe',preparation_attributes_return='attr_result',preparation_parse='parse_probe',file_adapter='adapter',file_open='open_probe',lower_cerror='cerror_stub',file_value_check='value_check',file_error_decision='error_decision',file_false='resource_false',file_error_copy='unused_error',file_make_error='unused_error')
        stages=cfg['stages']
        for k,v in stages.items():
            v.pop('image',None)
            if k in mapping:v['vm']=sym[mapping[k]]
        stages['file_cf_call']['next_address']=str(sym['cf_api'])
        stages['file_cf_call']['capture']['binding']=str(sym['cf_api'])
        stages['file_cf_call']['capture']['stub']='opaque(rip,5)'
        stages['returned']['finish']=False
        stages['returned']['static_add']=['fault_anchor']
        stages['fault_anchor']=dict(vm=sym['main'],capture={})
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['call','resource_entry'],stages=stages,file_resource=True,file_resource_caller_vm=sym['target_return'],file_resource_target_path='/fixture/file',release_path=str(d/'go'),helper_directory=str(HELPER.parent),max_events=1024)
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            p=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(p.stdout);(d/'gdb.stderr').write_text(p.stderr)
            self.assertEqual(p.returncode,0,p.stderr)
            r=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(r['error'],p.stdout+p.stderr);self.assertEqual(r['outcome'],'fault');self.assertEqual(len(r['traps']),1)
            rows={x['kind']:x for x in r['events']};kinds=[x['kind'] for x in r['events']]
            self.assertEqual(kinds.count('file_cf_backend'),2);self.assertEqual(kinds.count('resource_entry'),2);self.assertEqual(kinds.count('file_adapter'),2);self.assertEqual(kinds.count('file_open'),2)
            self.assertEqual(rows['file_creator']['flags'] & 4,0);self.assertEqual(rows['file_creator']['input_word_80'],123)
            self.assertEqual(rows['file_creator_return']['result_bool'],0)
            self.assertEqual(rows['file_cf_return']['result_bool'],0 if raw_failure else 1);self.assertEqual(rows['file_cf_return']['value']['address'],0)
            if not raw_failure:self.assertEqual(rows['file_error_decision']['error_out'],0)
            self.assertEqual(rows['file_cf_failed_decision']['branch_bool'],0 if raw_failure else 1)
            self.assertEqual(rows['resource_return']['result_bool'],0);self.assertEqual(rows['resource_return']['entry_event']['error_out'],0)
            request=rows['preparation_attributes_return']['response']['request'];raw=bytes.fromhex(rows['preparation_attributes_return']['response']['buffer_after']['bytes'])
            self.assertEqual(request['attributes']['common'],0x80000220);self.assertEqual(int.from_bytes(raw[4:8],'little'),0x80000200)
            self.assertEqual(rows['file_open_return']['signed_result'],-95 if raw_failure else 14)
            self.assertEqual(rows['file_adapter_return']['signed_result'],-45 if raw_failure else 0);self.assertNotIn('file_make_error',rows)
            if raw_failure:
                self.assertEqual(rows['file_errno_store']['value'],45)
                self.assertEqual(rows['file_errno_written']['after']['bytes'],'2d000000')
                self.assertEqual(rows['preparation_attributes_return']['response']['raw_result_signed64'],4294967295)
                self.assertEqual(rows['preparation_attributes_return']['public_signed32'],-1)
            else:self.assertNotIn('file_errno_store',rows)
            self.assertTrue(r['detach']);self.assertIn('handled=2 result=0',child.communicate(timeout=5)[0])
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_real_errno_storage_path(self):
        self.test_property_producer_caller_and_scope_signals(raw_failure=True)


class RegistrationOriginTests(unittest.TestCase):
    def test_composed_budget_and_scope_retirement(self):
        from tools.observe_bootstrap_stat_route import registration_origin
        cfg=StatRouteTests().config();registration_origin(cfg);s=cfg['stages']
        # The renderer's observed short conditional chooses one actual successor.
        s['reg_compare_return'].update(static_add=[],add=['reg_compare_taken'])
        common=['call','resource_entry','reg_path','reg_path_return','resource_return','reg_compare_false','reg_compare_finish','reg_compare_return','reg_compare_taken']
        tail=['reg_cleanup','reg_final_move','reg_final_written','returned']
        for middle in [['reg_direct','reg_direct_written'],['reg_convert','reg_domain_return','reg_code_return','reg_convert_return','reg_status_written']]:
            stage=copy.deepcopy(s)
            stage['reg_convert_return'].update(add=['reg_status_written'],static_add=['reg_cleanup','reg_direct'])
            peak,armed=previous.GetterStageTests().simulate(stage,[(k,None) for k in common+middle+tail],['call'])
            self.assertEqual(peak,4)
            for _,roles in armed[armed.index(next(x for x in armed if x[0]=='reg_cleanup')):]:
                self.assertFalse(set(roles)&{'resource_entry','resource_return','reg_path','reg_path_return','reg_compare_false','reg_compare_finish','reg_compare_return','reg_compare_taken','reg_convert'})

    def fixture(self,mode):
        from tools.observe_bootstrap_stat_route import registration_origin
        d=Path(tempfile.mkdtemp(prefix='registration-origin-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        source=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled; void handler(int s){handled++;}
char context[256],node[512],selector[]="getResourceValue:forKey:options:error:",path[128]="/private/preboot",error[256];
struct key {long a,b;char *s;} key={0,0,"NSURLFileResourceIdentifierKey"};
long code=-10817; int mode=MODE,nonfatal; void *out;
struct key domain={0,0,"fixture.status.domain"};
extern int invoke(void*,void*,void*,long,void*,void*);
__attribute__((noinline)) void *domain_fn(void *e){return &domain;}
__attribute__((noinline)) long code_fn(void *e){return code;}
__asm__(".text\n.global invoke\ninvoke: push %rbp\nmov %rsp,%rbp\nsub $16,%rsp\n.global invoke_call\ninvoke_call: call registration\n.global invoke_return\ninvoke_return: leave\nret\n.global registration\nregistration: push %rbp\nmov %rsp,%rbp\npush %r15\nsub $136,%rsp\nmov %rdi,-0x70(%rbp)\nmovq $0,-0x78(%rbp)\ncall comparison\n.global comparison_return\ncomparison_return: test %al,%al\nje comparison_nonfatal\nmovl $2,nonfatal(%rip)\n.global comparison_nonfatal\ncomparison_nonfatal: movl $1,nonfatal(%rip)\ncmpl $0,mode(%rip)\nje direct_error\nlea error(%rip),%rdi\ncall convert_api\n.global convert_result\nconvert_result: mov %eax,%r15d\ncmpl $2,mode(%rip)\nje direct_error\njmp cleanup\n.global direct_error\ndirect_error: mov $-10817,%r15d\n.global direct_written\ndirect_written: nop\n.global cleanup\ncleanup: nop\n.global final_move\nfinal_move: mov %r15d,%eax\n.global final_written\nfinal_written: add $136,%rsp\npop %r15\npop %rbp\nret\n.global comparison\ncomparison: push %rbp\nmov %rsp,%rbp\npush %r13\nsub $72,%rsp\nlea node(%rip),%rdi\nlea selector(%rip),%rsi\nlea out(%rip),%rdx\nlea key(%rip),%rcx\nmov $1,%r8\nxor %r9,%r9\ncall resource\n.global property_return\nproperty_return: test %al,%al\nje compare_false\nmov $1,%r13\njmp compare_finish\n.global compare_false\ncompare_false: xor %r13d,%r13d\n.global compare_finish\ncompare_finish: mov %r13d,%eax\nadd $72,%rsp\npop %r13\npop %rbp\nret\n.global resource\nresource: push %rbp\nmov %rsp,%rbp\nlea path(%rip),%rdx\nmov $128,%rcx\n.global path_call\npath_call: call path_api\n.global path_result\npath_result: xor %eax,%eax\nleave\nret\npath_api: mov $1,%eax\nret\n.global convert_api\nconvert_api: push %rbp\nmov %rsp,%rbp\ncall domain_fn\n.global domain_result\ndomain_result: lea error(%rip),%rdi\ncall code_fn\n.global code_result\ncode_result: leave\nret\n.global find_result\nfind_result: nop\nret\n");
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");if(mode==2)code=-17;int v=invoke(context,node,0,1,0,0);printf("handled=%d result=%d nonfatal=%d\n",handled,v,nonfatal);fflush(stdout);*(volatile int*)0=1;}
'''
        (d/'fixture.c').write_text(source.replace('MODE',str(mode)))
        subprocess.run(['cc','-static','-O0','-g','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        sym={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        cfg=StatRouteTests().config();registration_origin(cfg);s=cfg['stages']
        mapping=dict(call='invoke_call',returned='invoke_return',resource_entry='resource',reg_path='path_call',reg_path_return='path_result',reg_compare_false='compare_false',reg_compare_finish='compare_finish',reg_convert='convert_api',reg_domain_return='domain_result',reg_code_return='code_result',reg_direct='direct_error',reg_direct_written='direct_written',reg_cleanup='cleanup',reg_final_move='final_move',reg_final_written='final_written',reg_find_return='find_result')
        for name,spec in s.items():
            spec.pop('image',None)
            if name in mapping:spec['vm']=sym[mapping[name]]
        s['reg_compare_false']['capture']['value']='opaque(0)'
        s['reg_direct']['capture']['database']='opaque(0)'
        s['reg_find_return']['capture'].pop('unit');s['reg_find_return']['capture'].pop('data')
        # Keep the actual run alive through RT, trap and fault after observation.
        s['returned']['finish']=False;s['returned']['static_add']=['fault_anchor']
        s['fault_anchor']=dict(vm=sym['main'],capture={})
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=cfg['initial'],stages=s,registration_origin=True,registration_resource_caller_vm=sym['property_return'],registration_status_callers=[sym['convert_result']],release_path=str(d/'go'),helper_directory=str(HELPER.parent),max_events=1024)
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            p=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(p.stdout);(d/'gdb.stderr').write_text(p.stderr)
            self.assertEqual(p.returncode,0,p.stderr)
            r=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(r['error'],p.stdout+p.stderr);self.assertEqual(r['outcome'],'fault');self.assertEqual(len(r['traps']),1);self.assertTrue(r['detach'])
            rows={e['kind']:e for e in r['events']}
            self.assertEqual(rows['resource_return']['path'],'/private/preboot');self.assertEqual(rows['resource_return']['result_bool'],0)
            self.assertEqual(rows['reg_compare_return']['result_bool'],0)
            self.assertEqual(rows['reg_compare_taken']['registers']['rip'],sym['comparison_nonfatal'])
            self.assertEqual(rows['returned']['status'],-10817);self.assertTrue(rows['reg_cleanup']['frame_matches'])
            self.assertEqual(rows['reg_final_written']['status'],-10817)
            if mode:
                self.assertEqual(rows['reg_convert_return']['status'],-17 if mode==2 else -10817)
                if mode==1:self.assertEqual(rows['reg_status_written']['status'],-10817)
                else:self.assertNotIn('reg_status_written',rows)
            if mode!=1:self.assertEqual(rows['reg_direct_written']['status'],-10817)
            else:self.assertNotIn('reg_direct',rows)
            if mode==2:self.assertNotEqual(rows['reg_convert_return']['status'],rows['returned']['status'])
            self.assertIn('handled=2 result=-10817 nonfatal=1',child.communicate(timeout=5)[0])
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_direct_origin_and_nonfatal_property(self):self.fixture(0)
    def test_actual_error_conversion_and_copy(self):self.fixture(1)
    def test_unrelated_conversion_is_not_outer_origin(self):self.fixture(2)

class RegistrationProducerTests(unittest.TestCase):
    def test_composed_four_sites_and_retirement(self):
        from tools.observe_bootstrap_stat_route import registration_producer
        cfg=StatRouteTests().config();registration_producer(cfg);s=cfg['stages']
        seq=['call','p_call','p_entry','p_directory_call','p_dispatch_call','p_server_call','p_server_operation','p_server_operation_return','p_operation_return','p_dispatch_return','p_directory_return','p_test','p_failure','p_create','p_created','p_store','p_stored','p_return','p_consume','p_converted','p_status_written','reg_cleanup','reg_final_move','reg_final_written','returned']
        peak,armed=previous.GetterStageTests().simulate(s,[(k,None) for k in seq],['call'])
        self.assertEqual(peak,4)
        after=dict(armed)['reg_cleanup'];self.assertFalse(any(k.startswith('p_') for k in after))

    def fixture(self,mode):
        from tools.observe_bootstrap_stat_route import registration_producer
        d=Path(tempfile.mkdtemp(prefix='registration-producer-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        c=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled;void handler(int s){handled++;}
char context[256],node[512],info[512],unrelated[256],nested_slot[8];
char function[]="selected_bundle",other_function[]="unrelated",source_file[]="fixture.c";
struct domain {long a,b;char *text;} domain={0,0,"FixtureStatusDomain"};
char error_objects[16][256];int created_count,depth,mode=MODE;
void *creator(void*d,long code,void*u,char*f,char*s,long line){char *p=error_objects[created_count++%16];*(long*)(p+16)=code;return p;}
long operation(void*a,void*b,void*c,void*d,void*e,void*f){return -10817;}
int convert_api(void*e){return -10817;}
extern int invoke(void*,void*,void*,void*,void*,void*);
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");int value=invoke(context,node,0,0,0,0);printf("handled=%d result=%d creators=%d\n",handled,value,created_count);fflush(stdout);*(volatile int*)0=1;}
'''
        asm=r'''.text
.global invoke,invoke_call,invoke_return,outer_registration
invoke: push %rbp
mov %rsp,%rbp
sub $16,%rsp
invoke_call: call outer_registration
invoke_return: leave
ret
outer_registration: push %rbp
mov %rsp,%rbp
push %r15
push %rbx
sub $256,%rsp
movq $0,-224(%rbp)
movq $0,-120(%rbp)
lea context(%rip),%rdi
mov $4,%rsi
lea node(%rip),%rdx
mov %rdx,%rcx
mov $1,%r8
xor %r9,%r9
movq $0,(%rsp)
movq $0,8(%rsp)
movq $0,16(%rsp)
lea -224(%rbp),%rax
mov %rax,24(%rsp)
.global bundle_call,bundle_return,consume,converted,status_written,cleanup,final_move,final_written
bundle_call: call bundle
bundle_return: mov %eax,%ebx
mov -224(%rbp),%rdi
cmpl $1,mode(%rip)
jne consume
lea unrelated(%rip),%rdi
consume: call convert_api
converted: mov %eax,%r15d
status_written: nop
cleanup: nop
final_move: mov %r15d,%eax
final_written: add $256,%rsp
pop %rbx
pop %r15
pop %rbp
ret
.global bundle
bundle: push %rbp
mov %rsp,%rbp
push %rbx
sub $136,%rsp
cmpl $0,depth(%rip)
jne no_nested
movl $1,depth(%rip)
lea nested_slot(%rip),%rax
mov %rax,24(%rsp)
call bundle
no_nested:
lea domain(%rip),%rdi
mov $-10817,%rsi
xor %rdx,%rdx
lea other_function(%rip),%rcx
lea source_file(%rip),%r8
mov $99,%r9
call creator
lea context(%rip),%rdi
lea node(%rip),%rsi
mov %rsi,%rdx
lea info(%rip),%rcx
xor %r8,%r8
xor %r9,%r9
.global directory_call,directory_return,failure_test,failure_branch,success_branch,create_call,created_result,store,stored
 directory_call: call directory
 directory_return: mov %eax,%ebx
 failure_test: test %ebx,%ebx
je success_branch
 failure_branch: nop
lea domain(%rip),%rdi
movslq %ebx,%rsi
xor %rdx,%rdx
lea function(%rip),%rcx
lea source_file(%rip),%r8
mov $2246,%r9
 create_call: call creator
 created_result: mov %rax,%rbx
cmpl $2,mode(%rip)
jne good_store
lea unrelated(%rip),%rbx
good_store: mov 40(%rbp),%rax
 store: mov %rbx,(%rax)
 stored: xor %eax,%eax
jmp bundle_done
 success_branch: mov $1,%eax
bundle_done: add $136,%rsp
pop %rbx
pop %rbp
ret
.global directory,dispatch_call,dispatch_return
 directory: push %rbp
mov %rsp,%rbp
sub $16,%rsp
 dispatch_call: call dispatch
 dispatch_return: leave
ret
.global dispatch,server_call,operation_return,client_call
 dispatch: push %rbp
mov %rsp,%rbp
sub $16,%rsp
 server_call: call server
 operation_return: leave
ret
 client_call: call server
ret
.global server,server_operation,server_operation_return
 server: push %rbp
mov %rsp,%rbp
sub $16,%rsp
lea context(%rip),%rdi
lea info(%rip),%rsi
xor %rcx,%rcx
 server_operation: call operation
 server_operation_return: leave
ret
.section .note.GNU-stack,"",@progbits
'''
        (d/'fixture.c').write_text(c.replace('MODE',str(mode)));(d/'fixture.S').write_text(asm)
        subprocess.run(['cc','-static','-O0','-g','-o',str(d/'fixture'),str(d/'fixture.c'),str(d/'fixture.S')],check=True,capture_output=True)
        sym={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        cfg=StatRouteTests().config();registration_producer(cfg);s=cfg['stages']
        mapping=dict(call='invoke_call',returned='invoke_return',p_call='bundle_call',p_entry='bundle',p_return='bundle_return',p_directory_call='directory_call',p_directory_return='directory_return',p_dispatch_call='dispatch_call',p_dispatch_return='dispatch_return',p_server_call='server_call',p_client_call='client_call',p_server_operation='server_operation',p_test='failure_test',p_failure='failure_branch',p_success='success_branch',p_create='creator',p_consume='consume',reg_cleanup='cleanup',reg_final_move='final_move',reg_final_written='final_written')
        for k,v in s.items():
            v.pop('image',None)
            if k in mapping:v['vm']=sym[mapping[k]]
        s['p_create']['capture']['store_vm']=str(sym['store'])
        s['returned']['finish']=False;s['returned']['static_add']=['fault_anchor'];s['fault_anchor']=dict(vm=sym['main'],capture={})
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['call'],stages=s,registration_producer=True,producer_stores={str(sym['created_result']):sym['store']},release_path=str(d/'go'),helper_directory=str(HELPER.parent),max_events=1024)
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            p=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(p.stdout);(d/'gdb.stderr').write_text(p.stderr)
            self.assertEqual(p.returncode,0,p.stderr)
            r=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertTrue(r['detach']);self.assertEqual(len(r['traps']),1)
            rows={x['kind']:x for x in r['events']}
            self.assertEqual(sum(e['kind']=='p_create' for e in r['events']),1) # Nested frame and unrelated callsite refused.
            if mode:
                self.assertEqual(r['outcome'],'observer-error');self.assertIn('refus',r['error'])
                self.assertNotIn('p_consume',rows)
                if mode==2:self.assertNotIn('p_store',rows)
            else:
                self.assertIsNone(r['error'],p.stdout+p.stderr);self.assertEqual(r['outcome'],'fault')
                self.assertEqual(rows['p_server_operation_return']['status'],-10817)
                self.assertEqual(rows['p_failure']['status'],rows['p_create']['code'])
                value=rows['p_created']['object']['address']
                self.assertEqual(rows['p_stored']['object'],value);self.assertEqual(rows['p_return']['object']['address'],value)
                self.assertTrue(rows['p_consume']['same_object']);self.assertEqual(rows['p_consume']['error']['address'],value)
                self.assertEqual(rows['p_return']['result_bool'],0);self.assertEqual(rows['returned']['status'],-10817)
            stdout=child.communicate(timeout=5)[0];self.assertIn('handled=2 result=-10817 creators=4',stdout)
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_creator_store_consumer_nested_scope_and_signals(self):self.fixture(0)
    def test_unrelated_error_consumer_refused_and_detached(self):self.fixture(1)
    def test_wrong_store_object_refused_and_detached(self):self.fixture(2)

class RegistrationDataTests(unittest.TestCase):
    def test_composed_watch_creator_validation_budget(self):
        from tools.observe_bootstrap_stat_route import registration_data
        cfg=StatRouteTests().config();registration_data(cfg);s=cfg['stages']
        seq=['call','d_bundle_call','d_data_call','d_data_entry','d_action','d_node_call','d_node_return','d_predicate_call','d_predicate_return','d_node_false','d_data_return','d_operation','d_validation','d_reject','d_operation_return']
        dynamic={'d_bundle_call':None,'d_action':'d_node_call','d_node_return':'d_predicate_call','d_predicate_return':'d_node_false'}
        peak,armed=previous.GetterStageTests().simulate(s,[(k,dynamic.get(k)) for k in seq],['call'])
        self.assertLessEqual(peak,4)
        self.assertNotIn('d_error_write',dict(armed)['d_data_return'])
        inner=['call','d_bundle_call','d_data_call','d_data_entry','d_action','d_node_call','d_node_return','d_predicate_call','d_predicate_return','d_url_call','b_entry','b_check_call','b_check_return','b_url_call','b_url_return','b_create_call','b_create_return','b_create_nil','d_url_return','d_node_false','d_data_return','d_operation','d_validation','d_reject','d_operation_return']
        dynamic.update({'d_predicate_return':'d_url_call','b_check_return':'b_url_call','b_create_return':'b_create_nil','d_url_return':'d_node_false'})
        peak,armed=previous.GetterStageTests().simulate(s,[(k,dynamic.get(k)) for k in inner],['call'])
        self.assertEqual(peak,4)
        self.assertEqual(dict(armed)['b_create_nil'],['d_data_return','d_error_write','d_url_return'])
        self.assertFalse([k for k in dict(armed)['d_url_return'] if k.startswith('b_')])
        early=inner[:13]+['b_check_false','d_url_return','d_node_false']
        dynamic['b_check_return']='b_check_false'
        peak,armed=previous.GetterStageTests().simulate(s,[(k,dynamic.get(k)) for k in early],['call'])
        self.assertLessEqual(peak,4)

    def fixture(self,mode,access_mode=None,canonical_mode=None,mixed=False,abi=None,fixture_capture=None,fixture_source=None):
        from tools.observe_bootstrap_stat_route import registration_data
        d=Path(tempfile.mkdtemp(prefix='registration-data-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        c=r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled;void handler(int s){handled++;}
char context[256],info[512],node[512],url[256],dictionary[256],other_data[256],other_error[256],nested_slot[8],bundle_object[256];
struct constant_string{void*isa;long info;const char*chars;long length;} domain={0,0,"FixtureDomain",13};
struct error_object{void*isa;long reserved;long code;void*domain;void*info;char pad[216];} earlier={0,0,256,&domain,0};
char init_selector[]="initWithURL:flags:error:",predicate_selector[]="isDirectory",url_selector[]="copyCFBundleWithError:",check_selector[]="isBundle",node_url_selector[]="URL";
int mode=MODE,depth,nested;
void *node_init(void*a,void*b,void*c,long f,void*e){return mode==4?0:node;}
int predicate(void*a,void*b){return mode!=0;}
extern void *copy_bundle(void*,void*,void*);
int bundle_check(void*a,void*b,long x){if(!nested){nested=1;copy_bundle(node,url_selector,0);}return mode!=6;}
void *node_url(void*a,void*b){return url;}
void *create_unique(void*allocator,void*u){return mode==1?bundle_object:0;}
void *directory_data(void*a,void*b,void*c,void*d,void*e,void*f){return dictionary;}
long type_id(void*a){return 0x42;}
extern int invoke(void*,void*,void*,void*,void*,void*);
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");int v=invoke(context,info,0,0,0,0);printf("handled=%d result=%d\n",handled,v);fflush(stdout);*(volatile int*)0=1;}
'''
        asm=r'''.data
node_imp: .quad node_init
predicate_imp: .quad predicate
url_imp: .quad copy_bundle
check_imp: .quad bundle_check
node_url_imp: .quad node_url
.text
.global invoke,invoke_call,invoke_return
invoke: push %rbp
mov %rsp,%rbp
sub $16,%rsp
invoke_call: call outer
invoke_return: leave
ret
outer: push %rbp
mov %rsp,%rbp
sub $256,%rsp
movq $0,-224(%rbp)
lea -224(%rbp),%rax
mov %rax,24(%rsp)
.global bundle_call
bundle_call: call bundle
leave
ret
bundle: push %rbp
mov %rsp,%rbp
sub $64,%rsp
cmpl $0,depth(%rip)
jne after_nested
movl $1,depth(%rip)
lea nested_slot(%rip),%rax
mov %rax,24(%rsp)
call bundle
after_nested:
lea other_error(%rip),%rax
mov %rax,nested_slot(%rip)
mov 40(%rbp),%rdx
lea earlier(%rip),%rax
mov %rax,(%rdx)
.global earlier_after
earlier_after: call directory
leave
ret
directory: push %rbp
mov %rsp,%rbp
sub $16,%rsp
call dispatch
leave
ret
dispatch: push %rbp
mov %rsp,%rbp
sub $16,%rsp
call server_create
leave
ret
server_create: push %rbp
mov %rsp,%rbp
push %rbx
sub $24,%rsp
lea context(%rip),%rdi
lea info(%rip),%rsi
lea url(%rip),%rdx
xor %rcx,%rcx
xor %r8,%r8
.global data_call,data_result,operation_call,operation_result
data_call: call create_data
data_result: mov %rax,%rbx
lea context(%rip),%rdi
lea info(%rip),%rsi
lea node(%rip),%rdx
mov %rbx,%rcx
cmpl $2,mode(%rip)
jne good_argument
lea other_data(%rip),%rcx
good_argument: xor %r8,%r8
xor %r9,%r9
operation_call: call item_operation
operation_result: add $24,%rsp
pop %rbx
pop %rbp
ret
.global data_entry,action,node_call,node_result,node_nil,predicate_call,predicate_result,node_false,url_call,url_result,dir_call,dir_result,other_action,input_nil
create_data:
data_entry: push %rbp
mov %rsp,%rbp
push %r14
sub $152,%rsp
lea node(%rip),%rax
mov %rax,-120(%rbp)
mov $203,%eax
action: nop
lea node(%rip),%rdi
lea init_selector(%rip),%rsi
lea url(%rip),%rdx
mov $48,%rcx
xor %r8,%r8
node_call: call *node_imp(%rip)
node_result: test %rax,%rax
je node_nil
mov %rax,%rdi
lea predicate_selector(%rip),%rsi
predicate_call: call *predicate_imp(%rip)
predicate_result: test %al,%al
je node_false
lea node(%rip),%rdi
lea url_selector(%rip),%rsi
xor %rdx,%rdx
url_call: call *url_imp(%rip)
url_result: test %rax,%rax
je node_false
dir_call: call directory_data
dir_result: mov %rax,%r14
jmp data_done
node_nil: xor %r14d,%r14d
jmp data_done
node_false: xor %r14d,%r14d
jmp data_done
other_action: xor %r14d,%r14d
jmp data_done
input_nil: xor %r14d,%r14d
data_done: mov %r14,%rax
add $152,%rsp
pop %r14
pop %rbp
ret
.global copy_bundle,bundle_entry,check_call,check_false,url_get_call,create_call,create_nil
copy_bundle:
bundle_entry: push %rbp
mov %rsp,%rbp
push %rbx
push %r12
push %r14
sub $8,%rsp
mov %rdx,%rbx
mov %rdi,%r12
lea check_selector(%rip),%rsi
xor %edx,%edx
check_call: call *check_imp(%rip)
test %al,%al
je check_false
mov %r12,%rdi
lea node_url_selector(%rip),%rsi
url_get_call: call *node_url_imp(%rip)
mov %rax,%r12
xor %edi,%edi
mov %r12,%rsi
create_call: call create_unique
mov %rax,%r14
test %r14,%r14
je create_nil
jmp bundle_done
check_false: xor %r14d,%r14d
jmp bundle_done
create_nil: xor %r14d,%r14d
bundle_done: mov %r14,%rax
add $8,%rsp
pop %r14
pop %r12
pop %rbx
pop %rbp
ret
item_operation: push %rbp
mov %rsp,%rbp
sub $16,%rsp
call validation
leave
ret
validation: push %rbp
mov %rsp,%rbp
push %r15
push %r14
sub $208,%rsp
mov %rcx,-184(%rbp)
lea context(%rip),%r14
mov %r14,%rax
mov $-10817,%r15d
.global validation_test,reject,nonnull,type_call,type_test,accept,early_reject
validation_test: cmpq $0,-184(%rbp)
je reject
nonnull: test %rax,%rax
je reject
mov -184(%rbp),%rdi
mov $0x42,%r14
type_call: call type_id
type_test: cmp %rax,%r14
jne reject
accept: xor %r15d,%r15d
jmp validation_done
early_reject: nop
reject: nop
validation_done: mov %r15d,%eax
add $208,%rsp
pop %r14
pop %r15
pop %rbp
ret
.section .note.GNU-stack,"",@progbits
'''
        if access_mode is not None:
            c += '\nchar access_path[]="/fixture/selected",operation[]="file-read-data",key_chars[]="NSURLCanonicalPathKey"; struct constant_string access_key={0,0,key_chars,21}; char token[32]; int access_mode='+str(access_mode)+';\n'+ACCESS_C
            asm=asm.replace('check_imp: .quad bundle_check','check_imp: .quad access_read')
            asm += ACCESS_ASM
        if canonical_mode is not None:
            c += '\nint canonical_mode='+str(canonical_mode)+'; unsigned char canonical_attrs[256], canonical_masks[24]={5,0,0,0,0,0,0,136}; unsigned char canonical_output[128]; int canonical_errno=2;\n'
            start=asm.index('access_cf:');end=asm.index('access_real:',start)
            asm=asm[:start]+CANONICAL_ASM+asm[end:]
            c += '\nvoid *early_slot;\n'
            asm=asm.replace('earlier_after: call directory', 'earlier_after: push %rbx\npush %r12\npush %r14\npush %r15\nlea url(%rip),%rdi\nlea access_key(%rip),%rsi\nlea early_slot(%rip),%rdx\nxor %ecx,%ecx\ncall access_cf\npop %r15\npop %r14\npop %r12\npop %rbx\ncall directory')
            if mixed:
                asm=asm.replace('c_guard_fullpath: test $0x77fffff5,%ebx\njne c_guard_reject', 'xor %edx,%edx\nxor %esi,%esi\ncmp $0x08000000,%ebx\nje mixed_valid\nmov $1,%edx\nmov $1,%esi\nmixed_valid:\nc_guard_fullpath: test %sil,%dl\njne c_guard_reject')
        if fixture_source is not None:c,asm=fixture_source(c,asm)
        (d/'fixture.c').write_text(c.replace('MODE',str(mode)));(d/'fixture.S').write_text(asm)
        subprocess.run(['cc','-static','-O0','-g','-o',str(d/'fixture'),str(d/'fixture.c'),str(d/'fixture.S')],check=True,capture_output=True)
        sym={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        cfg=StatRouteTests().config();registration_data(cfg);s=cfg['stages']
        mapping=dict(call='invoke_call',d_bundle_call='bundle_call',d_data_call='data_call',d_data_entry='data_entry',d_action='action',d_other_action='other_action',d_input_nil='input_nil',d_node_call='node_call',d_node_nil='node_nil',d_predicate_call='predicate_call',d_node_false='node_false',d_url_call='url_call',d_dir_call='dir_call',d_data_return='data_result',d_operation='operation_call',d_operation_return='operation_result',d_validation='validation_test',d_reject='reject',d_nonnull='nonnull',d_type_call='type_call',d_type_test='type_test',d_accept='accept',d_early_reject='early_reject',b_entry='bundle_entry',b_check_call='check_call',b_check_false='check_false',b_url_call='url_get_call',b_create_call='create_call',b_create_nil='create_nil')
        for name,spec in s.items():
            spec.pop('image',None)
            if name in mapping:spec['vm']=sym[mapping[name]]
        if access_mode is not None:
            from tools.observe_bootstrap_stat_route import bundle_access_condition
            cfg=StatRouteTests().config();bundle_access_condition(cfg);s=cfg['stages']
            for name,spec in s.items():
                spec.pop('image',None)
                if name in mapping:spec['vm']=sym[mapping[name]]
                elif name.startswith('a_') and spec.get('vm'):spec['vm']=sym[name]
            if canonical_mode is not None:
                from tools.observe_bootstrap_stat_route import canonical_receiving
                root='bootstrap-mixed-fullpath-repair-receiving-20261030-r12' if mixed else 'bootstrap-canonical-resource-receiving-20261030-r11'
                cfg=StatRouteTests().config();canonical_receiving(cfg,Path('/mnt/DATA/xsim-linux-cache')/root/'prepared',mixed=mixed);s=cfg['stages']
                for name,spec in s.items():
                    spec.pop('image',None)
                    if name in mapping:spec['vm']=sym[mapping[name]]
                    elif name=='e_cf':spec['vm']=sym['access_cf']
                    elif name=='e_public_return':spec['vm']=sym['c_attributes_return']
                    elif name.startswith('e_') and spec.get('vm'):spec['vm']=sym['c_'+name[2:]]
                    elif name.startswith(('a_','c_')) and spec.get('vm'):spec['vm']=sym[name]
                # Preserve the 5-byte fixture call; original is its authenticated 6-byte indirect call.
                s['a_resource_result']['next_address']=str(sym['check_call']+6)
            s['a_resource']['next_address']=str(sym['access_cf'])
        if mode==3:s['d_bundle_call']['next_address']='word(rsp+24)+8'
        s['d_operation_return']['finish']=False;s['d_operation_return']['static_add']=['fault_anchor'];s['fault_anchor']=dict(vm=sym['main'],capture={})
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['call'],stages=s,registration_data=True,release_path=str(d/'go'),helper_directory=str(HELPER.parent),max_events=1024)
        if access_mode is not None:
            config.update(bundle_access_condition=True,access_read_call_size=5)
            # Same roles/selectors/receivers as production; only selref addresses move.
            table=copy.deepcopy(cfg['access_return_abi'])
            for item in table.values():item['selref']=sym['fsr_selref' if item['selector']=='fileSystemRepresentation' else 'length_selref']
            if abi=='name':table['a_path_probe']['selref']=sym['count_selref']
            if abi=='unreadable':table['a_path_probe']['selref']=0x10
            if abi=='inherited':s['a_path_probe']['capture']=dict(path='string(rax)')
            config['access_return_abi']=table
        if canonical_mode is not None:
            config.update(canonical_receiving=True,early_fixture_url=sym['url'])
            if canonical_mode==2:s['c_adapter']['vm']=0xdeadbeef
            s['c_registration_result']['finish']=False
        if fixture_capture is not None:return fixture_capture(d,sym,config)
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            p=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(p.stdout);(d/'gdb.stderr').write_text(p.stderr)
            self.assertEqual(p.returncode,0,p.stderr)
            r=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in p.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertTrue(r['detach']);self.assertEqual(len(r['traps']),1)
            rows={e['kind']:e for e in r['events']}
            if abi:
                self.assertEqual(r['outcome'],'observer-error',r)
                expected={'selector':'r13 is not the length selector','receiver':'path probe receiver identity refusal','name':"selector 'count'",'unreadable':'unreadable selector','inherited':'Cannot access memory at address 0xbf'}[abi]
                self.assertIn(expected,r['error'])
                self.assertIn('a_resource_result',rows);self.assertEqual(rows['a_cf_return']['result_bool'],1)
                self.assertNotIn('a_path_probe',rows);self.assertNotIn('a_real_call',rows);self.assertNotIn('d_operation',rows)
            elif mode in (2,3) or canonical_mode==2:
                self.assertEqual(r['outcome'],'observer-error');self.assertTrue('refus' in r['error'] or 'mapping' in r['error'])
                self.assertNotIn('d_operation',rows)
            else:
                self.assertIsNone(r['error'],p.stdout+p.stderr);self.assertEqual(r['outcome'],'fault')
                self.assertEqual(sum(e['kind']=='d_data_call' for e in r['events']),1)
                self.assertEqual(sum(e['kind']=='d_error_write' for e in r['events']),1)
                self.assertEqual(rows['d_error_write']['object']['address'],sym['earlier'])
                self.assertEqual(rows['d_error_write']['registers']['rip'],sym['earlier_after'])
                self.assertEqual(rows['d_data_return']['error_object']['address'],sym['earlier'])
                self.assertEqual(bytes.fromhex(rows['d_error_write']['domain_chars']['bytes'])[:14],b'FixtureDomain\0')
                self.assertEqual(rows['d_error_write']['domain_object']['address'],sym['domain'])
                for kind in ('b_entry','b_check_call','b_check_return','b_url_call','b_url_return','b_create_call','b_create_return','b_create_nil','b_check_false'):
                    self.assertLessEqual(sum(e['kind']==kind for e in r['events']),1,kind)
                if canonical_mode is not None:
                    self.assertEqual(rows['e_adapter_return']['result'],-45 if canonical_mode==0 else 0)
                    self.assertEqual(rows['e_cf']['key_text'],'NSURLCanonicalPathKey')
                    self.assertEqual(rows['e_cf_return']['result_bool'],int(canonical_mode!=0))
                    self.assertEqual(rows['c_adapter_return']['result'],-45 if canonical_mode==0 else 0)
                    self.assertEqual(rows['c_attributes_return']['public_result'],-1 if canonical_mode==0 else 0)
                    self.assertEqual(rows['c_adapter']['request']['path'],'/fixture/selected')
                    self.assertEqual(rows['c_adapter']['request']['options'],0x25)
                    if canonical_mode==0:
                        self.assertEqual(bytes.fromhex(rows['c_errno_written']['after']['bytes']),b'\x2d\x00\x00\x00')
                        self.assertTrue(rows['c_adapter_return']['response']['buffer_unchanged'])
                    else:
                        self.assertFalse(rows['c_adapter_return']['response']['buffer_unchanged'])
                        self.assertEqual(rows['c_adapter_return']['response']['buffer_after']['bytes'],rows['c_attributes_return']['response']['buffer_after']['bytes'])
                        self.assertEqual(rows['c_creator_return']['result_bool'],1)
                        self.assertIn('a_lower_result',rows)
                    self.assertIn('c_registration_result',rows)
                if access_mode is not None:
                    self.assertEqual(rows['a_wrapper']['token'],0)
                    if access_mode!=11:self.assertEqual(rows['a_wrapper_token']['own_token'],0 if access_mode==1 else sym['token'])
                    if access_mode in (1,11):
                        self.assertIn('a_wrapper_false',rows);self.assertNotIn('a_entry',rows)
                    else:
                        self.assertEqual(rows['a_entry']['token'],0 if access_mode in (9,10) else sym['token'])
                        if access_mode in (9,10):self.assertEqual(rows['a_token']['own_token'],0 if access_mode==9 else sym['token'])
                        deciding={0:'a_false',2:'a_false_resource',3:'a_false_resource',4:'a_false_real',5:'a_false_path',6:'a_false_path',7:'a_lower_result',8:'a_lower_result',9:'a_false',10:'a_lower_result'}[access_mode]
                        self.assertIn(deciding,rows)
                        if access_mode>=2 and access_mode!=9:
                            self.assertEqual(rows['a_resource']['key_text'],'NSURLCanonicalPathKey')
                            self.assertEqual(rows['a_cf_return']['result_bool'],int(access_mode!=2))
                        if access_mode in (3,4,5,6,7,8,10):
                            self.assertEqual(rows['a_path_probe']['return_abi'],'NSUInteger -length')
                            self.assertEqual(rows['a_path_probe']['length'],0 if access_mode==3 else 191)
                            self.assertNotIn('path',rows['a_path_probe'])
                            self.assertEqual(rows['a_path_probe']['canonical_value']['address'],rows['a_resource_result']['registers']['r12'])
                        else:self.assertNotIn('a_path_probe',rows)
                        if access_mode in (5,6,7,8,10):
                            self.assertEqual(rows['a_real_probe']['length'],0 if access_mode==5 else len('/fixture/selected'))
                            self.assertEqual(rows['a_real_probe']['real_value']['address'],sym['real_path_object'])
                        else:self.assertNotIn('a_real_probe',rows)
                        if access_mode in (6,7,8,10):
                            self.assertEqual(rows['a_representation']['return_abi'],'const char * -fileSystemRepresentation')
                            self.assertEqual(rows['a_representation']['path'],None if access_mode==6 else '/fixture/selected')
                        if access_mode in (7,8,10):
                            self.assertEqual(rows['a_lower']['path'],'/fixture/selected')
                            self.assertEqual(rows['a_lower_result']['signed_result'],-45 if access_mode in (7,10) else 0)
                        else:self.assertNotIn('a_lower',rows)
                if mode in (1,5):
                    self.assertEqual(rows['b_entry']['registers']['rip'],sym['bundle_entry']);self.assertEqual(rows['b_entry']['error_out'],0)
                    self.assertEqual(rows['b_check_call']['selector'],'isBundle');self.assertEqual(rows['b_check_return']['result_bool'],1)
                    self.assertEqual(rows['b_check_return']['registers']['rbp'],rows['b_entry']['frame'])
                    self.assertEqual(rows['b_url_return']['url']['address'],sym['url'])
                    self.assertEqual(rows['b_create_call']['url']['address'],sym['url']);self.assertEqual(rows['b_create_call']['allocator'],0)
                    self.assertEqual(rows['b_create_return']['bundle']['address'],sym['bundle_object'] if mode==1 else 0)
                    self.assertEqual(rows['d_url_return']['url']['address'],sym['bundle_object'] if mode==1 else 0)
                    self.assertEqual('b_create_nil' in rows,mode==5)
                elif mode==6:
                    self.assertEqual(rows['b_check_return']['result_bool'],int(access_mode==8));
                    if access_mode!=8:self.assertIn('b_check_false',rows);self.assertNotIn('b_create_call',rows)
                    self.assertEqual(rows['d_url_return']['url']['address'],0)
                else:self.assertNotIn('b_entry',rows)
                self.assertEqual(rows['d_operation']['data']['address'],rows['d_data_return']['data']['address'])
                if mode==1:
                    self.assertEqual(rows['d_data_return']['data']['address'],sym['dictionary']);self.assertIn('d_accept',rows);self.assertEqual(rows['d_operation_return']['status'],0)
                else:
                    self.assertEqual(rows['d_data_return']['data']['address'],0);self.assertIn('d_reject',rows);self.assertEqual(rows['d_operation_return']['status'],-10817)
            self.assertIn('handled=2',child.communicate(timeout=5)[0])
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_first_helper_false_earlier_error_store_and_validation(self):self.fixture(0)
    def test_usable_data_and_actual_accepting_branch(self):self.fixture(1)
    def test_mismatched_data_argument_refused_and_detached(self):self.fixture(2)
    def test_unrelated_watch_address_refused_and_detached(self):self.fixture(3)
    def test_initial_node_creation_failure(self):self.fixture(4)
    def test_bundle_creation_null_with_nested_helper_call(self):self.fixture(5)
    def test_bundle_check_false_branch(self):self.fixture(6)

    def test_canonical_composed_four_site_bound(self):
        from tools.observe_bootstrap_stat_route import canonical_receiving
        cfg=StatRouteTests().config();canonical_receiving(cfg,Path('/mnt/DATA/xsim-linux-cache/bootstrap-canonical-resource-receiving-20261030-r11/prepared'));s=cfg['stages']
        prefix=['call','d_bundle_call','d_data_call','d_data_entry','d_action','d_node_call','d_node_return','d_predicate_call','d_predicate_return','d_url_call','b_entry','b_check_call','a_read','a_wrapper','a_wrapper_token','a_wrapper_tail','a_entry','a_resource','a_cf','c_path','c_path_return','c_attributes','c_adapter','c_modern','c_guard_options','c_guard_route','c_guard_fullpath']
        resolve={'d_action':'d_node_call','d_node_return':'d_predicate_call','d_predicate_return':'d_url_call','a_wrapper':'a_wrapper_token','a_wrapper_token':'a_wrapper_tail','a_entry':'a_resource','c_guard_options':'c_guard_route','c_guard_route':'c_guard_fullpath','c_guard_fullpath':'c_guard_reject','c_adapter_return':'c_errno','a_resource_result':'a_false_resource','b_check_return':'b_check_false','d_url_return':'d_node_false'}
        suffix=['c_guard_reject','c_adapter_return','c_errno','c_errno_written','c_attributes_return','a_cf_return','a_resource_result','a_false_resource','a_result','b_check_return','b_check_false','d_url_return','d_node_false','d_data_return','d_operation','d_validation','d_reject','d_operation_return','c_bundle_result','c_registration_result']
        peak,_=previous.GetterStageTests().simulate(s,[(k,resolve.get(k)) for k in prefix+suffix],['call']);self.assertEqual(peak,4)
        success=prefix+['c_guard_volume','c_guard_directory','c_guard_combined','c_linux','c_linux_return','c_adapter_return','c_attributes_return','c_parse','c_creator','c_creator_return','a_cf_return','a_resource_result','a_path_probe','a_real_call','a_real_result','a_real_probe','a_representation','a_lower','a_lower_result','a_result','b_check_return','b_check_false','d_url_return','d_node_false','d_data_return','d_operation','d_validation','d_reject','d_operation_return','c_bundle_result','c_registration_result']
        resolve.update(c_guard_fullpath='c_guard_volume',c_guard_volume='c_guard_directory',c_guard_directory='c_guard_combined',c_adapter_return=None,a_resource_result='a_path_probe',a_path_probe='a_real_call',a_real_result='a_real_probe',a_real_probe='a_representation',a_representation='a_lower')
        peak,_=previous.GetterStageTests().simulate(s,[(k,resolve.get(k)) for k in success],['call']);self.assertEqual(peak,4)
        early=['call','d_bundle_call','e_cf','e_adapter','e_modern','e_guard_options','e_guard_route','e_guard_fullpath','e_guard_reject','e_adapter_return','e_errno','e_errno_written','e_public_return','e_cf_return']
        er={'e_guard_options':'e_guard_route','e_guard_route':'e_guard_fullpath','e_guard_fullpath':'e_guard_reject','e_adapter_return':'e_errno'}
        peak,_=previous.GetterStageTests().simulate(s,[(k,er.get(k)) for k in early],['call']);self.assertEqual(peak,4)


    def test_canonical_lower_failure_and_success_continuation(self):
        for lower_mode,access_mode in [(0,2),(1,7),(2,2)]:
            with self.subTest(lower_mode=lower_mode):self.fixture(6,access_mode,lower_mode)

    def test_mixed_fullpath_current_binding_signals_failure_success_refusal_detach(self):
        for lower_mode,access_mode in [(0,2),(1,7),(2,2)]:
            with self.subTest(lower_mode=lower_mode):self.fixture(6,access_mode,lower_mode,mixed=True)

    def test_mixed_fullpath_composed_four_sites(self):
        from tools.observe_bootstrap_stat_route import canonical_receiving
        cfg=StatRouteTests().config();canonical_receiving(cfg,Path('/mnt/DATA/xsim-linux-cache/bootstrap-mixed-fullpath-repair-receiving-20261030-r12/prepared'),mixed=True);s=cfg['stages']
        self.assertEqual(s['c_guard_fullpath']['vm'],0x3c77)
        self.assertNotIn('c_guard_directory',s)
        for prefix in ('c','e'):
            seq=['call','d_bundle_call']
            if prefix=='c':
                seq+=['d_data_call','d_data_entry','d_action','d_node_call','d_node_return','d_predicate_call','d_predicate_return','d_url_call','b_entry','b_check_call','a_read','a_wrapper','a_wrapper_token','a_wrapper_tail','a_entry','a_resource','a_cf','c_path','c_path_return','c_attributes']
            else:seq+=['e_cf']
            seq += [prefix+k for k in ('_adapter','_modern','_guard_options','_guard_fullpath','_linux','_linux_return','_adapter_return')]
            resolve={'d_action':'d_node_call','d_node_return':'d_predicate_call','d_predicate_return':'d_url_call','a_wrapper':'a_wrapper_token','a_wrapper_token':'a_wrapper_tail','a_entry':'a_resource',prefix+'_guard_options':prefix+'_guard_fullpath'}
            peak,_=previous.GetterStageTests().simulate(s,[(k,resolve.get(k)) for k in seq],['call']);self.assertEqual(peak,4)

    def test_access_composed_four_site_bound(self):
        from tools.observe_bootstrap_stat_route import bundle_access_condition
        cfg=StatRouteTests().config();bundle_access_condition(cfg);stages=cfg['stages']
        prefix=['call','d_bundle_call','d_data_call','d_data_entry','d_action','d_node_call','d_node_return','d_predicate_call','d_predicate_return','d_url_call','b_entry','b_check_call','a_read','a_wrapper','a_wrapper_token','a_wrapper_tail','a_entry']
        resolved={'d_action':'d_node_call','d_node_return':'d_predicate_call','d_predicate_return':'d_url_call','a_wrapper':'a_wrapper_token','a_wrapper_token':'a_wrapper_tail','a_entry':'a_resource','a_resource_result':'a_path_probe','a_path_probe':'a_real_call','a_real_result':'a_real_probe','a_real_probe':'a_representation','a_representation':'a_lower','b_check_return':'b_check_false','d_url_return':'d_node_false'}
        full=prefix+['a_resource','a_cf','a_cf_return','a_resource_result','a_path_probe','a_real_call','a_real_result','a_real_probe','a_representation','a_lower','a_lower_result','a_result','b_check_return','b_check_false','d_url_return','d_node_false','d_data_return','d_operation','d_validation','d_reject','d_operation_return']
        peak,_=previous.GetterStageTests().simulate(stages,[(k,resolved.get(k)) for k in full],['call']);self.assertEqual(peak,4)

    def test_access_actual_guards_fallback_and_lower_results(self):
        for access_mode in range(12):
            with self.subTest(access_mode=access_mode):self.fixture(6,access_mode)

    def test_path_probe_return_abi_refusals_detach(self):
        # Each refusal stops before any probe capture reads memory; the
        # inherited string(rax) read reproduces R12's exact 0xbf failure.
        for abi,access_mode in [('selector',12),('receiver',13),('name',7),('unreadable',7),('inherited',7)]:
            with self.subTest(abi=abi):self.fixture(6,access_mode,abi=abi)

    def test_path_probe_abi_on_mixed_binding_with_sandbox_success(self):
        # Canonical success plus an allowing sandbox answer continues past the
        # bundle check into the natural bundle/registration result sites.
        self.fixture(6,8,1,mixed=True)

    def test_path_probe_return_abi_matches_original_coreservices(self):
        from tools.observe_bootstrap_stat_route import bundle_access_condition
        from xsim.macho import MachO
        cfg=StatRouteTests().config();bundle_access_condition(cfg)
        runtime=Path('/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
        image=runtime/cfg['image'].lstrip('/')
        self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(),cfg['sha256'])
        m=MachO.open(image)
        def raw(vm,n):o=m.file_offset(vm);return m.data[o:o+n]
        def rip(vm,size):return vm+size+int.from_bytes(raw(vm+size-4,4),'little',signed=True)
        def selector(selref):
            target=int.from_bytes(raw(selref,8),'little')
            self.assertFalse(target>>63)  # chained rebase, not a bind
            o=m.file_offset(target & ((1<<36)-1));return m.data[o:m.data.index(b'\0',o)].decode()
        send=rip(0x13232,6)
        table=cfg['access_return_abi']
        # -length: r13 loaded from its selref, receiver moved to rdi, sent, then rax tested.
        self.assertEqual(raw(0x13251,3),bytes.fromhex('4c8b2d'));self.assertEqual(rip(0x13251,7),table['a_path_probe']['selref'])
        self.assertEqual(raw(0x13258,6),bytes.fromhex('4c89e74c89ee'))
        self.assertEqual(raw(0x1329a,3),bytes.fromhex('4c89ee'));self.assertEqual(raw(0x13297,3),bytes.fromhex('4c89ff'))
        self.assertEqual(table['a_real_probe']['selref'],table['a_path_probe']['selref'])
        self.assertEqual(raw(0x132b0,3),bytes.fromhex('488b35'));self.assertEqual(rip(0x132b0,7),table['a_representation']['selref'])
        self.assertEqual(raw(0x132b7,3),bytes.fromhex('4c89ff'))
        for call,site in [(0x1325e,0x13264),(0x1329d,0x132a3),(0x132ba,0x132c0)]:
            self.assertEqual(raw(call,2),b'\xff\x15');self.assertEqual(rip(call,6),send);self.assertEqual(call+6,site)
            self.assertEqual(raw(site,3),bytes.fromhex('4885c0'))
        for role,vm in [('a_path_probe',0x13264),('a_real_probe',0x132a3),('a_representation',0x132c0)]:
            self.assertEqual(cfg['stages'][role]['vm'],vm)
            self.assertEqual(selector(table[role]['selref']),table[role]['selector'])
        # Receivers: r12 from the resource slot at 0x1323b, r15 from the real-path result.
        self.assertEqual(raw(0x1323b,4),bytes.fromhex('4c8b65d0'));self.assertEqual(raw(0x1327f,3),bytes.fromhex('4989c7'))
        self.assertEqual((table['a_path_probe']['receiver'],table['a_real_probe']['receiver'],table['a_representation']['receiver']),('r12','r15','r15'))
        self.assertEqual({k:'string(rax)' in str(cfg['stages'][k]['capture']) for k in table},dict(a_path_probe=False,a_real_probe=False,a_representation=True))

ACCESS_ASM=r'''
.data
msgsend_imp: .quad fixture_msgsend
length_selref: .quad length_name
fsr_selref: .quad fsr_name
count_selref: .quad count_name
.global length_selref,fsr_selref,count_selref
.text
.global access_read,a_read,a_wrapper,a_wrapper_token,a_wrapper_tail,a_wrapper_false,a_entry,a_token,a_resource,a_resource_result,a_path_probe,a_real_call,a_real_result,a_real_probe,a_representation,a_lower,a_lower_result,a_false,a_false_resource,a_false_real,a_false_path,a_result,access_cf
access_read: push %rbp
mov %rsp,%rbp
sub $16,%rsp
lea url(%rip),%rdx
xor %ecx,%ecx
cmpl $11,access_mode(%rip)
jne read_nonnull
xor %edx,%edx
read_nonnull:
a_read: call access_readurl
leave
ret
access_readurl: lea operation(%rip),%r8
jmp a_wrapper
a_wrapper: push %rbp
mov %rsp,%rbp
sub $16,%rsp
mov %rdx,%r14
mov %rcx,%r15
test %rdx,%rdx
je a_wrapper_false
cmpl $1,access_mode(%rip)
je own_null
lea token(%rip),%rax
jmp a_wrapper_token
own_null: xor %eax,%eax
a_wrapper_token: test %rax,%rax
je a_wrapper_false
mov %rax,%rcx
mov %rdx,%r14
cmpl $0,access_mode(%rip)
jne keep_url
xor %edx,%edx
keep_url: leave
a_wrapper_tail: push %rdx
push %rcx
push %r8
call unrelated_access
pop %r8
pop %rcx
pop %rdx
cmpl $9,access_mode(%rip)
je clear_token
cmpl $10,access_mode(%rip)
jne call_access
clear_token: xor %ecx,%ecx
call_access: jmp a_entry
unrelated_access: push %rbp
mov %rsp,%rbp
push %rbx
push %r12
push %r14
push %r15
call a_entry
pop %r15
pop %r14
pop %r12
pop %rbx
leave
ret
a_wrapper_false: xor %eax,%eax
leave
ret
a_entry: push %rbp
mov %rsp,%rbp
sub $96,%rsp
mov %rcx,%r14
test %rcx,%rcx
jne entry_token_present
xor %eax,%eax
cmpl $9,access_mode(%rip)
je a_token
lea token(%rip),%rax
jmp a_token
entry_token_present:
cmpl $0,access_mode(%rip)
je a_false
jmp setup_resource
a_token: test %rax,%rax
je a_false
mov %rax,%r14
setup_resource: lea url(%rip),%rdi
lea access_key(%rip),%rcx
lea -48(%rbp),%rdx
movq $0,(%rdx)
xor %r8d,%r8d
lea check_selector(%rip),%rsi
a_resource: mov %rcx,%rsi
xor %ecx,%ecx
call access_cf
mov %eax,%r15d
mov -48(%rbp),%r12
a_resource_result: test %r15b,%r15b
je a_false_resource
# CoreServices 0x13251-0x1325e: r13=[selref length], objc_msgSend(r12,r13).
mov length_selref(%rip),%r13
mov %r12,%rdi
mov %r13,%rsi
cmpl $12,access_mode(%rip)
jne probe_selector_ready
mov count_selref(%rip),%r13
mov %r13,%rsi
probe_selector_ready:
cmpl $13,access_mode(%rip)
jne probe_receiver_ready
lea other_object(%rip),%r12
mov %r12,%rdi
probe_receiver_ready:
call *msgsend_imp(%rip)
a_path_probe: test %rax,%rax
je a_false_resource
mov %r12,%rdi
xor %esi,%esi
a_real_call: call access_real
mov %rax,%r15
a_real_result: test %r15,%r15
je a_false_real
# 0x13294-0x1329d: -length on the real-path object, selector still in r13.
mov %r15,%r12
mov %r15,%rdi
mov %r13,%rsi
call *msgsend_imp(%rip)
a_real_probe: test %rax,%rax
je a_false_path
# 0x132b0-0x132ba: -fileSystemRepresentation returns the C string.
mov fsr_selref(%rip),%rsi
mov %r15,%rdi
call *msgsend_imp(%rip)
a_representation: test %rax,%rax
je a_false_path
lea operation(%rip),%rdi
mov $1,%esi
mov %rax,%rdx
a_lower: call access_lower
a_lower_result: test %eax,%eax
sete %bl
jmp a_result
a_false:
a_false_resource:
a_false_real:
a_false_path: xor %ebx,%ebx
a_result: mov %ebx,%eax
leave
ret
access_cf: cmpl $2,access_mode(%rip)
je cf_false
lea access_path(%rip),%rax
mov %rax,(%rdx)
mov $1,%eax
ret
cf_false: xor %eax,%eax
ret
access_real: xor %eax,%eax
cmpl $4,access_mode(%rip)
je real_done
lea real_path_object(%rip),%rax
real_done: ret
access_lower: mov $-45,%eax
cmpl $8,access_mode(%rip)
jne lower_done
xor %eax,%eax
lower_done: ret
'''

# Original -length returns an NSUInteger: 191 (0xbf) is the measured R12
# canonical runtime path length. Only -fileSystemRepresentation is a C string.
ACCESS_C=r'''
char length_name[]="length",fsr_name[]="fileSystemRepresentation",count_name[]="count",other_object[64],real_path_object[64];
void *fixture_msgsend(void *self,const char *selector){
if(selector==fsr_name)return access_mode==6?0:access_path;
if(selector!=length_name)return (void*)-1L;
if(self==real_path_object)return (void*)(access_mode==5?0L:(long)(sizeof(access_path)-1));
return (void*)(access_mode==3?0L:191L);}
'''

CANONICAL_ASM=r'''
.global access_cf,c_path,c_path_return,c_attributes,c_attributes_return,c_adapter,c_modern,c_linux,c_guard_options,c_guard_route,c_guard_fullpath,c_guard_common,c_guard_volume,c_guard_directory,c_guard_combined,c_guard_reject,c_guard_exit,c_parse,c_creator,c_errno
access_cf: push %rbp
mov %rsp,%rbp
sub $64,%rsp
mov %rdx,-8(%rbp)
lea access_path(%rip),%rdx
mov $128,%ecx
mov $1,%esi
c_path: call cf_path_api
c_path_return: nop
lea access_path(%rip),%rdi
lea canonical_masks(%rip),%rsi
lea canonical_output(%rip),%rdx
mov $128,%ecx
mov $0x25,%r8
c_attributes: call canonical_public
c_attributes_return: test %eax,%eax
jne canonical_cf_false
lea access_path(%rip),%rsi
lea canonical_masks(%rip),%rdx
lea canonical_output(%rip),%rcx
lea canonical_attrs(%rip),%r9
c_parse: nop
lea url(%rip),%rdi
lea canonical_attrs(%rip),%rsi
movq $256,(%rsi)
lea access_path(%rip),%rax
mov %rax,232(%rsi)
mov -8(%rbp),%rdx
call c_creator
leave
ret
canonical_cf_false: xor %eax,%eax
leave
ret
cf_path_api: mov $1,%eax
ret
canonical_public: push %rbp
mov %rsp,%rbp
sub $32,%rsp
mov %r8,%r9
mov %rcx,%r8
mov %rdx,%rcx
mov %rsi,%rdx
mov %rdi,%rsi
mov $-2,%edi
call c_adapter
test %eax,%eax
jns canonical_public_done
neg %eax
mov %eax,%ebx
lea canonical_errno(%rip),%rax
c_errno: mov %ebx,(%rax)
mov $-1,%eax
canonical_public_done: leave
ret
c_adapter: push %rbp
mov %rsp,%rbp
sub $32,%rsp
mov %r9,%r8
call c_modern
leave
ret
c_modern: push %rbp
mov %rsp,%rbp
sub $32,%rsp
mov %rcx,-8(%rbp)
mov %r8,%rbx
c_guard_options: nop
mov $0x08000000,%ebx
cmpl $0,canonical_mode(%rip)
jne mask_valid
or $0x100,%ebx
mask_valid:
c_guard_route: nop
c_guard_fullpath: test $0x77fffff5,%ebx
jne c_guard_reject
lea canonical_masks(%rip),%rdx
c_guard_volume: nop
c_guard_directory: nop
xor %ecx,%ecx
c_guard_combined: nop
mov $257,%edi
mov $-100,%esi
lea access_path(%rip),%rdx
call c_linux
mov -8(%rbp),%rax
incl (%rax)
xor %eax,%eax
leave
ret
c_guard_common: jmp c_guard_reject
c_guard_reject: mov $-45,%r15
c_guard_exit: mov %r15,%rax
leave
ret
c_linux: mov $9,%eax
ret
c_creator: lea access_path(%rip),%rax
mov %rax,(%rdx)
mov $1,%eax
ret
'''
