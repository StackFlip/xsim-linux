"""Exercise the actual fault observer against Linux signals, without Apple code."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BackboarddObserverTests(unittest.TestCase):
    def test_realtime_and_int3_reach_null_fault_and_detach(self):
        self.assertIsNotNone(shutil.which('gcc'), 'gcc is required for observer regression')
        # The owned container supplies GDB when the Linux host has none. The
        # statically linked fixture remains an ordinary Linux program in both.
        prefix = [] if shutil.which('gdb') else ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='observer-test-') as tmp:
            directory = Path(tmp).resolve()
            source = directory / 'signals.c'
            binary = directory / 'signals'
            ready = directory / 'ready'
            go = directory / 'go'
            observer = directory / 'observe.gdb'
            shutil.copyfile(ROOT / 'tools/bootstrap_backboardd_observer.gdb.in', observer)
            source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int signal) { handled++; }
__attribute__((noinline)) static void null_fault(void) { *(volatile int *)0 = 1; }
int main(int argc, char **argv) {
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN+1, handler);
    FILE *ready = fopen(argv[1], "w"); fprintf(ready, "%d", getpid()); fclose(ready);
    while (access(argv[2], F_OK)) usleep(10000);
    raise(SIGRTMIN+1); raise(SIGRTMIN+1);
    printf("handled=%d\n", handled); fflush(stdout);
    __asm__ volatile("int3");
    puts("survived-int3"); fflush(stdout);
    null_fault();
}
''')
            compiled = subprocess.run(['gcc', '-g', '-O0', '-static', '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            process = subprocess.Popen(prefix + [str(binary), str(ready), str(go)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists(), 'fixture never became ready')
                observed = subprocess.run(prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(), '-ex', 'shell touch ' + str(go), '-x', str(observer)], capture_output=True, text=True, timeout=20)
                output, error = process.communicate(timeout=10)
                if os.environ.get('XSIM_OBSERVER_TEST_TRACE'):
                    print(observed.stdout + observed.stderr + output + error)
                self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
                records = [json.loads(line.removeprefix('XSIM_FAULT_RESULT ')) for line in observed.stdout.splitlines() if line.startswith('XSIM_FAULT_RESULT ')]
                self.assertEqual(len(records), 1, observed.stdout)
                self.assertEqual(records[0]['outcome'], 'fault-observed', observed.stdout)
                self.assertEqual(records[0]['signal'], 'SIGSEGV')
                self.assertGreater(records[0]['rip'], 0)
                self.assertIn('si_addr = 0x0', observed.stdout)
                self.assertIn('si_code = 1', observed.stdout)
                self.assertIn('#0', observed.stdout)
                self.assertIn('null_fault', observed.stdout)
                self.assertIn('detached', records[0]['detach'].lower())
                self.assertIn('handled=2', output)
                self.assertIn('survived-int3', output)
                self.assertNotIn('terminated with signal SIGTRAP', observed.stdout)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()


if __name__ == '__main__':
    unittest.main()
