"""Rule-10 fixture for tools/sample_thread_nice.py.

A synthetic host program raises nice in one thread, creates a child thread
from it, takes SIGRTMIN+1 and a breakpoint trap, writes a 184-byte record
naming a donor thread, then faults. The sampler must report the inherited
nice, the record and the donor, and must not change how the program ends.
With XSIM_OBSERVER_TEST_CONTAINER set, the same fixture also runs inside
that container.
"""
import contextlib
import io
import json
import os
from pathlib import Path
import signal
import select
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from tools import sample_thread_nice

ROOT = Path(__file__).resolve().parents[1]
SAMPLER = ROOT / 'tools/sample_thread_nice.py'
PROGRAM = r'''
import ctypes,os,signal,struct,sys,threading,time
libc=ctypes.CDLL(None,use_errno=True)
libc.prctl(0x59616d61,ctypes.c_ulong(-1),0,0,0)  # PR_SET_PTRACER_ANY for a sibling reader
record=ctypes.create_string_buffer(184)
seen=[]
signal.signal(signal.SIGRTMIN+1,lambda n,f:seen.append(n))
signal.signal(signal.SIGTRAP,lambda n,f:seen.append(n))
tids={}
RAISED=min(os.getpriority(os.PRIO_PROCESS,0)+3,19)
go=threading.Event();done=threading.Event()
def child():
    tids['child']=threading.get_native_id();done.wait()
def raiser():
    tids['raiser']=threading.get_native_id()
    os.setpriority(os.PRIO_PROCESS,tids['raiser'],RAISED)
    time.sleep(0.3)
    t=threading.Thread(target=child);t.start();go.set();done.wait();t.join()
r=threading.Thread(target=raiser);r.start()
if not go.wait(10):os._exit(3)
print('%d %d %d %d %d'%(ctypes.addressof(record),tids['raiser'],tids['child'],RAISED-3,RAISED),flush=True)
time.sleep(2.0)
os.kill(os.getpid(),signal.SIGRTMIN+1);os.kill(os.getpid(),signal.SIGTRAP)
image=bytearray(184);struct.pack_into('<IIQii',image,0,0x31637973,2,1,8,45);struct.pack_into('<I',image,60,tids['raiser'])
ctypes.memmove(record,bytes(image),184)
time.sleep(1.5)
assert seen==[signal.SIGRTMIN+1,signal.SIGTRAP],seen
done.set();r.join()
ctypes.string_at(0)
'''


def run_fixture(prefix, program, sampler):
    child = subprocess.Popen(prefix + ['python3', '-B', '-c', program], stdout=subprocess.PIPE, text=True)
    try:
        address, raiser, worker, base, raised = (int(x) for x in child.stdout.readline().split())
        if prefix:
            # docker exec: find the program's PID in the container by its raiser thread
            found = subprocess.run(prefix + ['sh', '-c', 'ls -d /proc/[0-9]*/task/%d' % raiser],
                                   capture_output=True, text=True, check=True).stdout.split('/')
            pid = int(found[2])
        else:
            pid = child.pid
        start = subprocess.run(prefix + ['cat', '/proc/%d/stat' % pid], capture_output=True, text=True,
                               check=True).stdout
        start = start[start.rindex(')') + 2:].split()[19]
        sampled = subprocess.run(prefix + ['python3', '-B', '-c', sampler, str(pid), start, '10', '0.005',
                                           hex(address)], capture_output=True, text=True, timeout=30)
        code = child.wait(timeout=30)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        child.stdout.close()
    events = [json.loads(line) for line in sampled.stdout.splitlines()]
    return code, sampled, events, raiser, worker, base, raised


class SampleThreadNiceTest(unittest.TestCase):
    def check_read_race(self, deny=False, before_zombie=False):
        # Keep the ordinary signals, donor capture and real fault. Only replace
        # the fixture's timed transitions with commands from the reader.
        program = PROGRAM.replace('time.sleep(2.0)', 'sys.stdin.readline()').replace(
            'ctypes.memmove(record,bytes(image),184)',
            "ctypes.memmove(record,bytes(image),184);print('changed',flush=True)").replace(
            'time.sleep(1.5)', """
if sys.stdin.readline().strip()=='deny':
    assert libc.prctl(4,0,0,0,0)==0  # PR_SET_DUMPABLE, a real live permission loss
    print('denied',flush=True)
    sys.stdin.readline()
""")
        child = subprocess.Popen(['python3', '-B', '-c', program], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            address, raiser, worker, base, raised = map(int, child.stdout.readline().split())
            proc = '/proc/%d/stat' % child.pid
            start = sample_thread_nice.stat_fields(proc)[19]
            real_read = sample_thread_nice.read_record
            real_stat = sample_thread_nice.stat_fields
            reads = 0

            def command(text, reply=None):
                child.stdin.write(text + '\n')
                child.stdin.flush()
                if reply:
                    self.assertTrue(select.select([child.stdout], [], [], 10)[0], reply)
                    self.assertEqual(child.stdout.readline().strip(), reply)

            def read_record(pid, address, size):
                nonlocal reads
                reads += 1
                if reads == 2:
                    command('change', 'changed')
                elif reads == 3:
                    if deny:
                        command('deny', 'denied')
                    else:
                        # A pidfd waits for the real fault without reaping the
                        # child, keeping /proc/PID/mem available to fail itself.
                        fd = os.pidfd_open(child.pid)
                        try:
                            command('fault')
                            self.assertTrue(select.select([fd], [], [], 10)[0])
                            os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
                        finally:
                            os.close(fd)
                        self.assertEqual(real_stat(proc)[0], 'Z')
                return real_read(pid, address, size)

            def stat_fields(path):
                fields = real_stat(path)
                if before_zombie and path == proc and fields[0] == 'Z':
                    # Recorded Linux teardown can still show R with PF_EXITING
                    # set and mem already inaccessible. Replay that state too.
                    self.assertTrue(int(fields[6]) & 4)
                    fields[0] = 'R'
                return fields

            output = io.StringIO()
            with patch.object(sample_thread_nice, 'read_record', read_record), \
                    patch.object(sample_thread_nice, 'stat_fields', stat_fields), \
                    contextlib.redirect_stdout(output):
                result = sample_thread_nice.main(['sampler', str(child.pid), start,
                                                  '2' if deny else '10', '0.005', hex(address)])
            events = [json.loads(line) for line in output.getvalue().splitlines()]
            self.assertEqual(result, 0, events)
            self.assertGreaterEqual(reads, 3)
            self.assertEqual(events[0]['process']['starttime'], start)
            self.assertEqual(events[-1]['reason'], 'deadline' if deny else 'exit')
            records = [e for e in events if e['kind'] == 'record']
            self.assertEqual(len(records), 3 if deny else 2, records)
            self.assertEqual(records[0]['bytes'], '00' * 184)
            self.assertTrue(records[1]['bytes'].startswith('7379633102000000'))
            self.assertEqual(records[1]['donor']['nice'], raised)
            if deny:
                self.assertIn('Permission denied', records[2]['error'])
                self.assertNotIn(real_stat(proc)[0], 'ZX')
                command('fault')
            self.assertEqual(child.wait(timeout=10), -signal.SIGSEGV)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdin.close()
            child.stdout.close()
            child.stderr.close()

    def test_exit_during_record_read(self):
        for before_zombie in (False, True):
            with self.subTest(before_zombie=before_zombie):
                self.check_read_race(before_zombie=before_zombie)

    def test_live_permission_error(self):
        self.check_read_race(deny=True)

    def test_wrong_start_time(self):
        start = sample_thread_nice.stat_fields('/proc/%d/stat' % os.getpid())[19]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = sample_thread_nice.main(['sampler', str(os.getpid()),
                                              str(int(start) + 1), '1', '0.005'])
        events = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(result, 2)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['reason'], 'identity')
        self.assertEqual(events[0]['process']['starttime'], start)

    def check(self, prefix):
        code, sampled, events, raiser, worker, base, raised = run_fixture(prefix, PROGRAM, SAMPLER.read_text())
        self.assertEqual(sampled.returncode, 0, sampled.stderr)
        # docker exec reports a signal death as 128 + signal
        self.assertIn(code, (-signal.SIGSEGV, 128 + signal.SIGSEGV))
        kinds = [e['kind'] for e in events]
        self.assertEqual(kinds[0], 'start')
        self.assertEqual(events[-1], dict(events[-1], kind='end', reason='exit'))
        self.assertEqual(len(events[0]['process']['rlimit_nice']), 2)
        new = {e['tid']: e for e in events if e['kind'] == 'new'}
        # The raiser was seen at the process nice and then raised itself, or
        # first seen already raised (the fixture inherits the host's nice).
        changes = [(e['old'], e['new']) for e in events if e['kind'] == 'nice' and e['tid'] == raiser]
        self.assertTrue(new[raiser]['nice'] == raised or changes == [(base, raised)], (new[raiser], changes))
        self.assertEqual(events[0]['process']['nice'], base)
        # A thread created by the raiser starts at the raiser's nice.
        self.assertEqual(new[worker]['nice'], raised)
        self.assertGreater(new[worker]['start_ticks'], 0)
        records = [e for e in events if e['kind'] == 'record']
        self.assertEqual(len(records), 2, records)
        self.assertEqual(records[0]['bytes'], '00' * 184)
        self.assertIsNone(records[0]['donor'])
        self.assertTrue(records[1]['bytes'].startswith('7379633102000000'))
        self.assertEqual(records[1]['donor']['nice'], raised)
        self.assertIn('record+1s', [e['reason'] for e in events if e['kind'] == 'table'])

    def test_host(self):
        self.check([])

    @unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER'), 'no container named')
    def test_container(self):
        self.check(['docker', 'exec', '-i', '--user', 'root', os.environ['XSIM_OBSERVER_TEST_CONTAINER']])


if __name__ == '__main__':
    unittest.main()
