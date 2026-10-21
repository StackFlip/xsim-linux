"""Qualify natural trap delivery before observing an original startup trap."""
import json
import hashlib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix

ROOT = Path(__file__).resolve().parents[1]
# SIGALRM ends every fixture this long after it starts. It exceeds the test's
# own waits (ready 10 s, gdb 20 s, stop 10 s, exit 10 s), so only a fixture
# whose stop failed lives long enough to reach it.
FIXTURE_LIFETIME = 60
SOURCE = '#define FIXTURE_LIFETIME %d\n' % FIXTURE_LIFETIME + r'''
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <pthread.h>
#include <stdatomic.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static atomic_int exited_threads;
static void *leaf(void *argument) { atomic_fetch_add(&exited_threads,1); return 0; }
static void *churn(void *argument) {
    while (1) { pthread_t child; if (!pthread_create(&child,0,leaf,0)) pthread_join(child,0); }
    return 0;
}
static void handler(int signal) { handled++; }
__attribute__((noinline)) void fixture_exit_entry(int status) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) static void fault(void) { __asm__ volatile("movl $1, 0" ::: "memory"); }
int main(int argc, char **argv) {
    alarm(argc > 4 ? atoi(argv[4]) : FIXTURE_LIFETIME);
    struct rlimit no_core={0,0}; setrlimit(RLIMIT_CORE,&no_core);
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN+1, handler);
    if (strncmp(argv[3], "unhandled", 9)) signal(SIGTRAP, handler);
    FILE *ready=fopen(argv[1],"w"); fprintf(ready,"%d",getpid()); fclose(ready);
    while (access(argv[2],F_OK)) usleep(10000);
    if (strstr(argv[3],"churn")) {
        pthread_t worker;
        for (int i=0;i<4;i++) pthread_create(&worker,0,churn,0);
        usleep(500000);
        printf("concurrent-thread-exits=%d\n",atomic_load(&exited_threads)); fflush(stdout);
    }
    raise(SIGRTMIN+1); raise(SIGRTMIN+1);
    printf("before-trap handled=%d\n",handled); fflush(stdout);
    __asm__ volatile("int3");
    printf("after-trap handled=%d\n",handled); fflush(stdout);
    fixture_exit_entry(78);
    if (strstr(argv[3],"handled-stall")) while (1) pause();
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
        self.qualify((False, True, 'mapped'), ('handled-fault', 'unhandled', 'handled-stall'))

    def test_selected_thread_observer_survives_concurrent_thread_exit(self):
        self.qualify(('selected',), ('handled-fault-churn', 'unhandled-churn', 'handled-stall-churn'))

    def test_selected_thread_observer_detaches_after_requested_site(self):
        self.qualify(('complete',), ('handled-fault-churn',))

    def test_detached_stall_fixtures_expire_when_never_stopped(self):
        self.qualify((False,), ('handled-stall',), expire_after=12)
        self.qualify(('selected',), ('handled-stall-churn',), expire_after=12)

    def qualify(self, trace_modes, fixture_modes, expire_after=None):
        self.assertIsNotNone(shutil.which('gcc'))
        prefix = observer_prefix()
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='startup-trap-fixture-') as temporary:
            directory = Path(temporary).resolve()
            source, binary = directory / 'signals.c', directory / 'signals'
            observer = directory / 'observe.gdb'
            shutil.copyfile(ROOT / 'tools/bootstrap_startup_trap_observer.gdb', observer)
            source.write_text(SOURCE)
            compiled = subprocess.run(['gcc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer',
                '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            symbols = subprocess.run(['nm', str(binary)], capture_output=True, text=True, check=True)
            exit_vm = int(next(line.split()[0] for line in symbols.stdout.splitlines()
                               if line.endswith(' fixture_exit_entry')), 16)
            for trace_exit in trace_modes:
                if trace_exit:
                    from tools.observe_logger_reader import render_script
                    target = dict(original_path=str(binary), original_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                                  text_vm=0, text_file_offset=0, fat_offset=0, preserve_sigtrap=True)
                    site = ['sym', 'fixture_exit_entry']
                    if trace_exit in ('mapped', 'selected', 'complete'):
                        target['checked_mapped_images'] = {str(binary): dict(
                            sha256=target['original_sha256'], aliases=[str(binary)])}
                        site = ['image', str(binary), exit_vm, 0x400000, 0]
                    if trace_exit in ('selected', 'complete'):
                        target['selected_thread_only'] = True
                    if trace_exit == 'complete':
                        target['detach_after_site'] = 'exit_entry'
                    render_script(observer, {'exit_entry': [site, ['exit-caller']]}, {}, target)
                else:
                    shutil.copyfile(ROOT / 'tools/bootstrap_startup_trap_observer.gdb', observer)
                marker = 'XSIM_LOGGER_RESULT ' if trace_exit else 'XSIM_FAULT_RESULT '
                for fixture_mode in fixture_modes:
                    mode = fixture_mode.removesuffix('-churn')
                    with self.subTest(mode=mode, trace_exit=trace_exit):
                        ready, go = directory / (mode + str(trace_exit) + '.ready'), directory / (mode + str(trace_exit) + '.go')
                        started = time.monotonic()
                        process = subprocess.Popen(prefix + [str(binary), str(ready), str(go), fixture_mode,
                            *([str(expire_after)] if expire_after else [])],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                        try:
                            deadline = time.monotonic() + 10
                            while not ready.exists() and time.monotonic() < deadline:
                                time.sleep(.01)
                            self.assertTrue(ready.exists())
                            timeout = ['timeout', '--signal=INT', '--kill-after=5', '3'] if mode == 'handled-stall' else []
                            mode_arguments = []
                            command = prefix + timeout + ['gdb', '-q', '-nx', '-batch', *mode_arguments, '-p', ready.read_text(),
                                '-ex', 'shell touch ' + str(go), '-x', str(observer)]
                            observed_started = time.monotonic()
                            observed = subprocess.run(command, capture_output=True, text=True, timeout=20)
                            saved = None
                            if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                                saved = Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE']) / (str(trace_exit) + '-' + fixture_mode
                                    + ('-expire' if expire_after else ''))
                                saved.mkdir(parents=True, exist_ok=True)
                                (saved / 'gdb.stdout').write_text(observed.stdout)
                                (saved / 'gdb.stderr').write_text(observed.stderr)
                                (saved / 'command.json').write_text(json.dumps(dict(command=command, exit_code=observed.returncode,
                                    elapsed_seconds=time.monotonic()-observed_started, fixture_sha256=hashlib.sha256(binary.read_bytes()).hexdigest()), indent=2)+'\n')
                            self.assertEqual(observed.returncode, 124 if timeout else 0, observed.stdout + observed.stderr)
                            rows = [json.loads(line.removeprefix(marker))
                                for line in observed.stdout.splitlines() if line.startswith(marker)]
                            self.assertEqual(len(rows), 1, observed.stdout + observed.stderr)
                            result = rows[0]
                            self.assertTrue(result['preserves_sigtrap'])
                            self.assertEqual(result['armed_breakpoint_count'], 1 if trace_exit else 0,
                                             observed.stdout + observed.stderr)
                            if trace_exit in ('mapped', 'selected', 'complete'):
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
                                if not expire_after:
                                    stop_fixture(process, ready, binary, prefix)
                            output, error = process.communicate(timeout=expire_after + 10 if expire_after else 10)
                            lived = time.monotonic() - started
                            if saved:
                                (saved / 'fixture.stdout').write_text(output)
                                (saved / 'fixture.stderr').write_text(error)
                                (saved / 'fixture-exit.json').write_text(json.dumps(dict(exit_code=process.returncode,
                                    lifetime_seconds=expire_after or FIXTURE_LIFETIME, lived_seconds=lived))+'\n')
                            self.assertIn('before-trap handled=2', output)
                            if expire_after:
                                self.assertIn('after-trap handled=3', output)
                                self.assertEqual(process.returncode, 128 + signal.SIGALRM if prefix else -signal.SIGALRM)
                                self.assertGreaterEqual(lived, expire_after)
                            if fixture_mode.endswith('-churn'):
                                exits = int(next(line.split('=')[1] for line in output.splitlines()
                                                 if line.startswith('concurrent-thread-exits=')))
                                self.assertGreaterEqual(exits, 20, output)
                            if mode == 'handled-fault':
                                self.assertEqual(result['outcome'], 'sites-observed' if trace_exit == 'complete' else 'fault-observed')
                                if trace_exit == 'complete':
                                    self.assertEqual(result['completed_site'], 'exit_entry')
                                    self.assertNotIn('signal_delivery_on_detach', result)
                                else:
                                    self.assertEqual(result['signal'], 'SIGSEGV')
                                    self.assertEqual(result['signal_delivery_on_detach'], 'SIGSEGV')
                                self.assertIn('detached', result['detach'].lower())
                                self.assertIn('after-trap handled=3', output)
                                self.assertEqual(process.returncode, 128 + signal.SIGSEGV if prefix else -signal.SIGSEGV)
                            elif mode == 'unhandled':
                                self.assertEqual(result['outcome'], 'unhandled-trap-detached' if trace_exit == 'selected' else 'trap-exit-observed', observed.stdout + observed.stderr)
                                if trace_exit == 'selected':
                                    self.assertEqual(result['signal_delivery_on_detach'], 'SIGTRAP')
                                    self.assertIn('detached', result['detach'].lower())
                                else:
                                    self.assertIn('inferior_exit', result)
                                self.assertNotIn('after-trap', output)
                                self.assertEqual(process.returncode, 128 + signal.SIGTRAP if prefix else -signal.SIGTRAP)
                        finally:
                            try:
                                stop_fixture(process, ready, binary, prefix)
                            finally:
                                # If the stop failed, the fixture's alarm still ends it and its client.
                                process.communicate()
