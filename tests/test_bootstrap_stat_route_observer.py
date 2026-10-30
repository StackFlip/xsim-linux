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
