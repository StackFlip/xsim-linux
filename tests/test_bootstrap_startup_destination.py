"""The generated observer runs on authored host code, never an Apple process."""

import copy
import hashlib
import json
import os
from pathlib import Path
import signal
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tools import observe_bootstrap_startup_destination as observer


FIXTURE = r'''
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <sys/prctl.h>
#include <sys/mman.h>
struct task {char p[36]; bool active,ipc_active; char p2[126];
 struct {uint32_t val[8];} audit_token; char p3[652]; struct ipc_space*itk_space;char tail[760];};
struct dtape_task {void*context;uint32_t saved_pid;char p[92];
 struct {uint64_t eid;} p_ident;char p2[5424];struct task xnu_task;};
struct ipc_entry {void*ie_object;uint32_t ie_bits;char p[12];};
struct ipc_space {char p[32];uint32_t is_bits,is_table_size;char p2[8];
 struct ipc_entry*is_table;char p3[8];struct task*is_task;};
struct ipc_object {uint32_t io_bits,io_references;char p[32];};
struct ipc_mqueue {union {struct {char p[84];uint32_t receiver_name;char p2[8];} port;} data;char tail[8];};
struct ipc_port {struct ipc_object ip_object;struct ipc_mqueue ip_messages;
 union {struct ipc_space*receiver;struct ipc_port*destination;uint32_t timestamp;} data;
 union {void*kobject;void*kolabel;} kdata;};
typedef struct {uint32_t msgh_bits,msgh_size;uintptr_t msgh_remote_port,msgh_local_port;
 uint32_t msgh_voucher_port,msgh_id;} mach_msg_header_t;
struct message {mach_msg_header_t h;unsigned char body[268];};
struct ipc_kmsg {char p[24];mach_msg_header_t*ikm_header;};
struct thread {char p[1736];struct task*task;};
struct dtape_thread {char p[1144];struct thread xnu_thread;};
namespace DarlingServer {
struct Process {char p[24];uint32_t _pid,_nspid;uint64_t _eid;char p2[176];struct dtape_task*_dtapeTask;};
struct Thread {char p[24];uint32_t _tid,_nstid;uint64_t _eid;
 struct {Process*_M_ptr;void*_ref;} _process;char p2[1192];dtape_thread*_dtapeThread;};
}
struct {DarlingServer::Thread*_M_ptr;void*_ref;} thread_local currentThreadVar;
static message msg;
static ipc_kmsg kmsg;
static ipc_port port;
static ipc_port chain[20];
static ipc_space space;
static ipc_space inactive_space;
static dtape_task dtask;
static dtape_thread dthread;
static DarlingServer::Process process;
static ipc_space holder_space;
static dtape_task holder_task;
static DarlingServer::Process holder_process;
static DarlingServer::Thread thread;
static ipc_entry holder_entries[128];
static const char*mode;
static const char*root;
static void mark(const char*name) {char p[4096];snprintf(p,sizeof(p),"%s/%s",root,name);FILE*f=fopen(p,"w");if(f)fclose(f);}
static void handler(int sig){if(sig==SIGRTMIN+1)mark("rt");else if(sig==SIGTRAP)mark("trap");}
extern "C" int do_copyin(ipc_kmsg*k,ipc_space*s) {
 if(!strcmp(mode,"failure"))return 0x10000003;
 if(!strcmp(mode,"generation_change"))dtask.xnu_task.audit_token.val[7]++;
 if(!strcmp(mode,"unreadable_tls_result"))currentThreadVar._M_ptr=(DarlingServer::Thread*)1;
 if(!strcmp(mode,"unreadable_result"))k->ikm_header=(mach_msg_header_t*)1;
 else k->ikm_header->msgh_remote_port=!strcmp(mode,"unreadable_port") ? 1 : (uintptr_t)&port;
 // Same address, a new incompatible object at the only result stop. The
 // observer must classify these current bytes, not reuse any prior identity.
 if(!strcmp(mode,"chain_reused"))chain[2].ip_object.io_bits=0x80010000;
 if(!strcmp(mode,"chain_inactive_result")){chain[2].ip_object.io_bits=0;chain[2].data.timestamp=93;}
 return 0;
}
extern "C" int invoke(ipc_kmsg*,ipc_space*,uintptr_t);
asm(R"(
.text
.global ipc_kmsg_copyin
.type ipc_kmsg_copyin,@function
ipc_kmsg_copyin:
 push %rbp
 mov %rsp,%rbp
 sub $0x40,%rsp
 mov %rdi,-0x10(%rbp)
 mov %rsi,-0x18(%rbp)
 call do_copyin
.global fixture_result
fixture_result:
 add $0x40,%rsp
 pop %rbp
 ret
.size ipc_kmsg_copyin,.-ipc_kmsg_copyin
.global invoke
.type invoke,@function
invoke:
 push %rbp
 mov %rsp,%rbp
 sub $0x60,%rsp
 mov %rdx,-0x18(%rbp)
 movl $292,-0x20(%rbp)
 call ipc_kmsg_copyin
.global fixture_caller
fixture_caller:
 leave
 ret
.size invoke,.-invoke
)");
int main(int argc,char**argv){
 root=argv[1];mode=argv[2];prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);alarm(30);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 process._pid=process._nspid=getpid();process._eid=123456;process._dtapeTask=&dtask;
 dtask.context=&process;dtask.saved_pid=getpid();dtask.p_ident.eid=123456;
 dtask.xnu_task.active=dtask.xnu_task.ipc_active=true;
 dtask.xnu_task.audit_token.val[5]=getpid();dtask.xnu_task.audit_token.val[7]=42;
 dtask.xnu_task.itk_space=&space;space.is_task=&dtask.xnu_task;space.is_bits=1;
 thread._tid=thread._nstid=getpid();thread._eid=123457;thread._process._M_ptr=&process;
 thread._dtapeThread=&dthread;dthread.xnu_thread.task=&dtask.xnu_task;currentThreadVar._M_ptr=&thread;
 port.ip_object.io_bits=0x80000000;port.ip_object.io_references=3;
 port.ip_messages.data.port.receiver_name=6789;port.data.receiver=&space;
 if(!strcmp(mode,"transit")){port.ip_messages.data.port.receiver_name=0;port.data.destination=(ipc_port*)0x12345000;}
 if(!strcmp(mode,"limbo")){port.ip_messages.data.port.receiver_name=0;port.data.destination=0;}
 if(!strcmp(mode,"inactive")){port.ip_object.io_bits=0;port.data.timestamp=71;}
 if(!strcmp(mode,"kobject")){port.ip_object.io_bits|=0x800|5;port.kdata.kobject=(void*)0x45678000;}
 if(!strcmp(mode,"kolabel")){port.ip_object.io_bits|=0xc00|5;port.kdata.kolabel=(void*)0x45678000;}
 if(!strcmp(mode,"wrong_type"))port.ip_object.io_bits|=0x10000;
 if(!strcmp(mode,"unreadable_receiver"))port.data.receiver=(ipc_space*)1;
 if(!strcmp(mode,"inactive_space")){inactive_space=space;inactive_space.is_bits|=0x40000000;port.data.receiver=&inactive_space;}
 if(!strcmp(mode,"wrong_sender"))thread._process._M_ptr=0;
 if(!strncmp(mode,"chain_",6)){
  holder_task=dtask;holder_space=space;holder_process=process;
  holder_task.context=&holder_process;holder_task.p_ident.eid=223456;
  holder_task.xnu_task.itk_space=&holder_space;holder_task.xnu_task.audit_token.val[7]=84;
  holder_space.is_task=&holder_task.xnu_task;
  holder_process._dtapeTask=&holder_task;holder_process._eid=223456;
  if(!strncmp(mode,"chain_bridge",12)){
   char p[4096];snprintf(p,sizeof(p),"%s/holder",root);FILE*f=fopen(p,"r");
   unsigned pid;fscanf(f,"%u",&pid);fclose(f);
   holder_process._pid=holder_process._nspid=holder_task.saved_pid=pid;
   holder_task.xnu_task.audit_token.val[5]=pid;
   holder_space.is_table=holder_entries;holder_space.is_table_size=128;
  }
  port.ip_messages.data.port.receiver_name=0;port.data.destination=&chain[0];
  for(int i=0;i<20;i++){
   chain[i].ip_object.io_bits=0x80000000;chain[i].ip_object.io_references=i+4;
   chain[i].ip_messages.data.port.receiver_name=0;
   chain[i].data.destination=&chain[(i+1)%20];
  }
  ipc_port*last=&chain[2];
  last->ip_messages.data.port.receiver_name=9876;last->data.receiver=&holder_space;
  if(!strncmp(mode,"chain_bridge",12)){
   last->ip_messages.data.port.receiver_name=1234;
   holder_entries[1234>>8].ie_object=last;
   holder_entries[1234>>8].ie_bits=((1234&255)<<24)|0x20000;
  }
  if(!strcmp(mode,"chain_limbo")){last->ip_messages.data.port.receiver_name=0;last->data.destination=0;}
  if(!strcmp(mode,"chain_inactive")){last->ip_object.io_bits=0;last->data.timestamp=92;}
  if(!strcmp(mode,"chain_kobject")){last->ip_object.io_bits|=0x805;last->kdata.kobject=(void*)0x45678000;}
  if(!strcmp(mode,"chain_kolabel")){last->ip_object.io_bits|=0xc05;last->kdata.kolabel=(void*)0x45678000;}
  if(!strcmp(mode,"chain_unreadable")){last->ip_messages.data.port.receiver_name=0;last->data.destination=(ipc_port*)1;}
  if(!strcmp(mode,"chain_unreadable_link")){
   long page=sysconf(_SC_PAGESIZE);
   char*mem=(char*)mmap(0,2*page,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
   if(mem==MAP_FAILED)return 2;
   ipc_port*partial=(ipc_port*)(mem+page-144);
   partial->ip_object.io_bits=0x80000000;partial->ip_object.io_references=7;
   partial->ip_messages.data.port.receiver_name=0;
   if(mprotect(mem+page,page,PROT_NONE))return 3;
   last->ip_messages.data.port.receiver_name=0;last->data.destination=partial;
  }
  if(!strcmp(mode,"chain_dead_pointer")){last->ip_messages.data.port.receiver_name=0;last->data.destination=(ipc_port*)~uintptr_t(0);}
  if(!strcmp(mode,"chain_zero_refs"))last->ip_object.io_references=0;
  if(!strcmp(mode,"chain_bad_name"))last->ip_messages.data.port.receiver_name=0xffffffff;
  if(!strcmp(mode,"chain_no_space"))last->data.receiver=0;
  if(!strcmp(mode,"chain_bad_tags"))last->ip_object.io_bits|=0x400;
  if(!strcmp(mode,"chain_inactive_space")){inactive_space=holder_space;inactive_space.is_bits|=0x40000000;last->data.receiver=&inactive_space;}
  if(!strcmp(mode,"chain_unreadable_space"))last->data.receiver=(ipc_space*)1;
  if(!strcmp(mode,"chain_bad_owner"))holder_process._eid++;
  if(!strcmp(mode,"chain_cycle")){last->ip_messages.data.port.receiver_name=0;last->data.destination=&chain[0];}
  if(!strcmp(mode,"chain_self_cycle"))port.data.destination=&port;
  if(!strcmp(mode,"chain_depth")){last->ip_messages.data.port.receiver_name=0;last->data.destination=&chain[3];}
 }
 char path[4096];snprintf(path,sizeof(path),"%s/body",root);FILE*f=fopen(path,"rb");fread(msg.body,1,268,f);fclose(f);
 msg.h={0x1513,300,5555,6666,0,0x40000000};kmsg.ikm_header=&msg.h;
 if(!strcmp(mode,"wrong_body"))msg.body[64]^=1;
 snprintf(path,sizeof(path),"%s/addresses",root);f=fopen(path,"w");fprintf(f,"%lu",(uintptr_t)&msg);fclose(f);
 mark("ready");snprintf(path,sizeof(path),"%s/go",root);while(access(path,F_OK)){
  char early[4096];snprintf(early,sizeof(early),"%s/early",root);
  if(!access(early,F_OK)){invoke(&kmsg,&space,(uintptr_t)&msg);msg.h.msgh_remote_port=5555;}
  usleep(1000);}
 raise(SIGRTMIN+1);asm volatile("int3");
 if(!strcmp(mode,"deadline")){for(;;)usleep(1000);}
 uintptr_t user_address=(uintptr_t)&msg;
 if(!strcmp(mode,"joined")){snprintf(path,sizeof(path),"%s/sender",root);while(access(path,F_OK))usleep(1000);}
 snprintf(path,sizeof(path),"%s/sender",root);f=fopen(path,"r");
 if(f){unsigned sender;fscanf(f,"%u %lu",&sender,&user_address);fclose(f);
  process._pid=process._nspid=dtask.saved_pid=dtask.xnu_task.audit_token.val[5]=sender;
  thread._tid=thread._nstid=sender;}
 invoke(&kmsg,&space,user_address);
 mark("after");*(volatile int*)0=1;
}
'''


def record_command(argv, root):
    started = time.monotonic()
    result = subprocess.run(argv, capture_output=True, timeout=30)
    Path(str(root)+'.stdout').write_bytes(result.stdout)
    Path(str(root)+'.stderr').write_bytes(result.stderr)
    Path(str(root)+'.json').write_text(json.dumps(dict(argv=argv, exit_code=result.returncode,
        elapsed_seconds=time.monotonic()-started,
        stdout_sha256=hashlib.sha256(result.stdout).hexdigest(),
        stderr_sha256=hashlib.sha256(result.stderr).hexdigest()), indent=2))
    if result.returncode:
        raise AssertionError(result.stderr.decode())
    return result


class SelectionTests(unittest.TestCase):
    def selection(self):
        return dict(schema='startup-destination-selection-v1',
            sender=observer.thread_identity(os.getpid(), os.getpid()), sequence=1,
            user_address=0x12345000, dispatch_message=0x12344000, channel=0x12343000,
            selected_monotonic_ns=time.monotonic_ns(),
            wire=(struct.pack('<6I', 0x1513, 292, 1111, 2222, 0, 0x40000000)+observer.BODY).hex(),
            lsd_sha256=observer.LSD_SHA, dispatch_sha256=observer.DISPATCH_SHA,
            send_vm=0x20d84, post_vm=0x20d89, selector_kind='authored-host-fixture')

    def test_full_exact_body_and_every_header_constraint(self):
        s = self.selection()
        self.assertEqual(len(observer.validate_selection(s, fixture=True)), 292)
        for offset in range(24, 292):
            other = copy.deepcopy(s)
            raw = bytearray.fromhex(other['wire']);raw[offset] ^= 1
            other['wire'] = raw.hex()
            with self.assertRaises(ValueError):
                observer.validate_selection(other, fixture=True)
        for key, value in (('send_vm', 0x1c906), ('post_vm', 0), ('lsd_sha256', 'x'),
                           ('sequence', -1), ('user_address', 0)):
            other = dict(s, **{key: value})
            with self.assertRaises(ValueError):
                observer.validate_selection(other, fixture=True)
        with self.assertRaises(ValueError):
            observer.validate_selection([s, s], fixture=True)
        with self.assertRaisesRegex(ValueError, 'authenticated original'):
            observer.validate_selection(s)

    def test_read_budget_and_partial_port_states(self):
        r = observer.Reader(lambda a, n: b'\0'*n, '1000-2000 r--p 0 00:00 0', {k: x[2] for k, x in observer.FIELDS.items()})
        for _ in range(256):
            r.raw(0x1000, 1)
        with self.assertRaisesRegex(ValueError, 'budget'):
            r.raw(0x1000, 1)
        r = observer.Reader(lambda a, n: b'', '1000-2000 r--p 0 00:00 0', r.layout)
        p = observer.port_snapshot(r, 0x1000)
        self.assertEqual(p['state'], 'unknown')
        self.assertIn('short', p['unavailable'])

    def test_failure_reads_no_destination_or_message(self):
        class NoReads:
            def integer(self, *args):raise AssertionError('memory read on failure')
        result = observer.result_snapshot(NoReads(), dict(rax=0x10000003, rbp=1, server_tid=2),
            dict(copyin_frame=1, server_tid=2), lambda: self.fail('TLS read on failure'))
        self.assertEqual(result['raw_result'], 0x10000003)
        self.assertIsNone(result['destination'])
        self.assertNotIn('destination_chain', result)

    def test_tagged_union_never_reads_unselected_fields(self):
        layout = {k: v[2] for k, v in observer.FIELDS.items()}
        for mode, bits, allowed, expected in (
            ('inactive', 0, {0: 0, 4: 1, 124: 0xffffffff, 144: 55}, 'inactive'),
            ('kernel-object', 0x80000801, {0: 0x80000801, 4: 1, 124: 0xffffffff, 152: 1}, 'kernel-object'),
            ('transit', 0x80000000, {0: 0x80000000, 4: 1, 124: 0, 144: 1}, 'transit'),
            ('limbo', 0x80000000, {0: 0x80000000, 4: 1, 124: 0, 144: 0}, 'limbo')):
            with self.subTest(mode=mode):
                reads = []
                def read(address, size):
                    offset = address-0x1000
                    self.assertIn(offset, allowed, 'dereferenced an unselected union field')
                    reads.append(offset)
                    return allowed[offset].to_bytes(size, 'little')
                r = observer.Reader(read, '1000-2000 r--p 0 00:00 0', layout)
                result = observer.port_snapshot(r, 0x1000)
                self.assertEqual(result['state'], expected)
                self.assertNotIn('unavailable', result)

    def test_chain_read_byte_and_depth_budgets(self):
        layout = {k: v[2] for k, v in observer.FIELDS.items()}
        calls = []
        def read(address, size):
            calls.append((address, size))
            offset = (address-0x1000) % 0x1000
            base = address-offset
            values = {0: 0x80000000, 4: 3, 124: 0, 144: base+0x1000}
            return values[offset].to_bytes(size, 'little')
        def run(**limits):
            calls.clear()
            reader = observer.Reader(read, '1000-20000 r--p 0 00:00 0', layout)
            with patch.multiple(observer, **limits):
                root, chain = observer.destination_chain_snapshot(reader, 0x1000)
            return root, chain, reader
        for limits, reason in ((dict(CHAIN_MAX_READS=5), 'read-bound'),
                               (dict(CHAIN_MAX_BYTES=24), 'byte-bound'),
                               (dict(CHAIN_MAX_PORTS=2), 'depth-bound')):
            with self.subTest(reason=reason):
                root, chain, reader = run(**limits)
                self.assertEqual(root['state'], 'transit')
                self.assertEqual(root['ownership'], 'unproved')
                self.assertEqual(chain['stop_reason'], reason)
                self.assertIsNone(chain['terminal_holder'])
                self.assertLessEqual(reader.reads, chain['limits']['reads'])
                self.assertLessEqual(reader.bytes, chain['limits']['bytes'])
                self.assertEqual(chain['reads'], reader.reads)
                self.assertEqual(chain['bytes'], reader.bytes)
                self.assertNotIn((0x3000, 4), calls)

    def test_chain_rejects_dead_and_invalid_objects_without_union_reads(self):
        layout = {k: v[2] for k, v in observer.FIELDS.items()}
        for port, bits, refs, reason in (
                (0, 0, 0, 'invalid-port'), (2**64-1, 0, 0, 'invalid-port'),
                (0x1000, 0x80010000, 4, 'invalid-object'),
                (0x1000, 0x80000000, 0, 'zero-references'),
                (0x1000, 0x80000400, 4, 'contradictory-tags')):
            with self.subTest(reason=reason, port=port):
                def read(address, size):
                    self.assertIn(address-0x1000, (0, 4, 124))
                    return {0: bits, 4: refs, 124: 0}[address-0x1000].to_bytes(size, 'little')
                reader = observer.Reader(read, '1000-2000 r--p 0 00:00 0', layout)
                with patch.object(observer, 'task_identity', side_effect=AssertionError('owner read')):
                    root, chain = observer.destination_chain_snapshot(reader, port)
                self.assertEqual(chain['stop_reason'], reason)
                self.assertIsNone(root['conditional_field'])
                self.assertIsNone(chain['terminal_holder'])
                if reason == 'invalid-port':self.assertEqual(reader.reads, 0)

    def test_unreadable_raw_name_preserves_inactive_and_kernel_root_fields(self):
        layout = {k: v[2] for k, v in observer.FIELDS.items()}
        for bits, state, offset, field in ((0, 'inactive', 144, 'death_timestamp'),
                                           (0x80000805, 'kernel-object', 152, 'kobject')):
            with self.subTest(state=state):
                def read(address, size):
                    values = {0: bits, 4: 3, offset: 71}
                    if address-0x1000 not in values:raise ValueError('unreadable raw name')
                    return values[address-0x1000].to_bytes(size, 'little')
                reader = observer.Reader(read, '1000-2000 r--p 0 00:00 0', layout)
                root, chain = observer.destination_chain_snapshot(reader, 0x1000)
                self.assertEqual(root['state'], state)
                self.assertEqual(root[field], 71)
                self.assertTrue(root['conditional_field']['read'])
                self.assertIsNone(chain['hops'][0]['receive_name'])
                self.assertEqual(chain['stop_reason'], 'unreadable')
                self.assertIsNone(chain['terminal_holder'])

    def test_unreadable_conditional_field_preserves_known_port_state(self):
        layout = {k: v[2] for k, v in observer.FIELDS.items()}
        for bits, state, selected in ((0, 'inactive', 'timestamp'),
                                      (0x80000805, 'kernel-object', 'kobject')):
            with self.subTest(state=state):
                def read(address, size):
                    if address-0x1000 not in (0, 4):
                        raise ValueError('unreadable conditional field')
                    return {0: bits, 4: 3}[address-0x1000].to_bytes(size, 'little')
                reader = observer.Reader(read, '1000-2000 r--p 0 00:00 0', layout)
                root, chain = observer.destination_chain_snapshot(reader, 0x1000)
                self.assertEqual(root['state'], state)
                self.assertEqual(root['conditional_field']['name'], selected)
                self.assertFalse(root['conditional_field']['read'])
                self.assertEqual(chain['terminal']['state'], state)
                self.assertEqual(chain['stop_reason'], 'unreadable')
                self.assertIsNone(chain['terminal_holder'])

    def test_original_selection_requires_authenticated_exact_sites(self):
        s = self.selection()
        s.update(selector_kind='authenticated-original-send', startup_event_sha256='a'*64,
            dispatch_frame=1,dispatch_caller_frame=2,dispatch_return_pc=3,final_frame=1,
            frame_chain=dict(frames=[dict(frame=1,saved_frame=2,return_pc=3)]),
            image_validations=dict(lsd=dict(sha256=observer.LSD_SHA, file_offset=0x4000),
                **{name:dict(sha256=observer.DISPATCH_SHA, file_offset=0x4000+vm,
                              instruction_bytes=observer.SEND_BYTES[vm])
                   for name, vm in (('send',0x20d84),('post',0x20d89))}))
        observer.validate_selection(s)
        for name, key, value in (('send','file_offset',0x20d84), ('post','instruction_bytes','00'*16),
                                  ('lsd','sha256','0'*64)):
            bad = copy.deepcopy(s);bad['image_validations'][name][key] = value
            with self.assertRaises(ValueError):observer.validate_selection(bad)

    def test_client_selector_joins_existing_startup_frame_and_populated_buffer(self):
        sender = observer.thread_identity(os.getpid(), os.getpid())
        obj, rbp = 0x40000000, 0x30000800
        data = bytearray(0x2000)
        wire = bytes.fromhex(self.selection()['wire'])
        data[0x58:0x58+292] = wire
        stack = bytearray(0x1000)
        struct.pack_into('<Q', stack, 0x800-0x70, 0x55550000)
        struct.pack_into('<QQ', stack, 0x800, 0x30000900, 0x10000100)
        maps = ('10000000-10045000 r-xp 00004000 00:01 1 /x/RuntimeRoot/usr/lib/system/libdispatch.dylib\n'
                '20000000-20003000 r-xp 00004000 00:01 2 /x/RuntimeRoot/usr/libexec/lsd\n'
                '30000000-30001000 rw-p 00000000 00:00 0 [stack]\n'
                '40000000-40002000 rw-p 00000000 00:00 0 [heap]\n')
        def read(address, size):
            base, buf = (obj, data) if address >= obj else (0x30000000, stack)
            return buf[address-base:address-base+size]
        def authenticate(pid, maps, suffix, address, sha, reader):
            if suffix.endswith('/lsd'):
                return dict(sha256=sha, file_offset=0x4000, instruction_bytes='fixture')
            vm = address-0x10000000
            return dict(sha256=sha, file_offset=0x4000+vm, instruction_bytes=observer.SEND_BYTES[vm])
        event = dict(kind='dispatch_entry', joined=True, context=sender, request=dict(object=obj),
                     channel=0x55550000, registers=dict(rsp=rbp+8, rbp=0x30000900))
        regs = dict(rip=0x10020d84, r14=obj, rbx=obj+0x58, rbp=rbp)
        with patch.object(observer, 'checked_image_site', side_effect=authenticate) as auth:
            s = observer.select_request(sender, 7, regs, read, maps, event)
            self.assertEqual(s['user_address'], obj+0x58)
            self.assertEqual(s['channel'], 0x55550000)
            self.assertEqual(auth.call_count, 3)
            for bad in (dict(event, joined=False), dict(event, request=dict(object=obj+1))):
                with self.assertRaises(ValueError):observer.select_request(sender, 7, regs, read, maps, bad)
            with self.assertRaises(ValueError):
                observer.select_request(sender, 7, dict(regs, rbx=obj), read, maps, event)


class GeneratedObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(os.environ.get('XSIM_DESTINATION_QUALIFICATION_ROOT', '/mnt/DATA/xsim-linux-cache'))
        root.mkdir(parents=True, exist_ok=True)
        cls.root = Path(tempfile.mkdtemp(prefix='destination-fixture-', dir=root))
        (cls.root/'fixture.cpp').write_text(FIXTURE)
        cls.image = cls.root/'fixture'
        record_command(['g++', '-g', '-O0', '-no-pie', '-fno-omit-frame-pointer',
                        '-o', str(cls.image), str(cls.root/'fixture.cpp')], cls.root/'compile')
        nm = record_command(['nm', str(cls.image)], cls.root/'nm').stdout.decode()
        syms = {s[2]: int(s[0], 16) for line in nm.splitlines() if len(s := line.split()) == 3}
        cls.auth = observer.inspect_image(cls.image, dict(entry=syms['ipc_kmsg_copyin'],
            result=syms['fixture_result'], caller=syms['fixture_caller']))
        cls.auth.update(kind='authored-host-fixture', source_sha256=observer.sha(cls.root/'fixture.cpp'))
        (cls.root/'authentication.json').write_text(json.dumps(cls.auth, indent=2))
        paths = (*observer.DEPENDENCIES, 'tests/test_bootstrap_startup_destination.py')
        (cls.root/'source-pins.json').write_text(json.dumps(
            {path: observer.sha(path) for path in paths}, indent=2))

    def wait_path(self, path, timeout=5):
        deadline = time.monotonic()+timeout
        while not path.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        return path.exists()

    def capture(self, mode='in_space', mutate=None, max_events=512, seconds=8, installed_copy=False,
                early_copyins=False):
        root = Path(tempfile.mkdtemp(prefix=mode+'-', dir=self.root))
        (root/'body').write_bytes(observer.BODY)
        stdout, stderr = (root/'fixture.stdout').open('wb'), (root/'fixture.stderr').open('wb')
        image = self.image
        if installed_copy:
            image = root/'installed-fixture'
            shutil.copy2(self.image, image)
        argv = [str(image), str(root), mode]
        started = time.monotonic()
        child = subprocess.Popen(argv, stdout=stdout, stderr=stderr)
        runner = None
        outcome = {}
        try:
            self.assertTrue(self.wait_path(root/'ready'))
            host = observer.thread_identity(child.pid, child.pid)
            config = observer.configuration(copy.deepcopy(self.auth), host, root/'selection',
                root/'armed', root/'ack', root/'stop', time.monotonic()+seconds,
                mapped_image=str(image), allow_fixture=True, max_events=max_events)
            selection = SelectionTests().selection()
            selection.update(sender=host, user_address=int((root/'addresses').read_text()))
            selection['wire'] = (struct.pack('<6I', 0x1513, 292, 5555, 6666, 0, 0x40000000)+observer.BODY).hex()
            if mutate:
                mutate(config, selection)
            (root/'generated-observer.gdb').write_text(observer.render(config))
            def run():
                try:
                    outcome['value'] = observer.run_observer(config, root/'capture')
                except BaseException as error:
                    outcome['error'] = repr(error)
            runner = threading.Thread(target=run)
            runner.start()
            for _ in range(500):
                if (root/'armed').exists() or not runner.is_alive():break
                time.sleep(.01)
            if (root/'armed').exists():
                if early_copyins:
                    (root/'early').touch()
                    time.sleep(.15)
                    (root/'early').unlink()
                selection['selected_monotonic_ns'] = time.monotonic_ns()
                payload = [selection, selection] if mode == 'ambiguous' else selection
                (root/'selection.new').write_text(json.dumps(payload))
                (root/'selection.new').rename(root/'selection')
                for _ in range(500):
                    if (root/'ack').exists() or not runner.is_alive():break
                    time.sleep(.01)
            if mode == 'cancelled':
                (root/'stop').touch()
            (root/'go').touch()
            runner.join(15)
            self.assertFalse(runner.is_alive(), str(root))
            self.assertNotIn('error', outcome, str(root)+str(outcome))
            result, receipt = outcome['value']
            self.assertFalse((root/'capture/observer.gdb').exists())
            script_index = receipt['command'].index('-x')+1
            self.assertFalse(Path(receipt['command'][script_index]).exists())
            self.assertTrue(receipt['detach_verified'], str(root)+str(receipt))
            self.assertFalse(any(receipt['tracers']))
            self.assertEqual(receipt['exit_code'], 0)
            self.assertEqual(observer.sha(root/'generated-observer.gdb'), receipt['script_sha256'])
            self.assertIn('detached', result['detach'].lower())
            if mode == 'deadline':
                child.terminate()
            else:
                child.wait(timeout=3)
                self.assertEqual(child.returncode, -signal.SIGSEGV, str(root))
                self.assertTrue((root/'rt').exists(), str(root))
                self.assertTrue((root/'trap').exists(), str(root))
            return result, receipt, root
        finally:
            if child.poll() is None:child.kill()
            child.wait()
            stdout.close();stderr.close()
            if runner is not None and runner.is_alive():
                (root/'stop').touch();runner.join(25)
            (root/'fixture-command.json').write_text(json.dumps(dict(
                argv=argv, exit_code=child.returncode, elapsed_seconds=time.monotonic()-started,
                image_sha256=observer.sha(image), source_sha256=observer.sha(self.root/'fixture.cpp'),
                stdout_sha256=observer.sha(root/'fixture.stdout'),
                stderr_sha256=observer.sha(root/'fixture.stderr')), indent=2))

    def test_matched_success_and_all_union_tags(self):
        for mode, expected in (('in_space','in-space'), ('transit','transit'), ('limbo','limbo'),
                               ('inactive','inactive'), ('kobject','kernel-object'), ('kolabel','kernel-object'),
                               ('wrong_type','unknown'), ('unreadable_port','unknown'),
                               ('inactive_space','in-space'), ('unreadable_receiver','in-space')):
            with self.subTest(mode=mode):
                result, _, root = self.capture(mode)
                self.assertIsNone(result['error'], str(root)+str(result))
                self.assertEqual(result['outcome'], 'snapshot', str(root))
                snap = result['snapshot']
                self.assertEqual(snap['raw_result'], 0)
                self.assertEqual(snap['identity'], 'paired-copyin-success')
                port = snap['destination']
                self.assertEqual(port['state'], expected)
                if mode == 'in_space':
                    self.assertEqual(port['receiver']['proof'], 'reciprocal-task-process-and-proc-lifetime')
                elif mode == 'unreadable_receiver':
                    self.assertEqual(port['ownership'], 'unproved')
                    self.assertIn('unavailable', port)
                elif mode == 'inactive_space':
                    self.assertEqual(port['ownership'], 'unproved')
                    self.assertIn('inactive', port['receiver']['unavailable'])
                else:
                    self.assertNotIn('receiver', port)
                self.assertEqual(len(result['traps']), 1)
                self.assertLessEqual(result['reads']['max_calls_per_event'], 256)
                self.assertLessEqual(result['reads']['max_bytes_per_event'], 16384)

    def test_failed_copyin_has_no_destination_reads(self):
        result, _, _ = self.capture('failure')
        self.assertEqual(result['snapshot']['raw_result'], 0x10000003)
        self.assertIsNone(result['snapshot']['destination'])
        self.assertNotIn('header', result['snapshot'])
        self.assertNotIn('destination_chain', result['snapshot'])
        # Entry needs its own reads; the failed result boundary adds none.
        entry_reads = result['reads']['total_calls']
        self.assertEqual(entry_reads, result['reads']['max_calls_per_event'])

    def assert_chain(self, result, receipt):
        self.assertIsNone(result['error'])
        self.assertEqual(result['outcome'], 'snapshot')
        self.assertEqual(result['events'], 2)  # The same entry/result sites only.
        self.assertEqual(result['deadline'], result['acknowledgement']['deadline'])
        self.assertEqual(len(result['traps']), 1)
        self.assertTrue(receipt['detach_verified'])
        self.assertEqual(result['snapshot']['identity'], 'paired-copyin-success')
        root = result['snapshot']['destination']
        chain = result['snapshot']['destination_chain']
        self.assertEqual(root['state'], 'transit')
        self.assertEqual(root['ownership'], 'unproved')
        self.assertNotIn('receiver', root)
        self.assertEqual(chain['root_address'], root['address'])
        self.assertEqual(chain['hops'][0]['address'], root['address'])
        self.assertEqual(chain['hops'][0]['forwarding_destination'], root['forwarding_destination'])
        self.assertLessEqual(len(chain['hops']), chain['limits']['ports'])
        self.assertLessEqual(chain['reads'], chain['limits']['reads'])
        self.assertLessEqual(chain['bytes'], chain['limits']['bytes'])
        self.assertLessEqual(result['reads']['max_calls_per_event'], 256)
        self.assertLessEqual(result['reads']['max_bytes_per_event'], 16384)
        for depth, hop in enumerate(chain['hops']):
            self.assertEqual(hop['depth'], depth)
            for key in ('address', 'bits', 'references', 'receive_name', 'conditional_field', 'stop_reason'):
                self.assertIn(key, hop)
            if depth:
                self.assertEqual(chain['hops'][depth-1]['forwarding_destination'], hop['address'])
        return chain

    def test_multihop_terminal_holder_does_not_become_root_owner(self):
        result, receipt, _ = self.capture('chain_in_space')
        chain = self.assert_chain(result, receipt)
        self.assertEqual(len(chain['hops']), 4)
        self.assertEqual([h['references'] for h in chain['hops']], [3, 4, 5, 6])
        self.assertEqual([h['receive_name'] for h in chain['hops']], [0, 0, 0, 9876])
        self.assertEqual([h['conditional_field']['name'] for h in chain['hops']],
                         ['destination', 'destination', 'destination', 'receiver'])
        self.assertEqual(chain['stop_reason'], 'in-space')
        terminal = chain['terminal_holder']
        self.assertEqual(terminal['port_address'], chain['hops'][-1]['address'])
        self.assertEqual(terminal['receiver']['proof'], 'reciprocal-task-process-and-proc-lifetime')
        self.assertEqual(terminal['receiver']['eternal_id'], 223456)
        self.assertNotEqual(terminal['receiver']['space'], result['snapshot']['entry']['sender']['space'])
        for hop in chain['hops'][:-1]:
            self.assertEqual(hop['stop_reason'], 'followed-in-transit-destination')
            self.assertNotIn('receiver', hop)

    def test_multihop_terminal_states_never_invent_a_holder(self):
        cases = (
            ('limbo', 'limbo', 'limbo', 'destination'),
            ('inactive', 'inactive', 'inactive', 'timestamp'),
            ('inactive_result', 'inactive', 'inactive', 'timestamp'),
            ('kobject', 'kernel-object', 'kernel-object', 'kobject'),
            ('kolabel', 'kernel-object', 'kernel-object', 'kolabel'),
            ('unreadable', 'unknown', 'unreadable', None),
            ('unreadable_link', 'unknown', 'unreadable', 'destination'),
            ('dead_pointer', 'unknown', 'invalid-port', None),
            ('reused', 'unknown', 'invalid-object', None),
            ('zero_refs', 'unknown', 'zero-references', None),
            ('bad_name', 'unknown', 'contradictory-state', None),
            ('no_space', 'unknown', 'contradictory-state', 'receiver'),
            ('bad_tags', 'unknown', 'contradictory-tags', None),
            ('inactive_space', 'in-space', 'in-space-owner-unproved', 'receiver'),
            ('unreadable_space', 'in-space', 'unreadable', 'receiver'),
            ('bad_owner', 'in-space', 'in-space-owner-unproved', 'receiver'),
        )
        for mode, state, reason, field in cases:
            with self.subTest(mode=mode):
                result, receipt, root = self.capture('chain_'+mode)
                chain = self.assert_chain(result, receipt)
                self.assertEqual(chain['stop_reason'], reason, str(root))
                self.assertIsNone(chain['terminal_holder'])
                hop = chain['hops'][-1]
                self.assertEqual(hop['state'], state)
                self.assertEqual(hop['ownership'], 'unproved')
                self.assertEqual(chain['terminal']['address'], hop['address'])
                self.assertEqual(hop['conditional_field']['name'] if field else None, field)
                if field is None:self.assertIsNone(hop['conditional_field'])
                if mode in ('inactive', 'inactive_result'):
                    self.assertEqual(hop['death_timestamp'], 92 if mode == 'inactive' else 93)
                if mode == 'reused':self.assertEqual(hop['bits'], 0x80010000)
                if mode == 'unreadable_link':
                    self.assertFalse(hop['conditional_field']['read'])
                    self.assertNotIn('value', hop['conditional_field'])

    def test_multihop_cycles_and_depth_bound_retain_unfollowed_pointer(self):
        for mode, reason, count in (('cycle', 'repeated-pointer', 4),
                                    ('self_cycle', 'repeated-pointer', 1),
                                    ('depth', 'depth-bound', observer.CHAIN_MAX_PORTS)):
            with self.subTest(mode=mode):
                result, receipt, _ = self.capture('chain_'+mode)
                chain = self.assert_chain(result, receipt)
                self.assertEqual(len(chain['hops']), count)
                self.assertEqual(chain['stop_reason'], reason)
                self.assertIsNone(chain['terminal'])
                self.assertIsNone(chain['terminal_holder'])
                addresses = [h['address'] for h in chain['hops']]
                self.assertEqual(len(set(addresses)), len(addresses))
                self.assertEqual(chain['reads'], 4*len(addresses))
                last = chain['hops'][-1]
                self.assertEqual(last['next_address'], last['forwarding_destination'])
                if reason == 'repeated-pointer':
                    self.assertEqual(last['next_address'], addresses[last['repeated_depth']])
                else:self.assertNotIn(last['next_address'], addresses)

    def test_frozen_symbols_can_authenticate_separately_installed_image(self):
        result, receipt, root = self.capture(installed_copy=True)
        self.assertEqual(result['outcome'], 'snapshot', str(root))
        self.assertTrue(receipt['detach_verified'])
        self.assertTrue(all('installed-fixture' in v['mapping'] for v in result['validations']))

    def test_wrong_sender_and_body_reach_fault_without_snapshot(self):
        for mode in ('wrong_sender', 'wrong_body'):
            with self.subTest(mode=mode):
                result, _, root = self.capture(mode)
                self.assertEqual(result['outcome'], 'fault', str(root)+str(result))
                self.assertIsNone(result['snapshot'])

    def test_generation_change_and_unreadable_result_remain_unproved(self):
        for mode in ('generation_change', 'unreadable_result', 'unreadable_tls_result'):
            with self.subTest(mode=mode):
                result, _, _ = self.capture(mode)
                self.assertEqual(result['snapshot']['raw_result'], 0)
                self.assertEqual(result['snapshot']['identity'], 'unproved')
                self.assertIsNone(result['snapshot']['destination'])

    def test_lifetime_source_image_bytes_and_ambiguous_selection_refuse(self):
        def bad_lifetime(c,s):s['sender'] = dict(s['sender'], start='1')
        def bad_source(c,s):c['source_pins'][next(iter(c['source_pins']))] = '0'*64
        def bad_image(c,s):c['authentication']['image_sha256'] = '0'*64
        def bad_bytes(c,s):c['authentication']['site_bytes']['entry'] = '00'*16
        def bad_body(c,s):s['wire'] = s['wire'][:-2]+'ff'
        for mutation in (bad_lifetime, bad_source, bad_image, bad_bytes, bad_body):
            with self.subTest(mutation=mutation.__name__):
                result, _, root = self.capture(mutate=mutation)
                self.assertEqual(result['outcome'], 'observer-error', str(root))
                self.assertIsNone(result['snapshot'])
        result, _, _ = self.capture('ambiguous')
        self.assertEqual(result['outcome'], 'observer-error')
        self.assertIsNone(result['snapshot'])

    def test_deadline_cancel_and_event_bound_detach(self):
        result, _, _ = self.capture('deadline', seconds=1)
        self.assertEqual(result['outcome'], 'deadline')
        result, _, _ = self.capture('cancelled')
        self.assertEqual(result['outcome'], 'cancelled')
        result, _, _ = self.capture(max_events=1)
        self.assertEqual(result['outcome'], 'event-bound')

    def test_late_supervisor_interrupt_cannot_abort_detach(self):
        supervise = observer.controlled_debugger
        def late_interrupt(argv, *args):
            # Exercise the emitted observer, then deterministically reproduce
            # the supervisor's SIGINT racing the already completed detach.
            return supervise([*argv, '-ex',
                'python import os,signal;os.kill(os.getpid(),signal.SIGINT)'], *args)
        with patch.object(observer, 'controlled_debugger', side_effect=late_interrupt):
            result, receipt, _ = self.capture()
        self.assertEqual(result['outcome'], 'snapshot')
        self.assertEqual(receipt['exit_code'], 0)
        self.assertTrue(receipt['detach_verified'])

    def test_preselection_copyins_do_not_spend_selected_event_budget(self):
        result, _, root = self.capture(max_events=2, early_copyins=True)
        self.assertEqual(result['outcome'], 'snapshot', str(root)+str(result))
        self.assertEqual(result['events'], 2)


if __name__ == '__main__':
    unittest.main()
