"""Qualify the exact renderer on synthetic signal, breakpoint and fault paths."""
from tests.test_lsd_registration_observer import RegistrationObserverTests
from tools.observe_native_launchctl_reply import render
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
raise(SIGRTMIN+1);__asm__ volatile("int3");transport(&p,3,92,48,1543,0,0,&p);demux(&p,&p);*(volatile int*)0=1;}
'''
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        stages=dict(entry=dict(vm=symbols['transport'],once=False,capture=dict(transport='enter(r)'),next_address='word(rsp)',add=['return']),
                    **{'return':dict(vm=0,capture=dict(transport='leave(r)',public='public_return(r)'))})
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['entry'],stages=stages,release_path=str(d/'go'))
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
            entry=next(e for e in record['events'] if e['kind']=='entry')['transport']
            returned=next(e for e in record['events'] if e['kind']=='return')['transport']
            self.assertEqual(entry['packet']['id'],704)
            self.assertEqual(entry['packet']['ool'][0]['size'],3039)
            self.assertEqual(returned['entry']['packet'],entry['packet'])
            self.assertEqual(returned['response']['id'],704)
            self.assertEqual(returned['raw_result'],0)
            self.assertEqual(len(entry['thread']),5)
            self.assertTrue(all(str(x).isdigit() for x in entry['thread'][-2:]))
            public=next(e for e in record['events'] if e['kind']=='return')['public']
            self.assertEqual(public['last_trap_return'],returned)
            self.assertIn('detached',record['detach'].lower())
            child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV)
        finally:
            if child.poll() is None:child.kill()
            child.communicate()

class SelectionTests(__import__('unittest').TestCase):
    def test_tank_and_inherited_parent_maps_do_not_select_parent(self):
        from tools.observe_native_launchctl_reply import select_role
        for path in ('/RuntimeRoot/sbin/launchd_sim_trampoline','/RuntimeRoot/sbin/launchd_sim'):
            self.assertIsNone(select_role({'pid':61},'1000-2000 r-xp 0000 00:01 7 '+path,{60}))
        self.assertIsNone(select_role({'pid':60},'',{60}))
        self.assertEqual(select_role({'pid':60},'1000-2000 r-xp 0000 00:01 7 /RuntimeRoot/sbin/launchd_sim',{60}),'parent')

    def test_all_four_transport_and_public_sites_are_initially_armed(self):
        from pathlib import Path
        from tools.observe_native_launchctl_reply import configure
        config=configure(Path('/mnt/DATA/xsim-linux-cache/native-lsd-volume-attributes-20261028-r1/build-attempt1/provider/libsystem_kernel.dylib'))
        self.assertEqual(set(config['initial']),{'entry','return','public_msg','public_overwrite'})
        self.assertEqual(config['stages']['entry']['vm'],0x795d0)
        self.assertEqual(config['stages']['return']['vm'],0x79651)
