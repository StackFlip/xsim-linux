"""Run the actual generated two-debugger bridge on authored host fixtures only.

Fault injection writes ONLY authored fixture memory, from the test harness.
Production observer code contains no write path. Every capture preserves its
commands, streams, inputs, fresh read evidence and independent detach audit.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import test_bootstrap_startup_destination as server_fixture
import test_bootstrap_launchd_port as launchd_fixture
from tools import bootstrap_launchd_kernel_bridge as bridge
from tools import observe_bootstrap_startup_destination as destination
from tools import observe_bootstrap_launchd_port as reader


# Uses the exact production generated code, with explicit fixture-only mutation
# between attestations. Imported by the generated debugger from this test file.
def inject_server(mode):
    import gdb
    original = bridge.HeldKernel.sample
    def sample(self):
        attempt = len(self.record['samples'])+1
        phase, _, fault = mode.partition(':')
        if mode == 'initial-unavailable' and attempt == 1:
            process = self.snapshot['destination_chain']['terminal_holder']['receiver']['process']
            gdb.selected_inferior().write_memory(process+32, (999).to_bytes(8, 'little'))
        if attempt == (2 if phase == 'before' else 3):
            w = self.witness
            initial = self.record['samples'][0]['entry_evidence']
            address, size, value = None, 4, 0
            if fault == 'generation':
                address, value = initial['address']+8, initial['bits'] ^ 0x04000000
            elif fault == 'right':
                address, value = initial['address']+8, initial['bits'] & ~bridge.RECEIVE
            elif fault == 'object':
                address, size, value = initial['address'], 8, w['retained']['root_object']
            elif fault == 'bounds':
                address, value = w['terminal']['space']+36, 1
            elif fault == 'refs':
                address, value = w['terminal']['object']+4, w['terminal']['refs']+1
            elif fault == 'root_refs':
                address, value = w['retained']['root_object']+4, 111
            elif fault == 'chain':
                address, size, value = w['retained']['root_object']+144, 8, w['terminal']['object']
            elif fault == 'owner':
                address, size, value = w['terminal']['process']+32, 8, 999
            elif fault == 'audit':
                address, value = w['terminal']['task']+164+28, 1001
            elif fault == 'kmsg':
                address, size, value = w['hold']['registers']['rbp']-16, 8, 1
            elif fault == 'lifetime':
                address, value = w['terminal']['process']+24, os.getpid()
            elif fault == 'stop':
                self.state = lambda: dict(self.baseline_state, all_stopped=False)
            if address:
                gdb.selected_inferior().write_memory(address, value.to_bytes(size, 'little'))
        return original(self)
    bridge.HeldKernel.sample = sample
    if mode in ('cached', 'swapped'):
        original_send, prior = bridge.frame_send, []
        def send(sock, value):
            if value.get('phase') == 'before':
                prior.append(copy.deepcopy(value))
            if value.get('phase') == 'after':
                if mode == 'cached':
                    value = prior[0]
                else:
                    value = dict(value, request_id='e'*64)
            return original_send(sock, value)
        bridge.frame_send = send


def inject_client(mode):
    if mode in ('cancel_wait', 'deadline_wait'):
        original_exchange = bridge.exchange
        def exchange(witness, request):
            if request['phase'] == 'before':
                if mode == 'cancel_wait':
                    (Path(witness['bridge']['directory']).parent/'stop').touch()
                time.sleep(max(0, witness['deadline']-time.monotonic())+.1 if mode == 'deadline_wait' else .3)
            return original_exchange(witness, request)
        bridge.exchange = exchange
    if mode in ('nonce', 'hash', 'phase', 'duplicate', 'state'):
        original = bridge.envelope
        def envelope(phase, *args, **kwargs):
            v = original(phase, *args, **kwargs)
            if phase == 'after':
                if mode == 'nonce':v['nonce'] = 'e'*64
                if mode == 'hash':v['selection_sha256'] = 'e'*64
                if mode == 'phase':v['phase'] = 'before'
                if mode == 'duplicate':v['request_id'] = saved_id[0]
                if mode == 'state':v['stopped_state']['maps_sha256'] = 'e'*64
            if phase == 'before':saved_id.append(v['request_id'])
            return v
        saved_id = []
        bridge.envelope = envelope
    if mode == 'reader_detach_failure':
        original_close = reader.GDBSession.close
        def close(self, identity):
            return dict(original_close(self, identity), verified=False)
        reader.GDBSession.close = close


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='kernel-bridge-', dir='/mnt/DATA/xsim-linux-cache')
        cls.root = Path(cls.temp.name)
        cls.evidence = Path(os.environ.get('XSIM_KERNEL_BRIDGE_EVIDENCE', cls.root/'evidence'))
        cls.evidence.mkdir(parents=True, exist_ok=True)
        # Add a live second server thread, to exercise the all-thread stop proof.
        source = server_fixture.FIXTURE.replace('#include <signal.h>', '#include <signal.h>\n#include <pthread.h>')
        source = source.replace('int main(int argc,char**argv){',
            'static void*worker(void*){for(;;)usleep(10000);return 0;}\nint main(int argc,char**argv){\n'
            'pthread_t worker_id;pthread_create(&worker_id,0,worker,0);')
        cls.source = cls.root/'server.cpp';cls.source.write_text(source)
        cls.binary = cls.root/'server'
        server_fixture.record_command(['g++', '-g', '-O0', '-pthread', '-no-pie',
            '-fno-omit-frame-pointer', str(cls.source), '-o', str(cls.binary)], cls.evidence/'compile-server')
        symbols = server_fixture.record_command(['nm', str(cls.binary)], cls.evidence/'symbols-server').stdout.decode()
        syms = {s[2]: int(s[0], 16) for line in symbols.splitlines() if len(s := line.split()) == 3}
        cls.auth = destination.inspect_image(cls.binary, dict(entry=syms['ipc_kmsg_copyin'],
            result=syms['fixture_result'], caller=syms['fixture_caller']), kernel_bridge=True)
        cls.auth.update(kind='authored-host-fixture', source_sha256=destination.sha(cls.source))
        (cls.evidence/'authentication.json').write_text(json.dumps(cls.auth, indent=2))
        with patch.dict(os.environ, XSIM_LAUNCHD_PORT_EVIDENCE=str(cls.evidence/'launchd-fixture-build')):
            launchd_fixture.ObserverTests.setUpClass()
        cls.counter = 0

    @classmethod
    def tearDownClass(cls):
        launchd_fixture.ObserverTests.tearDownClass()
        cls.temp.cleanup()

    def wait_path(self, path, runner=None, seconds=10):
        end = time.monotonic()+seconds
        while not path.exists() and time.monotonic() < end and (runner is None or runner.is_alive()):
            time.sleep(.01)
        return path.exists()

    def capture(self, fault='', *, cancel=False, expire=False, unavailable=False):
        type(self).counter += 1
        label = '%03d-%s' % (self.counter, (fault or 'success').replace(':', '-'))
        out = self.evidence/label;out.mkdir()
        work = self.root/label;work.mkdir()
        (work/'body').write_bytes(destination.BODY)
        launch_fixture = launchd_fixture.ObserverTests()
        launch_binary = launchd_fixture.ObserverTests.binary
        started = time.monotonic()
        launch = subprocess.Popen([str(launch_binary), 'service'], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))
        self.assertEqual(launch.stdout.readline(), b'ready\n')
        (work/'holder').write_text(str(launch.pid))
        streams = [(out/name).open('wb') for name in ('server.stdout', 'server.stderr')]
        server = subprocess.Popen([str(self.binary), str(work), 'chain_bridge'], stdout=streams[0], stderr=streams[1],
            preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0)))
        runner = None
        client = None
        try:
            self.assertTrue(self.wait_path(work/'ready'))
            server_id = destination.thread_identity(server.pid, server.pid)
            launch_id = destination.thread_identity(launch.pid, launch.pid)
            deadline = time.monotonic()+(2.5 if expire or fault == 'deadline_wait' else 12)
            opt = bridge.option(work/'ipc', deadline)
            config = destination.configuration(self.auth, server_id, work/'selection', work/'armed',
                work/'ack', work/'stop', deadline, allow_fixture=True, kernel_bridge=opt)
            if unavailable:
                # Authored fixture's current owner links become nonreciprocal.
                fault = 'initial-unavailable'
            script = destination.render(config)
            if fault:
                code = 'from test_bootstrap_launchd_kernel_bridge import inject_server\ninject_server('+repr(fault)+')\n'
                script = script.replace('observe_gdb('+repr(config)+')', code+'observe_gdb('+repr(config)+')')
            (out/'server-script.json').write_text(json.dumps(dict(sha256=hashlib.sha256(script.encode()).hexdigest())))
            env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(Path(__file__).resolve().parent),
                str(Path(__file__).resolve().parents[1])]), PYTHONDONTWRITEBYTECODE='1')
            values = {}
            def run_server():
                path = work/'server.gdb';path.write_text(script)
                values['command'] = destination.controlled_debugger(['gdb','-nx','-q','-batch',
                    '-iex','set non-stop off','-iex','add-auto-load-safe-path /usr/lib/x86_64-linux-gnu/libthread_db.so.1',
                    str(self.binary),'-p',str(server.pid),'-x',str(path)], work/'stop',
                    max(.001, deadline-time.monotonic()), out/'gdb-server.stdout', out/'gdb-server.stderr')
                path.unlink()
            # GDB's imports need test-only injection available. The supervisor inherits this env.
            old = {k:os.environ.get(k) for k in ('PYTHONPATH','PYTHONDONTWRITEBYTECODE')}
            os.environ.update({k:env[k] for k in old})
            runner = threading.Thread(target=run_server);runner.start()
            self.assertTrue(self.wait_path(work/'armed',runner), (out/'gdb-server.stderr').read_text())
            sel = server_fixture.SelectionTests().selection()
            sel.update(sender=server_id, user_address=int((work/'addresses').read_text()),
                wire=(struct.pack('<6I',0x1513,292,5555,6666,0,0x40000000)+destination.BODY).hex())
            destination.publish(work/'selection',sel)
            self.assertTrue(self.wait_path(work/'ack',runner))
            (work/'go').touch()
            published = self.wait_path(work/'ipc/witness.json',runner)
            self.assertEqual(published, not unavailable, str(out))
            if published:
                packet,_ = destination.read_handshake(work/'ipc/witness.json')
                w, wh = packet['witness'],packet['witness_sha256']
                self.assertEqual(w['launchd'],launch_id)
                self.assertGreater(len(w['hold']['server_state']['threads']),1)
            if cancel or expire or unavailable:
                if cancel:(work/'stop').touch()
            else:
                lc = launch_fixture.config(launch)
                lc.update(witness=w,witness_sha256=wh,selection_sha256=w['selection_sha256'],
                          launchd=w['launchd'],deadline=deadline)
                client_script = bridge.render(lc)
                client_code = 'from test_bootstrap_launchd_kernel_bridge import inject_client\ninject_client('+repr(fault)+')\n'
                client_script = client_script.replace('exchange(',client_code+'exchange(',1)
                (out/'client-script.json').write_text(json.dumps(dict(sha256=hashlib.sha256(client_script.encode()).hexdigest())))
                if not fault:
                    with patch.object(reader,'configuration',return_value=lc):
                        values['reader'],values['reader_command'] = bridge.run_launchd(packet,{},out/'supervised-reader')
                    generated=values['reader_command']['command']
                    self.assertFalse(Path(generated[generated.index('-x')+1]).exists())
                else:
                    path=work/'client.gdb';path.write_text(client_script)
                    client=server_fixture.record_command(['gdb','-nx','-q','-batch','-x',str(path)],out/'gdb-client')
                    path.unlink()
                    rows=[json.loads(s.split(' ',1)[1]) for s in client.stdout.decode().splitlines() if s.startswith('XSIM_LAUNCHD_PORT ')]
                    self.assertEqual(len(rows),1,str(out))
                    values['reader']=rows[0]
                # Release is attempted only after independent, current detach proof.
                self.assertTrue(bridge.detached(launch_id)['verified'])
                if fault and runner.is_alive():
                    try:values['release']=bridge.exchange(w,bridge.envelope('release',w,wh,w['selection_sha256']))
                    except (ValueError,OSError) as error:values['release_error']=str(error)
            runner.join(16)
            self.assertFalse(runner.is_alive(),str(out))
            for key,value in old.items():
                if value is None:os.environ.pop(key,None)
                else:os.environ[key]=value
            rows=[json.loads(s.split(' ',1)[1]) for s in (out/'gdb-server.stdout').read_text().splitlines()
                  if s.startswith('XSIM_DESTINATION_RESULT ')]
            self.assertEqual(len(rows),1,str(out))
            result=rows[0]
            self.assertEqual(values['command']['exit_code'],0,str(out))
            self.assertTrue(bridge.detached(server_id)['verified'],str(out))
            self.assertTrue(bridge.detached(launch_id)['verified'],str(out))
            self.assertIn('detached',result['detach'].lower())
            self.assertNotIn('observer-error',result['outcome'],str(out)+str(result.get('error')))
            server.wait(timeout=3)
            self.assertEqual(server.returncode,-signal.SIGSEGV,str(out))
            self.assertTrue((work/'rt').exists());self.assertTrue((work/'trap').exists())
            launch.stdin.write(b'g');launch.stdin.flush()
            stdout,stderr=launch.communicate(timeout=3)
            self.assertEqual(launch.returncode,-signal.SIGSEGV,str(out))
            self.assertIn(b'R',stdout);self.assertIn(b'T',stdout);self.assertIn(b'F',stdout)
            (out/'launchd.stdout').write_bytes(b'ready\n'+stdout);(out/'launchd.stderr').write_bytes(stderr)
            for p in (work/'ipc').glob('*.json'):
                (out/p.name).write_bytes(p.read_bytes())
            values['result']=result
            (out/'result.json').write_text(json.dumps(values,indent=2))
            return values
        finally:
            if runner and runner.is_alive():(work/'stop').touch();runner.join(16)
            if 'old' in locals():
                for key,value in old.items():
                    if value is None:os.environ.pop(key,None)
                    else:os.environ[key]=value
            for proc in (server,launch):
                if proc.poll() is None:proc.kill()
                proc.wait()
            for stream in streams:stream.close()
            (out/'processes.json').write_text(json.dumps(dict(elapsed_seconds=time.monotonic()-started,
                server=dict(argv=[str(self.binary),str(work),'chain_bridge'],exit_code=server.returncode,
                    source_sha256=destination.sha(self.source),image_sha256=destination.sha(self.binary)),
                launchd=dict(argv=[str(launch_binary),'service'],exit_code=launch.returncode,
                    source_sha256=hashlib.sha256(launchd_fixture.FIXTURE.encode()).hexdigest(),
                    image_sha256=destination.sha(launch_binary))),indent=2))

    def test_real_pre_post_reads_and_detach(self):
        result=self.capture()
        held=result['result']['kernel_bridge']
        self.assertEqual(held['outcome'],'attested')
        self.assertEqual(result['reader']['outcome'],'matched')
        self.assertEqual(result['reader']['role']['kind'],'service-demand')
        self.assertEqual(len(held['samples']),3)
        for sample in held['samples']:
            self.assertTrue(sample['reads'])
            self.assertIn('raw',sample['entry_evidence'])
        before,after=result['reader']['kernel_before'],result['reader']['kernel_after']
        self.assertLess(before['checked_monotonic'],after['checked_monotonic'])
        self.assertNotEqual(before['request_id'],after['request_id'])
        self.assertEqual(before['entry_evidence'],after['entry_evidence'])
        self.assertEqual(before['kernel_sample_index'],1)
        self.assertEqual(after['kernel_sample_index'],2)
        self.assertTrue(held['launchd_detach']['verified'])

    def test_changed_kernel_memory_fails_fresh_read(self):
        for phase in ('before','after'):
            for fault in ('generation','right','object','bounds','refs','root_refs','chain','owner','audit','kmsg','lifetime','stop'):
                with self.subTest(phase=phase,fault=fault):
                    result=self.capture(phase+':'+fault)
                    self.assertEqual(result['reader']['outcome'],'unproved')
                    self.assertIsNone(result['reader']['role'])
                    self.assertEqual(result['result']['kernel_bridge']['outcome'],'unproved')
                    self.assertIn('error',result['result']['kernel_bridge']['samples'][-1])

    def test_transport_refusals(self):
        for fault in ('cached','swapped','nonce','hash','phase','duplicate','state'):
            with self.subTest(fault=fault):
                result=self.capture(fault)
                self.assertEqual(result['reader']['outcome'],'unproved')
                self.assertIsNone(result['reader']['role'])
                self.assertTrue(result['reader']['stop_reasons'])

    def test_cancel_deadline_and_detach_failure(self):
        for kwargs in (dict(cancel=True),dict(expire=True),dict(unavailable=True),
                       dict(fault='reader_detach_failure'),dict(fault='cancel_wait'),dict(fault='deadline_wait')):
            with self.subTest(kwargs=kwargs):
                result=self.capture(**kwargs)
                if 'reader' in result:self.assertEqual(result['reader']['outcome'],'unproved')
                else:self.assertEqual(result['result']['kernel_bridge']['outcome'],'unproved')

    def test_unproved_detach_keeps_server_stopped(self):
        kernel = object.__new__(bridge.HeldKernel)
        identity = destination.thread_identity(os.getpid(), os.getpid())
        kernel.witness = dict(launchd=identity)
        kernel.config, kernel.record, kernel.debugger = dict(server=identity), {}, identity
        ticks = iter(range(100))
        with patch.object(bridge, 'detached', return_value=dict(verified=False)), \
                patch.object(bridge.time, 'monotonic', side_effect=lambda: next(ticks)), \
                patch.object(bridge.os, 'kill') as kill:
            kernel.cleanup()
        self.assertTrue(kernel.record['server_stop_queued'])
        self.assertEqual(kernel.record['outcome'],'cleanup-unproved')
        self.assertEqual([c.args[1] for c in kill.call_args_list], [signal.SIGINT,signal.SIGKILL,signal.SIGSTOP])

    def test_absent_or_unauthenticated_bridge_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            opt=bridge.option(Path(temp)/'ipc',time.monotonic()+5)
            with self.assertRaisesRegex(ValueError,'DWARF'):
                bridge.validate_option(opt,dict(layout={},kind='authored-host-fixture'),opt['deadline'])
        self.assertEqual(bridge.GEN_MASK,0xff000000)
        self.assertEqual(bridge.RECEIVE,0x20000)

    def test_partial_packet_cannot_extend_absolute_deadline(self):
        receiver,sender=socket.socketpair()
        def trickle():
            try:
                sender.sendall(struct.pack('!I',100))
                for _ in range(100):
                    sender.sendall(b' ')
                    time.sleep(.005)
            except OSError:
                pass
            finally:
                sender.close()
        worker=threading.Thread(target=trickle)
        started=time.monotonic()
        worker.start()
        try:
            with self.assertRaises((ValueError,TimeoutError)):
                bridge.frame_receive(receiver,started+.04)
            self.assertLess(time.monotonic()-started,.5)
        finally:
            receiver.close();worker.join(1)
        self.assertFalse(worker.is_alive())


if __name__ == '__main__':unittest.main()
