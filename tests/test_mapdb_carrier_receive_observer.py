import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import observe_mapdb_carrier_receive as observer

WRAPPER = r'''
#define _GNU_SOURCE
#include <sys/prctl.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#include <string.h>
__attribute__((noinline)) void wrapper_site(void){asm volatile("nop");}
int main(int n,char **v){
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 FILE*f=fopen(v[1],"wx");fprintf(f,"%d",getpid());fclose(f);
 wrapper_site();int fd=open(v[2],O_RDONLY);char b[22]={0};int count=0,k;
 while(count<21&&(k=read(fd,b+count,21-count))>0)count+=k;
 if(strcmp(b,"XSIM_STARTUP_RELEASE\n"))return 79;
 close(fd);execv(v[3],v+3);return 80;
}
'''
CODE = r'''
.text
.global rpc_send,rpc_receive,kevent_entry,kevent_return,fixture_run
.type rpc_send,@function
rpc_send:
 nop
 ret
.rept 16
 nop
.endr
.type rpc_receive,@function
rpc_receive:
 push %rbp
 mov %rsp,%rbp
 sub $32,%rsp
 mov %rdi,-24(%rbp)
 mov %rsi,%rax
.global rpc_recv
rpc_recv:
 nop
 leave
 ret
.rept 16
 nop
.endr
.type kevent_entry,@function
kevent_entry:
 nop
 mov $1,%eax
kevent_return:
 ret
.rept 16
 nop
.endr
.section .note.GNU-stack,"",@progbits
'''
LOADER = r'''
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <stdint.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>
static void *lib;
static int handled;
static void handler(int n){handled++;}
struct event {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;uint64_t udata,ext[2];};
static void *run(void *p){
 void (*send)(int,struct msghdr*)=dlsym(lib,"rpc_send");
 void (*recv)(struct msghdr*,long)=dlsym(lib,"rpc_receive");
 int (*kevent)(int,struct event*,int,struct event*,int,unsigned,void*)=dlsym(lib,"kevent_entry");
 uint32_t request[]={42,123,456,2,7,333,444};
 struct iovec iov={request,sizeof(request)};struct msghdr msg={.msg_iov=&iov,.msg_iovlen=1};send(9,&msg);
 int reply[]={42,0};iov.iov_base=reply;iov.iov_len=sizeof(reply);recv(&msg,sizeof(reply));
 struct event input={333,-8,0x81,0x123,0,0x456,{0,0}},output={333,-8,0x4000,0,45,0x456,{0,0}};
 struct {long sec,nsec;} timeout={0,0};
 if(kevent(10,&input,1,&output,1,3,&timeout)!=1)_exit(82);
 return 0;
}
int main(int n,char **v){
 struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 lib=dlopen(v[1],RTLD_NOW);if(!lib)return 81;
 run(0);pthread_t t;pthread_create(&t,0,run,0);pthread_join(t,0);
 raise(SIGRTMIN+1);asm volatile("int3");
 FILE*f=fopen(v[2],"wx");fprintf(f,"%d",handled);fclose(f);
 *(volatile int*)0=1;return 0;
}
'''


class ReceiveObserverTests(unittest.TestCase):
    def test_production_validation_uses_receive_pins_and_requires_fifo(self):
        config = dict(pid=1, start_ticks=1, association_evidence='authored test', exec_argv=['/target'],
                      wrapper_ready='/authored/ready', wrapper_images={'wrapper': dict(sha256='a' * 64)},
                      images={name: dict(sha256=pin) for name, pin in observer.PINS.items()},
                      startup_anchor=dict(name='parent-anchor', image='parent', vm_address=0x100000100),
                      errno_layout=dict(image='kernel', tls_offset=8, fallback_vm=0x9bf60),
                      phases=[dict(name='receive-from-startup', sites=[
                          dict(name=name, image=image, vm_address=vm) for name, image, vm in observer.SITES])])
        observer.validate(config)
        config['wrapper_ready'] = None
        with self.assertRaisesRegex(ValueError, 'production'):
            observer.validate(config)

    def test_short_and_unpaired_records_refuse(self):
        with self.assertRaises(ValueError):
            observer.rpc_request(b'')
        with self.assertRaises(ValueError):
            observer.events64(b'x')
        capture = observer.Capture(lambda p, n: b'\0' * n, lambda *a, **k: None)
        with self.assertRaisesRegex(ValueError, 'unpaired'):
            capture.hit('kevent-return', 1, dict(rsp=32, rax=0))

    def test_rpc_layouts(self):
        header = struct.pack('<IiiI', 28, 12, 13, 2)
        request = observer.rpc_request(header + struct.pack('<I4xQQQ', 100, 200, 300, 400))
        self.assertEqual(request['arguments'], dict(port_name=100, receive_buffer=200,
                                                  receive_buffer_size=300, saved_filter_flags=400))
        header = struct.pack('<IiiI', 38, 12, 13, 2)
        request = observer.rpc_request(header + struct.pack('<QiIIIIIQ', 1000, 2, 0, 4096, 123, 0, 0, 2000))
        self.assertEqual(request['arguments']['rcv_name'], 123)

    def test_errno_tls_and_real_fallback_reads(self):
        instance = observer.Observer.__new__(observer.Observer)
        instance.config = dict(errno_layout=dict(image='kernel', tls_offset=8, fallback_vm=0x100))
        instance.record = dict(authenticated_images={'kernel': dict(slide=0x1000)})
        memory = {0x208: (0x300).to_bytes(8, 'little'), 0x300: (45).to_bytes(4, 'little'),
                  0x1100: (22).to_bytes(4, 'little')}
        instance.capture = observer.Capture(lambda p, n: memory[p], lambda *a, **k: None)
        self.assertEqual(instance.read_errno(dict(gs_base=0x200))['signed32'], 45)
        memory[0x208] = b'\0' * 8
        self.assertEqual(instance.read_errno(dict(gs_base=0x200))['signed32'], 22)

    def test_record_cap_still_detaches_without_residual_hardware(self):
        self.test_exact_observer_startup_threads_signals_trap_fault(record_limit=3)

    def test_exact_observer_startup_threads_signals_trap_fault(self, record_limit=None):
        root = Path('/mnt/DATA/xsim-linux-cache/bootstrap-mapdb-carrier-receive-20261025-r48/qualification')
        root.mkdir(parents=True, exist_ok=True)
        saved = Path(tempfile.mkdtemp(prefix='receive-', dir=root))
        commands = []
        def run(args):
            started = time.monotonic()
            p = subprocess.run(args, capture_output=True, text=True, timeout=20)
            commands.append(dict(command=args, exit_code=p.returncode, stdout=p.stdout,
                                 stderr=p.stderr, elapsed_seconds=time.monotonic() - started))
            self.assertEqual(p.returncode, 0, p.stderr)
            return p.stdout
        def symbols(path):
            return {v[2]: int(v[0], 16) for line in run(['nm', '-n', str(path)]).splitlines()
                    if len(v := line.split()) == 3 and v[1].lower() == 't'}
        parent = driver = None
        try:
            for name, source in [('wrapper.c', WRAPPER), ('loader.c', LOADER), ('code.S', CODE)]:
                (saved / name).write_text(source)
            for name in ('wrapper', 'loader'):
                run(['cc', '-g', '-O0', '-no-pie', '-pthread', str(saved / (name + '.c')), '-ldl', '-o', str(saved / name)])
            run(['cc', '-nostdlib', '-shared', str(saved / 'code.S'), '-o', str(saved / 'code.so')])
            syms, wsyms = symbols(saved / 'code.so'), symbols(saved / 'wrapper')
            os.mkfifo(saved / 'gate', 0o600)
            argv = [str(saved / 'wrapper'), str(saved / 'ready'), str(saved / 'gate'),
                    str(saved / 'loader'), str(saved / 'code.so'), str(saved / 'signals')]
            parent = subprocess.Popen(argv)
            until = time.monotonic() + 5
            while not (saved / 'ready').exists() and time.monotonic() < until:
                time.sleep(.01)
            self.assertTrue((saved / 'ready').exists())
            raw = Path('/proc', str(parent.pid), 'stat').read_text()
            config = dict(qualification_only=True, pid=parent.pid,
                          start_ticks=raw[raw.rindex(')') + 2:].split()[19],
                          gate=str(saved / 'gate'), exec_argv=argv[3:],
                          association_evidence='authored host wrapper with same Popen PID',
                          wrapper_site=dict(name='wrapper', image='wrapper', vm_address=wsyms['wrapper_site'], address=wsyms['wrapper_site']),
                          wrapper_images={'wrapper': dict(suffix=str(saved / 'wrapper'), sha256=observer.sha256(saved / 'wrapper'))},
                          images={'target': dict(suffix=str(saved / 'code.so'), sha256=observer.sha256(saved / 'code.so'))},
                          max_events=4096, phases=[dict(name='receive', sites=[
                              dict(name=name, image='target', vm_address=syms[symbol])
                              for name, symbol in [('rpc-send', 'rpc_send'), ('rpc-recv', 'rpc_recv'),
                                                   ('kevent-entry', 'kevent_entry'), ('kevent-return', 'kevent_return')]])])
            observer.startup.validate(config)
            if record_limit is not None:
                config['qualification_record_limit'] = record_limit
            (saved / 'config.json').write_text(json.dumps(config))
            command = [sys.executable, '-B', str(Path(observer.__file__).resolve()), '--config',
                       str(saved / 'config.json'), '--output', str(saved / 'capture'), '--seconds', '10']
            with (saved / 'stdout').open('w') as out, (saved / 'stderr').open('w') as err:
                started = time.monotonic()
                driver = subprocess.Popen(command, stdout=out, stderr=err)
                self.assertEqual(driver.wait(timeout=16), 1 if record_limit else 0, (saved / 'stderr').read_text())
                commands.append(dict(command=command, exit_code=driver.returncode,
                                     elapsed_seconds=time.monotonic() - started))
            self.assertEqual(parent.wait(timeout=5), -signal.SIGSEGV)
            state = json.loads((saved / 'capture/observation.json').read_text())
            self.assertEqual(state['remaining_traced_tids'], [])
            self.assertNotIn('stop_all_error', state)
            self.assertNotIn('detach_errors', state)
            self.assertEqual((saved / 'signals').read_text(), '2')
            if record_limit is not None:
                self.assertEqual(state['outcome'], 'observer-error')
                self.assertIn('record cap', state['error'])
                self.assertEqual(state['receive_records'], record_limit)
                return
            self.assertEqual(state['outcome'], 'fault-detach', state)
            self.assertEqual([r['signal'] for r in state['events'] if r['kind'] == 'signal'],
                             [signal.SIGRTMIN + 1, signal.SIGTRAP, signal.SIGSEGV])
            rows = [json.loads(line) for line in (saved / 'capture/receive.jsonl').read_text().splitlines()]
            self.assertEqual(len(rows), 8)
            self.assertEqual(len({r['tid'] for r in rows}), 2)
            for r in rows:
                if r['kind'] == 'rpc-send':
                    self.assertEqual(r['request']['arguments'], dict(target=7, member=333, port_set=444))
                if r['kind'] == 'kevent-return':
                    self.assertEqual(r['result'], 1)
                    self.assertEqual(r['events'][0]['data'], 45)
            self.assertTrue(all(i['end_monotonic_ns'] is not None for i in state['intervals']))
            self.assertEqual(state['pending_kevents'], {str(parent.pid): [], str(next(r['tid'] for r in rows if r['tid'] != parent.pid)): []})
        finally:
            for p in (driver, parent):
                if p is not None and p.poll() is None:
                    p.kill()
                    p.wait(timeout=5)
            (saved / 'commands.json').write_text(json.dumps(commands, indent=2) + '\n')
