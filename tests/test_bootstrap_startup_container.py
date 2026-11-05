"""Qualify the actual generated observer on authored host processes, never Docker."""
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
from contextlib import nullcontext
from unittest.mock import patch

from tools import observe_bootstrap_startup_container as observer
from tools import launch_qualified_observer


SOURCE = r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <pthread.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
int scenario, count; volatile sig_atomic_t handled;
char identifier[]="com.apple.lsd", path[]="/authored/system/container";
unsigned char message_object[512], payload[128], channel[160];
const char *destination_go,*destination_done;
void final_send_impl(void){FILE*f=fopen(destination_go,"w");if(f)fclose(f);
 while(access(destination_done,F_OK))usleep(1000);}
static void handler(int s){handled++;}
extern void dispatch_entry(void*,void*,int);
extern void* outer(void);
void* other(void* p){dispatch_entry(channel,message_object,4);return 0;}
void run_other(void){pthread_t t;pthread_create(&t,0,other,0);pthread_join(t,0);}
int receive_impl(void *buf,int options,int send,int size,int port,int timeout,int notify){
 if(scenario==2)usleep(750000);
 if(scenario==3){printf("handled=%d receive-fault\n",handled);fflush(stdout);*(volatile int*)0=1;}
 uint32_t words[]={0x12,48,0,0xa03,0,0x40000000};memcpy(buf,words,24);
 if(scenario==1 && count++==0){((uint32_t*)buf)[1]=0x4000;return 0x10004004;}
 return 0;
}
__asm__(
 ".text\n.global outer\nouter:\npush %rbp\nmov %rsp,%rbp\ncall container_wrapper\n"
 ".global outer_return\nouter_return:\nleave\nret\n"
 "container_wrapper:\npush %rbp\nmov %rsp,%rbp\nsub $0x450,%rsp\n"
 "lea identifier(%rip),%rdi\nlea -0x448(%rbp),%rsi\nmovq $1,(%rsi)\n"
 ".global container_call\ncontainer_call:\ncall container_helper\n"
 ".global container_return\ncontainer_return:\ntest %rax,%rax\nleave\nret\n"
 "container_helper:\npush %rbp\nmov %rsp,%rbp\nsub $16,%rsp\nmov %rsi,-8(%rbp)\n"
 "cmpl $4,scenario(%rip)\njne 1f\ncall run_other\n1:\n"
 "cmpl $5,scenario(%rip)\njne 2f\nmov (%rbp),%rax\nmov %rax,-16(%rbp)\nmovq $0,(%rbp)\n2:\n"
 "lea channel(%rip),%rdi\nlea message_object(%rip),%rsi\nmov $4,%edx\ncall dispatch_entry\n"
 "cmpl $5,scenario(%rip)\njne 3f\nmov -16(%rbp),%rax\nmov %rax,(%rbp)\n3:\n"
 "lea path(%rip),%rax\ncmpl $6,scenario(%rip)\njne 4f\nmov -8(%rbp),%rcx\nmovq $51,(%rcx)\nxor %eax,%eax\n4:\nleave\nret\n"
 ".global dispatch_entry\ndispatch_entry:\npush %rbp\nmov %rsp,%rbp\nsub $0x100,%rsp\n"
 "mov %rdi,-0x58(%rbp)\nmovq $0xa03,-0x38(%rbp)\nmov %rsp,-0x48(%rbp)\n"
 "movq $0x2703,-0x68(%rbp)\nsub $0x4000,%rsp\n"
 "cmpl $11,scenario(%rip)\njne 6f\ncall send_helper\n6:\n"
 "5:\nsub $16,%rsp\nlea 16(%rsp),%rdi\nmov $0x700420e,%esi\nxor %edx,%edx\n"
 "mov $0x4000,%ecx\nmov $0xa03,%r8d\nxor %r9d,%r9d\nmovq $0x2703,(%rsp)\n"
 ".global receive_pre\nreceive_pre:\ncall receive_impl\n"
 ".global receive_post\nreceive_post:\nadd $16,%rsp\ncmp $0x10004004,%eax\nje 5b\nleave\nret\n"
 "send_helper:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %r14\nsub $0x80,%rsp\n"
 "lea channel(%rip),%rax\nmov %rax,-0x70(%rbp)\nlea message_object(%rip),%r14\nlea 0x58(%r14),%rbx\n"
 ".global final_send\nfinal_send:\ncall final_send_impl\nlea -16(%rbp),%rsp\npop %r14\npop %rbx\nleave\nret\n");
int main(int argc,char**argv){
 struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);
 alarm(15);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);scenario=atoi(argv[3]);
 if(scenario==11){destination_go=argv[4];destination_done=argv[6];}
 if(scenario==10){
  unsigned char *p=(void*)0x401000;
  if(mprotect(p,4096,PROT_READ|PROT_WRITE|PROT_EXEC))return 93;
  *p^=1;
  if(mprotect(p,4096,PROT_READ|PROT_EXEC))return 94;
 }
 if(scenario==8 || scenario==9){
  int fd=open("/proc/self/exe",O_RDONLY);struct stat st;fstat(fd,&st);
  off_t offset=(st.st_size/4096-3)*4096;
  for(int i=0;i<3;i++)if(mmap((void*)(uintptr_t)(0x2000000+i*0x4000),4096,
      PROT_READ|PROT_EXEC,MAP_PRIVATE|MAP_FIXED_NOREPLACE,fd,offset+i*4096)==MAP_FAILED)return 91;
  if(scenario==9 && mmap((void*)0x2100000,4096,PROT_READ|PROT_EXEC,
      MAP_PRIVATE|MAP_FIXED_NOREPLACE,fd,4096)==MAP_FAILED)return 92;
  close(fd);
 }
 uint32_t header[]={0x1513,48,0x103,0xa03,0,0x40000000};
 memcpy(payload,header,24);memcpy(message_object+0x58,header,24);
 if(scenario==11){uint32_t h[]={0x1513,292,5555,6666,0,0x40000000};
  memcpy(message_object+0x58,h,24);FILE*b=fopen(argv[5],"rb");fread(message_object+0x58+24,1,268,b);fclose(b);}
 if(scenario==7){*(uint32_t*)(message_object+0x48)=1;void*p=payload;memcpy(message_object+0x58,&p,8);}
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 outer();printf("handled=%d done\n",handled);fflush(stdout);*(volatile int*)0=1;
}
'''


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def identity():
    return dict(pid=10, start='20', tid=11, thread_start='21', boot_id='boot', pid_namespace='ns')


class FakeMemory:
    def __init__(self):
        self.data = {}
        self.calls = []
        self.memory = observer.Memory(self.read,
            '100000-200000 rw-p 00000000 00:00 0 [stack]\n'
            '300000-310000 r-xp 00000000 00:00 1 /authored\n'
            '400000-410000 rw-p 00000000 00:00 0 [data]\n')

    def put(self, address, data):
        self.data.update({address+i: byte for i, byte in enumerate(data)})

    def words(self, address, *values):
        self.put(address, struct.pack('<'+'Q'*len(values), *values))

    def read(self, address, size):
        self.calls.append((address, size))
        return bytes(self.data.get(address+i, 0) for i in range(size))


class StateTests(unittest.TestCase):
    def setUp(self):
        self.config = observer.configuration(dict(pid=10, start='20'), 4)
        self.addresses = dict(zip(observer.SITES, range(0x300100, 0x300700, 0x100)))
        self.state = observer.Observation(self.config, self.addresses)
        self.fake = FakeMemory()
        self.mem = self.fake.memory
        self.container_frame = 0x110000
        self.helper_frame = 0x10fb80
        self.dispatch_frame = 0x10fb00
        self.fake.words(self.container_frame, 0x110100, self.addresses['outer_return'])
        self.fake.words(0x110100, 0, 0x300f00)
        self.fake.words(self.helper_frame, self.container_frame, self.addresses['container_return'])
        self.fake.words(self.dispatch_frame, self.helper_frame, 0x300f10)
        self.fake.put(0x400000, b'com.apple.lsd\0')
        self.fake.put(0x400100, b'/test/path\0')
        self.fake.words(self.container_frame-0x448, 1)
        self.fake.put(0x401058, struct.pack('<6I', 0x1513, 24, 1, 2, 0, 123))
        self.r = dict(rbp=self.container_frame, rsp=self.container_frame-0x450,
                      rdi=0x400000, rsi=self.container_frame-0x448, rax=0,
                      rdx=4, rcx=0, r8=0, r9=0, rip=self.addresses['container_call'])

    def hit(self, role, r=None, context=None):
        self.state.hit(role, context or identity(), r or self.r, self.mem)

    def join(self):
        self.hit('container_call')
        self.fake.words(self.dispatch_frame+8, 0x300f10)
        r = dict(self.r, rbp=self.helper_frame, rsp=self.dispatch_frame+8,
                 rdi=0x402000, rsi=0x401000)
        self.hit('dispatch_entry', r)
        for offset, value in ((-0x58, 0x402000), (-0x38, 0xa03),
                              (-0x68, 0x2703), (-0x48, self.dispatch_frame-0x100)):
            self.fake.words(self.dispatch_frame+offset, value)
        return dict(r, rbp=self.dispatch_frame, rsp=0x10ba00, rdi=0x10ba10,
                    rsi=0x700420e, rdx=0, rcx=0x4000, r8=0xa03, r9=0)

    def test_configuration_pins_sites_and_scopes(self):
        self.assertEqual(self.config['seconds'], 60)
        self.assertEqual(self.config['discovery_seconds'], 600)
        self.assertIsNone(self.config['discovery_deadline'])
        self.assertEqual(self.config['sites']['container_call']['vm'], 0xc0f99)
        self.assertEqual(self.config['sites']['container_return']['vm'], 0xc0f9e)
        self.assertEqual(self.config['sites']['dispatch_entry']['vm'], 0x1c906)
        self.assertEqual(self.config['images']['core']['sha256'], observer.CORE_SHA)
        self.assertEqual(self.config['images']['dispatch']['sha256'], observer.DISPATCH_SHA)
        self.assertEqual(self.config['images']['lsd']['text_vm'], 0x100000000)
        self.assertEqual(self.config['images']['lsd']['text_file_offset'], 0x4000)
        for seconds in (0, -1, 61, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                observer.configuration(dict(pid=10, start='20'), 4, seconds)
        script = observer.render(self.config)
        self.assertIn('_observe_gdb(', script)
        self.assertIn('SIG35', script)
        self.assertNotIn('write_memory', Path(observer.__file__).read_text())

    def test_staged_replacement_never_exceeds_four_sites(self):
        self.assertEqual(self.state.active, {'container_call', 'container_return', 'dispatch_entry'})
        r = self.join()
        self.assertEqual(self.state.active, {'container_return', 'receive_pre', 'receive_post'})
        self.assertEqual(self.state.result['transaction_join'], 'proved-stopped-client-frame-chain')
        self.hit('container_return', dict(self.r, rax=0x400100))
        self.assertEqual(self.state.result['path_result'], 'nonnull')
        self.assertEqual(self.state.result['outcome'], 'container-return')
        self.assertEqual(self.state.result['before_db_bootstrap'], 'path-returned-on-pinned-startup-chain')
        self.assertFalse(self.state.active)

    def test_optional_outer_uses_only_fourth_slot_and_exact_frame(self):
        self.config['outer'] = True
        self.join()
        self.assertEqual(len(self.state.active), 4)
        self.hit('container_return', dict(self.r, rax=0x400100))
        self.assertEqual(self.state.active, {'outer_return'})
        self.hit('outer_return', dict(self.r, rbp=0x110100, rsp=self.container_frame+16))
        self.assertEqual(self.state.result['outcome'], 'outer-return')

    def test_all_lifetime_keys_and_frame_are_required_for_returns(self):
        self.hit('container_call')
        for key in observer.IDENTITY:
            changed = dict(identity(), **{key: 'stale'})
            self.hit('container_return', dict(self.r, rax=0x400100), changed)
        self.hit('container_return', dict(self.r, rbp=self.r['rbp']+8, rax=0x400100))
        self.hit('container_return', dict(self.r, rsp=self.r['rsp']+8, rax=0x400100))
        self.assertEqual(self.state.result['path_result'], 'unreturned')
        self.assertEqual(len(self.state.result['events']), 1)
        self.assertEqual(sum(self.state.result['rejections'].values()), len(observer.IDENTITY)+2)

    def test_missing_link_or_wrong_thread_cannot_select_receive(self):
        self.hit('container_call')
        r = dict(self.r, rbp=self.helper_frame, rsp=self.dispatch_frame+8,
                 rdi=0x402000, rsi=0x401000)
        self.hit('dispatch_entry', r, dict(identity(), tid=12))
        self.fake.words(self.helper_frame, 0, 0x300fff)
        self.hit('dispatch_entry', r)
        self.assertEqual(self.state.result['transaction_join'], 'unproved')
        self.assertIn('dispatch_entry', self.state.active)
        self.assertNotIn('receive_pre', self.state.active)
        self.assertFalse(self.state.result['events'][-1]['joined'])

    def test_receive_pair_retry_and_unreturned_are_distinct(self):
        r = self.join()
        self.fake.words(r['rsp'], 0x2703)
        self.hit('receive_pre', r)
        self.hit('receive_post', dict(r, rax=0), dict(identity(), thread_start='old'))
        first = self.state.result['receives'][0]
        self.assertEqual(first['status'], 'unreturned')
        self.assertNotIn('eax', first)
        self.hit('receive_post', dict(r, rax=0x10004004))
        self.assertTrue(first['retry_branch'])
        self.assertEqual(first['args']['notify'], 0x2703)
        self.assertEqual(first['receive_join'], 'proved')
        self.hit('receive_pre', r)
        self.hit('receive_post', dict(r, rax=0))
        self.assertFalse(self.state.result['receives'][1]['retry_branch'])
        self.hit('receive_pre', r)
        self.assertEqual(self.state.result['receives'][2]['status'], 'unreturned')
        self.assertNotIn('eax', self.state.result['receives'][2])

    def test_receive_slot_mismatch_is_retained_as_unproved(self):
        r = self.join()
        self.fake.words(r['rsp'], 0x2703)
        self.fake.words(r['rbp']-0x38, 0xbad)
        self.hit('receive_pre', r)
        receive = self.state.result['receives'][0]
        self.assertEqual(receive['receive_join'], 'unproved')
        self.assertFalse(receive['saved_argument_matches']['reply_port'])
        self.assertEqual(receive['args']['receive_name'], 0xa03)
        self.assertEqual(int.from_bytes(bytes.fromhex(receive['saved']['reply_port']['bytes']),
                                       'little'), 0xbad)

    def test_null_and_unreadable_paths_do_not_invent_success(self):
        self.join()
        self.hit('container_return', dict(self.r, rax=0))
        self.assertEqual(self.state.result['path_result'], 'null')
        self.assertEqual(self.state.result['before_db_bootstrap'], 'unproved')
        self.assertEqual(self.state.result['events'][-1]['branch'], 'null-to-c101f')

    def test_boundary_walk_crosses_allocation_gap_using_only_frames(self):
        r = self.join()
        low = 0x10b800
        self.fake.words(low, self.dispatch_frame, 0x300ef0)
        self.fake.words(self.dispatch_frame-0x48, self.dispatch_frame-0x100)
        self.fake.calls.clear()
        self.state.terminal_stack(identity(), dict(r, rbp=low), self.mem)
        walk = self.state.result['terminal_stack']
        self.assertTrue(walk['dispatch_in_current_chain'])
        self.assertEqual(walk['chain']['frames'][1]['frame'], self.dispatch_frame)
        self.assertTrue(all(size <= 16 for _, size in self.fake.calls))

    def test_inline_pointer_malformed_and_unmapped_reads(self):
        inline = observer.message(self.mem, 0x401000)
        self.assertEqual(inline['layout'], 'inline')
        self.assertEqual(inline['header']['id'], 123)
        self.fake.put(0x401048, struct.pack('<I', 1))
        self.fake.words(0x401058, 0x403000)
        self.fake.put(0x403000, struct.pack('<6I', 1, 0xffffffff, 2, 3, 4, 5))
        pointer = observer.message(self.mem, 0x401000)
        self.assertEqual(pointer['location'], 0x403000)
        self.assertEqual(pointer['data']['captured'], 1024)
        self.fake.words(0x401058, (1 << 64)-8)
        self.assertIn('unavailable', observer.message(self.mem, 0x401000))
        self.assertIn('unavailable', self.mem.sample(0, 24))
        self.assertIn('unavailable', self.mem.sample(0x400000, -1))
        self.fake.put(0x40fffe, b'xx')
        text = self.mem.cstring(0x40fffe)
        self.assertFalse(text['terminated'])
        self.assertEqual(text['text'], 'xx')
        self.fake.put(0x404000, b'x'*1024)
        self.assertIn('unterminated', self.mem.cstring(0x404000)['unavailable'])

    def test_malformed_and_bounded_frame_walks(self):
        for fp in (0, 0x110001, (1 << 64)-4):
            self.assertEqual(self.mem.walk(fp)['frames'], [])
        self.fake.words(0x110200, 0x110200, 0x300f00)
        self.assertIn('cyclic', self.mem.walk(0x110200)['stop'])
        self.fake.words(0x110200, 0x130000, 0x300f00)
        self.assertIn('excessive', self.mem.walk(0x110200, span=16384)['stop'])
        self.fake.words(0x110200, 0, 0x400000)
        self.assertIn('unmapped', self.mem.walk(0x110200)['stop'])
        self.assertEqual(self.mem.walk(self.helper_frame, max_frames=1)['stop'], 'frame-bound')
        short = observer.Memory(lambda a, n: b'x', '1000-2000 r--p 0 00:00 0 x')
        self.assertIn('short memory', short.sample(0x1000, 8)['unavailable'])


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.image = observer.configuration(dict(pid=10, start='20'), 1)['images']['kernel']
        self.origin = 0x7404e595e000

    def maps(self, origin=None, inode=42):
        origin = self.origin if origin is None else origin
        return ''.join('%x-%x r-xp %08x 00:01 %d /p/libsystem_kernel.dylib\n' % (
            origin+s['vm'], origin+s['vm']+s['size'], s['file_offset'], inode)
            for s in self.image['executable_segments'])

    def select(self, maps):
        facts = {}
        selected = observer.select_image_anchor(maps, self.image, facts)
        return selected, facts

    def test_multiple_segments_select_exact_primary_text_not_row_order(self):
        for lines in (self.maps().splitlines(), list(reversed(self.maps().splitlines()))):
            selected, facts = self.select('\n'.join(lines))
            self.assertEqual(selected['address'], self.origin)
            self.assertEqual(selected['slide'], self.origin)
            self.assertEqual(selected['file_offset'], 0)
            self.assertEqual(len(facts['text_candidates']), 1)
            self.assertEqual([c['slide'] for c in facts['candidates']], [self.origin]*4)
            self.assertEqual(len(facts['executable_mappings']), 4)

    def test_two_text_origins_and_partial_conflicting_load_refuse_with_inputs(self):
        for extra in (self.maps(self.origin-0x200000),
                      self.maps(self.origin-0x200000).splitlines()[-1]+'\n'):
            facts = {}
            with self.assertRaisesRegex(ValueError, 'ambiguous primary|conflicting'):
                observer.select_image_anchor(self.maps()+extra, self.image, facts)
            self.assertEqual(len(facts['executable_mappings']), 4+len(extra.splitlines()))
            self.assertIn('error', facts)
            self.assertNotIn('selected', facts)

    def test_absent_origin_and_unknown_segment_refuse(self):
        for maps in ('\n'.join(self.maps().splitlines()[1:]),
                     self.maps().replace('0009d000', '0009e000')):
            facts = {}
            with self.assertRaises(ValueError):
                observer.select_image_anchor(maps, self.image, facts)
            self.assertIn('error', facts)
            self.assertTrue(facts['executable_mappings'])

    def test_same_slide_different_inode_refuses(self):
        for old, new in ((' 42 ', ' 43 '), ('00:01', '00:02')):
            maps = self.maps().splitlines()
            maps[-1] = maps[-1].replace(old, new)
            with self.assertRaisesRegex(ValueError, 'backing identity'):
                self.select('\n'.join(maps))

    def test_split_text_mapping_preserves_origin(self):
        lines = self.maps().splitlines()[1:]
        for lo, hi in ((0, 0x1000), (0x1000, 0x93000)):
            lines.append('%x-%x r-xp %08x 00:01 42 /p/libsystem_kernel.dylib' % (
                self.origin+lo, self.origin+hi, lo))
        selected, facts = self.select('\n'.join(lines))
        self.assertEqual(selected['address'], self.origin)
        self.assertEqual(len(facts['candidates']), 5)

    def test_selected_anchor_still_requires_shared_hash_identity_and_live_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'image'
            data = bytes(range(256))*32
            path.write_bytes(data)
            st = path.stat()
            device = '%02x:%02x' % (os.major(st.st_dev), os.minor(st.st_dev))
            maps = '100000-101000 r-xp 00000000 %s %d %s\n' % (device, st.st_ino, path)
            image = dict(suffix=str(path), sha256=digest(path), text_vm=0,
                         text_file_offset=0, executable_segments=[dict(vm=0,file_offset=0,size=4096)])
            facts = {}
            selected = observer.select_image_anchor(maps, image, facts)
            def check(mapping=maps, sha=image['sha256'], read=lambda a,n: data[a-0x100000:a-0x100000+n]):
                return observer.checked_image_site(os.getpid(), mapping, str(path),
                    selected['address'], sha, read)
            self.assertEqual(check()['file_offset'], 0)
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                check(sha='0'*64)
            with self.assertRaisesRegex(ValueError, 'device/inode mismatch'):
                check(mapping=maps.replace(' %d ' % st.st_ino, ' %d ' % (st.st_ino+1)))
            with self.assertRaisesRegex(ValueError, 'live instruction bytes differ'):
                check(read=lambda a,n: b'\0'*n)


def fixture_selection(process, sequence, registers, read_memory, maps, event):
    """Only used by generated authored-fixture GDB, with real captured bytes."""
    from tools import observe_bootstrap_startup_destination as dest
    from test_bootstrap_startup_destination import SelectionTests
    if '/RuntimeRoot/' in maps:
        raise ValueError('authored selector refuses original maps')
    value = SelectionTests().selection()
    value.update(sender=process, sequence=sequence, user_address=registers['rbx'],
                 dispatch_message=registers['r14'], wire=bytes(read_memory(registers['rbx'],292)).hex(),
                 channel=observer.Memory(read_memory,maps).integer(registers['rbp']-0x70),
                 startup_event_sha256=hashlib.sha256(json.dumps(event,sort_keys=True).encode()).hexdigest())
    dest.validate_selection(value,fixture=True)
    return value


class DestinationHandshakeTests(unittest.TestCase):
    def test_selected_final_send_preserves_nested_dispatch_frame_and_four_sites(self):
        fixture = StateTests(); fixture.setUp()
        fixture.config['destination'] = {'fixture':True}
        fixture.addresses['final_send'] = 0x300800
        fixture.join()
        self.assertEqual(fixture.state.active, {'container_return', 'final_send'})
        frame = fixture.dispatch_frame-0x200
        fixture.fake.words(frame, fixture.dispatch_frame, 0x300900)
        fixture.fake.words(frame-0x70, 0x402000)
        regs = dict(fixture.r, rbp=frame, r14=0x401000, rip=0x300800)
        for key, value in (('rbp', frame-8), ('r14', 0x401001)):
            fixture.hit('final_send', dict(regs, **{key:value}))
            self.assertIn('final_send', fixture.state.active)
        fixture.hit('final_send', regs)
        self.assertEqual(fixture.state.active, {'container_return','receive_pre','receive_post'})
        self.assertTrue(fixture.state.result['events'][-1]['joined'])
        self.assertLessEqual(len(fixture.state.active), 4)

    def test_atomic_selection_ack_is_exact_and_does_not_restart_clock(self):
        from tools import observe_bootstrap_startup_destination as dest
        from test_bootstrap_group_reply_measurement import AuthoredClock
        from test_bootstrap_startup_destination import SelectionTests
        from unittest.mock import Mock
        for bad in (None, 'hash', 'server', 'sender', 'sequence', 'deadline', 'cancel', 'timeout'):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);clock=AuthoredClock();sequence=8;deadline=1060
                selected=SelectionTests().selection();selected['sequence']=sequence
                context=selected['sender'];server=dict(context, pid=context['pid']+1)
                paths=dict(server=server, authentication={'fixture':True}, cancel_paths=[str(root/'cancel')],
                    **{k+'_path':str(root/k) for k in ('request','armed','selection','acknowledged')})
                cfg=dict(destination=paths, sequence=sequence)
                events=[]
                def armed():
                    self.assertTrue(Path(paths['request_path']).exists())
                    self.assertFalse(Path(paths['selection_path']).exists())
                    events.append('armed')
                    dest.publish(paths['armed_path'], dict(server=server, authentication=paths['authentication'],deadline=deadline))
                def ack():
                    selection,digest=dest.read_handshake(paths['selection_path'])
                    events.append('ack')
                    value=dict(selection_sha256=digest, server=server,sender=context,sequence=sequence,deadline=deadline)
                    if bad in ('hash','server','sender','sequence','deadline'):
                        key={'hash':'selection_sha256'}.get(bad,bad)
                        value[key] = 'wrong'
                    dest.publish(paths['acknowledged_path'], value)
                clock.later(1040, armed)
                if bad=='cancel':clock.later(1041,lambda:(root/'cancel').touch())
                elif bad!='timeout':clock.later(1042,ack)
                def select(*args):
                    self.assertEqual(events,['armed']);events.append('select')
                    return selected
                memory=Mock(read=Mock(),maps_text='fixture')
                with patch.object(observer.time,'monotonic',clock.monotonic), \
                        patch.object(observer.time,'sleep',clock.sleep), \
                        patch.object(dest,'select_request',side_effect=select), \
                        patch.object(observer,'thread_identity',return_value=context):
                    if bad:
                        with self.assertRaises(ValueError):observer.destination_handshake(cfg,context,{},memory,{},deadline)
                    else:
                        result=observer.destination_handshake(cfg,context,{},memory,{},deadline)
                        self.assertEqual(result['selection'],selected)
                        self.assertEqual(events,['armed','select','ack'])
                        self.assertLessEqual(result['released_monotonic'],deadline)
                self.assertLess(clock.now,deadline+.02)
                self.assertFalse(list(root.glob('*.tmp')))


class HostQualificationTests(unittest.TestCase):
    def capture(self, scenario=0, *, seconds=2, outer=False, bad=None, destination_setup=None):
        self.assertIsNotNone(shutil.which('gdb'), 'host GDB is required; zero skips')
        self.assertIsNotNone(shutil.which('cc'), 'host C compiler is required')
        evidence = os.environ.get('XSIM_STARTUP_CONTAINER_QUALIFICATION_OUTPUT')
        saved = None
        if evidence:
            Path(evidence).mkdir(parents=True, exist_ok=True)
            saved = Path(tempfile.mkdtemp(prefix='host-', dir=evidence))

        def record(label, argv, result, began):
            if saved:
                (saved/(label+'.stdout')).write_bytes(result.stdout)
                (saved/(label+'.stderr')).write_bytes(result.stderr)
                (saved/(label+'.json')).write_text(json.dumps(dict(argv=argv,
                    exit_code=result.returncode, elapsed_seconds=time.monotonic()-began,
                    source_sha256=hashlib.sha256(SOURCE.encode()).hexdigest()), indent=2)+'\n')

        with tempfile.TemporaryDirectory(prefix='startup-container-host-') as tmp:
            root = Path(tmp)
            (root/'fixture.c').write_text(SOURCE)
            argv = ['cc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer',
                    '-no-pie', '-o', str(root/'fixture'), str(root/'fixture.c')]
            began = time.monotonic()
            compile_result = subprocess.run(argv, capture_output=True)
            record('compile', argv, compile_result, began)
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr.decode())
            argv = ['nm', str(root/'fixture')]
            began = time.monotonic()
            symbols_result = subprocess.run(argv, capture_output=True)
            record('symbols', argv, symbols_result, began)
            self.assertEqual(symbols_result.returncode, 0)
            symbols = {parts[2]: int(parts[0], 16) for line in symbols_result.stdout.decode().splitlines()
                       if len(parts := line.split()) == 3}
            argv = [str(root/'fixture'), str(root/'ready'), str(root/'go'), str(scenario)]
            if scenario == 11:
                from tools import observe_bootstrap_startup_destination as dest
                (root/'body').write_bytes(dest.BODY)
                argv += [str(destination_setup['root']/'go'), str(root/'body'), str(destination_setup['root']/'done')]
            began = time.monotonic()
            child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                timeout = time.monotonic()+3
                while not (root/'ready').exists() and time.monotonic() < timeout:
                    time.sleep(.01)
                self.assertTrue((root/'ready').exists())
                cfg = observer.configuration(dict(pid=child.pid,
                    start=observer.start_ticks('/proc/%d/stat' % child.pid)), 7, seconds, outer=outer)
                data = (root/'fixture').read_bytes()
                phoff = struct.unpack_from('<Q', data, 32)[0]
                phsize, phnum = struct.unpack_from('<HH', data, 54)
                segments = []
                for index in range(phnum):
                    kind, flags, offset, vm, _, size, _, _ = struct.unpack_from(
                        '<II6Q', data, phoff+index*phsize)
                    if kind == 1 and flags & 1:
                        self.assertEqual(offset % 4096, 0)
                        segments.append(dict(vm=vm, file_offset=offset,
                                             size=(size+4095)//4096*4096))
                self.assertEqual(len(segments), 1)
                text = segments[0]
                if scenario in (8, 9):
                    offset = (len(data)//4096-3)*4096
                    segments += [dict(vm=0x2000000+i*0x4000, file_offset=offset+i*4096,
                                      size=4096) for i in range(3)]
                cfg['images'] = dict(host=dict(suffix=str(root/'fixture'), sha256=digest(root/'fixture'),
                    text_vm=text['vm'], text_file_offset=text['file_offset'], executable_segments=segments))
                cfg['provider_sha256'] = 'not-applicable-authored-host-fixture'
                cfg['sites'] = {role: dict(image='host', vm=symbols[role]) for role in observer.SITES}
                cfg['release_path'] = str(root/'go')
                if destination_setup is not None:
                    cfg['destination'] = destination_setup['paths']
                    cfg['client_deadline'] = time.monotonic()+seconds
                    cfg['sites']['final_send'] = dict(image='host', vm=symbols['final_send'])
                    destination_setup['config'] = cfg
                if bad == 'hash':
                    cfg['images']['host']['sha256'] = '0'*64
                elif bad == 'start':
                    cfg['start_ticks'] = '1'
                elif bad == 'mapping':
                    cfg['images']['host']['suffix'] = '/absent'
                elif bad == 'absent-origin':
                    cfg['images']['host']['text_file_offset'] = 0
                elif bad == 'deadline':
                    cfg['discovery_deadline'] = time.monotonic()-1
                elif bad == 'capture':
                    cfg['max_events'] = None  # Exercise exception cleanup after arming.
                if bad:
                    # Parent pre-launch refusal is tested separately. The new
                    # GDB process sees the real clock and exercises its own
                    # expired-deadline detach, without a timing race.
                    clock = (patch.object(observer.time, 'monotonic',
                             return_value=cfg['discovery_deadline']-1)
                             if bad == 'deadline' else nullcontext())
                    with clock, self.assertRaises(RuntimeError):
                        observer.run_observer(cfg, root/'capture')
                    self.assertEqual((root/'go').exists(), bad == 'capture')
                    result = json.loads((root/'capture/result.json').read_text())
                    self.assertIsNotNone(result['error'])
                    if bad in ('hash', 'mapping', 'absent-origin', 'two-origins', 'bytes'):
                        auth = result['authentication']
                        self.assertFalse(auth['truncated'])
                        self.assertEqual(auth['maps_sha256'], hashlib.sha256(
                            auth['maps_text'].encode()).hexdigest())
                        facts = auth['images']['host']
                        self.assertFalse(facts['authenticated'])
                        self.assertEqual(facts['executable_mappings'], [
                            ' '.join(row.split(maxsplit=5)) for row in auth['maps_text'].splitlines()
                            if 'r-x' in row and row.endswith(cfg['images']['host']['suffix'])])
                        if bad == 'two-origins':
                            self.assertEqual(len(facts['text_candidates']), 2)
                        if bad == 'bytes':
                            self.assertIn('live instruction bytes differ', result['error'])
                        if bad not in ('hash', 'bytes'):
                            self.assertIn('error', facts)
                        self.assertNotIn('site_changes', result)
                    self.assertIn('detached', result['detach'].lower())
                    # Check actual surviving tasks before releasing the fixture.
                    self.assertTrue(all('TracerPid:\t0\n' in p.read_text()
                        for p in Path('/proc', str(child.pid), 'task').glob('*/status')))
                    (root/'go').touch()
                else:
                    if destination_setup is None:
                        result = observer.run_observer(cfg, root/'capture')
                    else:
                        render = observer.render
                        def fixture_render(config):
                            text = render(config)
                            injection = ('from tools import observe_bootstrap_startup_destination as d\n'
                                'sys.path.insert(0, '+repr(str(Path(__file__).parent))+')\n'
                                'from test_bootstrap_startup_container import fixture_selection\n'
                                'd.select_request = fixture_selection\n')
                            return text.replace('_observe_gdb('+repr(config)+')', injection+'_observe_gdb('+repr(config)+')')
                        with patch.object(observer, 'render', side_effect=fixture_render):
                            result = observer.run_observer(cfg, root/'capture')
                    self.assertIsNone(result['error'])
                    self.assertIn('detached', result['detach'].lower())
                    self.assertEqual(len(result.get('traps', [])), 1)
                    self.assertTrue(all(len(row['active']) <= 4 for row in result['site_changes']))
                stdout, stderr = child.communicate(timeout=5)
                record('fixture', argv, subprocess.CompletedProcess(argv, child.returncode, stdout, stderr), began)
                self.assertEqual(child.returncode, -signal.SIGSEGV)
                self.assertIn(b'handled=2 ', stdout)
                if saved:
                    for file in (root/'capture').iterdir():
                        shutil.copyfile(file, saved/file.name)
                    (saved/'fixture-pin.json').write_text(json.dumps(dict(
                        binary_sha256=digest(root/'fixture'), scenario=scenario), indent=2)+'\n')
                return result
            finally:
                if saved and (root/'capture').exists():
                    for file in (root/'capture').iterdir():
                        shutil.copyfile(file, saved/file.name)
                if child.poll() is None:
                    child.kill()
                child.communicate()

    def test_two_generated_observers_share_final_send_ack_deadline_and_detach(self):
        import threading
        from tools import observe_bootstrap_startup_destination as dest
        from test_bootstrap_startup_destination import GeneratedObserverTests
        GeneratedObserverTests.setUpClass()
        server_root = GeneratedObserverTests.root/'joined-lifecycle'
        server_root.mkdir()
        (server_root/'body').write_bytes(dest.BODY)
        stdout=(server_root/'fixture.stdout').open('wb');stderr=(server_root/'fixture.stderr').open('wb')
        child=subprocess.Popen([str(GeneratedObserverTests.image),str(server_root),'joined'],stdout=stdout,stderr=stderr)
        outcome={};runner=None
        try:
            self.assertTrue(GeneratedObserverTests().wait_path(server_root/'ready'))
            server=dest.thread_identity(child.pid,child.pid)
            paths=dict(authentication=GeneratedObserverTests.auth,server=server,
                cancel_paths=[str(server_root/'stop')],
                **{k+'_path':str(server_root/k) for k in ('request','selection','armed','acknowledged','stop')})
            setup=dict(root=server_root,paths=paths)
            def supervise():
                try:
                    if not GeneratedObserverTests().wait_path(server_root/'request',10):
                        raise ValueError('client never reached final send')
                    request,_=dest.read_handshake(server_root/'request')
                    config=dest.configuration(GeneratedObserverTests.auth,server,server_root/'selection',
                        server_root/'armed',server_root/'acknowledged',server_root/'stop',request['client_deadline'],
                        allow_fixture=True,scope=request)
                    # The server fixture adopts the selected client's PID and original
                    # user address only after publication, before the resumed send.
                    def sender_file():
                        if not GeneratedObserverTests().wait_path(server_root/'selection',10):return
                        selected,_=dest.read_handshake(server_root/'selection')
                        (server_root/'sender').write_text(str(selected['sender']['pid'])+' '+str(selected['user_address']))
                    writer=threading.Thread(target=sender_file);writer.start()
                    outcome['capture']=dest.run_observer(config,server_root/'capture')
                    writer.join(1)
                except BaseException as error:outcome['error']=repr(error)
                finally:(server_root/'done').touch()
            runner=threading.Thread(target=supervise);runner.start()
            result=self.capture(11,seconds=10,destination_setup=setup)
            runner.join(15)
            self.assertFalse(runner.is_alive())
            self.assertNotIn('error',outcome)
            server_result,record=outcome['capture']
            self.assertEqual(server_result['outcome'],'snapshot',str(server_root)+str(server_result))
            self.assertEqual(server_result['snapshot']['raw_result'],0)
            self.assertEqual(server_result['selection'],result['destination']['selection'])
            self.assertEqual(server_result['acknowledgement'],result['destination']['acknowledgement'])
            self.assertEqual(server_result['deadline'],result['client_deadline'])
            self.assertTrue(record['detach_verified'])
            self.assertTrue(all(len(change['active'])<=4 for change in result['site_changes']))
            self.assertTrue(any(e['kind']=='final_send' for e in result['events']))
            self.assertFalse(Path(record['command'][-1]).exists())
        finally:
            (server_root/'stop').touch();(server_root/'done').touch()
            if runner:runner.join(15)
            if child.poll() is None:child.kill()
            child.wait();stdout.close();stderr.close()


    def test_generated_observer_normal_return_and_outer(self):
        result = self.capture(outer=True)
        self.assertEqual(result['outcome'], 'outer-return')
        self.assertEqual(result['transaction_join'], 'proved-stopped-client-frame-chain')
        self.assertEqual(result['path_result'], 'nonnull')
        self.assertEqual(result['receives'][0]['eax'], 0)
        self.assertEqual(result['receives'][0]['args']['notify'], 0x2703)
        self.assertEqual(result['receives'][0]['receive_join'], 'proved')
        entry = next(e for e in result['events'] if e['kind'] == 'dispatch_entry')
        self.assertEqual(entry['request']['layout'], 'inline')
        self.assertEqual(entry['request']['header']['id'], 0x40000000)
        path = next(e for e in result['events'] if e['kind'] == 'container_return')
        self.assertEqual(path['path']['text'], '/authored/system/container')

    def test_generated_observer_pointer_message(self):
        result = self.capture(7)
        entry = next(e for e in result['events'] if e['kind'] == 'dispatch_entry')
        self.assertEqual(entry['request']['layout'], 'pointer')
        self.assertEqual(entry['request']['header']['id'], 0x40000000)

    def test_generated_observer_multiple_same_file_executable_segments(self):
        result = self.capture(8)
        self.assertEqual(result['outcome'], 'container-return')
        facts = result['authentication']['images']['host']
        self.assertTrue(facts['authenticated'])
        self.assertEqual(len(facts['executable_mappings']), 4)
        self.assertEqual(len(facts['text_candidates']), 1)
        self.assertEqual({row['slide'] for row in facts['candidates']}, {0})
        self.assertEqual(result['path_result'], 'nonnull')
        self.assertEqual(result['receives'][0]['receive_join'], 'proved')

    def test_generated_observer_retains_ambiguous_and_absent_origins(self):
        self.capture(9, bad='two-origins')
        self.capture(bad='absent-origin')

    def test_generated_observer_retains_live_byte_refusal(self):
        self.capture(10, bad='bytes')

    def test_generated_observer_retry_branch(self):
        result = self.capture(1)
        self.assertEqual([r['eax'] for r in result['receives']], [0x10004004, 0])
        self.assertTrue(result['receives'][0]['retry_branch'])

    def test_generated_observer_deadline_retains_unreturned_and_gap_walk(self):
        result = self.capture(2, seconds=.35)
        self.assertEqual(result['outcome'], 'bounded')
        self.assertEqual(result['path_result'], 'unreturned')
        self.assertEqual(result['receives'][0]['status'], 'unreturned')
        self.assertNotIn('eax', result['receives'][0])
        boundary = result['terminal_stack']
        self.assertTrue(boundary['selected_lifetime'])
        self.assertTrue(boundary['dispatch_in_current_chain'])
        frames = boundary['chain']['frames']
        self.assertTrue(any(f['saved_frame']-f['frame'] >= 0x4000 for f in frames))
        self.assertLess(result['elapsed_seconds'], 1.5)

    def test_generated_observer_fault_signal_detaches(self):
        result = self.capture(3)
        self.assertEqual(result['outcome'], 'fault')
        self.assertEqual(result['fault'], 'SIGSEGV')
        self.assertEqual(result['receives'][0]['status'], 'unreturned')

    def test_generated_observer_rejects_other_thread_before_join(self):
        result = self.capture(4)
        self.assertGreater(result['rejections'].get('dispatch_entry:no-active-call-on-thread-lifetime', 0), 0)
        self.assertEqual(result['transaction_join'], 'proved-stopped-client-frame-chain')
        self.assertEqual(len(result['receives']), 1)

    def test_generated_observer_missing_chain_does_not_arm_receive(self):
        result = self.capture(5)
        self.assertEqual(result['transaction_join'], 'unproved')
        self.assertEqual(result['receives'], [])
        self.assertEqual(result['path_result'], 'nonnull')

    def test_generated_observer_null_path_error_slot(self):
        result = self.capture(6)
        self.assertEqual(result['path_result'], 'null')
        returned = next(e for e in result['events'] if e['kind'] == 'container_return')
        self.assertEqual(int.from_bytes(bytes.fromhex(returned['error_slot']['bytes']), 'little'), 51)

    def test_generated_observer_detaches_on_authentication_errors(self):
        for bad in ('hash', 'start', 'mapping', 'deadline'):
            with self.subTest(bad=bad):
                self.capture(bad=bad)

    def test_generated_observer_detaches_on_capture_exception(self):
        self.capture(bad='capture')

    def test_qualification_contract_helpers_are_used_read_only(self):
        pins = launch_qualified_observer.hashes([observer.__file__])
        self.assertEqual(next(iter(pins.values())), digest(observer.__file__))

    def test_expired_discovery_refuses_before_any_debugger_or_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = observer.configuration(dict(pid=os.getpid(), start='1'), 0,
                                             discovery_deadline=time.monotonic()-1)
            output = Path(tmp)/'capture'
            with self.assertRaisesRegex(ValueError, 'before debugger launch'):
                observer.run_observer(config, output)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
