"""Qualify exact connection-event blocks and opaque handshake results."""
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

from test_handle_producer_observer import SOURCE as PRODUCER_SOURCE
from test_startup_trap_observer import stop_fixture

ROOT = Path(__file__).resolve().parents[1]
EXTRA = r'''
typedef struct { void *isa; uint64_t flags; void *invoke, *descriptor; Connection *connection; } EventBlock;
_Static_assert(sizeof(EventBlock)==40, "event block is exactly40");
Object fixture_xpc_type_error={.isa=1}, fixture_xpc_error_invalid={.isa=2}, fixture_xpc_error_interrupted={.isa=3};
extern void fixture_event(EventBlock *,void *);
extern void fixture_disconnect(Connection *);
extern void fixture_handshake(Connection *,void *,void *);
extern void fixture_store(Object *,Object *);
__asm__(
".text\n.global fixture_event\nfixture_event:\npush %rbp\nmov %rsp,%rbp\npush %r14\npush %rbx\n"
"mov %rdi,%r14\nmov %rsi,%rbx\nlea fixture_xpc_type_error(%rip),%rax\n"
".global fixture_event_type\nfixture_event_type:\nnop\n"
".global fixture_event_other\nfixture_event_other:\nnop\npop %rbx\npop %r14\nleave\nret\n"
".global fixture_disconnect\nfixture_disconnect:\npush %rbp\nmov %rsp,%rbp\npush %rbx\nmov %rdi,%rbx\n"
".global fixture_disconnect_before\nfixture_disconnect_before:\nnop\nmovq $3,144(%rbx)\n"
".global fixture_disconnect_after\nfixture_disconnect_after:\nnop\npop %rbx\nleave\nret\n"
".global fixture_handshake\nfixture_handshake:\npush %rbp\nmov %rsp,%rbp\nsub $0x160,%rsp\n"
"mov %rdi,-0x150(%rbp)\nlea -0x150(%rbp),%rax\nmov %rax,-0x100(%rbp)\n"
"mov %rdx,-0x158(%rbp)\nmov %rsi,%rax\n"
".global fixture_handshake_result\nfixture_handshake_result:\nnop\nleave\nret\n"
".global fixture_store\nfixture_store:\npush %rbx\npush %r12\nmov %rdi,%r12\nmov %rsi,%rbx\n"
".global fixture_store_before\nfixture_store_before:\nnop\norl $-1,64(%r12)\n"
".global fixture_store_after\nfixture_store_after:\nnop\npop %r12\npop %rbx\nret\n");
static void *event_worker(void *argument) {
    EventBlock *block=argument;
    fixture_event(block,&fixture_xpc_error_invalid);
    fixture_disconnect(block->connection);
    fixture_handshake(block->connection,0,&fixture_xpc_error_invalid);
    return 0;
}
'''
# Keep the existing signal/churn/copied-producer control and add the exact new
# event block at an unmapped boundary. The new error result remains opaque.
SOURCE = PRODUCER_SOURCE.replace('static void *produce(void *argument) {',
    EXTRA+'\nstatic void *produce(void *argument) {').replace(
    'handle.isa=(uintptr_t)&klass; handle.pid=-1; handle.identity=&identity;',
    'handle.isa=(uintptr_t)&klass; handle.identity=&identity; fixture_store(&handle,&identity);').replace(
    'Connection connection={.state=3};', 'Connection connection={.state=0};').replace(
    'fixture_dispatch(&connection,&block);', r'''
    char *event_map=mmap(0,page*2,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if (event_map==MAP_FAILED || munmap(event_map+page,page)) return 3;
    EventBlock *event=(EventBlock *)(event_map+page-sizeof(EventBlock));
    *event=(EventBlock){.connection=&connection};
    pthread_create(&t,0,event_worker,event); pthread_join(t,0);
    fixture_dispatch(&connection,&block);
''')


class ProcessConnectionObserverTests(unittest.TestCase):
    def test_event_boundary_worker_connection_error_state_and_initializer_store(self):
        from tools.observe_logger_reader import render_script
        prefix = [] if shutil.which('gdb') else ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large', prefix='connection-observer-') as tmp:
            directory = Path(tmp).resolve()
            source, binary, observer = [directory/n for n in ('fixture.c', 'fixture', 'observe.gdb')]
            ready, go, live = [directory/n for n in ('ready', 'go', 'observer-live.log')]
            source.write_text(SOURCE)
            built = subprocess.run(['gcc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer',
                '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            nm = subprocess.run(['nm', str(binary)], capture_output=True, text=True, check=True)
            symbols = {l.split()[-1]: int(l.split()[0], 16) for l in nm.stdout.splitlines() if len(l.split())==3}
            definitions = {
                'event_type': ('fixture_event_type', ['rbs-xpc-event-type']),
                'event_other': ('fixture_event_other', ['rbs-xpc-event']),
                'disconnect': ('fixture_disconnect', ['rbs-connection', 'frame-chain']),
                'disconnect_before': ('fixture_disconnect_before', ['rbs-connection-rbx']),
                'disconnect_after': ('fixture_disconnect_after', ['rbs-connection-rbx']),
                'handshake': ('fixture_handshake_result', ['rbs-handshake-result']),
                'store_before': ('fixture_store_before', ['raw-object-r12', 'raw-object-rbx']),
                'store_after': ('fixture_store_after', ['raw-object-r12', 'raw-object-rbx']),
                'producer_dispatch': ('fixture_dispatch', ['rbs-block-rsi']),
                'handle_return': ('fixture_handle_return', ['raw-object-rax']),
            }
            sites = {name: [['image', str(binary), symbols[symbol], 0x400000, 0], captures]
                for name, (symbol, captures) in definitions.items()}
            digest = hashlib.sha256(binary.read_bytes()).hexdigest()
            target = dict(original_path=str(binary), original_sha256=digest, text_vm=0,
                text_file_offset=0, fat_offset=0, preserve_sigtrap=True, selected_thread_only=True,
                checked_mapped_images={str(binary): dict(sha256=digest)},
                xpc_error_constants=dict(image=str(binary), sha256=digest, text_vm=0x400000,
                    fat_offset=0, anchor_vm=symbols['fixture_event_type'], symbols={
                        'type_error': symbols['fixture_xpc_type_error'],
                        'connection_invalid': symbols['fixture_xpc_error_invalid'],
                        'connection_interrupted': symbols['fixture_xpc_error_interrupted']}))
            render_script(observer, sites, {}, target)
            process = subprocess.Popen(prefix+[str(binary), str(ready), str(go)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic()+10
                while not ready.exists() and time.monotonic()<deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                command = prefix+['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                    '-ex', 'set logging file '+str(live), '-ex', 'set logging overwrite on',
                    '-ex', 'set logging enabled on', '-ex', 'shell touch '+str(go), '-x', str(observer)]
                started = time.monotonic()
                result = subprocess.run(command, capture_output=True, text=True, timeout=30)
                output, error = process.communicate(timeout=10)
                if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                    saved = Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE'])/'process-connection'
                    saved.mkdir(parents=True, exist_ok=True)
                    for name, value in [('gdb.stdout', result.stdout), ('gdb.stderr', result.stderr),
                        ('fixture.stdout', output), ('fixture.stderr', error), ('observer-live.log', live.read_text())]:
                        (saved/name).write_text(value)
                    (saved/'command.json').write_text(json.dumps(dict(command=command, exit_code=result.returncode,
                        elapsed_seconds=time.monotonic()-started, fixture_sha256=digest,
                        fixture_exit_code=process.returncode), indent=2)+'\n')
                self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                rows = [json.loads(l.removeprefix('XSIM_LOGGER_RESULT ')) for l in result.stdout.splitlines()
                    if l.startswith('XSIM_LOGGER_RESULT ')]
                self.assertEqual(len(rows), 1, result.stdout)
                row = rows[0]
                self.assertEqual(row['outcome'], 'fault-observed')
                self.assertEqual(row['signal'], 'SIGSEGV')
                self.assertEqual(row['armed_breakpoint_count'], len(definitions))
                self.assertNotIn('arm_errors', row)
                sites = {r['name']: r for r in row['sites']}
                self.assertEqual(set(sites), set(definitions))
                for site in sites.values():
                    self.assertFalse([k for k in site if k.startswith('capture_error')], site)
                event = sites['event_type']['rbs_xpc_event']
                self.assertEqual(len(bytes.fromhex(event['block']['bytes'])), 40)
                self.assertTrue(event['is_error_type'])
                self.assertTrue(event['is_connection_invalid'])
                self.assertFalse(event['is_connection_interrupted'])
                self.assertIsNone(sites['event_other']['rbs_xpc_event']['type_address'])
                connection = event['connection']['address']
                for name in ['disconnect', 'disconnect_before', 'disconnect_after']:
                    self.assertEqual(sites[name]['rbs_connection']['address'], connection)
                state = lambda name: struct.unpack_from('<Q', bytes.fromhex(sites[name]['rbs_connection']['bytes']), 144)[0]
                self.assertEqual(state('disconnect_before'), 0)
                self.assertEqual(state('disconnect_after'), 3)
                handshake = sites['handshake']['rbs_handshake']
                self.assertEqual(handshake['connection']['address'], connection)
                self.assertEqual(handshake['response_address'], 0)
                self.assertEqual(handshake['error_address'], symbols['fixture_xpc_error_invalid'])
                self.assertEqual(sites['producer_dispatch']['rbs_block']['connection']['address'], connection)
                before, after = [sites[name]['raw-object-r12'] for name in ['store_before', 'store_after']]
                self.assertEqual(before['address'], after['address'])
                self.assertEqual(struct.unpack_from('<i', bytes.fromhex(before['bytes']), 64)[0], 0)
                self.assertEqual(struct.unpack_from('<i', bytes.fromhex(after['bytes']), 64)[0], -1)
                self.assertEqual(sites['handle_return']['raw-object-rax'], after)
                self.assertNotEqual(sites['event_type']['thread'], sites['store_before']['thread'])
                self.assertIn('XSIM_LOGGER_XPC_CONSTANTS ', live.read_text())
                self.assertIn('handled=3', output)
                self.assertEqual(len(row['trap_observations']), 1)
                self.assertIn('detached', row['detach'].lower())
                self.assertEqual(process.returncode, 128+signal.SIGSEGV if prefix else -signal.SIGSEGV)
            finally:
                stop_fixture(process, ready, binary, prefix)
                process.communicate()
