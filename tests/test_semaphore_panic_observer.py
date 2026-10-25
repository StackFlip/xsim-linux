"""Qualify the exact owned-server injection observer before any attach."""
from pathlib import Path
import json
import os
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix

ROOT = Path(__file__).resolve().parents[1]


class SemaphorePanicObserverTests(unittest.TestCase):
    def test_ordinary_signal_trap_injection_and_fault(self):
        prefix = observer_prefix('xsim-native-aux')
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as directory:
            work = Path(directory).resolve()
            observer = work / 'observer.gdb'
            observer.write_bytes((ROOT / 'native/darlingserver/semaphore-panic-inject.gdb').read_bytes())
            source, binary, ready, go = [work / name for name in ('fixture.c', 'fixture', 'ready', 'go')]
            source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static void ordinary(int sig) {(void)sig; puts("ordinary");}
struct semaphore {void *port;};
__attribute__((noinline)) int semaphore_convert_wait_result(int wait_result, struct semaphore *semaphore) {
    (void)semaphore;
    printf("controlled_result=%d\n", wait_result); return wait_result;
}
int main(int argc, char **argv) {
    (void)argc; setbuf(stdout,NULL); prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
    signal(SIGRTMIN+1,ordinary); FILE *f=fopen(argv[1],"w");
    fprintf(f,"%d",getpid()); fclose(f);
    while(access(argv[2],F_OK))usleep(1000);
    raise(SIGRTMIN+1); __asm__ volatile("int3"); puts("survived-trap");
    struct semaphore internal = {0}; semaphore_convert_wait_result(0, &internal);
    struct semaphore sem = {(void *)1};
    semaphore_convert_wait_result(0, &sem); *(volatile int *)0=1; return 0;
}
''')
            subprocess.run(['gcc', '-static', '-g', '-O0', str(source), '-o', str(binary)], check=True)
            target = subprocess.Popen([*prefix, str(binary), str(ready), str(go)],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 5
                # The ready path exists briefly before stdio flushes its PID.
                pid = ''
                while time.monotonic() < deadline:
                    if ready.exists():
                        pid = ready.read_text().strip()
                    if pid.isdecimal() and int(pid) > 0:
                        break
                    time.sleep(.01)
                self.assertTrue(pid.isdecimal() and int(pid) > 0, 'fixture did not publish a PID')
                debug_prefix = observer_prefix('xsim-native-aux', {'XSIM_SEMAPHORE_INJECT_GO': str(go)})
                environment = dict(os.environ, XSIM_SEMAPHORE_INJECT_GO=str(go))
                result = subprocess.run([*debug_prefix, 'gdb', '-nx', '-q', '-batch', '-p', pid,
                    '-x', str(observer)],
                    env=environment, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('received signal SIGSEGV', result.stdout, result.stderr)
                self.assertIn('XSIM_SEMAPHORE_CONTROLLED_INJECTION after=-1', result.stdout)
                out, err = target.communicate(timeout=5)
                self.assertIn('ordinary', out, err)
                self.assertIn('survived-trap', out, err)
                self.assertIn('controlled_result=-1', out, err)
                self.assertIn('controlled_result=0', out, err)
                if destination := os.environ.get('XSIM_SEMAPHORE_OBSERVER_EVIDENCE'):
                    evidence = Path(destination)
                    evidence.mkdir(parents=True, exist_ok=False)
                    for path in (source, observer, binary):
                        (evidence / path.name).write_bytes(path.read_bytes())
                    (evidence / 'result.json').write_text(json.dumps(dict(
                        debugger_exit_code=result.returncode, debugger_stdout=result.stdout,
                        debugger_stderr=result.stderr, target_stdout=out, target_stderr=err,
                        target_exit_code=target.returncode), indent=2) + '\n')
            finally:
                if target.poll() is None:
                    if prefix and ready.exists():
                        subprocess.run([*prefix, 'kill', '-KILL', ready.read_text()], capture_output=True)
                    target.kill()
                    target.communicate()
                target.stdout.close()
                target.stderr.close()
