"""Qualify caller capture through ordinary signals, a fault and normal exit."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int signal) { handled++; }
__attribute__((noinline)) void fixture_exit_entry(int status) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) static void caller(int status) { fixture_exit_entry(status); }
int main(int argc, char **argv) {
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN+1, handler);
    FILE *ready = fopen(argv[1], "w"); fprintf(ready, "%d", getpid()); fclose(ready);
    while (access(argv[2], F_OK)) usleep(10000);
    raise(SIGRTMIN+1); raise(SIGRTMIN+1);
    printf("handled=%d\n", handled); fflush(stdout);
    __asm__ volatile("int3");
    puts("survived-int3"); fflush(stdout);
    caller(argc > 3 ? 0 : -7);
    if (argc > 3) return 0;
    __asm__ volatile("mov $-1, %%rax; movl $1, 0" ::: "rax", "memory");
    return 1;
}
'''


class OriginalExitObserverTests(unittest.TestCase):
    def test_signed_status_caller_fault_and_normal_exit(self):
        from tools.observe_logger_reader import render_script
        self.assertIsNotNone(shutil.which('gcc'))
        prefix = [] if shutil.which('gdb') else ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='exit-observer-test-') as tmp:
            directory = Path(tmp).resolve()
            source, binary, observer = [directory / name for name in ('signals.c', 'signals', 'observe.gdb')]
            source.write_text(SOURCE)
            compiled = subprocess.run(['gcc', '-static', '-g', '-O0', '-fno-omit-frame-pointer',
                                       '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            target = dict(original_path=str(binary), original_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                          text_vm=0, text_file_offset=0, fat_offset=0)
            render_script(observer, {'exit_entry': [['sym', 'fixture_exit_entry'], ['exit-caller']]}, {}, target)
            for normal in (False, True):
                with self.subTest(normal_exit=normal):
                    ready, go = directory / ('ready-' + str(normal)), directory / ('go-' + str(normal))
                    command = prefix + [str(binary), str(ready), str(go)] + (['normal'] if normal else [])
                    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    try:
                        deadline = time.monotonic() + 10
                        while not ready.exists() and time.monotonic() < deadline:
                            time.sleep(.01)
                        self.assertTrue(ready.exists())
                        observed = subprocess.run(prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                            '-ex', 'shell touch ' + str(go), '-x', str(observer)],
                            capture_output=True, text=True, timeout=30)
                        output, error = process.communicate(timeout=10)
                        self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
                        records = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT '))
                                   for line in observed.stdout.splitlines() if line.startswith('XSIM_LOGGER_RESULT ')]
                        self.assertEqual(len(records), 1, observed.stdout)
                        record = records[0]
                        self.assertNotIn('arm_errors', record)
                        self.assertEqual(len(record['sites']), 1)
                        site = record['sites'][0]
                        self.assertNotIn('capture_error_exit-caller', site)
                        caller = site['exit_caller']
                        self.assertEqual(caller['status'], 0 if normal else -7)
                        self.assertEqual(caller['return_address_location'], site['registers']['rsp'])
                        self.assertGreater(caller['return_pc'], 0)
                        self.assertEqual(len(bytes.fromhex(caller['caller_bytes'])), 48)
                        self.assertIn(str(binary), caller['maps'])
                        self.assertGreater(caller['frame_chain'][0]['pc'], 0)
                        if normal:
                            self.assertEqual(record['reason'], 'process-exited-without-fault')
                            self.assertEqual(record['inferior_exit']['exit_code'], 0)
                            self.assertEqual(process.returncode, 0)
                        else:
                            self.assertEqual(record['outcome'], 'fault-observed')
                            self.assertEqual(record['signal'], 'SIGSEGV')
                            self.assertIn('detached', record['detach'].lower())
                        self.assertIn('handled=2', output)
                        self.assertIn('survived-int3', output)
                    finally:
                        if process.poll() is None:
                            process.kill()
                            process.communicate()
