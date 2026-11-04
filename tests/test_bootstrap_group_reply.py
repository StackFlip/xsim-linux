"""Qualify the actual rendered observer/controller on authored host code only."""

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import tempfile
import time
import unittest

from tools import observe_bootstrap_group_reply as observer
from tools import observer_mapped_image


# The frame layout and short-circuit checks follow the pinned disassembly, but
# this is authored Linux code: no Apple bytes, runtime, container or guest state.
SOURCE = r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile sig_atomic_t handled;
static int scenario;
static void handler(int s){handled++;}
static void u32(void *p,int n,uint32_t v){memcpy((char*)p+n,&v,4);}
void make_request(unsigned char *p,void *output){
 memset(p,0,128);u32(p,0,0x1513);u32(p,4,60);u32(p,8,0x103);
 u32(p,12,0x207);u32(p,20,716210);p[28]=1;u32(p,32,18);u32(p,36,16);
 memcpy(p+44,&output,8);
}
int transport(unsigned char *p){
 void *output;memcpy(&output,p+44,8);
 memset(p,0,128);u32(p,0,0x12);u32(p,4,44);u32(p,12,0x207);
 u32(p,20,716310);p[28]=1;u32(p,36,-45);u32(p,40,0);
 switch(scenario){
 case 1:u32(p,20,716309);break;
 case 2:u32(p,8,1);break;
 case 3:u32(p,0,0x80000012);break;
 case 4:u32(p,4,52);break;
 case 5:p[28]=0;break;
 case 6:u32(p,32,-300);break;
 case 7:return 0x10000002;
 case 8:return 0x10004003;
 case 9:u32(p,36,0);u32(p,40,2);u32(output,0,202);u32(output,4,0);break;
 case 10:u32(p,0,0x7fffffff);u32(p,12,0xffffffff);u32(p,16,0xffffffff);
  p[24]=p[25]=p[26]=p[27]=p[29]=p[30]=p[31]=255;break;
 case 11:printf("handled=%d before-transport-fault\n",handled);fflush(stdout);
  *(volatile int*)0=1;
 }
 return 0;
}
extern long wrapper(void *);
__asm__(
 ".text\n.global wrapper\nwrapper:\npush %rbp\nmov %rsp,%rbp\n"
 "call group_helper\n.global fixture_caller\nfixture_caller:\nleave\nret\n"
 ".global group_helper\ngroup_helper:\npush %rbp\nmov %rsp,%rbp\nsub $144,%rsp\n"
 "mov %rdi,%rsi\nlea -128(%rbp),%rdi\ncall make_request\n"
 "lea -128(%rbp),%rdi\nmov $3,%esi\nmov $60,%edx\nmov $128,%ecx\n"
 "mov $0x207,%r8d\nxor %r9d,%r9d\nmovq $0,(%rsp)\n"
 ".global fixture_request\nfixture_request:\ncall transport\n"
 ".global fixture_reply\nfixture_reply:\ntest %eax,%eax\njz valid_transport\n"
 "mov %eax,%ecx\nand $-2,%ecx\ncmp $0x10000002,%ecx\nsete %cl\n"
 "cmp $0x10000010,%eax\nsete %al\nor %cl,%al\nmovzbl %al,%eax\n"
 "add $-65537,%rax\njmp fixture_result\nvalid_transport:\n"
 "cmpl $716310,-108(%rbp)\njne rejected\ncmpl $0,-120(%rbp)\njne rejected\n"
 "cmpl $0,-128(%rbp)\njs rejected\ncmpl $44,-124(%rbp)\njne rejected\n"
 "cmpb $1,-100(%rbp)\njne rejected\ncmpl $0,-96(%rbp)\njne rejected\n"
 ".global fixture_accepted\nfixture_accepted:\nmovslq -92(%rbp),%rcx\n"
 "test %rcx,%rcx\nmov -88(%rbp),%eax\ncmovne %rcx,%rax\njmp fixture_result\n"
 "rejected:\n.global fixture_rejected\nfixture_rejected:\nmov $-45,%rax\n"
 ".global fixture_result\nfixture_result:\nadd $144,%rsp\npop %rbp\nret\n");
int main(int argc,char **argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);scenario=atoi(argv[3]);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 if(scenario==99)usleep(700000);
 unsigned char output[64];memset(output,0xa5,sizeof(output));
 long result=wrapper(output);
 printf("handled=%d result=%ld\n",handled,result);fflush(stdout);
 *(volatile int*)0=1;
}
'''


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def frame():
    return dict(zip(observer.FRAME_KEYS,
        (101, '123', 102, '124', 'boot', 'pid:[123]', 7, 1000, 800, 900, 872)))


class GroupReplyTests(unittest.TestCase):
    def test_fixed_configuration_and_generated_hardware_sites(self):
        self.assertIn('checked_image_site', Path(observer_mapped_image.__file__).read_text())
        cfg = observer.configuration(dict(pid=101, start='123'), 7)
        self.assertEqual(cfg['sha256'], observer.BASE_SHA)
        self.assertEqual(cfg['image'], '/libxsim_kernel_base.dylib')
        self.assertEqual(cfg['extra_images'][0]['sha256'], observer.TOP_SHA)
        self.assertEqual(cfg['main_image']['sha256'], observer.LSD_SHA)
        self.assertEqual([cfg['stages'][n]['vm'] for n in
            ('group_request','group_reply','group_result')], [0x11dad,0x11db2,0x11e20])
        script = observer.render(cfg)
        self.assertIn('gdb.BP_HARDWARE_BREAKPOINT', script)
        self.assertNotIn('gdb.BP_BREAKPOINT,', script)
        self.assertNotIn('write_memory', script)
        self.assertNotIn('0x1db69e', script)
        for process, sequence, seconds in [(dict(pid=0,start='1'),0,1),
                (dict(pid=1,start='0'),0,1), (dict(pid=1,start='1'),-1,1),
                (dict(pid=1,start='1'),0,float('nan'))]:
            with self.assertRaises(ValueError): observer.configuration(process,sequence,seconds)

    def test_missing_ambiguous_and_mismatched_joins_stay_unproved(self):
        c = frame()
        self.assertEqual(observer.paired_frame([c], c)['status'], 'paired_stopped_client_frame')
        self.assertEqual(observer.paired_frame([], c)['status'], 'unproved')
        self.assertEqual(observer.paired_frame([c,c], c)['reason'], 'ambiguous_frame')
        for key in observer.FRAME_KEYS:
            with self.subTest(key=key):
                missing = dict(c); missing.pop(key)
                self.assertEqual(observer.paired_frame([c],missing)['status'], 'unproved')
                mismatch = dict(c, **{key: 'different'})
                self.assertEqual(observer.paired_frame([c],mismatch)['status'], 'unproved')
                self.assertEqual(observer.paired_frame([missing],c)['status'], 'unproved')

    def test_no_guest_identity_is_imported_even_from_supplied_equal_keys(self):
        c = dict(frame(), guest_pid=11, guest_tid=12, audit_generation=13)
        request = struct.pack('<6I8sIIIQQ',0x1513,60,0x103,0x207,0,716210,
                              b'\0\0\0\0\1\0\0\0',18,16,0,1234,0)
        reply = struct.pack('<6I8siiI',0x12,44,0,0x207,0,716310,
                            b'\0\0\0\0\1\0\0\0',0,-45,0)
        req = dict(context=c, raw=request.hex(), output={})
        post = dict(context=c, raw=reply.hex(), transport_status=0, output={})
        final = dict(context=c, signed_return=-45, validation_branch='accepted')
        result = observer.client_receipt(req, post, final)
        self.assertEqual(result['server_join']['status'],'unproved')
        # No registered guest provenance is accepted by this client-only module.
        self.assertEqual(result['decoded']['request_reply_join']['status'], 'unproved')
        changed_branch = dict(final, validation_branch='rejected')
        self.assertFalse(observer.client_receipt(req,post,changed_branch)['agrees_with_pinned_client'])
        bad = copy.deepcopy(final);bad['context']['sequence'] += 1
        with self.assertRaises(ValueError): observer.client_receipt(req,post,bad)

    def capture(self, scenario=0, finish=False, wrong=None, seconds=3):
        self.assertIsNotNone(shutil.which('gdb'), 'host gdb required for qualification')
        saved_root = os.environ.get('XSIM_GROUP_REPLY_QUALIFICATION_OUTPUT')
        saved = None
        if saved_root:
            Path(saved_root).mkdir(parents=True, exist_ok=True)
            saved = Path(tempfile.mkdtemp(prefix='host-', dir=saved_root))
        with tempfile.TemporaryDirectory(prefix='group-reply-fixture-') as temporary:
            d = Path(temporary)
            (d/'fixture.c').write_text(SOURCE)
            command = ['cc','-static','-g','-O0','-fno-omit-frame-pointer','-no-pie','-o',str(d/'fixture'),str(d/'fixture.c')]
            started = time.time()
            build = subprocess.run(command, capture_output=True)
            if saved:
                for name,data in [('stdout',build.stdout),('stderr',build.stderr)]:
                    (saved/('compile.'+name)).write_bytes(data)
                (saved/'compile.command.json').write_text(json.dumps(dict(command=command,
                    exit_code=build.returncode, elapsed_seconds=time.time()-started,
                    source_sha256=hashlib.sha256(SOURCE.encode()).hexdigest()),indent=2)+'\n')
            self.assertEqual(build.returncode,0,build.stderr.decode())
            symbols = {v[2]:int(v[0],16) for line in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines()
                       if len(v:=line.split())==3}
            child_command = [str(d/'fixture'),str(d/'ready'),str(d/'go'),str(scenario)]
            child_started = time.time()
            child = subprocess.Popen(child_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+3
                while not (d/'ready').exists() and time.monotonic()<deadline: time.sleep(.01)
                self.assertTrue((d/'ready').exists())
                raw = Path('/proc',str(child.pid),'stat').read_text()
                start = raw[raw.rindex(')')+2:].split()[19]
                cfg = observer.configuration(dict(pid=child.pid,start=start), 7, seconds)
                cfg.update(image=str(d/'fixture'),sha256=sha(d/'fixture'),text_vm=0x400000,
                    main_image=dict(suffix=str(d/'fixture'),sha256=sha(d/'fixture')),
                    extra_images=[],caller_vm=symbols['fixture_caller'], release_path=str(d/'go'))
                for role in ('request','reply','accepted','rejected','result'):
                    cfg['stages']['group_'+role]['vm'] = symbols['fixture_'+role]
                cfg['stages']['group_result']['finish'] = finish
                if wrong=='start': cfg['start_ticks']='1'
                if wrong=='image': cfg['sha256']='0'*64
                if wrong:
                    with self.assertRaises(RuntimeError): observer.run_observer(cfg,d/'capture')
                    self.assertFalse((d/'go').exists())
                    (d/'go').touch()
                    result = None
                else:
                    result = observer.run_observer(cfg,d/'capture')
                stdout,stderr = child.communicate(timeout=5)
                self.assertEqual(child.returncode,-signal.SIGSEGV)
                self.assertIn(b'handled=2 ',stdout)
                if saved:
                    (saved/'fixture.stdout').write_bytes(stdout)
                    (saved/'fixture.stderr').write_bytes(stderr)
                    (saved/'fixture.command.json').write_text(json.dumps(dict(command=child_command,
                        exit_code=child.returncode,started_unix_time=child_started,
                        elapsed_seconds=time.time()-child_started, executable_sha256=sha(d/'fixture'),
                        stdout_sha256=hashlib.sha256(stdout).hexdigest(),
                        stderr_sha256=hashlib.sha256(stderr).hexdigest()),indent=2)+'\n')
                if result:
                    self.assertIsNone(result['error'])
                    self.assertEqual(len(result['traps']),1)
                    self.assertIn('detached',result['detach'].lower())
                    if scenario == 11:
                        self.assertEqual([r['kind'] for r in result['events']],
                            ['group_request','fault_delivery'])
                    elif scenario != 99:
                        events = [r for r in result['events'] if r['kind'].startswith('group_')]
                        branch = ([] if scenario in (7,8) else
                                  ['group_rejected' if 1 <= scenario <= 6 else 'group_accepted'])
                        self.assertEqual([e['kind'] for e in events],
                            ['group_request','group_reply',*branch,'group_result'])
                        self.assertEqual(len(bytes.fromhex(events[0]['capture']['raw'])),128)
                        self.assertEqual(len(bytes.fromhex(events[1]['capture']['raw'])),128)
                        receipt = events[-1]['capture']['receipt']
                        self.assertTrue(receipt['agrees_with_pinned_client'])
                        self.assertEqual(receipt['decoded']['request']['operation'],18)
                        self.assertEqual(receipt['decoded']['server_state']['join']['status'],'unproved')
                        self.assertIsNone(receipt['decoded']['server_state']['credential'])
                        return result,receipt
                return result,None
            finally:
                if child.poll() is None: child.kill()
                child.communicate()
                if saved and (d/'capture').exists():
                    shutil.copytree(d/'capture',saved/'capture')

    def test_generated_observer_passes_rt_trap_then_delivers_fault(self):
        result,receipt = self.capture()
        self.assertEqual(result['outcome'],'fault')
        self.assertEqual(receipt['decoded']['reply']['validation'],'accepted')
        self.assertEqual(receipt['actual_send_thread_return'],-45)

    def test_controller_finishes_one_pair_and_preserves_later_fault(self):
        result,_ = self.capture(finish=True)
        self.assertEqual(result['outcome'],'following-operation')

    def test_default_finish_policy_preserves_fault_during_transport_without_pair(self):
        result,receipt = self.capture(11,finish=True)
        self.assertEqual(result['outcome'],'fault')
        self.assertIsNone(receipt)

    def test_generated_observer_exercises_all_six_real_wire_rejections(self):
        for scenario,field in enumerate(('id','remote','complex_bit','size','ndr[4]','mig_status'),1):
            with self.subTest(field=field):
                _,receipt = self.capture(scenario)
                self.assertEqual(receipt['decoded']['reply']['rejection'],field)
                self.assertEqual(receipt['actual_send_thread_return'],-45)

    def test_transport_failure_success_and_unchecked_fields(self):
        for scenario in (7,8,9,10):
            with self.subTest(scenario=scenario):
                _,receipt = self.capture(scenario)
                reply = receipt['decoded']['reply']
                if scenario in (7,8):
                    self.assertEqual(reply['validation'],'not_executed')
                    self.assertEqual(receipt['actual_send_thread_return'],-65536 if scenario==7 else -65537)
                else:
                    self.assertEqual(reply['validation'],'accepted')
                if scenario==9:
                    self.assertEqual(receipt['actual_send_thread_return'],2)
                    self.assertIsNone(receipt['decoded']['output']['groups_after'])

    def test_timeout_detaches_without_inventing_a_pair(self):
        result,receipt = self.capture(99,seconds=.2)
        self.assertEqual(result['outcome'],'bounded')
        self.assertFalse(any(r['kind'].startswith('group_') for r in result['events']))
        self.assertIsNone(receipt)

    def test_wrong_image_and_lifetime_refuse_before_release(self):
        for wrong in ('start','image'):
            with self.subTest(wrong=wrong): self.capture(wrong=wrong)


if __name__ == '__main__':
    unittest.main()
