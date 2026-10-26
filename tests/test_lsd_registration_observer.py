"""Synthetic signals, trap, fault, argument/error capture and bounded detach."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from tools.observe_lsd_registration import render

HELPER = Path('/mnt/DATA/xsim-linux-cache/bootstrap-lsd-registration-20261026-r53/evidence/mapped_image.py')
helper_spec = importlib.util.spec_from_file_location('r53_mapped_image', HELPER)
helper = importlib.util.module_from_spec(helper_spec)
helper_spec.loader.exec_module(helper)

SOURCE = r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile sig_atomic_t handled;
static void handler(int s){handled++;}
extern void registration(const char*);
__asm__(".text\n.global registration\nregistration:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %r12\nmov %rdi,%rdx\n.global fixture_path\nfixture_path:\nnop\nmov $42,%rax\n.global fixture_node\nfixture_node:\nnop\nmov $42,%rsi\nmov $0x11000001,%rcx\n.global fixture_call\nfixture_call:\nnop\nmov $11,%rax\n.global fixture_class\nfixture_class:\nnop\nmov $-50,%rsi\ncall fixture_error\n.global fixture_error_return\nfixture_error_return:\nnop\nmov $-50,%rax\n.global fixture_return\nfixture_return:\nnop\n.global fixture_next\nfixture_next:\nnop\npop %r12\npop %rbx\nleave\nret\n.global fixture_error\nfixture_error:\nmov $1234,%rax\nret\n");
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 registration("/original/MobileCoreTypes.bundle");
 printf("handled=%d\n",handled);fflush(stdout);
 if(argv[3][0]=='s')while(1)pause();
 *(volatile int*)0=1;
}
'''


class RegistrationObserverTests(unittest.TestCase):
    def test_later_resource_error_is_separate_from_tolerated_inner_errors(self):
        self.capture_resource_sequence()

    def capture_resource_sequence(self):
        base=Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT','/mnt/DATA/xsim-linux-cache/r53-fixtures')).resolve()
        base.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=base,prefix='later-resource-'))
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile sig_atomic_t handled;
static void handler(int s){handled++;}
struct attrs {uint16_t count,reserved;uint32_t common,volume,directory,file,fork;};
static struct attrs a={5,0,0x80000200,0xc0062000,0,0,0};
static long error_object=260;
__attribute__((noinline)) long backend(int fd,const char *path,const struct attrs *attrs,void *buf,unsigned long size,unsigned long options){return -2;}
__attribute__((noinline)) long resource(long node,const char *selector,long *value,const char *key,long options,long **error){
 char buffer[32]={0};
 if(node==1){backend(-2,"/tolerated/first",&a,buffer,32,9);backend(-2,"/tolerated/second",&a,buffer,32,9);*value=42;return 1;}
 backend(-2,"/later/missing",&a,buffer,32,9);*error=&error_object;return 0;
}
__attribute__((noinline)) long convert(long *error){return error==&error_object?-43:-999;}
int main(int argc,char **argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 long value=0;long *error=0;
 resource(1,"getResourceValue",&value,"volume URL",1,&error);
 resource(2,"getResourceValue",&value,"volume ID",1,&error);
 long status=convert(error);
 __asm__ volatile(".global fixture_registration_result\nfixture_registration_result:\nnop"::"a"(status));
 printf("handled=%d\n",handled);fflush(stdout);
 *(volatile int*)0=1;
}
'''
        (d/'fixture.c').write_text(source)
        built=subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],capture_output=True,text=True)
        self.assertEqual(built.returncode,0,built.stderr)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
        stages=dict(
            resource_entry=dict(vm=symbols['resource'],select_thread=True,remember=True,scope=True,capture=dict(node='rdi',key='string(rcx)',value_out='rdx',error_out='r9'),next_address='word(rsp)',add=['resource_return'],static_add=['backend_entry']),
            resource_return=dict(vm=0,selected_only=True,remember=True,capture=dict(result_bool='rax & 0xff',error_object="word(saved['resource_entry']['error_out'])",resource="saved['resource_entry']"),remove=['backend_entry','backend_return'],next_stage="'resource_entry' if rax & 0xff else 'conversion_entry'"),
            backend_entry=dict(vm=symbols['backend'],selected_only=True,remember=True,capture=dict(request="attr_request('getattrlistat',r)"),next_address='word(rsp)',add=['backend_return']),
            backend_return=dict(vm=0,selected_only=True,capture=dict(response="attr_result(saved['backend_entry']['request'],rax)"),add=['backend_entry']),
            conversion_entry=dict(vm=symbols['convert'],selected_only=True,capture=dict(error_object='rdi',same_failed_resource_error="rdi==saved['resource_return']['error_object']"),next_address='word(rsp)',add=['conversion_return']),
            conversion_return=dict(vm=0,selected_only=True,capture=dict(status=signed)),
            registration_result=dict(vm=symbols['fixture_registration_result'],selected_only=True,capture=dict(status=signed),finish=True))
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['resource_entry','registration_result'],stages=stages,release_path=str(d/'go'),helper_directory=str(HELPER.parent))
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            end=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(result.stdout);(d/'gdb.stderr').write_text(result.stderr)
            self.assertEqual(result.returncode,0,result.stderr)
            records=[json.loads(l.removeprefix('XSIM_REGISTRATION_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            self.assertEqual(len(records),1,result.stdout+result.stderr);record=records[0]
            self.assertIsNone(record['error'],result.stdout+result.stderr);self.assertEqual(record['outcome'],'following-operation');self.assertEqual(len(record['traps']),1)
            events=record['events'];requests=[e['request'] for e in events if 'request' in e];responses=[e['response'] for e in events if 'response' in e]
            resources=[e for e in events if e['kind']=='resource_return']
            self.assertEqual([r['path'] for r in requests],['/tolerated/first','/tolerated/second','/later/missing'])
            self.assertEqual([r['raw_result_signed64'] for r in responses],[-2,-2,-2])
            self.assertTrue(all(r['buffer_unchanged'] for r in responses))
            self.assertEqual(requests[0]['scope'],requests[1]['scope']);self.assertNotEqual(requests[1]['scope'],requests[2]['scope'])
            self.assertEqual([r['result_bool'] for r in resources],[1,0]);self.assertEqual(resources[0]['error_object'],0);self.assertNotEqual(resources[1]['error_object'],0)
            conversion=next(e for e in events if e['kind']=='conversion_entry');self.assertTrue(conversion['same_failed_resource_error'])
            self.assertEqual(conversion['error_object'],resources[1]['error_object'])
            self.assertEqual([e['status'] for e in events if e['kind'] in ('conversion_return','registration_result')],[-43,-43])
            self.assertIn('detached',record['detach'].lower())
            out,err=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
        finally:
            if child.poll() is None:child.kill()
            out,err=child.communicate();(d/'fixture.stdout').write_text(out);(d/'fixture.stderr').write_text(err)
            (d/'terminal.json').write_text(json.dumps(dict(returncode=child.returncode))+'\n')

    def test_nested_attribute_calls_and_exact_return_buffers_across_images(self):
        self.capture_attributes('normal')

    def test_attribute_buffer_cap_is_explicit(self):
        self.capture_attributes('capped')

    def test_unreadable_attribute_pointer_is_not_fabricated(self):
        self.capture_attributes('null-attributes')

    def test_wrong_provider_image_refuses_before_attribute_observation(self):
        self.capture_attributes('wrong-provider')

    def test_descriptor_mount_lookup_uses_exact_target_namespace(self):
        def read(path,*args,**kwargs):
            if str(path)=='/proc/self/mountinfo':return '1 0 0:10 / / rw - tmpfs x rw\n'
            if str(path)=='/proc/123/mountinfo':return '77 1 0:90 / /target rw - btrfs x rw\n'
            raise AssertionError(str(path))
        with patch.object(Path,'read_text',read):
            self.assertEqual(helper.descriptor_mount_device('77',123),(0,90))
            with self.assertRaisesRegex(ValueError,'absent from observer and target'):
                helper.descriptor_mount_device('78',123)

    def test_signals_trap_fault_arguments_error_and_dynamic_return(self):
        self.capture('fault')

    def test_following_operation_detaches(self):
        self.capture('following')

    def test_event_cap_detaches(self):
        self.capture('cap')

    def test_time_bound_detaches(self):
        self.capture('stall')

    def test_wrong_image_refuses_before_release(self):
        self.capture('wrong-image')

    def test_pid_start_mismatch_refuses(self):
        self.capture('wrong-start')

    def capture(self,mode):
        base=Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT','/mnt/DATA/xsim-linux-cache/r53-fixtures')).resolve()
        base.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=base,prefix=mode+'-'))
        binary=d/'fixture'; (d/'fixture.c').write_text(SOURCE)
        built=subprocess.run(['cc','-static','-g','-O0','-o',str(binary),str(d/'fixture.c')],capture_output=True,text=True)
        self.assertEqual(built.returncode,0,built.stderr)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(l.split())==3}
        def stage(name,**kw): return dict(vm=symbols['fixture_'+name],**kw)
        stages=dict(path=stage('path',capture=dict(path='string(rdx)'),add=['node']),node=stage('node',capture=dict(node='rax'),add=['error']),call=stage('call',select_thread=True,capture=dict(node='rsi',flags='rcx'),add=['class']),
                    error=stage('error',selected_only=True,capture=dict(code='rsi',caller='word(rsp)'),next_address='word(rsp)',add=['error_return']),
                    error_return=stage('error_return',selected_only=True,capture=dict(error_object='rax'),add=['error']),
                    **{'class':stage('class',capture=dict(bundle_class='rax'))},
                    returned=stage('return',capture=dict(status='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'),remove=['error']),
                    following=stage('next',once=False,finish=mode=='following'))
        config=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['path','call','returned','following'],stages=stages,release_path=str(d/'go'),helper_directory=str(HELPER.parent))
        if mode=='cap': config['max_events']=2
        if mode=='wrong-image':config['sha256']='0'*64
        if mode=='wrong-start':config['start_ticks']='-1'
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),'stall' if mode=='stall' else 'fault'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            end=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            argv=(['timeout','--signal=INT','--kill-after=3','2'] if mode=='stall' else [])+[shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')]
            result=subprocess.run(argv,capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(result.stdout);(d/'gdb.stderr').write_text(result.stderr)
            rows=[json.loads(l.removeprefix('XSIM_REGISTRATION_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            self.assertEqual(len(rows),1,result.stdout+result.stderr);record=rows[0]
            self.assertEqual(result.returncode,124 if mode=='stall' else 0,result.stderr)
            if mode.startswith('wrong'):
                self.assertEqual(record['outcome'],'observer-error');self.assertTrue(record['error']);self.assertFalse((d/'go').exists());self.assertEqual(record['events'],[])
            else:
                self.assertIsNone(record['error'],result.stdout+result.stderr);self.assertEqual(len(record['traps']),1)
                expected='event-bound' if mode=='cap' else 'following-operation' if mode=='following' else 'bounded' if mode=='stall' else 'fault'
                self.assertEqual(record['outcome'],expected)
                self.assertEqual(record['events'][0]['path'],'/original/MobileCoreTypes.bundle')
                if mode!='cap':
                    self.assertEqual([r['kind'] for r in record['events'][:8]],['path','node','call','class','error','error_return','returned','following'])
                    self.assertEqual(record['events'][2]['flags'],0x11000001)
                    self.assertEqual(record['events'][4]['code'],-50)
                    self.assertEqual(record['events'][5]['error_object'],1234)
                    self.assertEqual(record['events'][6]['status'],-50)
                if mode=='fault':
                    out,err=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
                self.assertIn('detached',record['detach'].lower())
            if child.poll() is None:self.assertIn('TracerPid:\t0',Path('/proc',str(child.pid),'status').read_text())
        finally:
            if child.poll() is None:child.kill()
            out,err=child.communicate();(d/'fixture.stdout').write_text(out);(d/'fixture.stderr').write_text(err)
            (d/'terminal.json').write_text(json.dumps(dict(returncode=child.returncode,mode=mode))+'\n')

    def capture_attributes(self,mode):
        base=Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT','/mnt/DATA/xsim-linux-cache/r53-fixtures')).resolve()
        base.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=base,prefix='attributes-'+mode+'-'))
        provider=r'''
#include <stdint.h>
#include <string.h>
struct attrs {uint16_t count,reserved;uint32_t common,volume,directory,file,fork;};
long fixture_getattrlistat(int fd,const char *path,const struct attrs *a,void *b,unsigned long n,unsigned long options){
 __asm__ volatile(".global fixture_body_check\nfixture_body_check:\nnop");
 if(!a)return -14;
 if(a->volume){__asm__ volatile(".global fixture_reject\nfixture_reject:\nnop");return -22;}
 if(n<4)return -22;
 __asm__ volatile(".global fixture_success\nfixture_success:\nnop");
 memset(b,0x6d,n);*(uint32_t*)b=n;return 0;
}
long fixture_getattrlist(const char *path,const struct attrs *a,void *b,unsigned long n,unsigned long options){
 return fixture_getattrlistat(-100,path,a,b,n,options);
}
'''
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/prctl.h>
static volatile sig_atomic_t handled;
static void handler(int s){handled++;}
struct attrs {uint16_t count,reserved;uint32_t common,volume,directory,file,fork;};
extern long fixture_getattrlist(const char*,const struct attrs*,void*,unsigned long,unsigned long);
extern long fixture_getattrlistat(int,const char*,const struct attrs*,void*,unsigned long,unsigned long);
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 unsigned char buffer[32];memset(buffer,0xa5,sizeof(buffer));
 struct attrs a={5,0,0x4010,0x1000,0,0,0};
 fixture_getattrlist("/outside/before",&a,buffer,sizeof(buffer),0x20);
 __asm__ volatile(".global fixture_property\nfixture_property:\nnop");
 fixture_getattrlist("/selected/bundle",argv[3][0]=='n'?0:&a,buffer,sizeof(buffer),0x20);
 a.common=0x10;a.volume=0;a.directory=2;a.file=0x1000;
 int fd=open("/",O_RDONLY);
 fixture_getattrlistat(fd,"selected-relative",&a,buffer,sizeof(buffer),0x25);
 close(fd);
 __asm__ volatile("xor %%eax,%%eax\n.global fixture_resource_result\nfixture_resource_result:\nnop":::"rax");
 fixture_getattrlist("/outside/after",&a,buffer,sizeof(buffer),0);
 printf("handled=%d\n",handled);fflush(stdout);
 *(volatile int*)0=1;
}
'''
        (d/'provider.c').write_text(provider);(d/'fixture.c').write_text(source)
        for argv in [['cc','-shared','-fPIC','-g','-O0','-o',str(d/'provider.so'),str(d/'provider.c')],
                     ['cc','-g','-O0','-no-pie','-o',str(d/'fixture'),str(d/'fixture.c'),str(d/'provider.so')]]:
            r=subprocess.run(argv,capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
        def symbols(path):
            return {l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm','-n',str(path)],text=True).splitlines() if len(l.split())==3}
        main_symbols=symbols(d/'fixture');provider_symbols=symbols(d/'provider.so')
        def image(path,text_vm):return dict(image=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),text_vm=text_vm,fat_offset=0)
        config=dict(image(d/'fixture',0x400000),images=dict(provider=image(d/'provider.so',0)),initial=['property'],helper_directory=str(HELPER.parent),release_path=str(d/'go'))
        stages=dict(property=dict(vm=main_symbols['fixture_property'],select_thread=True,scope=True,add=['getattr_entry','getattrat_entry','resource_result']),
                    resource_result=dict(vm=main_symbols['fixture_resource_result'],once=False,capture=dict(result='rax'),remove=['getattr_entry','getattrat_entry','getattr_return','getattrat_return','body']))
        for role,kind in [('getattr','getattrlist'),('getattrat','getattrlistat')]:
            stages[role+'_entry']=dict(vm=provider_symbols['fixture_'+kind],image='provider',selected_only=True,remember=True,
                capture=dict(request="attr_request('"+kind+"',r)"),next_address='word(rsp)',add=[role+'_return'])
            stages[role+'_return']=dict(vm=0,selected_only=True,capture=dict(response="attr_result(saved['"+role+"_entry']['request'],rax)"),add=[role+'_entry'])
        stages['getattrat_entry']['next_stage']="'body'"
        stages['body']=dict(vm=provider_symbols['fixture_body_check'],image='provider',selected_only=True,
                            capture=dict(attributes="attrlist(saved['getattrat_entry']['request']['attributes']['address'])"),
                            next_stage="'reject' if saved['getattrat_entry']['request']['attributes'].get('volume',0) else 'success'")
        for name in ['reject','success']:
            stages[name]=dict(vm=provider_symbols['fixture_'+name],image='provider',selected_only=True)
        stages['getattrat_return']['remove']=['reject','success']
        stages['resource_result']['remove']+=['reject','success']
        config['stages']=stages
        if mode=='capped':config['max_attribute_bytes']=8
        if mode=='wrong-provider':config['images']['provider']['sha256']='0'*64
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),'null' if mode=='null-attributes' else 'valid'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            end=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            r=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(r.stdout);(d/'gdb.stderr').write_text(r.stderr)
            self.assertEqual(r.returncode,0,r.stderr)
            rows=[json.loads(l.removeprefix('XSIM_REGISTRATION_RESULT ')) for l in r.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            self.assertEqual(len(rows),1,r.stdout+r.stderr);record=rows[0]
            if mode=='wrong-provider':
                self.assertEqual(record['outcome'],'observer-error');self.assertIn('verified mapped image',record['error'])
                self.assertEqual([e['kind'] for e in record['events']],['property'])
            else:
                self.assertIsNone(record['error'],r.stdout+r.stderr);self.assertEqual(record['outcome'],'fault');self.assertEqual(len(record['traps']),1)
                entries=[e['request'] for e in record['events'] if 'request' in e];returns=[e['response'] for e in record['events'] if 'response' in e]
                self.assertEqual(len(entries),3);self.assertEqual(len(returns),3)
                self.assertEqual([e['path'] for e in entries],['/selected/bundle','/selected/bundle','selected-relative'])
                self.assertEqual([e['scope']['role'] for e in entries],['property']*3)
                self.assertEqual([e['scope']['event_index'] for e in entries],[0]*3)
                self.assertEqual(entries[1]['dirfd'],-100);self.assertGreaterEqual(entries[2]['dirfd'],0);self.assertEqual(entries[2]['dirfd_link']['path'],'/')
                self.assertEqual(entries[0]['capacity'],32);self.assertEqual(entries[0]['options'],0x20)
                if mode=='null-attributes':self.assertEqual(entries[0]['attributes']['unavailable'],'null attribute pointer')
                else:
                    a=entries[0]['attributes'];self.assertEqual([a[k] for k in ['count','reserved','common','volume','directory','file','fork']],[5,0,0x4010,0x1000,0,0,0])
                self.assertEqual([e['raw_result_signed64'] for e in returns],[-14,-14,0] if mode=='null-attributes' else [-22,-22,0])
                self.assertTrue(returns[0]['buffer_unchanged']);self.assertFalse(returns[2]['buffer_unchanged'])
                after=returns[2]['buffer_after'];self.assertEqual(after['captured_length'],8 if mode=='capped' else 32);self.assertEqual(after['capped'],mode=='capped')
                self.assertEqual(bytes.fromhex(after['bytes'])[:8],b'\x20\x00\x00\x00mmmm')
                self.assertEqual(len([e for e in record['events'] if e['kind']=='resource_result']),1)
                self.assertEqual(len([e for e in record['events'] if e['kind']=='reject']),0 if mode=='null-attributes' else 1)
                self.assertEqual(len([e for e in record['events'] if e['kind']=='success']),1)
            self.assertIn('detached',record['detach'].lower())
            out,err=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
        finally:
            if child.poll() is None:child.kill()
            out,err=child.communicate();(d/'fixture.stdout').write_text(out);(d/'fixture.stderr').write_text(err)
            (d/'terminal.json').write_text(json.dumps(dict(returncode=child.returncode,mode=mode))+'\n')


if __name__=='__main__':unittest.main()
