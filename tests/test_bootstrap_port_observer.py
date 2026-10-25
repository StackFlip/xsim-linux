"""Qualify modern bootstrap scopes, original ABI slots and Mach audit reads."""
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
from unittest.mock import patch

from observer_fixture import observer_prefix

from test_startup_trap_observer import SOURCE as SIGNAL_SOURCE, stop_fixture

ROOT = Path(__file__).resolve().parents[1]

# This runs in GDB's proc namespace before the fixture's go file is touched.
# It records every census candidate without changing the strict selection rule.
IDENTITY_DETAILS = r'''
import hashlib,json,os,pathlib,sys,time
expected,rows=json.loads(sys.argv[1]),json.loads(sys.argv[2])
def process(pid):
 p=pathlib.Path('/proc')/str(pid);r={'pid':pid}
 try:
  first=(p/'stat').read_text();f=first[first.rindex(')')+2:].split()
  r.update(starttime_before=f[19],ppid=int(f[1]),argv=[x.decode(errors='replace') for x in (p/'cmdline').read_bytes().split(b'\0') if x],status=(p/'status').read_text(),exe=os.readlink(p/'exe'))
  last=(p/'stat').read_text();r['starttime_after']=last[last.rindex(')')+2:].split()[19]
 except OSError as e:r['error']=str(e)
 return r
def lineage(pid):
 out=[]
 for unused in range(8):
  if pid<=0:break
  r=process(pid);out.append(r)
  if 'ppid' not in r:break
  pid=r['ppid']
 return out
candidates=[]
for row in rows:
 p=pathlib.Path('/proc')/str(row['pid']);r=dict(census=row,process=process(row['pid']),lineage=lineage(row['pid']),matching_maps=[])
 try:
  for line in (p/'maps').read_text().splitlines():
   a=line.split(maxsplit=5)
   if len(a)!=6 or not line.endswith(row['original_path']):continue
   m=dict(raw=line,range=a[0],permissions=a[1],offset=a[2],mapped_device=a[3],mapped_inode=a[4],path=a[5])
   try:
    q=pathlib.Path(a[5]);st=q.stat();m['pathname_backing']=dict(device=st.st_dev,inode=st.st_ino,size=st.st_size,sha256=hashlib.sha256(q.read_bytes()).hexdigest())
   except OSError as e:m['pathname_error']=str(e)
   try:
    q=p/'map_files'/a[0];st=q.stat();m['map_file_backing']=dict(device=st.st_dev,inode=st.st_ino,size=st.st_size,sha256=hashlib.sha256(q.read_bytes()).hexdigest())
   except OSError as e:m['map_file_error']=str(e)
   r['matching_maps'].append(m)
 except OSError as e:r['maps_error']=str(e)
 candidates.append(r)
print(json.dumps(dict(unix_time=time.time(),expected_before_attach=expected,gdb_pid=int(sys.argv[3]),gdb_identity=process(int(sys.argv[3])),gdb_lineage=lineage(int(sys.argv[3])),selected_inferior_pid=int(sys.argv[4]),selected_inferior=process(int(sys.argv[4])),candidates=candidates),indent=2))
'''


def preserve_identity_census(directory, expected, command, result, elapsed):
    """Keep evidence outside the fixture's TemporaryDirectory, on every run."""
    parent = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT/'.cache/large'))
    parent.mkdir(parents=True, exist_ok=True)
    saved = Path(tempfile.mkdtemp(dir=parent, prefix='bootstrap-port-identity-')).resolve()
    for name in ('client-identity.json', 'identity-details.json', 'ready', 'client-identity.py'):
        source = directory/name
        if source.exists():
            shutil.copyfile(source, saved/name)
    (saved/'expected-before-attach.json').write_text(json.dumps(expected, indent=2)+'\n')
    (saved/'command.json').write_text(json.dumps(dict(command=command, exit_code=result.returncode,
        elapsed_seconds=elapsed), indent=2)+'\n')
    (saved/'gdb.stdout').write_text(result.stdout)
    (saved/'gdb.stderr').write_text(result.stderr)
    return saved


EXTRA = r'''
#include <stdint.h>
typedef struct { uint32_t bits,size,remote,local,voucher; int32_t id; } Header;
extern int fixture_lookup(const char *,int,uint64_t,uint64_t,void *,uint64_t,void *,uint32_t *,void *);
extern int fixture_checkin(uint32_t,const char *,uint32_t *,void *,uint64_t);
extern int fixture_interface(uint32_t,void *,void *,uint64_t,int);
extern int fixture_mach(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,void *,uint32_t);
static void fixture_fill(void *p) {
    unsigned char *b=p; Header h={0,32,404,101,0,1234}; memcpy(b,&h,24);
    memcpy(b+24,"payload!",8);
    uint32_t trailer[13]={0,52,17,1000,1000,1000,1000,1000,1000,1000,77,88,99};
    memcpy(b+32,trailer,sizeof(trailer));
}
static void fixture_exchange(int error) {
    unsigned char packet[128]={0}; Header h={0,32,101,404,0,1234}; memcpy(packet,&h,24);
    fixture_mach(packet,3,32,sizeof(packet),101,0,0,packet,0);
    fixture_interface(0x324,packet,packet,2,error);
}
__asm__(
".text\n.global fixture_lookup\nfixture_lookup:\npush %rbp\nmov %rsp,%rbp\n"
"push %r15\npush %r14\npush %r12\npush %rbx\nsub $16,%rsp\n"
"mov 24(%rbp),%r12\nmov 16(%rbp),%r15\nmov %r15d,%edi\ncall fixture_exchange\n"
"test %r15d,%r15d\njnz 1f\nmovl $202,(%r12)\nmov $202,%eax\n"
".global fixture_lookup_port\nfixture_lookup_port:\nnop\n"
"1:\n.global fixture_lookup_result\nfixture_lookup_result:\nnop\n"
"mov %r15d,%eax\nadd $16,%rsp\npop %rbx\npop %r12\npop %r14\npop %r15\nleave\nret\n"
".global fixture_checkin\nfixture_checkin:\npush %rbp\nmov %rsp,%rbp\n"
"push %r15\npush %r14\npush %r12\npush %rbx\nmov %rdx,%r15\n"
"xor %edi,%edi\ncall fixture_exchange\nmovl $101,(%r15)\nmov $101,%eax\n"
".global fixture_checkin_port\nfixture_checkin_port:\nnop\nxor %r12d,%r12d\n"
".global fixture_checkin_result\nfixture_checkin_result:\nnop\n"
"mov %r12d,%eax\npop %rbx\npop %r12\npop %r14\npop %r15\nleave\nret\n"
".global fixture_interface\nfixture_interface:\npush %rbp\nmov %rsp,%rbp\npush %r14\npush %rbx\n"
"mov %r8d,%r14d\nmov $0x111,%edi\nmov $0x324,%esi\nmov $0x222,%edx\nmov $0x333,%ecx\nmov $2,%r8d\n"
".global fixture_pipe_call\nfixture_pipe_call:\nnop\nxor %eax,%eax\n"
".global fixture_pipe_result\nfixture_pipe_result:\nnop\nmov %r14,%rax\n"
".global fixture_error_result\nfixture_error_result:\nnop\n"
".global fixture_interface_result\nfixture_interface_result:\nnop\n"
"mov %r14d,%eax\npop %rbx\npop %r14\nleave\nret\n"
".global fixture_mach\nfixture_mach:\npush %rbp\nmov %rsp,%rbp\n"
"mov 24(%rbp),%rdi\ncall fixture_fill\nxor %eax,%eax\n"
".global fixture_mach_result\nfixture_mach_result:\nnop\nleave\nret\n");
static void exercise(void) {
    uint32_t receive=0,send=0; unsigned char nonlaunch=0;
    fixture_lookup("com.example.unrelated",7,0,0,0,8,(void *)1100,(uint32_t *)1,&nonlaunch);
    fixture_checkin(17,"com.apple.runningboard",&receive,0,4);
    fixture_lookup("com.apple.runningboard",7,0,0,0,8,(void *)1100,(uint32_t *)1,&nonlaunch);
    fixture_lookup("com.apple.runningboard",7,0,0,0,8,0,&send,&nonlaunch);
    printf("bootstrap receive=%u send=%u\n",receive,send); fflush(stdout);
}
'''
SOURCE = SIGNAL_SOURCE.replace('int main(', EXTRA+'\nint main(').replace(
    'fixture_exit_entry(78);', 'exercise(); fixture_exit_entry(78);')
PEER_EXTRA = r'''
extern int fixture_activate(const char *,int,uint64_t,uint64_t,uint32_t *,void *,int);
extern void fixture_peer_created(const char *,void *,uint64_t);
extern void fixture_channel_connect(uint64_t,uint32_t,uint32_t,void *);
__asm__(
".text\n.global fixture_peer_created\nfixture_peer_created:\npush %r15\npush %r12\n"
"mov %rdi,%r15\nmov %rsi,%r12\nmov %rdx,%rax\n"
".global fixture_created_point\nfixture_created_point:\nnop\npop %r12\npop %r15\nret\n"
".global fixture_channel_connect\nfixture_channel_connect:\nret\n"
".global fixture_activate\nfixture_activate:\npush %rbp\nmov %rsp,%rbp\n"
"push %r12\npush %r14\nmov %r8,%r14\nmov 16(%rbp),%r12d\n"
"mov %r12d,%edi\ncall fixture_exchange\ntest %r12d,%r12d\njnz 1f\n"
"mov $101,%eax\nmov %r14,%rcx\n"
".global fixture_activate_port\nfixture_activate_port:\nnop\nmov %eax,(%rcx)\n"
"1:\n.global fixture_activate_result\nfixture_activate_result:\nnop\n"
"mov %r12d,%eax\npop %r14\npop %r12\nleave\nret\n");
static void peer_exercise(void) {
    uint32_t receive=0; unsigned char packet[128]={0};
    fixture_peer_created("com.example.actual-listener",(void *)0x111,0x222);
    fixture_activate("com.example.actual-listener",6,0,0x200,&receive,0,0);
    fixture_activate(0,6,0,0x200,(uint32_t *)1,0,1100);
    fixture_channel_connect(0x222,202,0,0);
    peer_local=202; fixture_mach(packet,2,0,128,999,0,0,packet,0);
    peer_local=101; fixture_mach(packet,2,0,128,999,0,0,packet,0);
    peer_local=888; fixture_mach(packet,2,0,128,999,0,0,packet,0);
    printf("peer receive=%u\n",receive); fflush(stdout);
}
'''
PEER_SOURCE = SOURCE.replace('static void fixture_fill(', 'static uint32_t peer_local=101;\nstatic void fixture_fill(').replace(
    'Header h={0,32,404,101,0,1234};', 'Header h={0,32,404,peer_local,0,1234};').replace(
    'int main(', PEER_EXTRA+'\nint main(').replace('exercise(); fixture_exit_entry(78);',
    'peer_exercise(); fixture_exit_entry(78);')
HANDLER_EXTRA = r'''
typedef struct { unsigned char packet[128]; uint64_t capacity,answer; int mode; } Checkin;
extern void fixture_handler(void *,uint64_t,Checkin *,uint32_t);
static void *fixture_getmsg(Checkin *p,uint64_t *size) { *size=p->capacity; return p->packet; }
static uint64_t fixture_requirement(Checkin *p) { return p->answer; }
static void *fixture_audit(Header *p,Checkin *m) {
    return (unsigned char *)p+((p->size+3)&~3u)+20+(m->mode==2);
}
static void fixture_nested(Checkin *p) {
    if (p->mode==1) { Checkin child=*p; child.mode=0; fixture_handler((void *)0x111,6,&child,9); }
}
__asm__(
".text\n.global fixture_handler\nfixture_handler:\npush %rbp\nmov %rsp,%rbp\n"
"push %rbx\npush %r12\npush %r14\npush %r15\nsub $0xb0,%rsp\n"
"mov %rdi,%rbx\nmov %rdx,%r14\nmov %rdx,%r12\nmov %r14,%rdi\n"
"lea -0xd0(%rbp),%rsi\ncall fixture_getmsg\n"
".global fixture_handler_message\nfixture_handler_message:\nnop\nmov %rax,%r14\n"
"mov %r12,%rdi\ncall fixture_requirement\n"
".global fixture_handler_requirement\nfixture_handler_requirement:\nnop\ntest %al,%al\njz 1f\n"
"mov %r14,%rdi\nmov %r12,%rsi\ncall fixture_audit\n"
".global fixture_handler_audit\nfixture_handler_audit:\nnop\nmov %r12,%rdi\ncall fixture_nested\n"
"1:\nmov $1,%r14\n.global fixture_handler_close\nfixture_handler_close:\nnop\n"
"add $0xb0,%rsp\npop %r15\npop %r14\npop %r12\npop %rbx\nleave\nret\n");
static void handler_exercise(void) {
    uint32_t receive=0;
    fixture_peer_created("com.example.actual-listener",(void *)0x111,0x222);
    fixture_activate("com.example.actual-listener",6,0,0x200,&receive,0,0);
    fixture_channel_connect(0x222,101,0,0);
    Checkin p={0}; Header h={0x80000000,52,404,101,0,0x77303074};
    memcpy(p.packet,&h,24); *(uint32_t *)(p.packet+24)=2;
    uint32_t trailer[13]={0,52,17,1000,1000,1000,1000,1000,1000,1000,77,88,99};
    memcpy(p.packet+52,trailer,sizeof(trailer));
    p.capacity=104; p.answer=0x4501; p.mode=1;
    fixture_handler((void *)0x111,6,&p,9);
    p.mode=0; p.answer=0; fixture_handler((void *)0x111,6,&p,9);
    p.answer=0x4501; p.capacity=103; fixture_handler((void *)0x111,6,&p,9);
    p.capacity=104; p.mode=2; fixture_handler((void *)0x111,6,&p,9);
    p.mode=0; p.capacity=0; fixture_handler((void *)0x111,6,&p,9);
    p.capacity=2*1024*1024; fixture_handler((void *)0x111,6,&p,9);
    printf("handler receive=%u\n",receive); fflush(stdout);
}
'''
HANDLER_SOURCE = PEER_SOURCE.replace('int main(',HANDLER_EXTRA+'\nint main(').replace(
    'peer_exercise(); fixture_exit_entry(78);','handler_exercise(); fixture_exit_entry(78);')

CALLBACK_EXTRA = HANDLER_EXTRA.replace(
    'int mode; } Checkin;', 'int mode; unsigned char peer[104]; char reason[300]; } Checkin;').replace(
    '__asm__(', r'''
static void *fixture_callback_peer(Checkin *p) { p->peer[0x60]=(p->mode==2); return p->peer; }
static void fixture_listener_callback(void *listener,void *peer) {
    Checkin *p=(Checkin *)((unsigned char *)peer-__builtin_offsetof(Checkin,peer));
    fixture_nested(p);
}
static void *fixture_copied_reason(Checkin *p) { return p->reason; }
__asm__(
''').replace(
    r'fixture_handler_audit:\nnop\nmov %r12,%rdi\ncall fixture_nested\n',
    r'''fixture_handler_audit:\nnop\nmov %r12,%rdi\ncall fixture_callback_peer\nmov %rax,%r15\n"
"mov %rbx,%rdi\nmov %r15,%rsi\n.global fixture_listener_call\nfixture_listener_call:\nnop\n"
"call fixture_listener_callback\n.global fixture_listener_return\nfixture_listener_return:\nnop\n"
"cmpb $0,0x60(%r15)\njne 2f\n.global fixture_listener_resumed\nfixture_listener_resumed:\nnop\njmp 1f\n"
"2:\nmov %r12,%rdi\ncall fixture_copied_reason\n.global fixture_listener_reason\nfixture_listener_reason:\nnop\n"
"mov $1,%r14\n.global fixture_listener_rejected\nfixture_listener_rejected:\nnop\n''').replace(
    'p.capacity=104; p.answer=0x4501; p.mode=1;',
    "memset(p.reason,'R',sizeof(p.reason)); p.capacity=104; p.answer=0x4501; p.mode=1;")
CALLBACK_SOURCE = PEER_SOURCE.replace('int main(',CALLBACK_EXTRA+'\nint main(').replace(
    'peer_exercise(); fixture_exit_entry(78);','handler_exercise(); fixture_exit_entry(78);')

CANCEL_EXTRA = CALLBACK_EXTRA.replace(
    'static void fixture_listener_callback(void *listener,void *peer) {', r'''
extern void fixture_cancel(void *);
static void fixture_cancel_layer(void *peer) { fixture_cancel(peer); }
__asm__(".text\n.global fixture_cancel\nfixture_cancel:\npush %rbp\nmov %rsp,%rbp\nnop\nleave\nret\n");
static void fixture_listener_callback(void *listener,void *peer) {
    fixture_cancel((void *)1);
    fixture_cancel_layer(peer);
''')
CANCEL_SOURCE = PEER_SOURCE.replace('int main(',CANCEL_EXTRA+'\nint main(').replace(
    'peer_exercise(); fixture_exit_entry(78);','handler_exercise(); fixture_exit_entry(78);')

LOOKUP_EXTRA = CANCEL_EXTRA.replace(
    'static void fixture_listener_callback(void *listener,void *peer) {', r'''
extern void fixture_process_block(void **,Checkin *);
static void fixture_lookup_token(void *out,Checkin *p) { memcpy(out,p->packet+72,32); }
static uint64_t fixture_lookup_method(void *receiver,void *selector,void *object,Checkin *p) {
    return receiver && p->mode==1 ? 0x7777 : 0;
}
static void fixture_lookup_exercise(void *peer) {
    Checkin *p=(Checkin *)((unsigned char *)peer-__builtin_offsetof(Checkin,peer));
    void *block[5]={0,0,0,0,peer}; fixture_process_block(block,p);
}
static const char fixture_lookup_selector[]="processForAuditToken:";
__asm__(
".text\n.global fixture_process_block\nfixture_process_block:\npush %rbp\nmov %rsp,%rbp\n"
"push %rbx\npush %r12\npush %r14\npush %r15\nsub $0xb0,%rsp\n"
"mov %rdi,%rbx\nmov %rsi,%r14\nlea -0xa0(%rbp),%rdi\ncall fixture_lookup_token\n"
"mov $0x2222,%rdi\ncmpl $2,144(%r14)\njne 1f\nxor %edi,%edi\n1:\n"
"lea fixture_lookup_selector(%rip),%rsi\nmov $1,%rdx\nmov %r14,%rcx\nlea fixture_lookup_method(%rip),%r12\n"
".global fixture_process_call\nfixture_process_call:\nnop\ncall *%r12\n"
".global fixture_process_raw\nfixture_process_raw:\nnop\nmov %rax,%r12\n"
".global fixture_process_retained\nfixture_process_retained:\nnop\ntest %r12,%r12\njnz 2f\n"
".global fixture_process_zero\nfixture_process_zero:\nnop\n2:\n"
"add $0xb0,%rsp\npop %r15\npop %r14\npop %r12\npop %rbx\nleave\nret\n");
static void fixture_listener_callback(void *listener,void *peer) {
    fixture_lookup_exercise(peer);
''')
LOOKUP_SOURCE = PEER_SOURCE.replace('int main(',LOOKUP_EXTRA+'\nint main(').replace(
    'peer_exercise(); fixture_exit_entry(78);','handler_exercise(); fixture_exit_entry(78);')

METHOD_EXTRA = LOOKUP_EXTRA.replace(r'''static uint64_t fixture_lookup_method(void *receiver,void *selector,void *object,Checkin *p) {
    return receiver && p->mode==1 ? 0x7777 : 0;
}''',r'''
extern uint64_t fixture_actual_method(void *,void *,void *,Checkin *);
static const char fixture_method_selector[]="processForAuditToken:";
static const char fixture_identifier_selector[]="identifierWithPid:";
static const char fixture_lower_selector[]="_processForIdentifier:auditToken:startTracking:";
static uint64_t fixture_identifier(void *receiver,void *selector,uint32_t pid,Checkin *p) {
    if(p->mode==1) { Checkin child=*p; child.mode=0;
        fixture_actual_method((void *)0x2222,(void *)fixture_method_selector,(void *)1,&child); }
    return p->mode==1 ? 0x7777 : 0;
}
static uint64_t fixture_lower(void *receiver,void *selector,uint64_t ident,void *object,uint32_t flag) {
    return ident;
}
static uint64_t fixture_lookup_method(void *receiver,void *selector,void *object,Checkin *p) {
    return receiver ? fixture_actual_method(receiver,selector,object,p) : 0;
}
__asm__(
".text\n.global fixture_actual_method\nfixture_actual_method:\npush %rbp\nmov %rsp,%rbp\n"
"push %r15\npush %r14\npush %r12\npush %rbx\n"
"mov %rdi,%r14\nmov %rdx,%rbx\nmov %rcx,%r12\n"
"mov $0x3333,%rdi\nlea fixture_identifier_selector(%rip),%rsi\nmov 92(%r12),%edx\nmov %r12,%rcx\n"
".global fixture_identifier_call\nfixture_identifier_call:\nnop\ncall fixture_identifier\nmov %rax,%r15\n"
".global fixture_identifier_result\nfixture_identifier_result:\nnop\ntest %rax,%rax\njz 1f\n"
"mov %r14,%rdi\nlea fixture_lower_selector(%rip),%rsi\nmov %r15,%rdx\nmov %rbx,%rcx\nmov $1,%r8d\n"
".global fixture_lower_call\nfixture_lower_call:\nnop\ncall fixture_lower\nmov %rax,%r14\njmp 2f\n"
"1:\n.global fixture_identifier_null\nfixture_identifier_null:\nnop\nxor %r14d,%r14d\n"
"2:\n.global fixture_method_result\nfixture_method_result:\nnop\nmov %r14,%rax\n"
"pop %rbx\npop %r12\npop %r14\npop %r15\nleave\nret\n");
''').replace(
    'static const char fixture_lookup_selector[]="processForAuditToken:";',
    '__asm__(".set fixture_lookup_selector,fixture_method_selector");')
METHOD_SOURCE = PEER_SOURCE.replace('int main(',METHOD_EXTRA+'\nint main(').replace(
    'peer_exercise(); fixture_exit_entry(78);','handler_exercise(); fixture_exit_entry(78);')

LOWER_EXTRA = METHOD_EXTRA.replace(r'''static uint64_t fixture_lower(void *receiver,void *selector,uint64_t ident,void *object,uint32_t flag) {
    return ident;
}''', r'''
extern uint64_t fixture_actual_lower(void *,void *,uint64_t,void *,uint32_t);
static unsigned fixture_lower_counter;
static uint64_t fixture_resolve(void *receiver,void *selector,uint64_t ident,void *object,uint64_t *properties,unsigned mode) {
    *properties=0x8888;
    if(mode==3) fixture_actual_lower(receiver,(void *)fixture_lower_selector,ident,object,1);
    return mode==1 ? 0 : 0x7777;
}
static uint64_t fixture_identity(void *receiver,void *selector,unsigned mode) {
    return receiver && mode!=2 ? 0xaaaa : 0;
}
static const char fixture_resolve_selector[]="_resolveProcessWithIdentifier:auditToken:properties:";
static const char fixture_identity_selector[]="identity";
static uint64_t fixture_lower(void *receiver,void *selector,uint64_t ident,void *object,uint32_t flag) {
    for(unsigned i=0;i<4;i++) fixture_actual_lower(receiver,selector,ident,object,flag);
    return ident;
}
__asm__(
".text\n.global fixture_actual_lower\nfixture_actual_lower:\npush %rbp\nmov %rsp,%rbp\n"
"push %rbx\npush %r12\npush %r13\npush %r14\npush %r15\nsub $0xb8,%rsp\n"
"mov %rdi,%r12\nmov %rdx,%r13\nmov %rcx,%r14\nmov %r8d,%r15d\n"
"mov fixture_lower_counter(%rip),%ebx\nincl fixture_lower_counter(%rip)\n"
"xor %edi,%edi\ntest %ebx,%ebx\njnz 1f\nmov $0x9999,%edi\n1:\n"
".global fixture_cache_result\nfixture_cache_result:\nnop\ntest %rdi,%rdi\njz 2f\n"
"mov %rdi,%r15\njmp 4f\n2:\n"
"mov %r12,%rdi\nlea fixture_resolve_selector(%rip),%rsi\nmov %r13,%rdx\nmov %r14,%rcx\n"
"lea -0xe0(%rbp),%r8\nmovq $0,(%r8)\nmov %ebx,%r9d\n"
".global fixture_resolve_call\nfixture_resolve_call:\nnop\ncall fixture_resolve\nmov %rax,%r14\n"
"mov %r14,%rdi\nlea fixture_identity_selector(%rip),%rsi\nmov %ebx,%edx\n"
".global fixture_identity_call\nfixture_identity_call:\nnop\ncall fixture_identity\n"
".global fixture_identity_result\nfixture_identity_result:\nnop\ntest %rax,%rax\njz 3f\n"
"mov %rax,%r15\njmp 4f\n3:\n.global fixture_identity_null\nfixture_identity_null:\nnop\nxor %r15d,%r15d\n"
"4:\n.global fixture_lower_result\nfixture_lower_result:\nnop\nmov %r15,%rax\n"
"add $0xb8,%rsp\npop %r15\npop %r14\npop %r13\npop %r12\npop %rbx\nleave\nret\n");
''').replace('_processForIdentifier:auditToken:startTracking:',
             '_processForIdentifier:withAuditToken:forceStartTracking:')
LOWER_SOURCE = PEER_SOURCE.replace('int main(',LOWER_EXTRA+'\nint main(').replace(
    'peer_exercise(); fixture_exit_entry(78);','handler_exercise(); fixture_exit_entry(78);')


# Keep the earlier lower-only qualification unchanged. This variant adds the
# actual resolver ABI and a separate, caller-guarded properties service frame.
RESOLVER_EXTRA = LOWER_EXTRA.replace('static uint64_t fixture_resolve(', 'static uint64_t fixture_resolve_finish(')
RESOLVER_EXTRA = RESOLVER_EXTRA.replace('extern uint64_t fixture_actual_lower(',
    'extern uint64_t fixture_resolve(void *,void *,uint64_t,void *,uint64_t *,unsigned);\nextern uint64_t fixture_actual_lower(')
RESOLVER_EXTRA = RESOLVER_EXTRA.replace(r'call fixture_resolve\nmov %rax,%r14\n',
    r'call fixture_resolve\n.global fixture_resolver_raw\nfixture_resolver_raw:\nnop\nmov %rax,%r14\n')
RESOLVER_EXTRA += r'''
static const char fixture_pid_selector[]="rbs_pid";
static const char fixture_properties_selector[]="propertiesForPid:";
static const char fixture_backend_selector[]="propertiesForPid:error:";
static const char fixture_pid_key[]="pid";
static unsigned fixture_service_counter;
static int fixture_pid(unsigned mode) { return mode==1?0:mode==2?-1:93; }
static int fixture_service(uint32_t routine,void *request,uint64_t *reply) {
    unsigned char packet[128]={0}; Header h={0,32,101,404,0,1234}; memcpy(packet,&h,24);
    fixture_mach(packet,3,32,sizeof(packet),101,0,0,packet,0);
    fixture_interface(routine,request,reply,0,0);
    *reply=0x7777; return fixture_service_counter++?45:0;
}
extern uint64_t fixture_properties(void *,void *,uint32_t);
extern uint64_t fixture_backend(void *,void *,uint32_t,uint64_t *);
__asm__(
".text\n.global fixture_resolve\nfixture_resolve:\npush %rbp\nmov %rsp,%rbp\n"
"push %rbx\npush %r12\npush %r13\npush %r14\nsub $0x40,%rsp\n"
"mov %rdi,%r12\nmov %rdx,%r13\nmov %rcx,%r14\nmov %r8,-0x28(%rbp)\nmov %r9d,-0x30(%rbp)\n"
"mov %r13,%rdi\nlea fixture_pid_selector(%rip),%rsi\n"
".global fixture_pid_call\nfixture_pid_call:\nnop\nmov -0x30(%rbp),%edi\ncall fixture_pid\n"
".global fixture_pid_result\nfixture_pid_result:\nnop\ntest %eax,%eax\njle 5f\n"
"mov %eax,%edx\nmov $0x555,%edi\nlea fixture_properties_selector(%rip),%rsi\n"
".global fixture_properties_call\nfixture_properties_call:\nnop\ncall fixture_properties\n"
".global fixture_properties_result\nfixture_properties_result:\nnop\njmp 6f\n"
"5:\n.global fixture_pid_nonpositive\nfixture_pid_nonpositive:\nnop\n"
"6:\nmov %r12,%rdi\nlea fixture_resolve_selector(%rip),%rsi\nmov %r13,%rdx\nmov %r14,%rcx\n"
"mov -0x28(%rbp),%r8\nmov -0x30(%rbp),%r9d\ncall fixture_resolve_finish\n"
"add $0x40,%rsp\npop %r14\npop %r13\npop %r12\npop %rbx\nleave\nret\n"
".global fixture_properties\nfixture_properties:\npush %rbp\nmov %rsp,%rbp\nsub $0x50,%rsp\n"
"lea -0x48(%rbp),%rcx\nmovq $0,(%rcx)\nlea fixture_backend_selector(%rip),%rsi\ncall fixture_backend\n"
".global fixture_backend_return\nfixture_backend_return:\nnop\nleave\nret\n"
".global fixture_backend\nfixture_backend:\npush %rbp\nmov %rsp,%rbp\nsub $0x40,%rsp\n"
"mov %edx,-0x10(%rbp)\nmovq $0,-0x30(%rbp)\nmov $0xabc,%edi\nlea fixture_pid_key(%rip),%rsi\nmovslq -0x10(%rbp),%rdx\n"
".global fixture_pid_set\nfixture_pid_set:\nnop\n"
"mov $712,%edi\nmov $0xabc,%esi\nlea -0x30(%rbp),%rdx\n"
".global fixture_service_call\nfixture_service_call:\nnop\ncall fixture_service\n"
".global fixture_service_result\nfixture_service_result:\nnop\ntest %eax,%eax\njnz 7f\nmov $0x8888,%eax\n"
".global fixture_attrs_result\nfixture_attrs_result:\nnop\nleave\nret\n7:\nxor %eax,%eax\nleave\nret\n");
'''
RESOLVER_SOURCE = PEER_SOURCE.replace('int main(',RESOLVER_EXTRA+'\nint main(').replace(
    'peer_exercise(); fixture_exit_entry(78);','handler_exercise(); fixture_exit_entry(78);')

class BootstrapPortObserverTests(unittest.TestCase):
    def test_identity_evidence_survives_failed_uniqueness_without_evidence_environment(self):
        identities=[dict(pid=os.getpid(),control='synthetic preservation case'),
                    dict(pid=os.getppid(),control='synthetic preservation case')]
        expected=dict(pid=os.getpid(),control='synthetic preservation case')
        with patch.dict(os.environ):
            os.environ.pop('XSIM_OBSERVER_FIXTURE_EVIDENCE',None)
            with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='identity-retention-fixture-') as tmp:
                directory=Path(tmp)
                (directory/'client-identity.json').write_text(json.dumps(identities))
                (directory/'identity-details.json').write_text(json.dumps(dict(candidates=identities)))
                result=subprocess.CompletedProcess(['synthetic-gdb-control'],0,'control stdout','control stderr')
                saved=preserve_identity_census(directory,expected,result.args,result,0)
                with self.assertRaises(AssertionError):
                    self.assertEqual(len(identities),1)
            self.assertFalse(directory.exists())
            self.assertEqual(json.loads((saved/'client-identity.json').read_text()),identities)
            self.assertEqual(json.loads((saved/'expected-before-attach.json').read_text()),expected)
            self.assertEqual(json.loads((saved/'identity-details.json').read_text())['candidates'],identities)

    def resolver_capture_fixture(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        reads=[]
        strings={0x440:b'propertiesForPid:error:\0',0x480:b'pid\0',0x490:b'rbs_pid\0'}
        def memory(address,size):
            reads.append((address,size))
            if (address,size)==(0x1108,8):return struct.pack('<Q',0x9000)
            if (address,size)==(0x8fe0,48):return b'A'*48
            if (address,size)==(0x10d0,8):return struct.pack('<Q',0x7777)
            if (address,size)==(0x1420,8):return struct.pack('<Q',0x8888)
            for base,data in strings.items():
                if base<=address and address+size<=base+len(data):return data[address-base:address-base+size]
            raise ValueError('unexpected read '+hex(address)+'/'+str(size))
        metadata=dict(properties_backend_caller=dict(image_suffix='/fixture',file_offset=0x1000,
                                                       bytes_before_return=(b'A'*48).hex()))
        capture=BootstrapPortCapture(metadata,memory,lambda:'8000-a000 r-xp 00000000 00:00 1 /fixture')
        arguments=dict(receiver=0x333,selector_pointer=0x444,identifier=0x7777,
                       opaque_audit_object=0x555,flag=1)
        method=dict(lower_pending=dict(arguments))
        resolver_args=dict(receiver=0x333,selector_pointer=0x444,identifier=0x7777,
                           opaque_audit_object=0x555,properties_pointer=0x1420)
        lower=dict(parent_method_frame=0x1700,arguments=dict(arguments),
                   resolver_pending=dict(resolver_args),properties_slot=0x1420)
        scope=dict(id=1,listener=0x111,frame=0x1900,selected=True,callback_peer=0x222,
                   callback_active=True,lookup_pending={'receiver':0x333},
                   method_frames={0x1700:method},lower_frames={0x1500:lower})
        capture.checkins[(1,2,0)]={0x1900:scope}
        regs=dict(rdi=0x333,rsi=0x444,rdx=0x7777,rcx=0x555,r8=0x1420,
                  rsp=0x1308,rbp=0x1500,rax=0,r14=0,r15=0)
        self.assertIsNotNone(capture.capture('resolver-lookup-entry',regs,(1,2,0)))
        return capture,scope,regs,reads

    def test_resolver_reuse_guards_and_raw_return_retire_children(self):
        capture,scope,regs,reads=self.resolver_capture_fixture()
        reads.clear()
        self.assertIsNone(capture.capture('resolver-lookup-pid-call',dict(regs,rbp=0x1300),(1,3,0)))
        self.assertEqual(reads,[])
        regs.update(rbp=0x1300,rdi=0x7777,rsi=0x490)
        call=capture.capture('resolver-lookup-pid-call',regs,(1,2,0))
        self.assertTrue(call['receiver_matches_identifier'])
        result=capture.capture('resolver-lookup-pid-result',dict(regs,rax=0xffffffff),(1,2,0))
        self.assertEqual(result['pid_signed32'],-1)
        self.assertIn('before original R12',capture.capture('resolver-lookup-nonpositive',regs,(1,2,0))['boundary'])
        reads.clear()
        self.assertIsNone(capture.capture('resolver-lookup-entry',dict(regs,rdx=1),(1,2,0)))
        self.assertEqual(reads,[])
        self.assertEqual(scope['resolver_frames'],{})
        self.assertIsNone(capture.capture('resolver-lookup-pid-result',regs,(1,2,0)))
        regs.update(rdi=0x333,rsi=0x444,rdx=0x7777,rcx=0x555)
        capture.capture('resolver-lookup-entry',regs,(1,2,0))
        regs.update(rbp=0x1300,rdi=0x999,rsi=0x440,rdx=93)
        capture.capture('resolver-lookup-properties-call',regs,(1,2,0))
        regs.update(rsp=0x1108,rcx=1)
        self.assertIsNotNone(capture.capture('properties-service-entry',regs,(1,2,0)))
        regs.update(rbp=0x1100,rdi=0xabc,rsi=0x480,rdx=93)
        capture.capture('properties-service-pid-set',regs,(1,2,0))
        regs.update(rdi=712,rsi=0xabc,rdx=0x10d0)
        capture.capture('properties-service-call',regs,(1,2,0))
        self.assertTrue(capture.summary()['remaining_service_intervals'])
        raw=capture.capture('lower-lookup-resolver-raw-result',dict(regs,rbp=0x1500,rax=0),(1,2,0))
        self.assertTrue(raw['raw_resolver_result_is_null'])
        self.assertEqual(scope['resolver_frames'],{})
        self.assertEqual(scope['properties_frames'],{})
        self.assertEqual(capture.summary()['remaining_service_intervals'],{})
        self.assertEqual(scope['lower_frames'][0x1500]['properties_slot'],0x1420)
        value=capture.capture('lower-lookup-identity-call',dict(regs,rbp=0x1500,rdi=0,r14=0),(1,2,0))
        self.assertEqual(value['properties_object'],0x8888)

    def test_properties_service_selection_outputs_and_interval_bounds(self):
        capture,scope,regs,reads=self.resolver_capture_fixture()
        regs.update(rbp=0x1300,rdi=0x999,rsi=0x440,rdx=93)
        capture.capture('resolver-lookup-properties-call',regs,(1,2,0))
        regs.update(rsp=0x1108,rcx=1)
        reads.clear()
        self.assertIsNone(capture.capture('properties-service-entry',dict(regs,rdx=94),(1,2,0)))
        self.assertEqual(reads,[])
        entry=capture.capture('properties-service-entry',regs,(1,2,0))
        self.assertEqual(entry['properties_entry']['error_output_address'],1)
        self.assertNotIn((1,8),reads)
        regs.update(rbp=0x1100,rdi=0xabc,rsi=0x480,rdx=93)
        capture.capture('properties-service-pid-set',regs,(1,2,0))
        for routine,request,slot in ((713,0xabc,0x10d0),(712,0xdef,0x10d0),(712,0xabc,1)):
            reads.clear();regs.update(rdi=routine,rsi=request,rdx=slot,rax=0)
            call=capture.capture('properties-service-call',regs,(1,2,0))
            self.assertFalse(call['selected_service_interval'])
            result=capture.capture('properties-service-result',regs,(1,2,0))
            self.assertFalse(result['matched_validated_712_call'])
            self.assertIn('reply_unavailable',result)
            self.assertIsNone(capture.capture('properties-service-attrs-result',regs,(1,2,0)))
            self.assertEqual(reads,[])
        regs.update(rdi=712,rsi=0xabc,rdx=0x10d0)
        call=capture.capture('properties-service-call',regs,(1,2,0))
        self.assertTrue(call['selected_service_interval'])
        self.assertIsNone(capture.capture('interface-entry',regs,(1,3,0)))
        self.assertEqual(capture.capture('interface-entry',regs,(1,2,0))['call_id'],call['service_call_id'])
        for status in (45,0):
            capture.capture('properties-service-call',regs,(1,2,0))
            result=capture.capture('properties-service-result',dict(regs,rax=status),(1,2,0))
            self.assertTrue(result['matched_validated_712_call'])
            self.assertEqual(result['reply_object'],0x7777)
            attrs=capture.capture('properties-service-attrs-result',dict(regs,rax=0x8888),(1,2,0))
            self.assertEqual(attrs is None,status!=0)
        self.assertIsNone(capture.capture('interface-entry',regs,(1,2,0)))
        self.assertEqual(capture.summary()['remaining_service_intervals'],{})
        # A reused API frame with a wrong PID invalidates its old association.
        reads.clear()
        self.assertIsNone(capture.capture('properties-service-entry',dict(regs,rdx=94),(1,2,0)))
        self.assertEqual(scope['properties_frames'],{})
        self.assertEqual(reads,[])

    def test_lower_scope_arguments_stack_out_pointer_and_retirement(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        reads=[]
        def memory(address,size):
            reads.append((address,size))
            if (address,size)==(0x1420,8):return struct.pack('<Q',0x8888)
            raise ValueError('unavailable synthetic pointer')
        capture=BootstrapPortCapture({},memory,lambda:'')
        method=dict(receiver=0x333,audit_argument_object=0x555,selector_pointer=0x444)
        scope=dict(id=1,listener=0x111,frame=0x1900,message=0x1400,selected=True,
                   callback_peer=0x222,callback_active=True,lookup_pending={},
                   method_frames={0x1700:method})
        capture.checkins[(1,2,0)]={0x1900:scope}
        regs=dict(rdi=0x333,rsi=0x444,rdx=0x7777,rcx=0x555,r8=1,
                  rsp=0x1508,rbp=0x1700,rax=0,r14=0,r15=0)
        self.assertIsNone(capture.capture('lower-lookup-entry',regs,(1,2,0)))
        scope['lookup_pending']={'receiver':0x333}
        capture.capture('method-lookup-lower-call',regs,(1,2,0))
        reads.clear()
        self.assertIsNone(capture.capture('lower-lookup-entry',regs,(1,3,0)))
        for name in ('rdi','rsi','rdx','rcx','r8'):
            wrong=dict(regs);wrong[name]+=1
            self.assertIsNone(capture.capture('lower-lookup-entry',wrong,(1,2,0)))
        self.assertEqual(reads,[])
        self.assertEqual(capture.capture('lower-lookup-entry',regs,(1,2,0))['lower_frame'],0x1500)
        regs.update(rbp=0x1500,r8=1)
        call=capture.capture('lower-lookup-resolve-call',regs,(1,2,0))
        self.assertFalse(call['properties_pointer_matches_frame'])
        regs.update(rdi=0,r14=0)
        identity=capture.capture('lower-lookup-identity-call',regs,(1,2,0))
        self.assertTrue(identity['receiver_is_null'])
        self.assertIn('properties_unavailable',identity)
        self.assertNotIn((1,8),reads)
        regs.update(rdi=0x333,r8=0x1420)
        call=capture.capture('lower-lookup-resolve-call',regs,(1,2,0))
        self.assertTrue(call['properties_pointer_matches_frame'])
        self.assertTrue(call['arguments_match_lower_entry'])
        regs.update(rdi=0x7777,r14=0x7777)
        identity=capture.capture('lower-lookup-identity-call',regs,(1,2,0))
        self.assertEqual(identity['properties_object'],0x8888)
        self.assertEqual(reads.count((0x1420,8)),1)
        result=capture.capture('lower-lookup-identity-result',regs,(1,2,0))
        self.assertTrue(result['identity_is_null'])
        self.assertEqual(result['identity_receiver'],0x7777)
        self.assertIn('before original R15',capture.capture('lower-lookup-identity-null',regs,(1,2,0))['boundary'])
        capture.capture('lower-lookup-result',regs,(1,2,0))
        self.assertEqual(capture.summary()['checkin_handler']['remaining_lower_frames'],{})
        regs.update(rdi=0x333,rsi=0x444,rdx=0x7777,rcx=0x555,r8=1)
        capture.capture('lower-lookup-entry',regs,(1,2,0))
        regs.update(rbp=0x1700)
        result=capture.capture('method-lookup-result',regs,(1,2,0))
        self.assertEqual(result['lower_frames_open_at_method_return'],1)
        self.assertEqual(capture.summary()['checkin_handler']['remaining_lower_frames'],{})
        self.assertEqual(capture.summary()['checkin_handler']['pending_lower_dispatches'],{})
        reads.clear()
        self.assertIsNone(capture.capture('lower-lookup-entry',regs,(1,2,0)))
        self.assertEqual(reads,[])

    def test_lower_frame_reuse_caps_and_unavailable_properties(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        reads=[]
        def memory(address,size):
            reads.append((address,size));raise ValueError('unavailable synthetic pointer')
        capture=BootstrapPortCapture({},memory,lambda:'')
        arguments=dict(receiver=0x333,selector_pointer=0x444,identifier=0x7777,
                       opaque_audit_object=0x555,flag=1)
        method=dict(lower_pending=dict(arguments))
        scope=dict(id=1,listener=0x111,frame=0x1900,selected=True,callback_peer=0x222,
                   callback_active=True,lookup_pending={'receiver':0x333},
                   method_frames={0x1800:method})
        capture.checkins[(1,2,0)]={0x1900:scope}
        regs=dict(rdi=0x333,rsi=0x444,rdx=0x7777,rcx=0x555,r8=1,
                  rsp=0x1708,rbp=0x1700,rax=0,r14=0x7777,r15=0)
        capture.capture('lower-lookup-entry',regs,(1,2,0))
        regs['rdx']=1
        self.assertIsNone(capture.capture('lower-lookup-entry',regs,(1,2,0)))
        self.assertEqual(capture.summary()['checkin_handler']['remaining_lower_frames'],{})
        self.assertIsNone(capture.capture('lower-lookup-identity-call',regs,(1,2,0)))
        self.assertEqual(reads,[])
        regs['rdx']=0x7777
        for i in range(16):
            regs['rsp']=0x4008+i*0x100
            self.assertIsNotNone(capture.capture('lower-lookup-entry',regs,(1,2,0)))
        regs['rsp']=0x6008
        self.assertIsNone(capture.capture('lower-lookup-entry',regs,(1,2,0)))
        self.assertEqual(capture.summary()['checkin_handler']['counts']['lower-frame-limit'],1)
        self.assertEqual(reads,[])
        regs.update(rsp=0x4008,rbp=0x4000,r8=0x3f20,rdx=1)
        result=capture.capture('lower-lookup-resolve-call',regs,(1,2,0))
        self.assertFalse(result['arguments_match_lower_entry'])
        regs.update(rdi=0x7777)
        result=capture.capture('lower-lookup-identity-call',regs,(1,2,0))
        self.assertIn('properties_unavailable',result)
        self.assertNotIn((0x3f20,8),reads)
        regs.update(rdi=0x333,rdx=0x7777)
        capture.capture('lower-lookup-resolve-call',regs,(1,2,0))
        regs['rdi']=0x7777
        result=capture.capture('lower-lookup-identity-call',regs,(1,2,0))
        self.assertIn('unavailable synthetic pointer',result['properties_unavailable'])
        self.assertIn((0x3f20,8),reads)
        del method['lower_pending']
        reads.clear()
        self.assertIsNone(capture.capture('lower-lookup-identity-call',regs,(1,2,0)))
        self.assertEqual(reads,[])

    def test_method_pending_interval_identity_frames_and_nil_branch(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        reads=[]
        def memory(address,size):
            reads.append((address,size));raise ValueError('no synthetic pointed read permitted')
        capture=BootstrapPortCapture({},memory,lambda:'')
        scope=dict(id=1,listener=0x111,frame=0x1900,message=0x1400,selected=True,
                   callback_peer=0x222,callback_active=True,listener_block_frame=0x1800,
                   listener_block=0x1500)
        capture.checkins[(1,2,0)]={0x1900:scope}
        regs=dict(rdi=0x333,rsi=0x444,rdx=0x555,rsp=0x1708,rbp=0x1700,rax=0,r12=0,r14=0,r15=0,r8=1,rcx=0x555)
        self.assertIsNone(capture.capture('method-lookup-entry',regs,(1,2,0)))
        scope['lookup_pending']=dict(receiver=0x333,selector_pointer=0x444,audit_argument_object=0x555)
        self.assertIsNone(capture.capture('method-lookup-entry',regs,(1,3,0)))
        regs['rdx']=1
        self.assertIsNone(capture.capture('method-lookup-entry',regs,(1,2,0)))
        regs['rdx']=0x555
        self.assertEqual(capture.capture('method-lookup-entry',regs,(1,2,0))['method_frame'],0x1700)
        self.assertEqual(reads,[])
        regs.update(rsp=0x1608,rbp=0x1600)
        capture.capture('method-lookup-entry',regs,(1,2,0))
        self.assertIn('before original R14',capture.capture('method-lookup-identifier-null',regs,(1,2,0))['boundary'])
        self.assertTrue(capture.capture('method-lookup-result',regs,(1,2,0))['result_is_null'])
        regs.update(rbp=0x1710)
        self.assertIsNone(capture.capture('method-lookup-identifier-result',regs,(1,2,0)))
        regs.update(rbp=0x1700,rdx=0xffffffff0000004d)
        actual=capture.capture('method-lookup-identifier-call',regs,(1,2,0))
        self.assertEqual(actual['pid_argument'],77)
        self.assertIn('unavailable',actual['selector'])
        regs.update(rax=0x7777,r15=0x7777)
        self.assertFalse(capture.capture('method-lookup-identifier-result',regs,(1,2,0))['identifier_is_null'])
        regs.update(r14=0)
        self.assertTrue(capture.capture('method-lookup-result',regs,(1,2,0))['result_is_null'])
        regs.update(rbp=0x1800)
        self.assertEqual(capture.capture('process-lookup-raw-result',regs,(1,2,0))['method_frames_open_at_outer_return'],0)
        reads.clear();regs.update(rsp=0x1708)
        self.assertIsNone(capture.capture('method-lookup-entry',regs,(1,2,0)))
        self.assertEqual(reads,[])
        self.assertEqual(capture.summary()['checkin_handler']['pending_outer_dispatches'],{})
        self.assertEqual(capture.summary()['checkin_handler']['remaining_method_frames'],{})

    def test_process_lookup_object_frame_selector_and_raw_token_bounds(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        reads=[];data=bytearray(4096)
        struct.pack_into('<Q',data,0x120,0x222)
        struct.pack_into('<8I',data,0x760,*range(8))
        data[0x300:0x400]=b'S'*256
        def memory(address,size):
            reads.append((address,size));offset=address-0x1000
            if not 0<=offset<=len(data)-size:raise ValueError('outside synthetic allocation')
            return bytes(data[offset:offset+size])
        capture=BootstrapPortCapture(dict(client_audit_pid=5),memory,lambda:'')
        scope=dict(id=1,listener=0x111,frame=0x1900,message=0x1400,selected=True,
                   callback_peer=0x222,callback_active=True,fresh_audit_token=list(range(8)))
        capture.checkins[(1,2,0)]={0x1900:scope}
        regs=dict(rdi=1,rsp=0x1808,rbp=0x1800,rsi=0x1300,rdx=1,r12=0x777,rax=0)
        self.assertIsNone(capture.capture('listener-block-entry',regs,(1,3,0)))
        scope['callback_active']=False
        self.assertIsNone(capture.capture('listener-block-entry',regs,(1,2,0)))
        self.assertEqual(reads,[])
        scope['callback_active']=True;regs['rdi']=0x1100
        struct.pack_into('<Q',data,0x120,0x333)
        self.assertIsNone(capture.capture('listener-block-entry',regs,(1,2,0)))
        struct.pack_into('<Q',data,0x120,0x222)
        self.assertEqual(capture.capture('listener-block-entry',regs,(1,2,0))['block_frame'],0x1800)
        struct.pack_into('<Q',data,0x120,0x333)
        self.assertIsNone(capture.capture('listener-block-entry',regs,(1,2,0)))
        reads.clear()
        self.assertIsNone(capture.capture('process-lookup-call',regs,(1,2,0)))
        self.assertEqual(reads,[])
        struct.pack_into('<Q',data,0x120,0x222)
        capture.capture('listener-block-entry',regs,(1,2,0))
        regs.update(rdi=0,rbp=0x1810);reads.clear()
        self.assertIsNone(capture.capture('process-lookup-call',regs,(1,2,0)))
        self.assertEqual(reads,[])
        regs['rbp']=0x1800
        actual=capture.capture('process-lookup-call',regs,(1,2,0))
        self.assertTrue(actual['receiver_is_null'])
        self.assertEqual(actual['audit_argument_object'],1)
        self.assertTrue(actual['selector']['truncated'])
        self.assertTrue(actual['matches_fresh_checkin_audit_token'])
        self.assertTrue(actual['matches_observed_client_audit_pid'])
        self.assertNotIn((1,32),reads)
        regs['rsi']=0;actual=capture.capture('process-lookup-call',regs,(1,2,0))
        self.assertIn('unavailable',actual['selector'])
        regs['rsi']=1;actual=capture.capture('process-lookup-call',regs,(1,2,0))
        self.assertIn('unavailable',actual['selector'])
        regs.update(rdi=0x444,rdx=0)
        actual=capture.capture('process-lookup-call',regs,(1,2,0))
        self.assertFalse(actual['receiver_is_null'])
        self.assertTrue(actual['audit_argument_object_is_null'])
        self.assertTrue(capture.capture('process-lookup-raw-result',regs,(1,2,0))['raw_result_is_null'])
        self.assertFalse(capture.capture('process-lookup-retained-result',regs,(1,2,0))['retained_result_is_null'])
        self.assertIn('zero',capture.capture('process-lookup-zero-branch',regs,(1,2,0))['boundary'])
        scope['callback_active']=False;reads.clear()
        self.assertIsNone(capture.capture('process-lookup-call',regs,(1,2,0)))
        self.assertEqual(reads,[])

    def test_cancel_caller_bounds_active_peer_worker_and_unwind_errors(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        reads=[]
        data=bytearray(8192)
        struct.pack_into('<Q',data,0x100,0x2400)
        struct.pack_into('<QQ',data,0x600,0x1700,0x2500)
        struct.pack_into('<QQ',data,0x700,0x1800,0x2600)
        struct.pack_into('<QQ',data,0x800,0,0x2700)
        def memory(address,size):
            reads.append((address,size));offset=address-0x1000
            if not 0<=offset<=len(data)-size:raise ValueError('outside synthetic allocation')
            return bytes(data[offset:offset+size])
        capture=BootstrapPortCapture({},memory,lambda:'1000-3000 rwxp 00000000 00:01 1 fixture')
        scope=dict(id=1,listener=0x111,frame=0x1800,message=0x2000,selected=True,
                   callback_peer=0x222,callback_active=True)
        capture.checkins[(1,2,0)]={0x1800:scope}
        regs=dict(rdi=1,rsp=1,rbp=1)
        self.assertIsNone(capture.capture('listener-cancel-entry',regs,(1,2,0)))
        regs['rdi']=0x222
        self.assertIsNone(capture.capture('listener-cancel-entry',regs,(1,3,0)))
        scope['callback_active']=False
        self.assertIsNone(capture.capture('listener-cancel-entry',regs,(1,2,0)))
        self.assertEqual(reads,[])
        scope['callback_active']=True;regs.update(rsp=0x1100,rbp=0x1600)
        actual=capture.capture('listener-cancel-entry',regs,(1,2,0))
        self.assertEqual(actual['direct_caller']['return_pc'],0x2400)
        self.assertEqual([x['caller']['return_pc']for x in actual['frames']],[0x2500,0x2600,0x2700])
        self.assertTrue(actual['enclosing_frame_observed'])
        regs['rbp']=0x1fff
        error=capture.capture('listener-cancel-entry',regs,(1,2,0))
        self.assertFalse(error['enclosing_frame_observed'])
        self.assertIn('unwind_error',error['frames'][0])
        regs['rbp']=0x4000
        self.assertIn('unwind_error',capture.capture('listener-cancel-entry',regs,(1,2,0))['frames'][0])
        regs['rbp']=0x1600;struct.pack_into('<Q',data,0x100,0x9999)
        self.assertIn('unavailable',capture.capture('listener-cancel-entry',regs,(1,2,0))['direct_caller'])
        reads.clear();regs.update(rsp=1,rbp=1)
        self.assertIsNone(capture.capture('listener-cancel-entry',regs,(1,2,0)))
        self.assertEqual(reads,[])
        self.assertEqual(capture.handler_counts['cancel-per-scope-limit'],1)
        scope.update(cancel_count=0,frame=0x2f00)
        for frame in range(0x1600,0x1800,16):
            struct.pack_into('<QQ',data,frame-0x1000,frame+16,0x2500)
        regs.update(rsp=0x1100,rbp=0x1600)
        limited=capture.capture('listener-cancel-entry',regs,(1,2,0))
        self.assertTrue(limited['frame_limit_reached'])
        self.assertEqual(len(limited['frames']),15)
        self.assertFalse(limited['enclosing_frame_observed'])

    def test_listener_callback_peer_scope_and_reason_read_bounds(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        reads=[]
        def memory(address,size):
            reads.append((address,size))
            if address in (0x2060,0x3060) and size==1:
                return bytes([address==0x3060])
            if 0x4000<=address<0x4004 and size==1:
                return b'why\0'[address-0x4000:address-0x4000+1]
            raise ValueError('outside synthetic allocation')
        capture=BootstrapPortCapture(dict(maximum_reason_bytes=3),memory,lambda:'')
        capture.checkins[(1,2,0)]={
            0x1800:dict(id=1,listener=0x111,message=0x5000,selected=True),
            0x1700:dict(id=2,listener=0x111,message=0x5100,selected=True)}
        regs=dict(rbp=0x1800,rbx=0x111,r15=0x2000,rdi=0x111,rsi=0x2000,rax=0,r14=1)
        self.assertIsNone(capture.capture('listener-callback-call',regs,(1,3,0)))
        self.assertIsNone(capture.capture('listener-callback-return',regs,(1,2,0)))
        self.assertEqual(reads,[])
        self.assertEqual(capture.capture('listener-callback-call',regs,(1,2,0))['peer'],0x2000)
        regs['r15']=1
        self.assertIsNone(capture.capture('listener-callback-return',regs,(1,2,0)))
        self.assertEqual(reads,[])
        regs.update(rbp=0x1700,r15=0x3000,rsi=0x3000)
        capture.capture('listener-callback-call',regs,(1,2,0))
        self.assertEqual(capture.capture('listener-callback-return',regs,(1,2,0))['post_callback_peer_byte'],1)
        regs['rax']=0x4000;reads.clear()
        reason=capture.capture('listener-invalidation-reason',regs,(1,2,0))['copied_invalidation_reason']
        self.assertEqual((reason['text'],reason['terminated'],reason['truncated']),('why',False,True))
        self.assertEqual(reads,[(0x4000,1),(0x4001,1),(0x4002,1)])
        capture.metadata['maximum_reason_bytes']=4
        self.assertTrue(capture.capture('listener-invalidation-reason',regs,(1,2,0))['copied_invalidation_reason']['terminated'])
        regs['rax']=0;reads.clear()
        self.assertIn('unavailable',capture.capture('listener-invalidation-reason',regs,(1,2,0))['copied_invalidation_reason'])
        self.assertEqual(reads,[])
        regs['rax']=1
        self.assertIn('unavailable',capture.capture('listener-invalidation-reason',regs,(1,2,0))['copied_invalidation_reason'])
        self.assertEqual(reads,[(1,1)])
        self.assertIn('rejection',capture.capture('listener-rejected',regs,(1,2,0))['boundary'])
        capture.capture('checkin-close',regs,(1,2,0))
        regs.update(rbp=0x1800,r15=0x2000)
        self.assertEqual(capture.capture('listener-callback-return',regs,(1,2,0))['post_callback_peer_byte'],0)
        self.assertIn('zero-byte',capture.capture('listener-resumed',regs,(1,2,0))['boundary'])
        capture.capture('checkin-close',regs,(1,2,0))
        self.assertEqual(capture.summary()['checkin_handler']['remaining_scopes'],{})

    def test_checkin_scope_thread_frame_role_and_overflow_guards(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        data=bytearray(8192);reads=[]
        data[:len(b'listener\0')]=b'listener\0'
        struct.pack_into('<I',data,0x80,101)
        struct.pack_into('<Q',data,0x100,0x2000)
        struct.pack_into('<Q',data,0x730,104)
        struct.pack_into('<5Ii',data,0x400,0x80000000,52,404,101,0,0x77303074)
        struct.pack_into('<13I',data,0x434,0,52,9,1,2,3,4,5,6,7,8,9,10)
        def memory(address,size):
            reads.append((address,size));offset=address-0x1000
            self.assertGreaterEqual(offset,0);self.assertLessEqual(offset+size,len(data))
            return bytes(data[offset:offset+size])
        capture=BootstrapPortCapture(dict(service_names=[],checkin_listener_name='listener',client_audit_pid=8),
            memory,lambda:'1000-3000 rwxp 00000000 00:01 1 fixture')
        regs=dict.fromkeys(('rdi','rsi','rdx','rcx','r8','r9','rax','rbx','rbp','rsp','r12','r13','r14','r15'),0)
        regs.update(r15=0x1000,r12=0x111,rax=0x222,rsp=0x1100)
        capture.capture('connection-created',regs,(1,2,0))
        regs.update(rdi=0x111,rdx=0x333,rsp=0x1808)
        self.assertIsNone(capture.capture('mach-event-entry',regs,(1,2,0)))
        regs.update(rdi=0x1000,rsi=6,r8=0x1080,rsp=0x1100)
        capture.capture('activate-entry',regs,(1,2,0));regs['r12']=0
        capture.capture('activate-result',regs,(1,2,0))
        regs.update(rdi=0x222,rsi=101,rdx=0)
        capture.capture('channel-connect',regs,(1,2,0))
        regs.update(rdi=0x111,rsi=6,rdx=0x333,rcx=9,rsp=0x1808)
        capture.capture('mach-event-entry',regs,(1,2,0))
        regs.update(rbp=0x1800,rbx=0x111,r14=0x333,rax=0x1400)
        opened=capture.capture('checkin-message',regs,(1,2,0))
        self.assertEqual(opened['packet']['trailer']['audit_token'],[3,4,5,6,7,8,9,10])
        regs.update(r14=0x1400,rax=0x4501)
        self.assertIsNone(capture.capture('peer-requirement-result',regs,(1,3,0)))
        self.assertEqual(capture.capture('peer-requirement-result',regs,(1,2,0))['al'],1)
        struct.pack_into('<I',data,0x45c,77);regs['rax']=0x1448;reads.clear()
        actual=capture.capture('checkin-audit-pointer',regs,(1,2,0))
        self.assertEqual(actual['audit_token'][5],77)
        self.assertFalse(actual['matches_earlier_packet_audit_token'])
        self.assertFalse(actual['matches_observed_client_audit_pid'])
        self.assertEqual(reads,[(0x1448,32)])
        regs['rax']=1;reads.clear()
        self.assertIn('audit_unavailable',capture.capture('checkin-audit-pointer',regs,(1,2,0)))
        self.assertEqual(reads,[])
        regs.update(rbp=0x1810,r14=1)
        self.assertIsNone(capture.capture('checkin-close',regs,(1,2,0)))
        regs.update(rbp=0x1800,rbx=0x222)
        self.assertIsNone(capture.capture('checkin-close',regs,(1,2,0)))
        regs['rbx']=0x111
        self.assertEqual(capture.capture('checkin-close',regs,(1,2,0))['original_message'],0x1400)
        capture.metadata['maximum_checkins']=0
        regs.update(rdi=0x111,rdx=0x333,rsp=0x1808)
        capture.capture('mach-event-entry',regs,(1,2,0))
        regs.update(r14=0x333,rax=1);reads.clear()
        self.assertIsNone(capture.capture('checkin-message',regs,(1,2,0)))
        self.assertEqual(reads,[])
        self.assertIsNone(capture.capture('checkin-close',regs,(1,2,0)))
        summary=capture.summary()['checkin_handler']
        self.assertEqual(summary['remaining_scopes'],{})
        self.assertEqual(summary['counts']['closed'],2)
        self.assertEqual(summary['counts']['checkin-limit'],1)
        regs.update(rdi=0x111,rdx=0x333,rsp=0x1908)
        capture.capture('mach-event-entry',regs,(1,2,0))
        pending=capture.summary()['checkin_handler']['pending_event_contexts_without_checkin']
        self.assertEqual(pending['(1, 2, 0)'][0]['frame'],0x1900)

    def test_peer_activation_nested_scopes_and_capture_budgets(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        data=bytearray(4096);struct.pack_into('<Q',data,0x100,0x1800)
        struct.pack_into('<I',data,0x80,101)
        def memory(address,size):
            offset=address-0x1000
            self.assertGreaterEqual(offset,0);self.assertLessEqual(offset+size,len(data))
            return bytes(data[offset:offset+size])
        regs=dict.fromkeys(('rdi','rsi','rdx','rcx','r8','r9','rax','rbx','rbp','rsp','r12','r13','r14','r15'),0)
        regs.update(rsp=0x1100,r8=0x1080,rsi=6,rcx=512)
        capture=BootstrapPortCapture(dict(service_names=[],maximum_records=1),memory,
            lambda:'1000-2000 rwxp 00000000 00:01 1 fixture')
        first=capture.capture('activate-entry',regs,(1,2,0))
        self.assertIsNone(first['call']['name'])
        self.assertIsNone(capture.capture('activate-entry',regs,(1,2,0)))
        regs['r12']=1100;regs['r8']=1
        self.assertIsNone(capture.capture('activate-result',regs,(1,2,0)))
        regs['r12']=0
        self.assertIsNone(capture.capture('activate-result',regs,(1,2,0)))
        summary=capture.summary()
        self.assertEqual(summary['remaining_calls'],{})
        self.assertEqual(summary['observed_receive_names'],[101])
        self.assertEqual(summary['budget']['emitted'],1)
        self.assertEqual(summary['budget']['event_limit_drops'],3)
        limited=BootstrapPortCapture(dict(service_names=[],maximum_record_bytes=1),memory,lambda:'')
        regs.update(rax=2,r12=3,r15=0)
        self.assertIsNone(limited.capture('connection-created',regs,(1,2,0)))
        self.assertEqual(limited.summary()['budget']['byte_limit_drops'],1)
        self.assertEqual(limited.summary()['channels'][0]['channel'],2)
        limited.metadata['maximum_channels']=1
        regs.update(rax=3,r15=1)
        self.assertIsNone(limited.capture('connection-created',regs,(1,2,0)))
        self.assertEqual(limited.summary()['suppressed']['connection-created'],1)
        capped=BootstrapPortCapture(dict(service_names=[],maximum_activations=0),memory,lambda:'')
        regs.update(rdi=1)
        self.assertIsNone(capped.capture('activate-entry',regs,(1,2,0)))
        self.assertIsNone(capped.capture('activate-result',regs,(1,2,0)))
        self.assertEqual(capped.summary()['remaining_calls'],{})

    def test_listener_and_returned_name_traffic_after_bootstrap_scope_closes(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        data=bytearray(4096);reads=[]
        data[:len(b'com.apple.runningboard\0')]=b'com.apple.runningboard\0'
        struct.pack_into('<I',data,0x80,101)
        struct.pack_into('<Q',data,0x100,0x1800)
        struct.pack_into('<Q',data,0x110,0x1400)
        struct.pack_into('<5Ii',data,0x300,0,32,101,404,0,1234)
        struct.pack_into('<5Ii',data,0x400,0,32,404,101,0,1234)
        struct.pack_into('<13I',data,0x420,0,52,9,1,2,3,4,5,6,7,8,9,10)
        def memory(address,size):
            reads.append((address,size));offset=address-0x1000
            self.assertGreaterEqual(offset,0);self.assertLessEqual(offset+size,len(data))
            return bytes(data[offset:offset+size])
        capture=BootstrapPortCapture(dict(service_names=['com.apple.runningboard'],observe_listener_receives=True),
            memory,lambda:'1000-2000 rwxp 00000000 00:01 1 fixture')
        regs=dict.fromkeys(('rdi','rsi','rdx','rcx','r8','r9','rax','rbx','rbp','rsp','r12','r13','r14','r15'),0)
        regs.update(rdi=17,rsi=0x1000,rdx=0x1080,rsp=0x1100)
        capture.capture('checkin-entry',regs,(1,2,0))
        self.assertEqual(capture.capture('checkin-result',regs,(1,2,0))['port'],101)
        self.assertEqual(capture.summary()['remaining_calls'],{})
        regs.update(rdi=0x1300,rsi=1,rdx=32,rcx=128,r8=101)
        sent=capture.capture('mach-entry',regs,(1,2,0))
        self.assertIsNone(sent['call_id']);self.assertTrue(sent['matches_returned_local_send_name'])
        capture.capture('mach-result',regs,(1,2,0))
        regs.update(rdi=0,rsi=2,rdx=0,r8=303)
        self.assertIsNone(capture.capture('mach-entry',regs,(1,2,0)))
        received=capture.capture('mach-result',regs,(1,2,0))
        self.assertIsNone(received['call_id']);self.assertTrue(received['matches_returned_local_receive_name'])
        self.assertEqual(received['packet']['trailer']['audit_token'],[3,4,5,6,7,8,9,10])
        capture.metadata.update(maximum_nonclient_receives_per_port=0,client_audit_pid=8)
        struct.pack_into('<I',data,0x448,77)
        self.assertIsNone(capture.capture('mach-entry',regs,(1,2,0)))
        self.assertIsNone(capture.capture('mach-result',regs,(1,2,0)))
        self.assertEqual(capture.summary()['suppressed']['nonclient-receive-limit'],1)
        struct.pack_into('<I',data,0x448,8)
        self.assertIsNone(capture.capture('mach-entry',regs,(1,2,0)))
        self.assertTrue(capture.capture('mach-result',regs,(1,2,0))['matches_observed_client_audit_pid'])
        struct.pack_into('<I',data,0x40c,999)
        self.assertIsNone(capture.capture('mach-entry',regs,(1,2,0)))
        self.assertIsNone(capture.capture('mach-result',regs,(1,2,0)))
        struct.pack_into('<Q',data,0x110,1);reads.clear()
        self.assertIsNone(capture.capture('mach-entry',regs,(1,2,0)))
        regs['rax']=0x10004003
        self.assertIsNone(capture.capture('mach-result',regs,(1,2,0)))
        self.assertTrue(all(address!=1 for address,_ in reads))

    def test_trailer_reads_stay_within_the_supplied_receive_capacity(self):
        from tools.bootstrap_port_capture import BootstrapPortCapture
        data=bytearray(128)
        struct.pack_into('<5Ii',data,0,0,32,11,22,0,1234)
        struct.pack_into('<13I',data,32,0,52,9,1,2,3,4,5,6,7,8,9,10)
        reads=[]
        def memory(address,size):
            offset=address-0x1000
            self.assertGreaterEqual(offset,0);self.assertLessEqual(offset+size,128)
            reads.append((offset,size));return bytes(data[offset:offset+size])
        capture=BootstrapPortCapture(dict(service_names=[],maximum_packet_bytes=24),memory,lambda:'')
        packet=capture.packet(0x1000,84,True)
        self.assertTrue(packet['truncated']);self.assertEqual(packet['trailer']['audit_token'],[3,4,5,6,7,8,9,10])
        reads.clear();struct.pack_into('<I',data,36,53)
        packet=capture.packet(0x1000,84,True)
        self.assertIn('unavailable',packet['trailer']);self.assertNotIn('audit_token',packet['trailer'])
        self.assertTrue(all(size<=24 for _,size in reads))
        reads.clear();struct.pack_into('<I',data,36,52)
        packet=capture.packet(0x1000,83,True)
        self.assertIn('unavailable',packet['trailer']);self.assertNotIn('audit_token',packet['trailer'])
        reads.clear();packet=capture.packet(0x1000,32,True)
        self.assertNotIn('trailer',packet);self.assertTrue(all(offset+size<=32 for offset,size in reads))
        reads.clear();struct.pack_into('<I',data,4,200)
        self.assertIn('unavailable',capture.packet(0x1000,128,True));self.assertEqual(reads,[(0,24)])
        reads.clear();self.assertIn('unavailable',capture.packet(0,128,True));self.assertEqual(reads,[])

    def test_modern_bootstrap_and_mach_audit_with_signals_trap_and_fault(self):
        self.run_signal_fixture(False)

    def test_peer_activation_channel_and_receipt_with_signals_trap_and_fault(self):
        self.run_signal_fixture(True)

    def test_checkin_handler_bounds_requirement_and_common_close_with_signals(self):
        self.run_signal_fixture(True, True)

    def test_listener_callback_branches_with_signals_and_recursive_scope(self):
        self.run_signal_fixture(True, True, True)

    def test_cancel_nested_real_caller_stack_with_signals(self):
        self.run_signal_fixture(True, True, True, True)

    def test_original_process_lookup_zero_nonzero_and_nil_receiver_with_signals(self):
        self.run_signal_fixture(True, True, True, True, True)

    def test_internal_method_identifier_branches_and_nested_frames_with_signals(self):
        self.run_signal_fixture(True, True, True, True, True, True)

    def test_lower_cache_resolver_identity_and_nested_frames_with_signals(self):
        self.run_signal_fixture(True, True, True, True, True, True, True)

    def test_resolver_pid_properties_service_and_scoped_mach_with_signals(self):
        self.run_signal_fixture(True, True, True, True, True, True, True, True)

    def run_signal_fixture(self, peer, handler=False, callback=False, cancel=False, lookup=False, method=False, lower=False, resolver=False,
                           source_override=None, extra_definitions=None, extra_target=None, assert_capture=None):
        from tools.observe_logger_reader import render_script
        from tools.observe_original_bootstrap_ports import CLIENT_IDENTITY_SCAN
        prefix = observer_prefix()
        definitions = {
            'checkin_entry': ('fixture_checkin','checkin-entry'),
            'checkin_port': ('fixture_checkin_port','port-extracted'),
            'checkin_result': ('fixture_checkin_result','checkin-result'),
            'lookup_entry': ('fixture_lookup','lookup-entry'),
            'lookup_port': ('fixture_lookup_port','port-extracted'),
            'lookup_result': ('fixture_lookup_result','lookup-result'),
            'interface_entry': ('fixture_interface','interface-entry'),
            'pipe_call': ('fixture_pipe_call','interface-pipe-call'),
            'pipe_result': ('fixture_pipe_result','interface-pipe-result'),
            'error_result': ('fixture_error_result','interface-error-result'),
            'interface_result': ('fixture_interface_result','interface-result'),
            'mach_entry': ('fixture_mach','mach-entry'),
            'mach_result': ('fixture_mach_result','mach-result'),
        }
        if peer:
            definitions = {name: value for name,value in definitions.items()
                           if name.startswith(('pipe_', 'error_', 'interface_', 'mach_'))} | {
                'connection_created': ('fixture_created_point','connection-created'),
                'activate_entry': ('fixture_activate','activate-entry'),
                'activate_port': ('fixture_activate_port','port-extracted'),
                'activate_result': ('fixture_activate_result','activate-result'),
                'channel_connect': ('fixture_channel_connect','channel-connect'),
            }
        if handler:
            definitions |= {
                'mach_event_entry': ('fixture_handler','mach-event-entry'),
                'checkin_message': ('fixture_handler_message','checkin-message'),
                'peer_requirement_result': ('fixture_handler_requirement','peer-requirement-result'),
                'checkin_audit_pointer': ('fixture_handler_audit','checkin-audit-pointer'),
                'checkin_close': ('fixture_handler_close','checkin-close'),
            }
        if callback:
            definitions |= {
                'listener_callback_call': ('fixture_listener_call','listener-callback-call'),
                'listener_callback_return': ('fixture_listener_return','listener-callback-return'),
                'listener_invalidation_reason': ('fixture_listener_reason','listener-invalidation-reason'),
                'listener_resumed': ('fixture_listener_resumed','listener-resumed'),
                'listener_rejected': ('fixture_listener_rejected','listener-rejected'),
            }
        if cancel:
            definitions['listener_cancel_entry']=('fixture_cancel','listener-cancel-entry')
        if lookup:
            definitions |= {
                'listener_block_entry': ('fixture_process_block','listener-block-entry'),
                'process_lookup_call': ('fixture_process_call','process-lookup-call'),
                'process_lookup_raw_result': ('fixture_process_raw','process-lookup-raw-result'),
                'process_lookup_retained_result': ('fixture_process_retained','process-lookup-retained-result'),
                'process_lookup_zero_branch': ('fixture_process_zero','process-lookup-zero-branch'),
            }
        if method:
            definitions |= {
                'method_lookup_entry': ('fixture_actual_method','method-lookup-entry'),
                'method_identifier_call': ('fixture_identifier_call','method-lookup-identifier-call'),
                'method_identifier_result': ('fixture_identifier_result','method-lookup-identifier-result'),
                'method_identifier_null': ('fixture_identifier_null','method-lookup-identifier-null'),
                'method_lower_call': ('fixture_lower_call','method-lookup-lower-call'),
                'method_lookup_result': ('fixture_method_result','method-lookup-result'),
            }
        if lower:
            definitions |= {
                'lower_lookup_entry': ('fixture_actual_lower','lower-lookup-entry'),
                'lower_cache_result': ('fixture_cache_result','lower-lookup-cache-result'),
                'lower_resolve_call': ('fixture_resolve_call','lower-lookup-resolve-call'),
                'lower_identity_call': ('fixture_identity_call','lower-lookup-identity-call'),
                'lower_identity_result': ('fixture_identity_result','lower-lookup-identity-result'),
                'lower_identity_null': ('fixture_identity_null','lower-lookup-identity-null'),
                'lower_lookup_result': ('fixture_lower_result','lower-lookup-result'),
            }
        if resolver:
            definitions |= {
                'resolver_lookup_entry': ('fixture_resolve','resolver-lookup-entry'),
                'resolver_pid_call': ('fixture_pid_call','resolver-lookup-pid-call'),
                'resolver_pid_result': ('fixture_pid_result','resolver-lookup-pid-result'),
                'resolver_nonpositive': ('fixture_pid_nonpositive','resolver-lookup-nonpositive'),
                'resolver_properties_call': ('fixture_properties_call','resolver-lookup-properties-call'),
                'resolver_properties_result': ('fixture_properties_result','resolver-lookup-properties-result'),
                'resolver_raw_result': ('fixture_resolver_raw','lower-lookup-resolver-raw-result'),
                'properties_service_entry': ('fixture_backend','properties-service-entry'),
                'properties_pid_set': ('fixture_pid_set','properties-service-pid-set'),
                'properties_service_call': ('fixture_service_call','properties-service-call'),
                'properties_service_result': ('fixture_service_result','properties-service-result'),
                'properties_attrs_result': ('fixture_attrs_result','properties-service-attrs-result'),
            }
        source_text=RESOLVER_SOURCE if resolver else LOWER_SOURCE if lower else METHOD_SOURCE if method else LOOKUP_SOURCE if lookup else CANCEL_SOURCE if cancel else CALLBACK_SOURCE if callback else HANDLER_SOURCE if handler else PEER_SOURCE if peer else SOURCE
        if source_override is not None:
            source_text = source_override
        definitions.update(extra_definitions or {})
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='bootstrap-port-observer-') as temporary:
            directory=Path(temporary).resolve()
            source,binary,observer,ready,go,live=[directory/n for n in ('fixture.c','fixture','observe.gdb','ready','go','observer-live.log')]
            source.write_text(source_text)
            compiled=subprocess.run(['gcc','-static','-pthread','-g','-O0','-fno-omit-frame-pointer','-o',str(binary),str(source)],capture_output=True,text=True)
            self.assertEqual(compiled.returncode,0,compiled.stderr)
            nm=subprocess.run(['nm',str(binary)],capture_output=True,text=True,check=True)
            symbols={line.split()[-1]:int(line.split()[0],16) for line in nm.stdout.splitlines() if len(line.split())==3}
            digest=hashlib.sha256(binary.read_bytes()).hexdigest()
            sites={name:[['image',str(binary),symbols[symbol],0x400000,0],[]] for name,(symbol,_) in definitions.items()}
            target=dict(original_path=str(binary),original_sha256=digest,text_vm=0,text_file_offset=0,fat_offset=0,
                preserve_sigtrap=True,selected_thread_only=True,
                checked_mapped_images={str(binary):dict(sha256=digest)},
                bootstrap_ports=dict(service_names=['com.apple.runningboard'],
                    site_actions={name:action for name,(_,action) in definitions.items()
                                  if name not in (extra_definitions or {})},
                    observe_listener_receives=peer,receive_seeded_only=peer,client_audit_pid=77,
                    checkin_listener_name='com.example.actual-listener'if handler else None))
            if extra_target is not None:
                target.update(extra_target(binary, symbols, definitions))
            if resolver:
                pc=symbols['fixture_backend_return']; offset=pc-0x400000
                target['bootstrap_ports']['properties_backend_caller']=dict(image_suffix=str(binary),
                    file_offset=offset,bytes_before_return=binary.read_bytes()[offset-32:offset+16].hex())
            render_script(observer,sites,{},target)
            # Embedded host GDB Python does not add the repo cwd to sys.path.
            observer.write_text(observer.read_text().replace(
                "sys.path.insert(0, '/workspace')",
                "sys.path.insert(0, '/workspace')\nsys.path.insert(0, %r)" % str(ROOT)))
            identity_script=directory/'client-identity.py';identity_script.write_text(CLIENT_IDENTITY_SCAN)
            identity_output=directory/'client-identity.json'
            process=subprocess.Popen(prefix+[str(binary),str(ready),str(go),'handled-fault-churn'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+10
                # fopen publishes the path before fprintf/fclose publishes the PID.
                pid = ''
                while time.monotonic() < deadline:
                    if ready.exists():
                        pid = ready.read_text().strip()
                    if pid.isdecimal() and int(pid) > 0:
                        break
                    time.sleep(.01)
                self.assertTrue(pid.isdecimal() and int(pid) > 0, 'fixture did not publish a PID')
                expected_script = "import json,pathlib,sys; p=pathlib.Path('/proc')/sys.argv[1];s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split();print(json.dumps(dict(pid=int(sys.argv[1]),starttime=f[19],ppid=int(f[1]),argv=[x.decode(errors='replace') for x in (p/'cmdline').read_bytes().split(b'\\0') if x],status=(p/'status').read_text())))"
                expected_command = prefix+['python3','-B','-c',expected_script,pid]
                expected_result = subprocess.run(expected_command,capture_output=True,text=True,timeout=10)
                self.assertEqual(expected_result.returncode,0,expected_result.stderr)
                expected = json.loads(expected_result.stdout)
                expected['command'] = expected_command
                expected['command_exit_code'] = expected_result.returncode
                identity_command=['python3','-B',str(identity_script),str(binary),digest]
                details_output=directory/'identity-details.json'
                identity_python = '\n'.join([
                    'import subprocess,pathlib,os,gdb,json',
                    'rows=subprocess.check_output('+repr(identity_command)+',text=True)',
                    'pathlib.Path('+repr(str(identity_output))+').write_text(rows)',
                    'details_command='+repr(['python3','-B','-c',IDENTITY_DETAILS,json.dumps(expected)])+"+[rows,str(os.getpid()),str(gdb.selected_inferior().pid)]",
                    'pathlib.Path('+repr(str(details_output))+').write_text(subprocess.check_output(details_command,text=True))',
                ])
                identity_ex='python exec('+repr(identity_python)+')'
                command=prefix+['gdb','-q','-nx','-batch','-p',pid,'-ex','set logging file '+str(live),'-ex','set logging overwrite on','-ex','set logging enabled on','-ex',identity_ex,'-ex','shell touch '+str(go),'-x',str(observer)]
                start=time.monotonic();result=subprocess.run(command,capture_output=True,text=True,timeout=40)
                identity_saved=preserve_identity_census(directory,expected,command,result,time.monotonic()-start)
                output,error=process.communicate(timeout=10)
                if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                    saved=Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE'])/('bootstrap-resolver'if resolver else'bootstrap-lower'if lower else'bootstrap-method'if method else'bootstrap-lookup'if lookup else'bootstrap-cancel'if cancel else'bootstrap-callback'if callback else'bootstrap-handler'if handler else'bootstrap-peer'if peer else'bootstrap-ports');saved.mkdir(parents=True,exist_ok=True)
                    for name,value in [('gdb.stdout',result.stdout),('gdb.stderr',result.stderr),('fixture.stdout',output),('fixture.stderr',error),('observer-live.log',live.read_text()),('fixture.c',source_text),('client-identity.json',identity_output.read_text()),('client-identity.py',CLIENT_IDENTITY_SCAN)]:
                        (saved/name).write_text(value)
                    (saved/'command.json').write_text(json.dumps(dict(command=command,exit_code=result.returncode,elapsed_seconds=time.monotonic()-start,fixture_sha256=digest,fixture_exit_code=process.returncode),indent=2)+'\n')
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                identities=json.loads(identity_output.read_text())
                self.assertEqual(len(identities),1,'Identity census retained at '+str(identity_saved)+': '+json.dumps(identities,sort_keys=True))
                details=json.loads(details_output.read_text())
                self.assertEqual(details['selected_inferior_pid'],expected['pid'])
                self.assertEqual(details['selected_inferior']['starttime_before'],expected['starttime'])
                self.assertEqual(identities[0]['namespace_pid'],int(pid))
                self.assertGreater(identities[0]['tracer_pid'],0)
                self.assertEqual(identities[0]['original_sha256'],digest)
                records=[json.loads(line.removeprefix('XSIM_LOGGER_RESULT '))for line in result.stdout.splitlines()if line.startswith('XSIM_LOGGER_RESULT ')]
                self.assertEqual(len(records),1,result.stdout);record=records[0]
                emitted=[json.loads(line.removeprefix('XSIM_LOGGER_SITE '))for line in result.stdout.splitlines()if line.startswith('XSIM_LOGGER_SITE ')]
                self.assertEqual(record['sites'],emitted,
                                 'Final event history must preserve the state emitted before later scope changes')
                self.assertEqual(record['outcome'],'fault-observed');self.assertEqual(record['signal'],'SIGSEGV')
                self.assertEqual(record['armed_breakpoint_count'],len(definitions));self.assertNotIn('arm_errors',record)
                self.assertEqual(len(record['trap_observations']),1);self.assertIn('after-trap handled=3',output)
                self.assertIn('handler receive=101'if handler else'peer receive=101'if peer else'bootstrap receive=101 send=202',output)
                self.assertIn('detached',record['detach'].lower())
                self.assertEqual(process.returncode,128+signal.SIGSEGV if prefix else -signal.SIGSEGV)
                captures=record['sites'];self.assertFalse([r for r in captures if any(k.startswith('capture_error')for k in r)])
                if assert_capture is not None:
                    assert_capture(record, output)
                    return
                values=[r['bootstrap_port_capture']for r in captures]
                calls=[x['call']for x in values if 'call'in x]
                if handler:
                    messages=[x for x in values if 'checkin_id'in x and 'packet'in x]
                    self.assertEqual(len(messages),7)
                    requirements=[x['al']for x in values if 'al'in x]
                    self.assertEqual(requirements,[1,1,0,1,1,1,1])
                    audits=[x for x in values if 'audit_pointer'in x]
                    self.assertEqual(len(audits),6)
                    self.assertEqual(sum('audit_token'in x for x in audits),2)
                    self.assertTrue(all(x['matches_observed_client_audit_pid']for x in audits if 'audit_token'in x))
                    closes=[x for x in values if x.get('boundary')=='common continuation']
                    self.assertEqual(len(closes),7)
                    self.assertEqual(record['bootstrap_ports_summary']['checkin_handler']['remaining_scopes'],{})
                    self.assertEqual(record['bootstrap_ports_summary']['checkin_handler']['counts']['closed'],7)
                    self.assertNotEqual(messages[0]['frame'],messages[1]['frame'])
                    if callback:
                        called=[x for x in values if x.get('boundary')=='application listener callback call']
                        returned=[x for x in values if 'post_callback_peer_byte'in x]
                        resumed=[x for x in values if x.get('boundary')=='post-callback zero-byte branch after original resume']
                        rejected=[x for x in values if x.get('boundary')=='post-callback nonzero-byte listener rejection branch']
                        reasons=[x['copied_invalidation_reason']for x in values if 'copied_invalidation_reason'in x]
                        self.assertEqual((len(called),len(returned),len(resumed),len(rejected)),(6,6,5,1))
                        self.assertEqual(sorted(x['post_callback_peer_byte']for x in returned),[0,0,0,0,0,1])
                        self.assertEqual(len(reasons),1)
                        self.assertTrue(reasons[0]['truncated'])
                        self.assertFalse(reasons[0]['terminated'])
                        self.assertEqual(reasons[0]['text'],'R'*256)
                        for call in called:
                            close=next(x for x in closes if x['checkin_id']==call['checkin_id'])
                            self.assertEqual(close['listener'],call['listener'])
                        if cancel:
                            cancellations=[x for x in values if 'direct_caller'in x]
                            self.assertEqual(len(cancellations),6)
                            self.assertTrue(all(x['enclosing_frame_observed']for x in cancellations))
                            self.assertTrue(all(len(x['frames'])<=15 for x in cancellations))
                            for item in cancellations:
                                self.assertIn(str(binary),item['direct_caller']['mapping'])
                                call=next(x for x in called if x['checkin_id']==item['checkin_id'])
                                self.assertEqual(item['peer'],call['peer'])
                            self.assertEqual(record['bootstrap_ports_summary']['checkin_handler']['counts']['unselected-cancel'],6)
                        if lookup:
                            lookups=[x for x in values if 'audit_argument_object'in x]
                            raw=[x for x in values if 'raw_result'in x]
                            retained=[x for x in values if 'retained_result'in x]
                            zeros=[x for x in values if x.get('boundary')=='original zero retained-result branch']
                            self.assertEqual((len(lookups),len(raw),len(retained),len(zeros)),(6,6,6,5))
                            self.assertEqual(sum(x['receiver_is_null']for x in lookups),1)
                            self.assertTrue(all(x['audit_argument_object']==1 for x in lookups))
                            self.assertTrue(all(x['selector']['text']=='processForAuditToken:'and x['selector']['terminated']for x in lookups))
                            self.assertEqual(sum(not x['raw_result_is_null']for x in raw),1)
                            self.assertEqual(sum(not x['retained_result_is_null']for x in retained),1)
                            if method:
                                entries=[x for x in values if x.get('boundary')=='actual guarded processForAuditToken implementation entry']
                                ids=[x for x in values if 'retained_identifier'in x]
                                nils=[x for x in values if x.get('boundary')=='taken nil-identifier branch before original R14 zeroing']
                                results=[x for x in values if 'retained_method_result'in x]
                                self.assertEqual((len(entries),len(ids),len(nils),len(results)),(6,6,5,6))
                                self.assertEqual(sum(not x['result_is_null']for x in results),1)
                                self.assertEqual(record['bootstrap_ports_summary']['checkin_handler']['pending_outer_dispatches'],{})
                                self.assertEqual(record['bootstrap_ports_summary']['checkin_handler']['remaining_method_frames'],{})
                                if lower:
                                    entries=[x for x in values if x.get('boundary')=='actual guarded lower process lookup entry']
                                    cache=[x for x in values if 'cached_process'in x]
                                    identities=[x for x in values if 'retained_resolver_handle'in x]
                                    results=[x for x in values if 'lower_return_candidate'in x]
                                    self.assertEqual((len(entries),len(cache),len(identities),len(results)),(5,5,4,5))
                                    self.assertEqual(sum(not x['cache_result_is_null']for x in cache),1)
                                    self.assertEqual(sum(x['receiver_is_null']for x in identities),1)
                                    self.assertTrue(all(x['properties_object']==0x8888 for x in identities))
                                    self.assertTrue(all(x['receiver_matches_resolver_handle']for x in identities))
                                    self.assertEqual(sum(x['result_is_null']for x in results),2)
                                    self.assertEqual(record['bootstrap_ports_summary']['checkin_handler']['pending_lower_dispatches'],{})
                                    self.assertEqual(record['bootstrap_ports_summary']['checkin_handler']['remaining_lower_frames'],{})
                                    if resolver:
                                        pid_results=[x['pid_signed32'] for x in values if 'raw_pid_result'in x]
                                        self.assertEqual(pid_results,[0,-1,93,93])
                                        service=[x for x in values if 'raw_service_result'in x]
                                        self.assertEqual([x['service_result_signed32']for x in service],[0,45])
                                        self.assertTrue(all(x['matched_validated_712_call']for x in service))
                                        self.assertTrue(all(x['reply_object']==0x7777 for x in service))
                                        self.assertEqual(len([x for x in values if 'raw_attrs_result'in x]),1)
                                        self.assertEqual(len([x for x in values if 'raw_resolver_result'in x]),4)
                                        scoped=[x for x in values if str(x.get('call_id','')).startswith('properties-')]
                                        self.assertTrue(any('packet'in x for x in scoped))
                                        summary=record['bootstrap_ports_summary']
                                        self.assertEqual(summary['remaining_service_intervals'],{})
                                        for name in ('pending_resolver_dispatches','remaining_resolver_frames',
                                                     'pending_properties_dispatches','remaining_properties_frames'):
                                            self.assertEqual(summary['checkin_handler'][name],{})
                    return
                if peer:
                    self.assertEqual([(x['kind'],x['name'],x['type'],x['flags'])for x in calls],
                        [('activate','com.example.actual-listener',6,512),('activate',None,6,512)])
                    outcomes=[x for x in values if 'port_read'in x]
                    self.assertEqual([(x['result'],x['port_read'],x.get('port'))for x in outcomes],
                        [(0,True,101),(1100,False,None)])
                    channel=next(x for x in values if 'connection'in x)
                    self.assertEqual((channel['channel'],channel['receive_port'],channel['connection']['object']),(0x222,202,0x111))
                    receives=[x for x in values if x.get('call_id')is None and x.get('matches_returned_local_receive_name')]
                    self.assertEqual([x['packet']['header']['local']for x in receives],[202,101])
                    self.assertTrue(all(x['matches_observed_client_audit_pid']for x in receives))
                    self.assertEqual(record['bootstrap_ports_summary']['observed_receive_names'],[101,202])
                    self.assertEqual(record['bootstrap_ports_summary']['remaining_calls'],{})
                    return
                self.assertEqual([(x['kind'],x['name'],x['flags'])for x in calls],
                    [('checkin','com.apple.runningboard',4),('lookup','com.apple.runningboard',8),('lookup','com.apple.runningboard',8)])
                self.assertTrue(all(x['caller']['return_pc'] for x in calls))
                outcomes=[x for x in values if 'port_read'in x]
                self.assertEqual([(x['result'],x['port_read'],x.get('port'))for x in outcomes],[(0,True,101),(1100,False,None),(0,True,202)])
                receives=[x for x in values if (x.get('packet') or {}).get('trailer')]
                self.assertEqual(len(receives),3)
                for x in receives:
                    self.assertEqual(x['packet']['header']['id'],1234)
                    self.assertEqual(x['packet']['trailer']['audit_token'],[1000,1000,1000,1000,1000,77,88,99])
                pipes=[x for x in values if 'pipe'in x]
                self.assertEqual([(x['pipe'],x['routine'],x['request'],x['response_slot'],x['flags'])for x in pipes],
                                 [(0x111,0x324,0x222,0x333,2)]*3)
                self.assertEqual(record['bootstrap_ports_summary']['observed_returned_local_ports'],[101,202])
                self.assertEqual(record['bootstrap_ports_summary']['remaining_calls'],{})
            finally:
                stop_fixture(process,ready,binary,prefix);process.communicate()
