"""Qualify passive signal tracing on synthetic Linux processes only."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from tools import run_display_passive_capture as wrapper


class DisplayPassiveCaptureTests(unittest.TestCase):
    def test_trace_parser_preserves_sender_and_target(self):
        line = ' python3-123 [001] d..2 12.0: signal_generate: sig=15 errno=0 code=0 comm=sfb-listener pid=456 grp=1 res=0'
        with patch.object(wrapper, 'sender', return_value=dict(si_pid=123, si_uid=1000, cmdline='sender')):
            result = wrapper.parse_trace(line)
        self.assertEqual((result['signal'], result['target_pid'], result['si_uid']), (15, 456, 1000))
        self.assertIsNone(wrapper.parse_trace('unrelated event'))

    def test_contention_records_each_check_and_load(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/'checks'
            with patch.object(wrapper.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', '')), patch.object(wrapper.os, 'getloadavg', return_value=(5, 5, 5)):
                self.assertTrue(wrapper.contention(output))
            self.assertEqual(len(json.loads(output.read_text())['checks']), 3)

    def test_live_trace_observes_synthetic_rt_trap_fault_and_sender(self):
        # A host with writable tracefs needs no container. Otherwise use a
        # disposable fixture, never a live owner's container or Darling prefix.
        with tempfile.TemporaryDirectory(prefix='display-signal-qualification-',dir='/tmp') as directory:
            root = Path(directory)
            command = [sys.executable, str(Path(wrapper.__file__).resolve()), 'trace', str(root)]
            docker = None
            cidfile = root/'container-id'
            if not os.access('/sys/kernel/tracing/instances', os.W_OK):
                # The staged hook's PATH shim supports owner-container exec only.
                # Resolve the installed client explicitly for this isolated fixture;
                # --pull=never and --network=none keep qualification self-contained.
                docker = next((str(p) for p in (Path('/usr/bin/docker'), Path('/usr/local/bin/docker'))
                               if p.is_file() and os.access(p, os.X_OK)), None)
                self.assertIsNotNone(docker, 'writable tracefs or installed Docker is required')
                command = [docker, 'run', '--rm', '--pull=never', '--network=none',
                    '--privileged', '--pid=host', '--cidfile', str(cidfile),
                    '--mount', 'type=bind,src=/sys/kernel/tracing,dst=/sys/kernel/tracing',
                    '--mount', f'type=bind,src={root},dst={root}',
                    '--mount', f'type=bind,src={Path(wrapper.__file__).resolve()},dst=/fixture/tools/observer.py,readonly',
                    os.environ.get('XSIM_SIGNAL_TEST_IMAGE', 'xsim-native-builder:24.04'),
                    'python3', '/fixture/tools/observer.py', 'trace', str(root)]
            trace = subprocess.Popen(command, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True)
            rows = root/'signals.jsonl'
            reader = threading.Thread(target=wrapper.trace_reader, args=(trace, rows))
            reader.start()
            fixture = None
            try:
                end = time.monotonic()+30
                while not (root/'signal-trace-ready').exists():
                    if trace.poll() is not None or time.monotonic()>end:
                        self.fail('trace readiness failed: ' + (trace.stderr.read() if trace.poll() is not None else 'timeout'))
                    time.sleep(.05)
                fixture = subprocess.Popen([sys.executable, '-c',
                    'import ctypes,os,resource,signal,time; resource.setrlimit(resource.RLIMIT_CORE,(0,0)); '
                    'signal.signal(signal.SIGRTMIN+1,lambda *a:os.write(1,b"rt\\n")); '
                    'signal.signal(signal.SIGTRAP,lambda *a:ctypes.string_at(0)); '
                    'os.write(1,b"ready\\n"); time.sleep(20)'], stdout=subprocess.PIPE, text=True)
                self.assertEqual(fixture.stdout.readline().strip(), 'ready')
                os.kill(fixture.pid, signal.SIGRTMIN+1)
                self.assertEqual(fixture.stdout.readline().strip(), 'rt')
                os.kill(fixture.pid, signal.SIGTRAP)
                self.assertEqual(fixture.wait(timeout=5), -signal.SIGSEGV)
                end = time.monotonic()+5
                while time.monotonic()<end:
                    data = [json.loads(s) for s in rows.read_text().splitlines()] if rows.exists() else []
                    own = [r for r in data if r['target_pid']==fixture.pid and r['si_pid']==os.getpid()]
                    faults = [r for r in data if r['target_pid']==fixture.pid
                              and r['si_pid']==fixture.pid and r['signal']==signal.SIGSEGV]
                    if {r['signal'] for r in own} >= {signal.SIGRTMIN+1, signal.SIGTRAP} and faults:
                        break
                    time.sleep(.1)
                self.assertGreaterEqual({r['signal'] for r in own}, {signal.SIGRTMIN+1, signal.SIGTRAP})
                self.assertTrue(faults, 'actual null-dereference fault must reach the tracer')
                self.assertTrue(all(r['si_uid']==os.getuid() and r['cmdline'] for r in own))
            finally:
                if fixture is not None and fixture.poll() is None:
                    fixture.kill(); fixture.wait()
                (root/'signal-trace-stop').touch()
                try:
                    trace.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    if docker and cidfile.exists():
                        subprocess.run([docker, 'kill', cidfile.read_text().strip()],
                                       capture_output=True, timeout=10, check=True)
                    trace.kill()
                    trace.wait(timeout=10)
                    raise
                finally:
                    reader.join(timeout=10)
                    trace.stdout.close()
                    errors = trace.stderr.read()
                    trace.stderr.close()
                    if fixture is not None:
                        fixture.stdout.close()
            self.assertEqual(trace.returncode, 0, errors)


if __name__ == '__main__':
    unittest.main()
