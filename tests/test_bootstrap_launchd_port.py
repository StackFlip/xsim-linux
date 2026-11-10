"""Offline qualification of the generated reader on authored Linux processes.

Set XSIM_LAUNCHD_PORT_EVIDENCE to retain every command/stream/result/hash. No
container backend, original launch, or fallback. Fixture kernel attestations
are synthetic, explicitly marked in the configuration, and prove no Mach join.
The syscall audit exposes native GDB's DR7 clear at detach; passing these
characterization tests does not qualify a strict no-register-write backend.
"""

import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from observer_fixture import disable_fixture_core_reports

from tools import observe_bootstrap_launchd_port as observer


FIXTURE = r'''
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <pthread.h>
#include <link.h>
unsigned char arena[65536] = {1};
uintptr_t table[53] = {1}, root = 1, type_storage = 1, class_slot = 1, get_class_slot = 1;
uint32_t main_port = 1;
void pin_site(void);
asm(".text\n.global pin_site\n.type pin_site,@function\npin_site:\n.rept 32\nnop\n.endr\nret\n");
void q(unsigned char*p,int off,uintptr_t v){memcpy(p+off,&v,8);}
void w(unsigned char*p,int off,uint32_t v){memcpy(p+off,&v,4);}
void text(unsigned char*p,int off,const char*s){strcpy((char*)p+off,s);}
unsigned bucket(unsigned n){uint64_t h=5381;for(int i=0;i<4;i++){unsigned b=(n>>(i*8))&255;if(!b)break;h=h*33+b;}return h%53;}
void record(unsigned char*p,unsigned n,uintptr_t context,int kind){
 unsigned b=bucket(n);q(p,0,table[b]);q(p,8,(uintptr_t)&table[b]);w(p,16,n);
 q(p,24,(uintptr_t)pin_site);q(p,32,context);p[40]=kind;
 if(table[b])q((unsigned char*)table[b],8,(uintptr_t)p);table[b]=(uintptr_t)p;
}
void endpoint(unsigned char*p,unsigned char*wrapper,unsigned n,const char*name){
 q(p,0x60,(uintptr_t)&arena[0x6000]);q(p,0x68,(uintptr_t)wrapper);
 q(p,0x80,(uintptr_t)&arena[0x7000]);q(p,0x90,(uintptr_t)pin_site);
 q(p,0x98,0x1234);p[0xa0]=2;text(p,0xa8,name);
 q(wrapper,0,(uintptr_t)&type_storage);w(wrapper,0x18,n);
}
void handler(int sig){char c=sig==SIGTRAP?'T':'R';write(1,&c,1);}
void*worker(void*p){for(;;)usleep(10000);return 0;}
int main(int argc,char**argv){
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 alarm(25);memset(arena,0,sizeof(arena));memset(table,0,sizeof(table));
 unsigned char*d=arena,*e=arena+0x1000,*e2=arena+0x1400,*r=arena+0x2000,*r2=arena+0x2040;
 unsigned char*wrap=arena+0x3000,*wrap2=arena+0x3040,*child=arena+0x4000,*job=arena+0x5000;
 root=(uintptr_t)d;text(d,0x3e8,"system");main_port=1234;
 class_slot=(uintptr_t)&type_storage;get_class_slot=(uintptr_t)pin_site;
 const char*m=argv[1];
 if(!strcmp(m,"main"))record(r,1234,0,0);
 else if(!strcmp(m,"domain")){q(d,0x138,(uintptr_t)child);text(child,0x3e8,"child");record(r,1234,(uintptr_t)child,0);main_port=55;}
 else if(!strcmp(m,"server")){record(r,1234,0,0);main_port=55;}
 else if(!strcmp(m,"kind")){record(r,1234,0,1);}
 else if(!strcmp(m,"context")){record(r,1234,0x12345000,0);}
 else {
  endpoint(e,wrap,1234,"com.example.service");q(d,0x2b8,(uintptr_t)e);main_port=55;
 }
 if(!strcmp(m,"alias")){q(e2,0x48,(uintptr_t)e);text(e2,0xa8,"com.example.alias");q(e,0x20,(uintptr_t)e2);}
 if(!strcmp(m,"job")){q(d,0x2b8,0);q(d,0x148,(uintptr_t)job);q(job,0xb8,(uintptr_t)e);}
 if(!strcmp(m,"both_lists")){q(d,0x148,(uintptr_t)job);q(job,0xb8,(uintptr_t)e);}
 if(!strcmp(m,"wrong_type"))q(wrap,0,123);
 if(!strcmp(m,"invalid_name"))w(wrap,0x18,0xfffffffe);
 if(!strcmp(m,"unmatched"))w(wrap,0x18,555);
 if(!strcmp(m,"no_demand"))q(e,0x80,0);
 if(!strcmp(m,"wrong_flags"))e[0xa0]=0;
 if(!strcmp(m,"needs_activation")){w(e,0xa0,0x200);q(e,0x80,0);}
 if(!strcmp(m,"watched_needs_activation"))w(e,0xa0,0x202);
 if(!strcmp(m,"active_needs_activation")){w(e,0xa0,0x201);q(e,0x80,0);}
 if(!strcmp(m,"non_launching")){w(e,0xa0,0x602);q(e,0x80,0);}
 if(!strcmp(m,"no_wrapper"))q(e,0x68,0);
 if(!strcmp(m,"no_endpoint"))q(d,0x2b8,0);
 if(!strcmp(m,"duplicate")){record(r,1234,0,0);record(r2,1234,0,0);q(d,0x2b8,0);}
 if(!strcmp(m,"conflict"))record(r,1234,0,0);
 if(!strcmp(m,"service_conflict")){endpoint(e2,wrap2,1234,"com.example.other");q(e,0x20,(uintptr_t)e2);}
 if(!strcmp(m,"duplicate_endpoint"))q(d,0x2c0,(uintptr_t)e);
 if(!strcmp(m,"table_cycle")){record(r,1234,0,0);q(r,0,(uintptr_t)r);}
 if(!strcmp(m,"hash")){record(r,1234,0,0);q(r,8,1);}
 if(!strcmp(m,"domain_cycle"))q(d,0x138,(uintptr_t)d);
 if(!strcmp(m,"alias_cycle"))q(e,0x48,(uintptr_t)e);
 if(!strcmp(m,"endpoint_cycle"))q(e,0x20,(uintptr_t)e);
 if(!strcmp(m,"job_cycle")){q(d,0x148,(uintptr_t)job);q(job,0x78,(uintptr_t)job);}
 if(!strcmp(m,"depth")){q(d,0x138,(uintptr_t)child);text(child,0x3e8,"child");}
 if(!strcmp(m,"unreadable"))q(e,0x68,1);
 if(!strcmp(m,"unreadable_root"))root=1;
 if(!strcmp(m,"unreadable_table"))table[0]=1;
 if(!strcmp(m,"string"))memset(e+0xa8,'x',300);
 if(!strcmp(m,"binding"))class_slot=123;
 if(!strcmp(m,"getter_binding"))get_class_slot=123;
 /* A loader rendezvous in the executable has no glibc probe metadata. */
 struct r_debug*debug=0;
 if(!strcmp(m,"rendezvous")){
  for(ElfW(Dyn)*p=_DYNAMIC;p->d_tag!=DT_NULL;p++)if(p->d_tag==DT_DEBUG){
   debug=(struct r_debug*)p->d_un.d_ptr;
   debug->r_brk=(ElfW(Addr))pin_site;
  }
  if(!debug)return 2;
 }
 pthread_t th;pthread_create(&th,0,worker,0);
 puts("ready");
 if(debug)printf("loader %p %p %p\n",(void*)debug,(void*)debug->r_map,(void*)debug->r_brk);
 fflush(stdout);char c;read(0,&c,1);
 raise(SIGRTMIN+1);asm volatile("int3");write(1,"F",1);*(volatile int*)0=1;
}
'''


def retain(label, value):
    root = os.environ.get('XSIM_LAUNCHD_PORT_EVIDENCE')
    if root:
        path = Path(root)/label
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(value, bytes):
            path.write_bytes(value)
        else:
            path.write_text(json.dumps(value, indent=2)+'\n')


def command(argv, label, timeout=30, **kwargs):
    start = time.monotonic()
    result = subprocess.run(argv, capture_output=True, timeout=timeout, **kwargs)
    retain(label+'.stdout', result.stdout)
    retain(label+'.stderr', result.stderr)
    retain(label+'.json', dict(argv=argv, exit_code=result.returncode,
        elapsed_seconds=time.monotonic()-start,
        stdout_sha256=hashlib.sha256(result.stdout).hexdigest(),
        stderr_sha256=hashlib.sha256(result.stderr).hexdigest()))
    return result


def validate_kernel(phase, witness, witness_hash, selection_hash, state):
    """Synthetic host bridge only; imported by the *generated* GDB script."""
    mode = os.environ.get('XSIM_LAUNCHD_PORT_FIXTURE', '')
    receipt = dict(schema='launchd-terminal-attestation-v1', phase=phase,
        witness_sha256=witness_hash, selection_sha256=selection_hash,
        nonce=witness['nonce'], sequence=witness['sequence'], server=witness['server'],
        launchd=witness['launchd'], terminal=witness['terminal'], owner=witness['owner'],
        retained=witness['retained'], deadline=witness['deadline'],
        server_stopped=True, reference_retained=True, launchd_state_sha256=observer.digest(state),
        entry=dict(space=witness['terminal']['space'], name=witness['terminal']['name'],
                   object=witness['terminal']['object'], receive_right=True),
        checked_monotonic=time.monotonic(), fixture=True)
    prefix, _, field = mode.partition(':')
    if prefix == phase:
        if field in ('name', 'space', 'object'):
            receipt['entry'][field] += 1
        elif field == 'lifetime':
            receipt['launchd'] = dict(receipt['launchd'], start='999999999')
        elif field == 'server_lifetime':
            receipt['server'] = dict(receipt['server'], thread_start='999999999')
        elif field in ('selection_sha256', 'witness_sha256', 'launchd_state_sha256'):
            receipt[field] = '0'*64
        elif field in ('reference_retained', 'server_stopped'):
            receipt[field] = False
        elif field == 'terminal':
            receipt['terminal'] = dict(receipt['terminal'], refs=8)
        elif field == 'owner':
            receipt['owner'] = dict(receipt['owner'], process_eternal_id=9)
        elif field == 'retained':
            receipt['retained'] = dict(receipt['retained'], chain_sha256='0'*64)
        elif field == 'missing':
            return None
        elif field == 'stale':
            receipt['checked_monotonic'] = 0
        elif field == 'deadline':
            time.sleep(max(0, witness['deadline']-time.monotonic())+.05)
        elif field == 'interrupt':
            raise KeyboardInterrupt('fixture interrupt')
        elif field == 'signal_interrupt':
            os.kill(os.getpid(), signal.SIGINT)
            time.sleep(.02)
    if phase == 'after' and mode == 'queued_signals':
        os.kill(witness['launchd']['pid'], signal.SIGRTMIN+1)
        os.kill(witness['launchd']['pid'], signal.SIGTRAP)
    return receipt


class DiagnosticSession(observer.GDBSession):
    """Inspect debugger state around the unmodified production attach method."""
    def pause(self, lifetime, deadline):
        try:
            return super().pause(lifetime, deadline)
        finally:
            settings = {k: self.gdb.parameter(k) for k in (
                'may-call-functions', 'may-write-memory', 'may-write-registers',
                'may-insert-breakpoints', 'auto-solib-add', 'sysroot', 'non-stop')}
            print('XSIM_GDB_ATTACH '+json.dumps(dict(settings=settings,
                breakpoints=self.gdb.execute('maintenance info breakpoints', to_string=True),
                objfiles=[f.filename for f in self.gdb.objfiles()])), flush=True)


class ReportingFaultSession(observer.GDBSession):
    """Faults in reported host-fixture reads/state; never writes target memory."""
    def __init__(self):
        super().__init__()
        self.mode = os.environ['XSIM_LAUNCHD_PORT_SESSION_FAULT']
        self.flag_reads = self.states = 0

    def read(self, address, size):
        raw = super().read(address, size)
        if size == 2:  # This fixture has one endpoint and one 16-bit flags field.
            self.flag_reads += 1
            if self.flag_reads == 2:
                if self.mode == 'coherence':
                    return (int.from_bytes(raw, 'little') ^ 1).to_bytes(2, 'little')
                if self.mode == 'unreadable':
                    raise ValueError('fixture second flags read unavailable')
        return raw

    def state(self, lifetime):
        state = super().state(lifetime)
        self.states += 1
        if self.mode == 'state' and self.states == 2:
            state['maps_sha256'] = '0'*64
        return state

    def close(self, lifetime):
        result = super().close(lifetime)
        if self.mode == 'detach':
            result['verified'] = False
        if self.mode == 'detach_exception':
            raise ValueError('fixture detach verification unavailable')
        return result


class ObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('gcc') or not shutil.which('gdb'):
            raise RuntimeError('host gcc and gdb required; no container fallback')
        cls.temp = tempfile.TemporaryDirectory(prefix='launchd-port-fixture-')
        cls.root = Path(cls.temp.name)
        source = cls.root/'fixture.c'
        source.write_text(FIXTURE)
        cls.binary = cls.root/'fixture'
        r = command(['gcc', '-g', '-O0', '-pthread', '-fPIE', '-pie', str(source),
                     '-o', str(cls.binary)], 'compile')
        if r.returncode:
            raise AssertionError(r.stderr.decode())
        symbols = command(['nm', '-n', str(cls.binary)], 'symbols')
        cls.symbols = {line.split()[2]: int(line.split()[0], 16)
                       for line in symbols.stdout.decode().splitlines() if len(line.split()) == 3
                       and re_hex(line.split()[0])}
        data = cls.binary.read_bytes()
        phoff = struct.unpack_from('<Q', data, 32)[0]
        size, count = struct.unpack_from('<HH', data, 54)
        segments = []
        for i in range(count):
            typ, flags, off, vm, _, filesz, memsz, _ = struct.unpack_from('<IIQQQQQQ', data, phoff+i*size)
            if typ == 1 and filesz:
                segments.append(dict(vm=vm, size=memsz, file_offset=off,
                                     file_size=filesz, executable=bool(flags & 1)))
        text = next(s for s in segments if s['executable'])
        cls.image = dict(suffix='/fixture', sha256=hashlib.sha256(data).hexdigest(),
            aliases=[str(cls.binary)], text_vm=text['vm'], text_file_offset=text['file_offset'],
            segments=segments, executable_segments=[dict(vm=text['vm'],
                file_offset=text['file_offset'], size=(text['file_size']+4095)//4096*4096)])
        retain('fixture-pins.json', dict(image_sha256=cls.image['sha256'],
            source_sha256=hashlib.sha256(FIXTURE.encode()).hexdigest(), symbols=cls.symbols,
            gcc=shutil.which('gcc'), gdb=shutil.which('gdb'),
            gdb_sha256=hashlib.sha256(Path(shutil.which('gdb')).read_bytes()).hexdigest()))
        cls.counter = 0

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def config(self, process, seconds=15):
        identity = observer.thread_identity(process.pid, process.pid)
        now = time.monotonic()
        witness = dict(schema='launchd-terminal-witness-v1', selection_sha256='a'*64,
            nonce='authored-host-fixture-unique-stop', sequence=1,
            created_monotonic=now, deadline=now+seconds, server=identity.copy(), launchd=identity.copy(),
            provider_sha256=observer.PROVIDER_SHA, server_sha256=observer.SERVER_SHA,
            terminal=dict(object=0x1111000, space=0x2222000, name=1234,
                          task=0x3333000, process=0x4444000, io_bits=0x80000000, refs=5),
            owner=dict(space_bits=2, active=1, ipc_active=1, audit=[0, 0, 0, 0, 0, 28, 0, 52],
                       task_space=0x2222000, dtape_task=0x3331000, process_dtask=0x3331000,
                       namespace_pid=28, saved_pid=28, eternal_id=22, process_eternal_id=22),
            retained=dict(root_object=0x1110000, terminal_object=0x1111000, chain_sha256='b'*64))
        symbols = self.symbols
        return dict(fixture=True, witness=witness, witness_sha256=observer.digest(witness),
            selection_sha256='a'*64, launchd=identity, deadline=witness['deadline'],
            globals={k: symbols[v] for k, v in dict(main='main_port', table='table', root='root',
                xpc_class='type_storage', class_slot='class_slot', get_class_slot='get_class_slot').items()},
            images={k: copy.deepcopy(self.image) for k in ('launchd', 'xpc', 'objc')},
            sites={k: [symbols['pin_site']] for k in ('launchd', 'xpc', 'objc')},
            limits=observer.LIMITS.copy())

    def capture(self, mode='service', *, bridge='', alter=None, seconds=15,
                diagnose=False, audit_writes=False, fault=''):
        type(self).counter += 1
        label = '%03d-%s-%s%s' % (self.counter, mode, bridge.replace(':', '-'), fault)
        target_start = time.monotonic()
        proc = subprocess.Popen([str(self.binary), mode], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                preexec_fn=disable_fixture_core_reports)
        result = None
        try:
            ready = proc.stdout.readline()
            self.assertEqual(ready, b'ready\n')
            loader = None
            if mode == 'rendezvous':
                line = proc.stdout.readline()
                fields = line.split()
                self.assertEqual(fields[0], b'loader')
                debug, link_map, marker = (int(v, 16) for v in fields[1:])
                self.assertTrue(debug and link_map and marker)
                def loader_bytes():
                    with open('/proc/%d/mem' % proc.pid, 'rb', buffering=0) as mem:
                        return dict(debug=os.pread(mem.fileno(), 40, debug).hex(),
                                    marker=os.pread(mem.fileno(), 32, marker).hex())
                before = loader_bytes()
                self.assertEqual(before['marker'], '90'*32)
                self.assertEqual(struct.unpack_from('<QQ', bytes.fromhex(before['debug']), 8),
                                 (link_map, marker))
                loader = dict(debug=debug, link_map=link_map, marker=marker, before=before)
                ready += line
            config = self.config(proc, seconds)
            target_tids = sorted(int(p.name) for p in
                                 (Path('/proc')/str(proc.pid)/'task').iterdir())
            actual_lifetime = copy.deepcopy(config['launchd'])
            if alter:
                alter(config)
            script = observer.render(config, 'test_bootstrap_launchd_port')
            if diagnose:
                script = script.replace(
                    'from tools.observe_bootstrap_launchd_port import observe,GDBSession\n',
                    'from tools.observe_bootstrap_launchd_port import observe\n'
                    'from test_bootstrap_launchd_port import DiagnosticSession as GDBSession\n')
            if fault:
                self.assertFalse(diagnose)
                script = script.replace(
                    'from tools.observe_bootstrap_launchd_port import observe,GDBSession\n',
                    'from tools.observe_bootstrap_launchd_port import observe\n'
                    'from test_bootstrap_launchd_port import ReportingFaultSession as GDBSession\n')
            path = self.root/(label+'.gdb')
            path.write_text(script)
            retain(label+'/config.json', config)
            retain(label+'/script.json', dict(sha256=hashlib.sha256(script.encode()).hexdigest()))
            env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(Path(__file__).resolve().parent),
                       str(Path(__file__).resolve().parents[1])]), XSIM_LAUNCHD_PORT_FIXTURE=bridge,
                       XSIM_LAUNCHD_PORT_SESSION_FAULT=fault)
            argv = ['gdb', '-nx', '-q', '-batch', '-x', str(path)]
            if audit_writes:
                if not shutil.which('strace'):
                    raise RuntimeError('host strace required for write audit')
                trace = self.root/(label+'.strace')
                # Following forks would trace GDB's own PTRACE_TRACEME probe
                # child, preventing that probe from running. Trace the GDB
                # command thread; its global permissions guard all threads.
                argv = ['strace', '-qq', '-yy', '-o', str(trace), '-e',
                        'trace=ptrace,process_vm_writev,pwrite64,pwritev,pwritev2,write,writev', *argv]
            r = command(argv, label+'/gdb', env=env)
            if audit_writes:
                raw_trace = trace.read_bytes()
                retain(label+'/gdb.strace', raw_trace)
                trace_text = raw_trace.decode()
                target_writes, probe_writes = [], []
                for line in trace_text.splitlines():
                    write = re.search(
                        r'ptrace\(PTRACE_(?:POKE(?:TEXT|DATA|USER)|SET(?:REGS|REGSET|FPREGS|FPXREGS)), (\d+)'
                        r'|process_vm_writev\((\d+)'
                        r'|(?:pwrite64|pwritev2?|writev?)\(\d+</proc/(\d+)/(?:task/\d+/)?mem>', line)
                    if write:
                        pid = int(next(v for v in write.groups() if v is not None))
                        (target_writes if pid in target_tids else probe_writes).append(line)
                # Do not hide GDB's native DR7 write behind its high-level
                # permission flags or an unchanged memory-byte comparison.
                self.write_audit = dict(
                    scope='GDB command thread; target task identities checked independently',
                    trace_sha256=hashlib.sha256(raw_trace).hexdigest(), target_writes=target_writes,
                    other_process_writes=probe_writes, strict_no_write=not target_writes,
                    pid=proc.pid, target_tids=target_tids,
                    attach_seen=bool(re.search(r'PTRACE_(?:ATTACH|SEIZE)', trace_text)),
                    detach_seen='PTRACE_DETACH' in trace_text)
                retain(label+'/write-audit.json', self.write_audit)
                self.assertRegex(trace_text, r'PTRACE_(?:ATTACH|SEIZE), '+str(proc.pid)+r'\b')
                self.assertIn('PTRACE_DETACH, '+str(proc.pid), trace_text)
                for line in target_writes:
                    self.assertRegex(line, r'ptrace\(PTRACE_POKEUSER, \d+, '
                        r'offsetof\(struct user, u_debugreg\)\+56, NULL\)\s+= 0$')
            self.assertEqual(r.returncode, 0, r.stdout.decode()+r.stderr.decode())
            rows = [json.loads(line.split(' ', 1)[1]) for line in r.stdout.decode().splitlines()
                    if line.startswith('XSIM_LAUNCHD_PORT ')]
            self.assertEqual(len(rows), 1, r.stdout.decode()+r.stderr.decode())
            result = rows[0]
            retain(label+'/result.json', result)
            if diagnose:
                diagnostics = [json.loads(line.split(' ', 1)[1]) for line in r.stdout.decode().splitlines()
                               if line.startswith('XSIM_GDB_ATTACH ')]
                self.assertEqual(len(diagnostics), 1)
                retain(label+'/attach-diagnostics.json', diagnostics[0])
                self.assertEqual(diagnostics[0]['settings'], dict(
                    **{k: False for k in ('may-call-functions', 'may-write-memory',
                       'may-write-registers', 'may-insert-breakpoints', 'auto-solib-add', 'non-stop')},
                    sysroot='/dev/null'))
                self.assertEqual(diagnostics[0]['objfiles'], [])
                self.assertIn('No breakpoints', diagnostics[0]['breakpoints'])
            if fault == 'detach':
                self.assertFalse(result['detach']['verified'], result)
            elif fault == 'detach_exception':
                self.assertNotIn('detach', result)
            else:
                self.assertTrue(result['detach']['verified'], result)
            self.assertTrue(observer.same_identity(observer.thread_identity(proc.pid, proc.pid), actual_lifetime))
            tracers = [int(next(line.split()[1] for line in p.read_text().splitlines()
                               if line.startswith('TracerPid:')))
                       for p in (Path('/proc')/str(proc.pid)/'task').glob('*/status')]
            self.assertTrue(tracers)
            self.assertEqual(set(tracers), {0})
            if loader:
                loader['after'] = loader_bytes()
                retain(label+'/loader.json', loader)
                self.assertEqual(loader['before'], loader['after'])
            proc.stdin.write(b'g'); proc.stdin.flush()
            output, error = proc.communicate(timeout=5)
            retain(label+'/fixture.stdout', ready+output)
            retain(label+'/fixture.stderr', error)
            retain(label+'/fixture.json', dict(argv=[str(self.binary), mode], exit_code=proc.returncode,
                elapsed_seconds=time.monotonic()-target_start, tracers=tracers,
                source_sha256=hashlib.sha256(FIXTURE.encode()).hexdigest(), image_sha256=self.image['sha256']))
            self.assertEqual(proc.returncode, -signal.SIGSEGV)
            self.assertIn(b'R', output); self.assertIn(b'T', output); self.assertIn(b'F', output)
            return result
        finally:
            if proc.poll() is None:
                proc.kill()
                output, error = proc.communicate()
                retain(label+'/forced-cleanup.json', dict(exit_code=proc.returncode,
                    stdout=output.decode(errors='replace'), stderr=error.decode(errors='replace')))

    def assert_no_endpoint_proof(self, result):
        self.assertIsNone(result['endpoint_identity'])
        self.assertIsNone(result['endpoint_state'])

    def assert_coherence_retained(self, result):
        reads, rereads = result['reads'], result['coherence_reads']
        self.assertEqual(len(reads), len(rereads))
        for index, (first, second) in enumerate(zip(reads, rereads)):
            self.assertEqual(second, dict(first, initial_read_index=index))
        self.assertEqual(result['read_budget']['calls'], 2*len(reads))
        self.assertEqual(result['read_budget']['bytes'], 2*sum(row['size'] for row in reads))

    def test_endpoint_state_is_independent_of_watched_demand(self):
        for mode, flags, source, outcome, reason in (
                ('needs_activation', 0x200, False, 'unproved', 'endpoint is not watched'),
                ('watched_needs_activation', 0x202, True, 'matched', None),
                ('active_needs_activation', 0x201, False, 'unproved', 'endpoint is not watched'),
                ('non_launching', 0x602, False, 'unproved', 'endpoint is non-launching')):
            with self.subTest(mode=mode):
                result = self.capture(mode)
                self.assertEqual(result['outcome'], outcome, result['stop_reasons'])
                self.assertEqual(result['scan']['complete'], outcome == 'matched')
                self.assertTrue(result['scan']['read_complete'])
                if reason:
                    self.assertIsNone(result['role'])
                    self.assertEqual(result['stop_reasons'], [reason])
                else:
                    self.assertEqual(result['role']['kind'], 'service-demand')
                identity = result['endpoint_identity']
                endpoint = result['scan']['canonical_endpoints'][0]
                self.assertEqual(identity['endpoint'], endpoint['address'])
                self.assertEqual(identity['wrapper'], endpoint['wrapper'])
                self.assertEqual(identity['wrapper_class'], result['addresses']['xpc_class'])
                self.assertEqual(identity['port_name'], result['kernel_before']['entry']['name'])
                self.assertEqual(identity['port_name'], result['kernel_after']['entry']['name'])
                self.assertEqual(identity['name']['text'], 'com.example.service')
                self.assertEqual(bytes.fromhex(identity['name']['hex']), b'com.example.service')
                self.assertEqual(result['endpoint_state'], dict(flags=flags,
                    demand_source=endpoint['demand_source'], active=bool(flags & 1),
                    watching=bool(flags & 2), needs_activation=True,
                    non_launching=bool(flags & 0x400), source_present=source))
                self.assert_coherence_retained(result)

    def test_endpoint_identity_requires_coherence_state_and_detach(self):
        for mode in ('service', 'needs_activation'):
            for fault in ('coherence', 'unreadable', 'state', 'detach', 'detach_exception'):
                with self.subTest(mode=mode, fault=fault):
                    result = self.capture(mode, fault=fault)
                    self.assertEqual(result['outcome'], 'unproved')
                    self.assertIsNone(result['role'])
                    self.assert_no_endpoint_proof(result)
                    self.assertTrue(result['scan']['read_complete'])
                    self.assertTrue(result['scan']['candidates'])
                    self.assertTrue(result['reads'])
                    self.assertTrue(result['coherence_reads'])
                    if fault in ('coherence', 'unreadable'):
                        second = next(r for r in result['coherence_reads'] if r['label'] == 'endpoint flags')
                        first = result['reads'][second['initial_read_index']]
                        self.assertEqual(first['hex'], '0200' if mode == 'service' else '0002')
                        if fault == 'coherence':
                            self.assertEqual(second['hex'], '0300' if mode == 'service' else '0102')
                            self.assertIn('changed read: endpoint flags', result['stop_reasons'])
                        else:
                            self.assertEqual(second['error'], 'fixture second flags read unavailable')
                            self.assertNotIn('hex', second)
                    else:
                        self.assert_coherence_retained(result)

    def test_loader_rendezvous_scan_and_native_register_write_limitation(self):
        result = self.capture('rendezvous', bridge='queued_signals', diagnose=True, audit_writes=True)
        self.assertEqual(result['outcome'], 'matched', result['stop_reasons'])
        self.assertEqual(result['role']['kind'], 'service-demand')
        self.assertEqual(len(result['state_before']['threads']), 2)
        self.assertEqual(result['state_before'], result['state_after'])
        self.assertEqual(result['kernel_before']['phase'], 'before')
        self.assertEqual(result['kernel_after']['phase'], 'after')
        self.assertTrue(result['reads'])
        self.assertFalse(self.write_audit['strict_no_write'])
        self.assertEqual(len(self.write_audit['target_writes']), 1)

    def test_loader_rendezvous_failed_attestation_still_detaches(self):
        result = self.capture('rendezvous', bridge='after:object', diagnose=True, audit_writes=True)
        self.assertEqual(result['outcome'], 'unproved')
        self.assertIsNone(result['role'])
        self.assertTrue(result['reads'])
        self.assertIn('after kernel witness/entry/lifetime/state attestation mismatch', result['stop_reasons'])

    def test_loader_rendezvous_uses_unmodified_generated_reader(self):
        result = self.capture('rendezvous', audit_writes=True)
        self.assertEqual(result['outcome'], 'matched', result['stop_reasons'])
        self.assertEqual(result['role']['kind'], 'service-demand')
        self.assertTrue(result['kernel_before']['fixture'])
        self.assertTrue(result['kernel_after']['fixture'])

    def test_supported_roles_and_aliases_use_generated_read_path(self):
        for mode, role in [('main', 'main-server'), ('domain', 'domain-server'),
                           ('server', 'server-table'), ('service', 'service-demand'),
                           ('alias', 'service-demand'), ('job', 'service-demand'),
                           ('both_lists', 'service-demand')]:
            with self.subTest(mode=mode):
                result = self.capture(mode)
                self.assertEqual(result['outcome'], 'matched', result['stop_reasons'])
                self.assertEqual(result['role']['kind'], role)
                self.assertEqual(result['witness']['terminal'], result['kernel_after']['terminal'])
                self.assertTrue(result['image_proofs'])
                self.assertTrue(result['reads'])
                self.assertTrue(result['scan']['read_complete'])
                self.assert_coherence_retained(result)
                if role == 'service-demand':
                    self.assertEqual(result['endpoint_identity']['name']['text'], 'com.example.service')
                    self.assertEqual(result['endpoint_state']['flags'], 2)
                else:
                    self.assert_no_endpoint_proof(result)
                if mode == 'alias':
                    self.assertEqual(len(result['scan']['candidates']), 2)
                    self.assertEqual(len(result['scan']['candidates'][1]['alias_chain']), 2)

    def test_cycles_conflicts_missing_fields_and_bounds_refuse(self):
        for mode in ('kind', 'context', 'wrong_type', 'invalid_name', 'unmatched',
                     'no_demand', 'wrong_flags', 'no_wrapper', 'no_endpoint',
                     'duplicate', 'conflict', 'service_conflict',
                     'duplicate_endpoint', 'table_cycle', 'hash', 'domain_cycle',
                     'alias_cycle', 'endpoint_cycle', 'job_cycle', 'unreadable',
                     'unreadable_root', 'unreadable_table', 'string', 'binding', 'getter_binding'):
            with self.subTest(mode=mode):
                result = self.capture(mode)
                self.assertEqual(result['outcome'], 'unproved', result)
                self.assertIsNone(result['role'])
                self.assertTrue(result['stop_reasons'])
                if mode in ('no_demand', 'wrong_flags'):
                    self.assertIsNotNone(result['endpoint_identity'])
                    self.assertTrue(result['scan']['read_complete'])
                else:
                    self.assert_no_endpoint_proof(result)
                if mode in ('no_wrapper', 'no_endpoint', 'unmatched'):
                    self.assertTrue(result['scan']['read_complete'])
        for field in ('reads', 'bytes', 'depth', 'endpoints', 'records', 'jobs', 'domains', 'string'):
            mode = {'depth': 'depth', 'endpoints': 'alias', 'records': 'duplicate',
                    'jobs': 'job_cycle', 'domains': 'depth'}.get(field, 'service')
            with self.subTest(bound=field):
                result = self.capture(mode, alter=lambda c: c['limits'].update({field: 1}))
                self.assertEqual(result['outcome'], 'unproved')
                self.assert_no_endpoint_proof(result)

    def test_kernel_witness_mismatch_before_and_after(self):
        for phase in ('before', 'after'):
            for field in ('name', 'space', 'object', 'witness_sha256', 'selection_sha256',
                          'lifetime', 'server_lifetime', 'terminal', 'owner', 'retained', 'reference_retained',
                          'server_stopped', 'launchd_state_sha256', 'missing', 'stale'):
                with self.subTest(phase=phase, field=field):
                    result = self.capture(bridge=phase+':'+field)
                    self.assertEqual(result['outcome'], 'unproved')
                    self.assert_no_endpoint_proof(result)
                    if phase == 'before':
                        self.assertNotIn('scan', result)
                    else:
                        self.assertTrue(result['scan']['candidates'])

    def test_queued_signals_delivered_after_detach(self):
        result = self.capture('main', bridge='queued_signals')
        self.assertEqual(result['outcome'], 'matched', result['stop_reasons'])

    def test_deadline_and_interrupt_detach(self):
        for bridge in ('before:deadline', 'after:deadline', 'before:interrupt', 'after:interrupt',
                       'before:signal_interrupt', 'after:signal_interrupt'):
            with self.subTest(bridge=bridge):
                result = self.capture(bridge=bridge, seconds=4)
                self.assertEqual(result['outcome'], 'unproved')
                self.assert_no_endpoint_proof(result)
                if bridge.startswith('after:'):
                    self.assertTrue(result['scan']['candidates'])

    def test_stale_and_wrong_process_require_no_reads(self):
        for field in ('start', 'thread_start', 'pid_namespace'):
            def alter(c):
                c['launchd'][field] = '999999999'
                c['witness']['launchd'][field] = '999999999'
                c['witness_sha256'] = observer.digest(c['witness'])
            result = self.capture(alter=alter)
            self.assertEqual(result['outcome'], 'unproved')
            self.assert_no_endpoint_proof(result)
            self.assertNotIn('reads', result)
        result = self.capture(alter=lambda c: c.update(witness_sha256='0'*64))
        self.assert_no_endpoint_proof(result)
        self.assertNotIn('scan', result)
        self.assertEqual(result['outcome'], 'unproved')

    def test_shared_capture_deadline_is_not_shortened(self):
        process = type('CurrentProcess', (), {'pid': os.getpid()})()
        with patch.object(observer.time, 'monotonic', return_value=1000):
            config = self.config(process, seconds=60)
            observer.validate(config)
            for change in ('later-deadline', 'stale-witness'):
                bad = copy.deepcopy(config)
                if change == 'later-deadline':
                    bad['deadline'] = bad['witness']['deadline'] = 1060.001
                else:
                    bad['witness']['created_monotonic'] = 939
                bad['witness_sha256'] = observer.digest(bad['witness'])
                with self.subTest(change=change), self.assertRaises(ValueError):
                    observer.validate(bad)

    def test_image_mapping_and_live_site_authentication_refusals(self):
        alterations = [
            lambda c: c['images']['launchd'].update(sha256='0'*64),
            lambda c: c['sites']['launchd'].append(c['globals']['table']),
            lambda c: c['globals'].update(table=c['sites']['launchd'][0]),
            lambda c: c['images']['launchd']['executable_segments'][0].update(vm=1),
        ]
        for alter in alterations:
            with self.subTest(alter=alter):
                result = self.capture(alter=alter)
                self.assertEqual(result['outcome'], 'unproved')
                self.assert_no_endpoint_proof(result)
                self.assertNotIn('scan', result)

    def test_post_snapshot_state_change_and_detach_failure(self):
        process = type('CurrentProcess', (), {'pid': os.getpid()})()
        config = self.config(process)
        state = dict(lifetime=config['launchd'], threads=[config['launchd']],
                     all_stopped=True, maps_sha256=hashlib.sha256(b'').hexdigest())
        class Session:
            def pause(self, *args): pass
            def maps(self): return ''
            def read(self, *args): raise AssertionError('unexpected memory read')
            def state(self, *args): return state.copy()
            def close(self, *args): return dict(verified=True)
        def scan(reader, addresses, target, limits, out):
            out.update(complete=True, role=dict(kind='main-server'))
        with patch.object(observer, 'authenticate', return_value={}), patch.object(observer, 'scan', side_effect=scan):
            session = Session()
            with patch.object(session, 'state', side_effect=[state, dict(state, all_stopped=False)]):
                result = observer.observe(config, session, validate_kernel)
            self.assertEqual(result['outcome'], 'unproved')
            self.assertIn('stopped process/thread/mapping state changed', result['stop_reasons'])
            with patch.object(session, 'close', return_value=dict(verified=False)):
                result = observer.observe(config, session, validate_kernel)
            self.assertEqual(result['outcome'], 'unproved')
            self.assertTrue(any('detach' in s for s in result['stop_reasons']))



def re_hex(value):
    return all(c in '0123456789abcdefABCDEF' for c in value)


class PureTests(unittest.TestCase):
    def test_short_unreadable_changed_and_budgeted_reads(self):
        limits = observer.LIMITS.copy()
        maps = '1000-3000 rw-p 00000000 00:00 0\n'
        r = observer.Reader(lambda a, n: b'', maps, limits, time.monotonic()+1)
        with self.assertRaisesRegex(ValueError, 'short'):
            r.raw(0x1000, 8, 'short')
        self.assertIn('error', r.rows[0])
        values = iter([b'a', b'b'])
        r = observer.Reader(lambda a, n: next(values), maps, limits, time.monotonic()+1)
        r.raw(0x1000, 1, 'changing')
        self.assertEqual(r.coherent(), ['changed read: changing'])
        self.assertEqual(r.rows, [dict(address=0x1000, size=1, label='changing', hex='61')])
        self.assertEqual(r.rereads, [dict(address=0x1000, size=1, label='changing', hex='62',
                                       initial_read_index=0)])
        self.assertEqual((r.calls, r.bytes), (2, 2))
        for key in ('reads', 'bytes'):
            r = observer.Reader(lambda a, n: bytes(n), maps, dict(limits, **{key: 1}), time.monotonic()+1)
            r.raw(0x1000, 1, 'one')
            with self.assertRaisesRegex(ValueError, 'limit'):
                r.raw(0x1000, 1, 'two')
        with self.assertRaisesRegex(ValueError, 'unreadable'):
            observer.Reader(lambda a, n: bytes(n), maps, limits, time.monotonic()+1).raw(1, 8, 'bad')

    def test_coherence_preserves_initial_rows_and_existing_bounds(self):
        maps = '1000-3000 rw-p 00000000 00:00 0\n'
        for field in ('reads', 'bytes'):
            with self.subTest(field=field):
                r = observer.Reader(lambda a, n: b'a'*n, maps,
                                    dict(observer.LIMITS, **{field: 3}), time.monotonic()+1)
                r.raw(0x1000, 1, 'first')
                r.raw(0x1001, 1, 'second')
                initial = copy.deepcopy(r.rows)
                self.assertEqual(r.coherent(), ['coherence: read/byte limit'])
                self.assertEqual(r.rows, initial)
                self.assertEqual(r.rereads, [dict(initial[0], initial_read_index=0)])
                self.assertEqual((r.calls, r.bytes), (3, 3))

    def test_original_recipe_pins_and_addresses(self):
        self.assertEqual(observer.port_bucket(38415), 26)  # Static arithmetic only, never a selector.
        with self.assertRaisesRegex(ValueError, 'module'):
            observer.render({}, 'module;arbitrary()')
        script = observer.render({}, 'bridge')
        self.assertNotIn('Breakpoint', script)
        self.assertIn('set may-call-functions off', script)
        self.assertIn('set may-write-memory off', script)
        self.assertIn('set may-write-registers off', script)
        self.assertIn('set may-insert-breakpoints off', script)


if __name__ == '__main__':
    unittest.main()
