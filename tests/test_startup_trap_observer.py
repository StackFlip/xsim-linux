"""Qualify natural trap delivery before observing an original startup trap."""
import json
import hashlib
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int signal) { handled++; }
__attribute__((noinline)) void fixture_exit_entry(int status) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) static void fault(void) { __asm__ volatile("movl $1, 0" ::: "memory"); }
int main(int argc, char **argv) {
    struct rlimit no_core={0,0}; setrlimit(RLIMIT_CORE,&no_core);
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN+1, handler);
    if (strcmp(argv[3], "unhandled")) signal(SIGTRAP, handler);
    FILE *ready=fopen(argv[1],"w"); fprintf(ready,"%d",getpid()); fclose(ready);
    while (access(argv[2],F_OK)) usleep(10000);
    raise(SIGRTMIN+1); raise(SIGRTMIN+1);
    printf("before-trap handled=%d\n",handled); fflush(stdout);
    __asm__ volatile("int3");
    printf("after-trap handled=%d\n",handled); fflush(stdout);
    fixture_exit_entry(78);
    if (!strcmp(argv[3],"handled-stall")) while (1) pause();
    fault();
}
'''


def stop_fixture(process, ready, binary, prefix):
    if prefix and ready.exists():
        # Killing docker exec does not kill its container child. Verify the
        # unique fixture image and stable starttime inside the owned container.
        script = """import pathlib,sys,os,signal
p=pathlib.Path('/proc')/sys.argv[1]
try:
 s=(p/'stat').read_text();start=s[s.rindex(')')+2:].split()[19]
 args=(p/'cmdline').read_bytes().split(b'\\0')
 if args and args[0].decode()==sys.argv[2]:
  again=(p/'stat').read_text();assert again[again.rindex(')')+2:].split()[19]==start
  os.kill(int(sys.argv[1]),signal.SIGKILL)
except OSError:pass
"""
        stopped = subprocess.run(prefix + ['python3', '-c', script, ready.read_text(), str(binary)],
            capture_output=True, text=True, timeout=10)
        if stopped.returncode:
            raise RuntimeError(stopped.stderr)
    elif process.poll() is None:
        process.kill()


class StartupTrapObserverTests(unittest.TestCase):
    def test_handled_trap_reaches_fault_unhandled_trap_exits_and_bound_detaches(self):
        self.assertIsNotNone(shutil.which('gcc'))
        prefix = [] if shutil.which('gdb') else ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='startup-trap-fixture-') as temporary:
            directory = Path(temporary).resolve()
            source, binary = directory / 'signals.c', directory / 'signals'
            observer = directory / 'observe.gdb'
            shutil.copyfile(ROOT / 'tools/bootstrap_startup_trap_observer.gdb', observer)
            source.write_text(SOURCE)
            compiled = subprocess.run(['gcc', '-static', '-g', '-O0', '-fno-omit-frame-pointer',
                '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            symbols = subprocess.run(['nm', str(binary)], capture_output=True, text=True, check=True)
            exit_vm = int(next(line.split()[0] for line in symbols.stdout.splitlines()
                               if line.endswith(' fixture_exit_entry')), 16)
            for trace_exit in (False, True, 'mapped'):
                if trace_exit:
                    from tools.observe_logger_reader import render_script
                    target = dict(original_path=str(binary), original_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                                  text_vm=0, text_file_offset=0, fat_offset=0, preserve_sigtrap=True)
                    site = ['sym', 'fixture_exit_entry']
                    if trace_exit == 'mapped':
                        target['checked_mapped_images'] = {str(binary): dict(
                            sha256=target['original_sha256'], aliases=[str(binary)])}
                        site = ['image', str(binary), exit_vm, 0x400000, 0]
                    render_script(observer, {'exit_entry': [site, ['exit-caller']]}, {}, target)
                else:
                    shutil.copyfile(ROOT / 'tools/bootstrap_startup_trap_observer.gdb', observer)
                marker = 'XSIM_LOGGER_RESULT ' if trace_exit else 'XSIM_FAULT_RESULT '
                for mode in ('handled-fault', 'unhandled', 'handled-stall'):
                    with self.subTest(mode=mode, trace_exit=trace_exit):
                        ready, go = directory / (mode + str(trace_exit) + '.ready'), directory / (mode + str(trace_exit) + '.go')
                        process = subprocess.Popen(prefix + [str(binary), str(ready), str(go), mode],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                        try:
                            deadline = time.monotonic() + 10
                            while not ready.exists() and time.monotonic() < deadline:
                                time.sleep(.01)
                            self.assertTrue(ready.exists())
                            timeout = ['timeout', '--signal=INT', '--kill-after=5', '1'] if mode == 'handled-stall' else []
                            command = prefix + timeout + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                                '-ex', 'shell touch ' + str(go), '-x', str(observer)]
                            observed = subprocess.run(command, capture_output=True, text=True, timeout=20)
                            self.assertEqual(observed.returncode, 124 if timeout else 0, observed.stdout + observed.stderr)
                            rows = [json.loads(line.removeprefix(marker))
                                for line in observed.stdout.splitlines() if line.startswith(marker)]
                            self.assertEqual(len(rows), 1, observed.stdout + observed.stderr)
                            result = rows[0]
                            self.assertTrue(result['preserves_sigtrap'])
                            self.assertEqual(result['armed_breakpoint_count'], 1 if trace_exit else 0,
                                             observed.stdout + observed.stderr)
                            if trace_exit == 'mapped':
                                validation = result['mapped_site_validations']['exit_entry']
                                self.assertEqual(validation['sha256'], target['original_sha256'])
                                self.assertEqual(len(validation['instruction_bytes']), 32)
                            self.assertEqual(len(result['trap_observations']), 1, observed.stdout + observed.stderr)
                            if trace_exit:
                                self.assertEqual(len(result['sites']), 0 if mode == 'unhandled' else 1)
                                if mode != 'unhandled':self.assertEqual(result['sites'][0]['exit_caller']['status'], 78)
                            trap = result['trap_observations'][0]
                            self.assertEqual(trap['signal'], 'SIGTRAP')
                            self.assertGreater(trap['rip'], 0)
                            self.assertIn(str(binary), trap['maps'])
                            self.assertTrue(trap['final_frame_chains'])
                            if mode == 'handled-stall':
                                self.assertEqual(result['outcome'], 'stall-observed')
                                self.assertIn('detached', result['detach'].lower())
                                self.assertIsNone(process.poll(), 'observer killed a bounded live fixture')
                                stop_fixture(process, ready, binary, prefix)
                            output, error = process.communicate(timeout=10)
                            self.assertIn('before-trap handled=2', output)
                            if mode == 'handled-fault':
                                self.assertEqual(result['outcome'], 'fault-observed')
                                self.assertEqual(result['signal'], 'SIGSEGV')
                                self.assertEqual(result['signal_delivery_on_detach'], 'SIGSEGV')
                                self.assertIn('detached', result['detach'].lower())
                                self.assertIn('after-trap handled=3', output)
                                self.assertEqual(process.returncode, 128 + signal.SIGSEGV if prefix else -signal.SIGSEGV)
                            elif mode == 'unhandled':
                                self.assertEqual(result['outcome'], 'trap-exit-observed')
                                self.assertIn('inferior_exit', result)
                                self.assertNotIn('after-trap', output)
                                self.assertEqual(process.returncode, 128 + signal.SIGTRAP if prefix else -signal.SIGTRAP)
                        finally:
                            stop_fixture(process, ready, binary, prefix)
                            process.communicate()
