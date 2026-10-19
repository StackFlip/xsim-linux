"""Qualify producer pointer captures across copied blocks and worker threads."""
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

from test_startup_trap_observer import stop_fixture

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <stdatomic.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/mman.h>
#include <unistd.h>
typedef struct object { uint64_t isa; char pad[56]; int32_t pid, unused; void *identity; } Object;
typedef struct connection { char pad[24]; Object *current; char gap[112]; uint64_t state, unused; } Connection;
typedef struct byref { void *isa; struct byref *forwarding; uint64_t flags; void *copy, *dispose; Object *value; } Byref;
typedef struct block { void *isa; uint64_t flags; void *invoke, *descriptor; Connection *connection; Byref *byref; } Block;
_Static_assert(sizeof(Object)==80 && sizeof(Connection)==160 && sizeof(Byref)==48 && sizeof(Block)==48, "fixture layout");
static volatile sig_atomic_t handled;
static atomic_int thread_exits;
static Object klass, label, identity, handle;
static void handler(int signal) { handled++; }
static void *leaf(void *argument) { atomic_fetch_add(&thread_exits,1); return 0; }
static void *churn(void *argument) { while (1) { pthread_t t; if (!pthread_create(&t,0,leaf,0)) pthread_join(t,0); } return 0; }
__attribute__((noinline)) void fixture_dispatch(void *queue, Block *block) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void fixture_block_entry(Block *block) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void fixture_block_stored(Block *block) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void fixture_identity_args(Object *class, const char *selector, Object *label, int pid) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void fixture_handle_args(Object *self, const char *selector, Object *identity) { __asm__ volatile("" ::: "memory"); }
extern void fixture_branch(Block *);
extern void fixture_byref(Byref *);
extern Object *fixture_identity_result(Object *);
extern Object *fixture_handle_result(Object *);
__asm__(
".global fixture_branch\nfixture_branch:\npush %rbx\nmov %rdi,%rbx\n"
".global fixture_branch_capture\nfixture_branch_capture:\nnop\nmov $-7,%rax\n"
".global fixture_getpid_return\nfixture_getpid_return:\nnop\npop %rbx\nret\n"
".global fixture_byref\nfixture_byref:\npush %rbx\nmov %rdi,%rbx\n"
".global fixture_byref_capture\nfixture_byref_capture:\nnop\npop %rbx\nret\n"
".global fixture_identity_result\nfixture_identity_result:\nmov %rdi,%rax\n"
".global fixture_identity_return\nfixture_identity_return:\nnop\nret\n"
".global fixture_handle_result\nfixture_handle_result:\nmov %rdi,%rax\n"
".global fixture_handle_return\nfixture_handle_return:\nnop\nret\n");
static void *produce(void *argument) {
    Block *block=argument;
    fixture_block_entry(block);
    fixture_branch(block);
    fixture_identity_args(&klass,"identityForLabel:pid:",&label,-7);
    fixture_identity_result(&identity);
    fixture_handle_args(&handle,"initWithIdentity:",&identity);
    handle.isa=(uintptr_t)&klass; handle.pid=-1; handle.identity=&identity;
    fixture_handle_result(&handle);
    block->byref->forwarding->value=&handle;
    fixture_block_stored(block);
    return 0;
}
int main(int argc, char **argv) {
    struct rlimit no_core={0,0}; setrlimit(RLIMIT_CORE,&no_core);
    prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
    signal(SIGRTMIN+1,handler); signal(SIGTRAP,handler);
    FILE *ready=fopen(argv[1],"w"); fprintf(ready,"%d",getpid()); fclose(ready);
    while (access(argv[2],F_OK)) usleep(10000);
    pthread_t t;
    for (int i=0;i<4;i++) pthread_create(&t,0,churn,0);
    usleep(500000);
    printf("concurrent-thread-exits=%d\n",atomic_load(&thread_exits)); fflush(stdout);
    raise(SIGRTMIN+1); raise(SIGRTMIN+1); __asm__ volatile("int3");
    printf("handled=%d\n",handled); fflush(stdout);
    Connection connection={.state=3};
    Byref forwarded={0}; forwarded.forwarding=&forwarded;
    Byref byref={.forwarding=&forwarded};
    Block block={.connection=&connection,.byref=&byref};
    size_t page=(size_t)sysconf(_SC_PAGESIZE);
    char *mapping=mmap(0,page*2,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if (mapping==MAP_FAILED || munmap(mapping+page,page)) return 2;
    Block *copied=(Block *)(mapping+page-sizeof(Block));
    *copied=block; copied->byref=&forwarded;
    fixture_dispatch(&connection,&block);
    pthread_create(&t,0,produce,copied); pthread_join(t,0);
    fixture_byref(&byref);
    __asm__ volatile("movl $1, 0" ::: "memory");
    return 1;
}
'''


class HandleProducerObserverTests(unittest.TestCase):
    def test_copied_block_forwarding_identity_handle_and_natural_fault(self):
        from tools.observe_logger_reader import render_script
        self.assertIsNotNone(shutil.which('gcc'))
        prefix = [] if shutil.which('gdb') else ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='handle-producer-fixture-') as tmp:
            directory = Path(tmp).resolve()
            source, binary, observer = [directory / n for n in ('fixture.c', 'fixture', 'observe.gdb')]
            ready, go, live = [directory / n for n in ('ready', 'go', 'observer-live.log')]
            source.write_text(SOURCE)
            compiled = subprocess.run(['gcc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer',
                                      '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            nm = subprocess.run(['nm', str(binary)], capture_output=True, text=True, check=True)
            symbols = {line.split()[-1]: int(line.split()[0], 16) for line in nm.stdout.splitlines()
                       if len(line.split()) == 3}
            definitions = {
                'dispatch': ('fixture_dispatch', ['rbs-block-rsi']),
                'block': ('fixture_block_entry', ['rbs-block-rdi']),
                'branch': ('fixture_branch_capture', ['rbs-block-rbx']),
                'getpid': ('fixture_getpid_return', ['signed-eax', 'rbs-block-rbx']),
                'identity_args': ('fixture_identity_args', ['signed-ecx', 'raw-object-rdx', 'selector-rsi']),
                'identity_return': ('fixture_identity_return', ['raw-object-rax']),
                'handle_args': ('fixture_handle_args', ['raw-object-rdi', 'raw-object-rdx', 'selector-rsi']),
                'handle_return': ('fixture_handle_return', ['raw-object-rax']),
                'stored': ('fixture_block_stored', ['rbs-block-rdi']),
                'byref_return': ('fixture_byref_capture', ['rbs-byref-rbx']),
            }
            sites = {name: [['image', str(binary), symbols[symbol], 0x400000, 0], captures]
                     for name, (symbol, captures) in definitions.items()}
            digest = hashlib.sha256(binary.read_bytes()).hexdigest()
            target = dict(original_path=str(binary), original_sha256=digest, text_vm=0,
                          text_file_offset=0, fat_offset=0, preserve_sigtrap=True,
                          selected_thread_only=True,
                          checked_mapped_images={str(binary): dict(sha256=digest, aliases=[str(binary)])})
            render_script(observer, sites, {}, target)
            process = subprocess.Popen(prefix + [str(binary), str(ready), str(go)],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                command = prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                    '-ex', 'set logging file ' + str(live), '-ex', 'set logging overwrite on',
                    '-ex', 'set logging enabled on', '-ex', 'shell touch ' + str(go), '-x', str(observer)]
                started = time.monotonic()
                observed = subprocess.run(command, capture_output=True, text=True, timeout=30)
                output, error = process.communicate(timeout=10)
                if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                    saved = Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE']) / 'handle-producer'
                    saved.mkdir(parents=True, exist_ok=True)
                    for name, value in [('gdb.stdout', observed.stdout), ('gdb.stderr', observed.stderr),
                                        ('fixture.stdout', output), ('fixture.stderr', error),
                                        ('observer-live.log', live.read_text())]:
                        (saved / name).write_text(value)
                    (saved / 'command.json').write_text(json.dumps(dict(command=command,
                        exit_code=observed.returncode, elapsed_seconds=time.monotonic()-started,
                        fixture_sha256=digest, fixture_exit_code=process.returncode), indent=2)+'\n')
                self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
                records = [json.loads(l.removeprefix('XSIM_LOGGER_RESULT ')) for l in observed.stdout.splitlines()
                           if l.startswith('XSIM_LOGGER_RESULT ')]
                self.assertEqual(len(records), 1, observed.stdout)
                result = records[0]
                self.assertEqual(result['outcome'], 'fault-observed', observed.stdout)
                self.assertEqual(result['signal'], 'SIGSEGV')
                self.assertEqual(result['armed_breakpoint_count'], len(definitions))
                self.assertNotIn('arm_errors', result)
                self.assertEqual(len(result['trap_observations']), 1)
                self.assertEqual(result['final_selected_thread'][1], int(ready.read_text()))
                self.assertIn('XSIM_LOGGER_RESULT ', live.read_text())
                rows = {r['name']: r for r in result['sites']}
                self.assertEqual(set(rows), set(definitions))
                for row in rows.values():
                    self.assertFalse([k for k in row if k.startswith('capture_error_')], row)
                dispatch, block = rows['dispatch']['rbs_block'], rows['block']['rbs_block']
                self.assertNotEqual(rows['dispatch']['thread'], rows['block']['thread'])
                self.assertNotEqual(dispatch['address'], block['address'])
                self.assertEqual(dispatch['connection'], block['connection'])
                self.assertEqual(dispatch['byref']['forwarding']['address'], block['byref']['forwarding']['address'])
                self.assertEqual(rows['branch']['rbs_block'], block)
                self.assertEqual(rows['getpid']['signed_eax'], -7)
                self.assertEqual(rows['identity_args']['signed_ecx'], -7)
                self.assertEqual(rows['identity_args']['selector'], 'identityForLabel:pid:')
                identity = rows['identity_return']['raw-object-rax']['address']
                self.assertEqual(rows['handle_args']['raw-object-rdx']['address'], identity)
                self.assertEqual(rows['handle_args']['selector'], 'initWithIdentity:')
                handle = rows['handle_return']['raw-object-rax']
                self.assertEqual(rows['handle_args']['raw-object-rdi']['address'], handle['address'])
                self.assertEqual(struct.unpack_from('<i', bytes.fromhex(handle['bytes']), 64)[0], -1)
                self.assertEqual(rows['stored']['rbs_block']['byref']['value'], handle)
                self.assertEqual(rows['byref_return']['rbs_byref']['value'], handle)
                self.assertIn('handled=3', output)
                exits = int(next(l.split('=')[1] for l in output.splitlines() if l.startswith('concurrent-thread-exits=')))
                self.assertGreaterEqual(exits, 20)
                self.assertIn('detached', result['detach'].lower())
                self.assertEqual(process.returncode, 128 + signal.SIGSEGV if prefix else -signal.SIGSEGV)
            finally:
                stop_fixture(process, ready, binary, prefix)
                process.communicate()
