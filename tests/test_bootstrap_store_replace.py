"""Qualify the replacement preflight observer on real ordinary signals/faults."""
import unittest
from unittest.mock import patch
from tools import observe_bootstrap_store_replace as observer
from tests import test_bootstrap_diagnostic_mode as signals


class StoreReplaceTests(unittest.TestCase):
    def test_bsd_path_capture_distinguishes_getxattr_from_fgetxattr(self):
        cfg=observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        expression=cfg['stages']['bsd_entry']['capture']['path']
        def read(address):
            self.assertEqual(address,0x123400);return '/real/store.csstore'
        self.assertEqual(eval(expression,{'__builtins__':{}},dict(rax=234,rdi=0x123400,string=read)), '/real/store.csstore')
        self.assertIsNone(eval(expression,{'__builtins__':{}},dict(rax=235,rdi=15,string=read)))

    def test_nested_preflight_and_bsd_returns_keep_four_slots(self):
        cfg = observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        active=set(cfg['initial'])
        sequence = ('store_replace','linux_entry','linux_return','amkrtemp','amkrtemp_return',
                    'metadata','filtered','linux_entry','linux_return','filtered_return',
                    'setter','linux_entry','linux_return','setter_return','metadata_return',
                    'move_selector','swap_ready','swap','linux_entry','linux_return','swap_return','store_return')
        for name in sequence:
            self.assertIn(name,active); active.remove(name)
            spec=cfg['stages'][name];active.difference_update(spec.get('remove',[]))
            active.update(spec.get('add',[]));active.update(spec.get('static_add',[]))
            if name == 'move_selector': active.add('swap_ready')
            self.assertLessEqual(len(active),4, (name, active))
        self.assertEqual(active,set())
        self.assertTrue(cfg['stages']['store_return']['finish'])

    def test_fallback_and_removal_banks_keep_four_slots(self):
        cfg=observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        for tail in [('move_selector','fallback_ready','link','link_return','rename','rename_return',
                      'removefile','removefile_return','remove_late_done'),
                     ('removefile','removefile_return','remove_preflight_done','move_selector',
                      'swap_ready','swap','swap_return')]:
            active={'store_return','linux_entry','move_selector','removefile'}
            for name in tail:
                self.assertIn(name,active);active.remove(name)
                spec=cfg['stages'][name];active.difference_update(spec.get('remove',[]))
                active.update(spec.get('add',[]));active.update(spec.get('static_add',[]))
                if 'next_stage' in spec:active.add(tail[tail.index(name)+1])
                self.assertLessEqual(len(active),4,(name,active))

    def test_only_the_owned_server_descendants_are_selected(self):
        rows=[dict(pid=1,ppid=0,comm='darlingserver',argv=['darlingserver','/owned']),
              dict(pid=2,ppid=1,comm='mldr'),dict(pid=3,ppid=2,comm='mldr'),
              dict(pid=4,ppid=0,comm='darlingserver',argv=['darlingserver','/other']),
              dict(pid=5,ppid=4,comm='mldr')]
        self.assertEqual([p['pid'] for p in observer.owned_processes(rows,'/owned')],[1,2,3])

    def test_linux_paths_distinguish_swap_at_from_link(self):
        cfg=observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        expressions=cfg['stages']['linux_entry']['capture']
        regs=dict(rdi=316,rsi=-100,rdx=1,rcx=-100,r8=2,string=lambda p:{1:'/expanded/new',2:'/expanded/old'}[p])
        self.assertEqual(eval(expressions['path'],{'__builtins__':{}},regs),'/expanded/new')
        self.assertEqual(eval(expressions['second_path'],{'__builtins__':{}},regs),'/expanded/old')

    def test_candidate_arguments_and_errno_are_passive(self):
        cfg=observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        for name, address in [('filtered',0x1b170),('setter',0x1be30),
                              ('amkrtemp',0x2384a),('swap',0x2449b),('removefile',0x24f76),
                              ('link',0x25062),('rename',0x24c45)]:
            self.assertEqual(cfg['stages'][name]['vm'],address)
            self.assertEqual(cfg['stages'][name]['capture']['path'],'string(rdi)')
        expr=cfg['stages']['setter_return']['capture']['errno']
        self.assertEqual(eval(expr, {'__builtins__':{}}, dict(tsd_errno=lambda:2)),2)

    def test_type_branch_banks_and_real_property_values(self):
        cfg=observer.type_configuration(dict(images={'kernel':dict(sha256='host')}))
        for tail in [
            ('original_directory','directory_property','directory_producer','directory_property_return','original_directory_return',
             'original_file','file_property','file_producer','file_property_return','original_file_return','original_type_error'),
            ('original_directory','directory_property','directory_producer','directory_property_return','original_directory_return',
             'original_file','file_property','file_producer','file_property_return','original_file_return',
             'temporary_directory','directory_property','directory_producer','directory_property_return','temporary_directory_return',
             'temporary_file','file_property','file_producer','file_property_return','temporary_file_return','temporary_type_error')]:
            active=set(cfg['initial'])
            sequence=('store_replace','original_cache','attributes','attributes_return','original_cache_return',
                      'temporary_cache','attributes','attributes_return','temporary_cache_return')+tail+('store_return',)
            for name in sequence:
                self.assertIn(name,active,(name,active))
                active.remove(name);spec=cfg['stages'][name]
                active.difference_update(spec.get('remove',[]))
                active.update(spec.get('add',[]));active.update(spec.get('static_add',[]))
                if 'next_stage' in spec:
                    active.add(eval(spec['next_stage'],{'__builtins__':{}},
                                    dict(word=lambda p:0,saved={name.removesuffix('_return'):{'value_out':123}})))
                self.assertLessEqual(len(active),4,(name,active))
            self.assertEqual(active,set())
        for kind in ('directory','file'):
            spec=cfg['stages'][kind+'_property_return']
            expr=spec['capture']['value']
            for pointer in (0,4096):
                value=eval(expr,{'__builtins__':{}},dict(saved={kind+'_property':{'value_out':123}},
                    word=lambda p:pointer,opaque=lambda p,n:{'address':p}))
                self.assertEqual(value,{'address':pointer})
        self.assertEqual(cfg['stages']['original_type_error']['vm'],0x24802)
        self.assertEqual(cfg['stages']['temporary_type_error']['vm'],0x2481f)

    def test_repeated_stores_rearm_and_downstream_stays_within_four_slots(self):
        cfg=observer.type_configuration(dict(images={'kernel':dict(sha256='host')}),repeat=True)
        self.assertFalse(cfg['stages']['store_return']['finish'])
        self.assertEqual(cfg['stages']['store_return']['static_add'],['store_replace'])
        active={'store_return','type_passed','temporary_type_error'}
        for name in ('type_passed','linux_entry','linux_return','metadata','filtered',
                     'linux_entry','linux_return','filtered_return','setter','setter_return',
                     'metadata_return','store_return'):
            self.assertIn(name,active);active.remove(name);spec=cfg['stages'][name]
            active.difference_update(spec.get('remove',[]))
            active.update(spec.get('add',[]));active.update(spec.get('static_add',[]))
            self.assertLessEqual(len(active),4,(name,active))
        self.assertEqual(active,{'store_replace'})

    def test_type_stages_under_gdb_with_signal_trap_and_fault(self):
        import hashlib, json, os, shutil, signal, subprocess, tempfile, time
        from pathlib import Path
        source = r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
struct object {long a,b; const char *text; const char *urltext;};
static struct object url={0,0,"key","file:///original.csstore"},key={0,0,"type",0};
static long info[32],attrs[32],false_value[8],true_value[8];
static int handled; static void handler(int s){handled++;}
#define N __attribute__((noinline))
N int attributes(const char*p,const void*a,void*b,long n,long opt){return 0;}
N int original_cache(void*u,void*k,void*i,void**e){attributes("/original.csstore",attrs,info,256,0);return 1;}
N int temporary_cache(void*u,void*k,void*i,void**e){attributes("/temporary.csstore",attrs,info,256,0);return 1;}
N int directory_producer(void*u,long*a,void**v){*v=false_value;return 1;}
N int file_producer(void*u,long*a,void**v){*v=false_value;return 1;}
N int directory_property(void*u,void*k,void**v,void**e){return directory_producer(u,attrs,v);}
N int file_property(void*u,void*k,void**v,void**e){return file_producer(u,attrs,v);}
N int original_directory(void*u,unsigned char*v,void**e){void*x=0;directory_property(u,&key,&x,e);*v=x==true_value;return 1;}
N int original_file(void*u,unsigned char*v,void**e){void*x=0;file_property(u,&key,&x,e);*v=x==true_value;return 1;}
N void original_type_error(void){}
N void store_return(void){}
N void store_replace(void){void*e=0;unsigned char v=0;
original_cache(&url,&key,info,&e);temporary_cache(&url,&key,info,&e);
original_directory(&url,&v,&e);original_file(&url,&v,&e);
if(!v)original_type_error();store_return();}
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");attrs[2]=0660;store_replace();
printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
'''
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            d=Path(tmp);(d/'fixture.c').write_text(source)
            subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True)
            symbols={line.split()[2]:int(line.split()[0],16) for line in subprocess.check_output(
                ['nm',str(d/'fixture')],text=True).splitlines() if len(line.split())==3}
            cfg=observer.type_configuration(dict(images={'kernel':dict(sha256='host')}))
            image=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
            cfg.update(image,images={'fixture':image},release_path=str(d/'go'),profile_seconds=10)
            for name,spec in cfg['stages'].items():
                if name in symbols:
                    spec.update(image='fixture',vm=symbols[name])
                    if 'next_address' in spec:spec['next_address']='word(rsp)'
                elif not name.endswith('_return'):
                    # Unreached alternate branch sites still require valid mapped addresses.
                    spec.update(image='fixture',vm=symbols['main'])
            for name in ('store_replace','store_return','original_type_error'):
                cfg['stages'][name]['capture']={}
            for kind in ('directory','file'):
                cfg['stages'][kind+'_property_return']['capture']['true_value']=str(symbols['true_value'])
            (d/'capture.gdb').write_text(observer.render(cfg))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'capture.gdb')],capture_output=True,text=True,timeout=15)
                self.assertEqual(result.returncode,0,result.stderr)
                rows=[json.loads(x.split(' ',1)[1]) for x in result.stdout.splitlines() if x.startswith('XSIM_REGISTRATION_EVENT ')]
                by_kind={row['kind']:row for row in rows}
                self.assertIn('original_type_error',by_kind,result.stdout)
                self.assertEqual(by_kind['file_producer']['mode'],0o660)
                self.assertEqual(by_kind['file_property_return']['value']['address'],symbols['false_value'])
                summary=json.loads(next(x.split(' ',1)[1] for x in result.stdout.splitlines() if x.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertIsNone(summary['error'],result.stdout)
                self.assertTrue(summary['detach'])
                output,_=child.communicate(timeout=3)
                self.assertEqual(child.returncode,-signal.SIGSEGV)
                self.assertEqual(output,b'handled=2\n')
            finally:
                if child.poll() is None:child.kill();child.wait()

    def test_all_call_returns_follow_real_branches_and_deliver_signals(self):
        import hashlib, json, re, shutil, signal, subprocess, tempfile, time
        from pathlib import Path
        source = r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled;
static void handler(int s){handled++;}
__attribute__((noinline)) int first(const char*p,void**e){return 1;}
__attribute__((noinline)) int failing(const char*p,void**e){static long err[32]={4};*e=err;return 0;}
__attribute__((noinline)) int forbidden(const char*p,void**e){return 99;}
__attribute__((noinline)) int body(const char*p,void**e){if(first(p,e)){first((const char*)-1,0);return failing(p,e);}return forbidden(p,e);}
__attribute__((noinline)) void done(void){}
__attribute__((noinline)) void wrapper(void){void*e=0;body("/synthetic.csstore",&e);done();}
int main(int argc,char**argv){alarm(30);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");wrapper();
printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
'''
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            d=Path(tmp);(d/'fixture.c').write_text(source)
            subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True)
            symbols={line.split()[2]:int(line.split()[0],16) for line in subprocess.check_output(
                ['nm',str(d/'fixture')],text=True).splitlines() if len(line.split())==3}
            dis=subprocess.check_output(['objdump','-d',str(d/'fixture')],text=True)
            instructions={}
            for line in dis.splitlines():
                m=re.match(r'\s*([0-9a-f]+):\s*((?:[0-9a-f]{2} )*[0-9a-f]{2})\s+([^\s]+)\s*(.*)',line)
                if m and symbols['body']<=int(m[1],16)<symbols['done']:
                    instructions[int(m[1],16)]=(len(m[2].split()),m[3],m[4])
            def next_control(a):
                while True:
                    size,op,arg=instructions[a]
                    if op=='jmp':a=int(arg.split()[0],16)
                    elif op.startswith(('j','call','ret')):return a
                    else:a+=size
            controls=[]
            for a,(size,op,arg) in instructions.items():
                if op=='jmp' or not op.startswith(('j','call','ret')):continue
                controls.append((a,op,a+size,None if op.startswith('ret') else next_control(a+size),
                    next_control(int(arg.split()[0],16)) if op.startswith('j') else None,arg,
                    'rsi' if op.startswith('call') else None))
            cfg=observer.calltrace_configuration(dict(images={'kernel':dict(sha256='host')}),
                controls,start=next_control(symbols['body']),repeat=False)
            image=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
            cfg.update(image,images={'fixture':image},release_path=str(d/'go'),profile_seconds=15)
            for spec in cfg['stages'].values():spec['image']='fixture'
            cfg['stages']['store_replace'].update(vm=symbols['wrapper'],capture={})
            cfg['stages']['store_return'].update(vm=symbols['done'],capture={},finish=True)
            (d/'capture.gdb').write_text(observer.render(cfg))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'capture.gdb')],capture_output=True,text=True,timeout=25)
                self.assertEqual(result.returncode,0,result.stderr)
                rows=[json.loads(x.split(' ',1)[1]) for x in result.stdout.splitlines() if x.startswith('XSIM_REGISTRATION_EVENT ')]
                summary=json.loads(next(x.split(' ',1)[1] for x in result.stdout.splitlines() if x.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertIsNone(summary['error'],result.stdout)
                calls=[x for x in rows if 'callee' in x]
                self.assertEqual(len(calls),3,result.stdout)
                self.assertIn('<first>',calls[0]['callee']);self.assertIn('<failing>',calls[2]['callee'])
                returns=[x for x in rows if x['kind'].startswith('trace_') and x['kind'].endswith('_return')]
                self.assertEqual([x['result'] for x in returns],[1,1,0])
                self.assertTrue(returns[2]['error']['address'])
                self.assertIsNone(calls[1]['first_path']);self.assertIn('unavailable',calls[1]['first_object'])
                self.assertEqual(calls[2]['first_path'],'/synthetic.csstore')
                self.assertTrue(summary.get('detach'),result.stdout);self.assertEqual(summary['outcome'],'following-operation')
                output,_=child.communicate(timeout=3)
                self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(output,b'handled=2\n')
            finally:
                if child.poll() is None:child.kill();child.wait()

    def test_setter_buffer_with_real_signals_and_fault(self):
        import hashlib, json, shutil, signal, subprocess, tempfile, time
        from pathlib import Path
        source = r"""#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled; static void handler(int s){handled++;}
static unsigned attrs[6]={5,0x1c38200,0,0,0,0};
static unsigned char packed[32]={0x12,0x34,0x56,0x78};
#define N __attribute__((noinline))
N int setter(const char*p,void*a,void*b,long n,long o){return -1;}
N void metadata(void){setter("/temporary.csstore",attrs,packed,32,1);}
N void metadata_return(void){}
N void store_return(void){}
N void store_replace(void){metadata();metadata_return();store_return();}
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");store_replace();
printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
"""
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            d=Path(tmp);(d/'fixture.c').write_text(source)
            subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True)
            symbols={line.split()[2]:int(line.split()[0],16) for line in subprocess.check_output(
                ['nm',str(d/'fixture')],text=True).splitlines() if len(line.split())==3}
            cfg=observer.setter_configuration(dict(images={'kernel':dict(sha256='host')}))
            image=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
            cfg.update(image,images={'fixture':image},release_path=str(d/'go'),profile_seconds=10)
            for name,spec in cfg['stages'].items():
                if name in symbols: spec.update(image='fixture',vm=symbols[name])
                if name in ('metadata','setter'):spec['next_address']='word(rsp)'
            for name in ('store_replace','store_return','metadata','metadata_return'):
                cfg['stages'][name]['capture']={}
            cfg['stages']['store_return'].update(finish=True,static_add=[])
            (d/'capture.gdb').write_text(observer.render(cfg))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'capture.gdb')],capture_output=True,text=True,timeout=15)
                self.assertEqual(result.returncode,0,result.stderr)
                rows=[json.loads(x.split(' ',1)[1]) for x in result.stdout.splitlines() if x.startswith('XSIM_REGISTRATION_EVENT ')]
                by_kind={row['kind']:row for row in rows}
                self.assertIn('setter',by_kind,result.stdout)
                self.assertEqual(by_kind['setter']['bitmap'],[0x1c38200,0,0,0,0],result.stdout)
                self.assertEqual(by_kind['setter']['size'],32)
                self.assertEqual(by_kind['setter']['options'],1)
                self.assertIn('12345678',str(by_kind['setter']['packed_buffer']))
                self.assertEqual(by_kind['setter_return']['result'],-1)
                self.assertIn('errno',by_kind['setter_return'])
                summary=json.loads(next(x.split(' ',1)[1] for x in result.stdout.splitlines() if x.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertIsNone(summary['error'],result.stdout);self.assertTrue(summary['detach'])
                output,_=child.communicate(timeout=3)
                self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(output,b'handled=2\n')
            finally:
                if child.poll() is None:child.kill();child.wait()

    def test_actual_signal_trap_fault_periodic_and_detach(self):
        with patch.object(signals,'controller',observer),patch.object(signals,'render',observer.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method):getattr(signals.DiagnosticModeTests(),method)()


if __name__=='__main__':unittest.main()
