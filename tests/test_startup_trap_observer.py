"""Qualify natural trap delivery before observing an original startup trap."""
import json
import hashlib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from observer_fixture import observer_prefix, signal_status, uses_container

ROOT = Path(__file__).resolve().parents[1]
# SIGALRM ends every fixture this long after it starts. It exceeds the test's
# own waits (ready 10 s, gdb 20 s, stop 10 s, exit 10 s), so only a fixture
# whose stop failed lives long enough to reach it. GDB's stall guard separates
# setup (10 s), observation (3 s), and detach (5 s) within the outer 20 s.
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
#include <time.h>
#include <unistd.h>
static void phase(const char *name) {
    struct timespec now; clock_gettime(CLOCK_MONOTONIC, &now);
    fprintf(stderr,"fixture-phase %s %ld.%09ld\n",name,now.tv_sec,now.tv_nsec); fflush(stderr);
}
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
    phase("ready");
    while (access(argv[2],F_OK)) usleep(10000);
    phase("released");
    if (strstr(argv[3],"churn")) {
        pthread_t worker;
        for (int i=0;i<4;i++) pthread_create(&worker,0,churn,0);
        phase("churn-start");
        usleep(500000);
        phase("churn-end");
        printf("concurrent-thread-exits=%d\n",atomic_load(&exited_threads)); fflush(stdout);
    }
    phase("realtime-signals"); raise(SIGRTMIN+1); raise(SIGRTMIN+1);
    printf("before-trap handled=%d\n",handled); fflush(stdout);
    phase("before-trap"); __asm__ volatile("int3"); phase("after-trap");
    printf("after-trap handled=%d\n",handled); fflush(stdout);
    fixture_exit_entry(78);
    if (strstr(argv[3],"handled-stall")) while (1) pause();
    fault();
}
'''


def stop_fixture(process, ready, binary, prefix):
    if uses_container() and ready.exists():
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


def supervise_observer(command, go, directory, marker, stall, setup_bound=10, capture_bound=3, detach_bound=5):
    """Give setup its own bound; release the fixture only after GDB is armed.

    Run beside GDB (inside the selected backend), so the external SIGINT and
    fallback SIGKILL always target this debugger's private process group.
    Every deadline and stream survives assertions or observer failure.
    """
    directory = Path(directory)
    started = time.monotonic()
    timing = dict(command=command, started_monotonic=started, started_unix_time=time.time(), setup_bound=setup_bound,
                  capture_bound=capture_bound if stall else None, detach_bound=detach_bound)
    stdout_path, stderr_path = directory / 'gdb.stdout', directory / 'gdb.stderr'
    with stdout_path.open('w') as stdout, stderr_path.open('w') as stderr:
        debugger = subprocess.Popen(command, stdout=stdout, stderr=stderr, start_new_session=True)
        timing['debugger_pid'] = debugger.pid
        deadline = started + setup_bound
        interrupted = False
        armed = False
        try:
            # Incremental reads preserve the exact time the flushed marker was
            # received, without repeatedly scanning growing trap/backtrace logs.
            with stdout_path.open() as stream:
                while debugger.poll() is None:
                    now = time.monotonic()
                    if not armed and now < deadline:
                        for line in stream:
                            if line.startswith(marker):
                                armed = True
                                timing['armed_monotonic'] = time.monotonic()
                                Path(go).touch()
                                timing['released_monotonic'] = time.monotonic()
                                # Non-stall cases retain their original 20 s
                                # total guard, reserving 5 s for clean detach.
                                deadline = (timing['released_monotonic'] + capture_bound if stall
                                            else started + 20 - detach_bound)
                                break
                    if time.monotonic() >= deadline:
                        timing['interrupt_monotonic'] = time.monotonic()
                        timing['interrupt_reason'] = 'capture-bound' if armed else 'setup-bound'
                        os.killpg(debugger.pid, signal.SIGINT)
                        interrupted = True
                        break
                    time.sleep(.01)
            if interrupted:
                try:
                    debugger.wait(timeout=detach_bound)
                except subprocess.TimeoutExpired:
                    timing['kill_monotonic'] = time.monotonic()
                    os.killpg(debugger.pid, signal.SIGKILL)
            debugger.wait()
        finally:
            if debugger.poll() is None:
                os.killpg(debugger.pid, signal.SIGKILL)
                debugger.wait()
            timing.update(debugger_exit_code=debugger.returncode, ended_monotonic=time.monotonic())
            timing['exit_code'] = (125 if not armed or 'kill_monotonic' in timing else
                                   124 if interrupted else debugger.returncode)
            (directory / 'supervisor.json').write_text(json.dumps(timing, indent=2) + '\n')
    return timing['exit_code']


def observer_supervisor_main():
    options = json.loads(sys.argv[1])
    result = supervise_observer(**options)
    directory = Path(options['directory'])
    sys.stdout.write((directory / 'gdb.stdout').read_text())
    sys.stderr.write((directory / 'gdb.stderr').read_text())
    return result


class StartupTrapObserverTests(unittest.TestCase):
    def test_handled_trap_reaches_fault_unhandled_trap_exits_and_bound_detaches(self):
        self.qualify((False, True, 'mapped'), ('handled-fault', 'unhandled', 'handled-stall'))

    def test_selected_thread_observer_survives_concurrent_thread_exit(self):
        self.qualify(('selected',), ('handled-fault-churn', 'unhandled-churn', 'handled-stall-churn'))

    def test_selected_thread_observer_detaches_after_requested_site(self):
        self.qualify(('complete',), ('handled-fault-churn',))

    def test_selected_thread_stall_bound_excludes_slow_debugger_setup(self):
        # Before the handshake, this leaves <0.5 s of the launch-relative 3 s
        # bound: SIGINT arrives during churn, before the real trap is raised.
        self.qualify(('selected',), ('handled-stall-churn',), setup_delay=2.65)

    def test_unarmed_debugger_has_separate_setup_deadline(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='startup-trap-setup-') as temporary:
            directory = Path(temporary)
            go = directory / 'go'
            try:
                result = supervise_observer([sys.executable, '-c', 'import time; time.sleep(30)'],
                                            go, directory, 'XSIM_LOGGER_ARMED ', True,
                                            setup_bound=.1, detach_bound=.2)
            finally:
                if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                    saved = Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE']) / 'unarmed-setup'
                    shutil.copytree(directory, saved)
            timing = json.loads((directory / 'supervisor.json').read_text())
            self.assertEqual(result, 125)
            self.assertEqual(timing['interrupt_reason'], 'setup-bound')
            self.assertGreaterEqual(timing['interrupt_monotonic'] - timing['started_monotonic'], .1)
            self.assertNotIn('released_monotonic', timing)
            self.assertFalse(go.exists())

    def test_detached_stall_fixtures_expire_when_never_stopped(self):
        self.qualify((False,), ('handled-stall',), expire_after=12)
        self.qualify(('selected',), ('handled-stall-churn',), expire_after=12)

    def qualify(self, trace_modes, fixture_modes, expire_after=None, setup_delay=0):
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
                        fixture_command = prefix + [str(binary), str(ready), str(go), fixture_mode,
                            *([str(expire_after)] if expire_after else [])]
                        process = subprocess.Popen(fixture_command,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                        saved = None
                        if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                            saved = Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE']) / (str(trace_exit) + '-' + fixture_mode
                                + ('-expire' if expire_after else '') + ('-slow-setup' if setup_delay else ''))
                            saved.mkdir(parents=True, exist_ok=True)
                        try:
                            deadline = time.monotonic() + 10
                            while not ready.exists() and time.monotonic() < deadline:
                                time.sleep(.01)
                            self.assertTrue(ready.exists())
                            observed_started = time.monotonic()
                            mode_arguments = []
                            if setup_delay:
                                mode_arguments = ['-ex', 'python import time; time.sleep(max(0, %r - time.monotonic()))'
                                                  % (observed_started + setup_delay)]
                            debugger_command = ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(), *mode_arguments,
                                '-ex', 'python import time; print("XSIM_FIXTURE_SCRIPT_START " + str(time.monotonic()), flush=True)',
                                '-x', str(observer)]
                            capture_directory = directory / ('capture-' + mode + str(trace_exit))
                            capture_directory.mkdir()
                            options = dict(command=debugger_command, go=str(go), directory=str(capture_directory),
                                           marker='XSIM_LOGGER_ARMED ' if trace_exit else 'XSIM_TRAP_OBSERVER_ARMED',
                                           stall=mode == 'handled-stall')
                            command = prefix + ['python3', '-c',
                                'from test_startup_trap_observer import observer_supervisor_main; '
                                'raise SystemExit(observer_supervisor_main())', json.dumps(options)]
                            receipt = dict(command=command, fixture_command=fixture_command,
                                started_monotonic=observed_started, setup_delay=setup_delay,
                                fixture_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                                fixture_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                                observer_sha256=hashlib.sha256(observer.read_bytes()).hexdigest())
                            if saved:
                                (saved / 'command.json').write_text(json.dumps(receipt, indent=2)+'\n')
                            try:
                                observed = subprocess.run(command, capture_output=True, text=True, timeout=20)
                                receipt['exit_code'] = observed.returncode
                            finally:
                                if saved:
                                    for path in capture_directory.iterdir():
                                        shutil.copyfile(path, saved / path.name)
                                    receipt['elapsed_seconds'] = time.monotonic() - observed_started
                                    (saved / 'command.json').write_text(json.dumps(receipt, indent=2)+'\n')
                            timing = json.loads((capture_directory / 'supervisor.json').read_text())
                            if saved:
                                (saved / 'supervisor.stdout').write_text(observed.stdout)
                                (saved / 'supervisor.stderr').write_text(observed.stderr)
                            self.assertEqual(observed.returncode, 124 if mode == 'handled-stall' else 0, observed.stdout + observed.stderr)
                            self.assertLessEqual(timing['armed_monotonic'] - timing['started_monotonic'], timing['setup_bound'])
                            if setup_delay:
                                self.assertGreaterEqual(timing['armed_monotonic'] - observed_started, setup_delay)
                            if mode == 'handled-stall':
                                self.assertEqual(timing['interrupt_reason'], 'capture-bound')
                                self.assertGreaterEqual(timing['interrupt_monotonic'] - timing['released_monotonic'], 3)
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
                                # Verify detach independently of the debugger's
                                # own report, before stopping the live fixture.
                                detached = subprocess.run(prefix + ['python3', '-c',
                                    "import pathlib,sys; print((pathlib.Path('/proc')/sys.argv[1]/'status').read_text())",
                                    ready.read_text()], capture_output=True, text=True, timeout=10)
                                if saved:
                                    (saved / 'detached.status').write_text(detached.stdout)
                                    (saved / 'detached.stderr').write_text(detached.stderr)
                                self.assertEqual(detached.returncode, 0, detached.stderr)
                                status = dict(line.split(':', 1) for line in detached.stdout.splitlines() if ':' in line)
                                self.assertEqual(status['TracerPid'].strip(), '0', detached.stdout)
                                self.assertNotIn(status['State'].split()[0], ('T', 't'), detached.stdout)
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
                                self.assertEqual(process.returncode, signal_status(signal.SIGALRM))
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
                                self.assertEqual(process.returncode, signal_status(signal.SIGSEGV))
                            elif mode == 'unhandled':
                                self.assertEqual(result['outcome'], 'unhandled-trap-detached' if trace_exit == 'selected' else 'trap-exit-observed', observed.stdout + observed.stderr)
                                if trace_exit == 'selected':
                                    self.assertEqual(result['signal_delivery_on_detach'], 'SIGTRAP')
                                    self.assertIn('detached', result['detach'].lower())
                                else:
                                    self.assertIn('inferior_exit', result)
                                self.assertNotIn('after-trap', output)
                                self.assertEqual(process.returncode, signal_status(signal.SIGTRAP))
                        finally:
                            try:
                                stop_fixture(process, ready, binary, prefix)
                            finally:
                                # If the stop failed, the fixture's alarm still ends it and its client.
                                output, error = process.communicate()
                                if saved:
                                    (saved / 'fixture.stdout').write_text(output)
                                    (saved / 'fixture.stderr').write_text(error)
                                    (saved / 'fixture-exit.json').write_text(json.dumps(dict(exit_code=process.returncode,
                                        lifetime_seconds=expire_after or FIXTURE_LIFETIME,
                                        lived_seconds=time.monotonic()-started))+'\n')
