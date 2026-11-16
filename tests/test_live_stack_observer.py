"""Qualify the exact attach observer through ordinary signals, int3 and fault."""
import hashlib
import json
import os
import signal
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix, observer_path, signal_status


class LiveStackObserverTests(unittest.TestCase):
    def test_attach_signals_fault_all_threads_and_detach(self):
        self.qualify(False)

    def test_attach_signals_abort_all_threads_and_detach(self):
        self.qualify(True)

    def test_attach_signals_illegal_instruction_all_threads_and_detach(self):
        self.qualify(False, illegal=True)

    def qualify(self, abort, illegal=False):
        root = Path(__file__).resolve().parents[1]
        base = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', root / '.cache/large')).resolve()
        saved = Path(tempfile.mkdtemp(prefix='live-stack-', dir=base))
        source, binary, ready, go, output = [saved / name for name in
                                           ('fixture.c', 'fixture', 'ready', 'go', 'snapshot.json')]
        source.write_text(r'''
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int s) { handled++; }
static void *worker(void *p) { for (;;) pause(); return p; }
__attribute__((noinline)) void fault(void) { *(volatile int *)0 = 1; }
int main(int argc, char **argv) {
 prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
 setbuf(stdout, NULL); signal(SIGRTMIN+1, handler); signal(SIGTRAP, handler);
 pthread_t t; pthread_create(&t, 0, worker, 0);
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK)) usleep(10000);
 raise(SIGRTMIN+1); __asm__ volatile("int3");
 printf("handled=%d\n",handled); fault();
}
'''.replace('*(volatile int *)0 = 1;', 'raise(SIGABRT);' if abort else '__asm__ volatile("ud2");' if illegal else '*(volatile int *)0 = 1;'))
        build = ['gcc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer',
                 '-o', str(binary), str(source)]
        compiled = subprocess.run(build, capture_output=True, text=True, timeout=20)
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        prefix = observer_prefix()
        with (saved / 'fixture.stdout').open('w') as out, (saved / 'fixture.stderr').open('w') as err:
            process = subprocess.Popen(prefix + [str(binary), str(ready), str(go)], stdout=out, stderr=err)
        try:
            until = time.monotonic() + 8
            while not ready.exists() and time.monotonic() < until:
                time.sleep(.02)
            self.assertTrue(ready.exists())
            pid = ready.read_text().strip()
            start = subprocess.check_output(prefix + ['python3', '-c',
                "from pathlib import Path;s=Path('/proc/%s/stat').read_text();print(s[s.rindex(')')+2:].split()[19])" % pid], text=True).strip()
            config = dict(starttime=start, output=str(output), fixture_go=str(go), await_fault=not abort, await_abort=abort, ready=str(saved/'observer-ready'))
            observe = observer_prefix(environment={'XSIM_STACK_CONFIG': json.dumps(config)}) + [
                'gdb', '-q', '-nx', '-batch', '-p', pid, '-x', observer_path('tools/live_stack_observer.py')]
            tick = time.monotonic()
            result = subprocess.run(observe, capture_output=True, text=True, timeout=25)
            (saved / 'gdb.stdout').write_text(result.stdout)
            (saved / 'gdb.stderr').write_text(result.stderr)
            record = dict(command=observe, exit_code=result.returncode,
                          elapsed_seconds=time.monotonic()-tick,
                          build=dict(command=build, exit_code=compiled.returncode,
                                     stdout=compiled.stdout, stderr=compiled.stderr),
                          observer_sha256=hashlib.sha256((root/'tools/live_stack_observer.py').read_bytes()).hexdigest())
            (saved / 'record.json').write_text(json.dumps(record, indent=2) + '\n')
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshot = json.loads(output.read_text())
            self.assertEqual(snapshot['outcome'], 'captured', snapshot)
            self.assertTrue((saved/'observer-ready').exists())
            self.assertEqual(snapshot['signals'], [5, 6 if abort else 4 if illegal else 11])
            if not abort and not illegal: self.assertEqual(snapshot['fault_address'], 0)
            if illegal: self.assertEqual(snapshot['fault_address'], snapshot['fault_pc'])
            self.assertGreater(snapshot['fault_pc'], 0)
            self.assertEqual(len(bytes.fromhex(snapshot['instruction_hex'])), 32)
            self.assertIn('si_addr', snapshot['siginfo'])
            self.assertGreaterEqual(len(snapshot['threads']), 2)
            self.assertTrue(all(row['register_values'] and row['frames'] for row in snapshot['threads']))
            self.assertTrue(any('fault' in row['backtrace'] for row in snapshot['threads']))
            self.assertIn('detached', snapshot['detach'].lower())
            process.wait(timeout=5)
            self.assertEqual(process.returncode, signal_status(signal.SIGABRT if abort else signal.SIGILL if illegal else signal.SIGSEGV))
            self.assertIn('handled=2', (saved/'fixture.stdout').read_text())
            (saved/'qualification.json').write_text(json.dumps(dict(passed=True, **record), indent=2)+'\n')
            print('STACK_QUALIFICATION ' + str(saved), flush=True)
        finally:
            if process.poll() is None:
                if ready.exists():
                    subprocess.run(prefix + ['kill', '-KILL', ready.read_text().strip()], capture_output=True, timeout=5)
                process.wait(timeout=5)
