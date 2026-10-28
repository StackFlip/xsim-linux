"""Qualify the exact route renderer and hardware-site transitions offline."""
from tests import test_bootstrap_volume_attributes_observer as previous
from tools.observe_bootstrap_filesystem_route import render,configure
from unittest.mock import patch

class Qualification(previous.Qualification):
    def setUp(self):
        super().setUp()
        p=patch('tests.test_lsd_registration_observer.render',render)
        p.start();self.addCleanup(p.stop)

class RouteTests(previous.GetterStageTests):
    @property
    def config(self):
        import json
        from pathlib import Path
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        return configure(original,Path('/mnt/DATA/xsim-linux-cache/bootstrap-volume-attributes-receiving-20261028-r1/prepared'))

    # These inherited whole-path expectations describe the predecessor engine.
    def test_complete_packed_success_to_null_volume_registration_stays_within_four(self):
        self.route_path(True)
    def test_prior_failure_path_stays_within_four_sites(self):
        self.route_path(False)
    def route_path(self,buffered):
        s=self.config['stages']
        initial=['preparation_prepare_return','resource_return','volume_producer','preparation_table']
        sequence=[('preparation_table',None),('route_public',None),('route_dispatch',None),('route_private','route_convert' if buffered else None)]
        if buffered:
            for _ in range(45):sequence += [(k,None) for k in ('route_convert','route_load','route_store','route_stored')]
        sequence += [('route_private_return',None),('preparation_table_return',None)]
        peak,_=self.simulate(s,sequence,initial);self.assertEqual(peak,4)

    def test_route_expressions_execute_after_signal_trap_before_fault(self):
        import hashlib,json,shutil,subprocess,tempfile,time
        from pathlib import Path
        from tests.test_lsd_registration_observer import HELPER
        d=Path(tempfile.mkdtemp(prefix='route-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile int handled;
static void handler(int s){handled++;}
static char lower[2168],upper[2168];
extern void public_stub(void*,void*,long);
__asm__(".text\n.global public_stub\npublic_stub:\nmov $347,%eax\n.global dispatch\ndispatch:\ncall private_impl\nret\n.global private_impl\nprivate_impl:\npush %rbp\nmov %rsp,%rbp\ncall converter\npop %rbp\nmov $1,%eax\nret\n.global converter\nconverter:\npush %rbp\nmov %rsp,%rbp\nmov %rdi,%rax\n.global load\nload:\nmov 56(%rax),%rcx\nmov %rsi,%rax\n.global store\nstore:\nmov %rcx,48(%rax)\n.global stored\nstored:\nnop\npop %rbp\nret\n");
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 *(unsigned long*)(lower+56)=0x12345678;
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");public_stub(lower,upper,2168);
 printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;
}
'''
        if getattr(self,'interposed',False):
            source=source.replace('extern void public_stub(void*,void*,long);','extern void public_stub(void*,void*,long); extern void wrapper(void*,void*,long);')
            source=source.replace('public_stub(lower,upper,2168);','wrapper(lower,upper,2168);')
            source += '\n__asm__(".text\\n.global wrapper\\nwrapper:\\npush %rbp\\nmov %rsp,%rbp\\ncall public_stub\\npop %rbp\\nret\\n");\n'
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-O0','-g','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        import copy
        stages=copy.deepcopy(self.config['stages'])
        names=dict(route_public='public_stub',route_dispatch='dispatch',route_private='private_impl',route_convert='converter',route_load='load',route_store='store',route_stored='stored')
        if getattr(self,'interposed',False):names['route_wrapper']='wrapper'
        selected={k:stages[k] for k in [*names,'route_private_return',*(['route_wrapper_return'] if getattr(self,'interposed',False) else [])]}
        for name,spec in selected.items():
            spec.pop('image',None);spec['selected_only']=False
            if name in names:spec['vm']=symbols[names[name]]
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['route_wrapper' if getattr(self,'interposed',False) else 'route_public','route_private'],stages=selected,release_path=str(d/'go'),helper_directory=str(HELPER.parent))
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
            events=r['events'];self.assertEqual([e['kind'] for e in events][:5] if getattr(self,'interposed',False) else [e['kind'] for e in events][:4],(['route_wrapper'] if getattr(self,'interposed',False) else [])+['route_public','route_dispatch','route_private','route_convert'])
            self.assertEqual(next(e for e in events if e['kind']=='route_dispatch')['number'],347)
            store=next(e for e in events if e['kind']=='route_stored');self.assertEqual(store['after']['bytes'],'7856341200000000')
            self.assertTrue(r['detach']);self.assertIn('handled=2',child.communicate(timeout=5)[0])
        finally:
            if child.poll() is None:child.kill();child.wait()
