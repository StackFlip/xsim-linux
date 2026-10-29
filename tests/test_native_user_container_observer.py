"""Qualify the exact renderer on synthetic signal, breakpoint and fault paths."""
from tests.test_lsd_registration_observer import RegistrationObserverTests
from tools.observe_native_user_container import render
from tools.observe_native_trampoline import packet
from unittest.mock import patch
import struct

class Qualification(RegistrationObserverTests):
    def setUp(self):
        p=patch('tests.test_lsd_registration_observer.render',render)
        p.start();self.addCleanup(p.stop)
    def test_packet_keeps_body_and_port_names(self):
        raw=struct.pack('<IIIIIi',0x80001513,92,100,200,0,704)+bytes(68)
        result=packet(lambda a,n:raw[:n],0x1234,92)
        self.assertEqual(result['id'],704)
        self.assertEqual(result['remote'],100)
        self.assertEqual(result['hex'],raw.hex())
        self.assertIsNone(packet(None,0,92))

    def test_actual_transport_handler_and_bounded_ool_expressions(self):
        import hashlib,json,subprocess,shutil,os,signal,tempfile,time
        from pathlib import Path
        from tools.observe_native_trampoline import capture_stages
        root=Path('/mnt/DATA/xsim-linux-cache/port-join-qualification');root.mkdir(exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=root))
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <sys/prctl.h>
static void signal_handler(int s){}
static unsigned char body[3039]="representative trampoline OOL";
struct __attribute__((packed)) packet {uint32_t bits,size,remote,local,voucher;int32_t id;uint32_t count;uint64_t address;uint8_t dealloc,copy,pad,type;uint32_t length;unsigned char tail[48];};
static struct packet p={0x80001513,92,5123,1543,0,704,1,0,0,1,0,1,3039};
__attribute__((noinline)) long transport(void*a,long options,long send,long receive,long port,long timeout,long priority,void*out){return 0;}
__attribute__((noinline)) long demux(void*a,void*b){return 1;}
int main(int argc,char**argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);alarm(15);signal(SIGRTMIN+1,signal_handler);signal(SIGTRAP,signal_handler);p.address=(uintptr_t)body;
FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");demux(&p,&p);transport(&p,3,92,48,1543,0,0,&p);*(volatile int*)0=1;}
'''
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        stages=dict(lsd_entry=dict(vm=symbols['demux'],static_add=['entry'],capture=dict(backtrace='user_wait()')),entry=dict(vm=symbols['transport'],once=False,capture=dict(transport='user_enter(r)'),next_address='word(rsp)',add=['return']),
                    **{'return':dict(vm=0,capture=dict(transport='user_leave(r)'))})
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['lsd_entry'],stages=stages,release_path=str(d/'go'))
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            deadline=time.monotonic()+4
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'stdout').write_text(result.stdout);(d/'stderr').write_text(result.stderr)
            rows=[json.loads(l.removeprefix('XSIM_REGISTRATION_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            self.assertEqual(len(rows),1,result.stdout+result.stderr);record=rows[0]
            self.assertIsNone(record['error'],result.stdout+result.stderr)
            self.assertEqual(record['outcome'],'fault');self.assertEqual(len(record['traps']),1)
            self.assertEqual(record['events'][0]['kind'],'lsd_entry')
            self.assertTrue(all(len(e['lifetime'])==4 for e in record['events']))
            entry=next(e for e in record['events'] if e['kind']=='entry')['transport']
            returned=next(e for e in record['events'] if e['kind']=='return')['transport']
            self.assertEqual(entry['packet']['id'],704)
            self.assertEqual(entry['packet']['ool'][0]['size'],3039)
            self.assertEqual(returned['entry']['packet'],entry['packet'])
            self.assertEqual(returned['response']['id'],704)
            self.assertEqual(returned['raw_result'],0)
            self.assertEqual(len(entry['lifetime']),4)
            self.assertEqual(record['user_pending'],[])
            self.assertIn('backtrace',record['final_user_wait'])
            task=next(t for t in record['final_user_wait']['tasks'] if t['tid']==child.pid)
            self.assertIn('stat',task)
            self.assertEqual(task['stat'].split(')')[-1].split()[19],record['events'][0]['lifetime'][3])
            self.assertTrue(entry['frame_pointers']['candidates'])
            self.assertTrue(entry['frame_pointers']['candidates'][0]['return_mapping'])
            self.assertTrue(entry['frames']['candidates'])
            self.assertIn('unvalidated',entry['frames']['interpretation'])
            self.assertIn('detached',record['detach'].lower())
            child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV)
        finally:
            if child.poll() is None:child.kill()
            child.communicate()

class StagingTests(__import__('unittest').TestCase):
    def test_user_call_uses_four_sites_and_restores_volume_continuation(self):
        import json
        from pathlib import Path
        from tools.observe_native_user_container import configure
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/native-launchctl-start-reply-20261029-r1/run/attempt3/volume-config.json').read_text())
        config=configure(original,Path('/mnt/DATA/xsim-linux-cache/native-lsd-volume-attributes-20261028-r1/build-attempt1/provider/libsystem_kernel.dylib'))
        self.assertEqual(config['initial'],['user_entry'])
        for name in ('readiness_rpc_entry','readiness_rpc_return'):
            self.assertFalse(config['stages'][name]['selected_only'])
            self.assertFalse(config['stages'][name]['once'])
            self.assertIn(name,config['stages']['user_entry']['remove'])
        entry=config['stages']['user_entry']
        self.assertEqual(len(entry['add']+entry['static_add']),4)
        for role in ('user_rpc_entry','user_rpc_return'):
            self.assertTrue(config['stages'][role]['selected_only'])
        ret=config['stages']['user_outer_return']
        self.assertEqual(set(ret['remove']),{'user_path','user_rpc_entry','user_rpc_return'})
        self.assertEqual(ret['static_add'],['call'])

    def test_readiness_uses_real_lsd_entry_and_defers_core_services(self):
        from pathlib import Path
        import json
        from tools.observe_native_user_container import stage_readiness
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/native-parent-entry-readiness-20261029-r1/run/attempt1/volume-config.json').read_text())
        image=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/libexec/lsd')
        from types import SimpleNamespace
        raw=bytearray(64);struct.pack_into('<Q',raw,8,0x1234)
        fake=SimpleNamespace(data=bytes(raw),commands=[(0x80000028,0,24)],segments=[SimpleNamespace(name='__TEXT',address=0x100000000)])
        with patch('pathlib.Path.read_bytes',return_value=bytes(raw)),patch('xsim.macho.MachO',return_value=fake):
            config=stage_readiness(original,image)
        self.assertEqual(config['stages']['lsd_entry']['vm'],0x100001234)
        self.assertEqual(config['initial'],['lsd_entry'])
        self.assertEqual(config['stages']['lsd_entry']['static_add'],['user_entry','readiness_rpc_entry','readiness_rpc_return'])
        self.assertEqual(config['stages']['user_entry']['image'],'user_core_services')
        self.assertEqual(config['images']['user_core_services']['image'],'/System/Library/Frameworks/CoreServices.framework/CoreServices')

    def test_raw_zero_return_candidate_does_not_read_negative_address(self):
        from tools.observe_native_user_container import HELPERS
        from types import SimpleNamespace
        ns=dict(pathlib=SimpleNamespace(Path=lambda p:SimpleNamespace(read_text=lambda:'1000-2000 rw-p 0000 00:00 0')),pid=1,
                memory=lambda a,n:bytes(n),opaque=lambda a,n:(_ for _ in ()).throw(AssertionError('unexpected instruction read')))
        exec(HELPERS,ns)
        result=ns['user_chain'](dict(rbp=0x1100,rsp=0x1000))
        self.assertEqual(result['candidates'][0]['return_pc'],0)
        self.assertIsNone(result['candidates'][0]['preceding_bytes'])
