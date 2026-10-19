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
        prefix = [] if shutil.which('gdb') else ['docker', 'exec', '--user', 'root', '--env', 'XSIM_OBSERVER_SYSCALL_TRACE=' + os.environ.get('XSIM_OBSERVER_SYSCALL_TRACE', '0'), '--env', 'XSIM_OBSERVER_KEVENT_TRACE=' + os.environ.get('XSIM_OBSERVER_KEVENT_TRACE', '0'), 'xsim-bootstrap']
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
#include <stdint.h>
static volatile sig_atomic_t handled;
static void handler(int signal) { handled++; }
__attribute__((noinline)) static void null_fault(void) { __asm__ volatile("mov $-1, %%rax; movl $1, 0" ::: "rax", "memory"); }
volatile unsigned long long xsim_fixture_personality_slot = 0x20019008070c10;
struct type_info { void *vtable; char *name; };
__attribute__((noinline)) void __cxa_throw(void *obj, struct type_info *type, void *destroy) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void objc_exception_throw(void *obj) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void _Unwind_RaiseException(void *obj) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void xsim_camera_model_init(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void xsim_camera_model_return(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) int xsim_runtime_host_initialize(void) { return 7; }
struct kevent { uint64_t ident; int16_t filter; uint16_t flags; int32_t qos; uint64_t udata; uint32_t fflags,xflags; int64_t data; uint64_t ext[4]; };
__attribute__((noinline)) long xsim_sys_kevent_id(uint64_t id, struct kevent *changes, int nchanges, struct kevent *events, int nevents, void *data, void *available, unsigned flags) { events[0]=changes[0]; return 1; }
struct job { void *loop; struct kevent events[32]; int count,error; };
__attribute__((noinline)) void xsim_fixture_deliver(struct job *job) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void xsim_fixture_mach_receive(void *unote, int flags, void *message) { __asm__ volatile("" ::: "memory"); }
int main(int argc, char **argv) {
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN+1, handler);
    FILE *ready = fopen(argv[1], "w"); fprintf(ready, "%d", getpid()); fclose(ready);
    while (access(argv[2], F_OK)) usleep(10000);
    raise(SIGRTMIN+1); raise(SIGRTMIN+1);
    printf("handled=%d\n", handled); fflush(stdout);
    __asm__ volatile("int3");
    puts("survived-int3"); fflush(stdout);
    struct type_info type = {0, "synthetic_exception"};
    char obj[256] = "synthetic object";
    volatile unsigned long long sample = xsim_fixture_personality_slot;
    __cxa_throw(obj, &type, 0);
    objc_exception_throw(obj);
    _Unwind_RaiseException(obj);
    xsim_camera_model_init();
    xsim_camera_model_return();
    xsim_runtime_host_initialize();
    uint64_t unote[8]={0,0x12345678}, message[16]={0};
    struct kevent event={.ident=0x303,.filter=-8,.flags=0x191,.udata=(uintptr_t)unote}, output[1];
    xsim_sys_kevent_id(0x1234,&event,1,output,1,0,0,0x403);
    struct job job={.events={event},.count=1};
    xsim_fixture_deliver(&job);
    xsim_fixture_mach_receive(unote,0x191,message);
    if (argc > 3) raise(SIGINT);
    null_fault();
}
''')
            compiled = subprocess.run(['gcc', '-g', '-O0', '-static', '-Wl,--allow-multiple-definition', '-o', str(binary), str(source)], capture_output=True, text=True)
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
                self.assertEqual(records[0]['slots']['matches'], [])
                self.assertNotIn('observer-error', records[0].get('reason',''))
                self.assertIn('detached', records[0]['detach'].lower())
                self.assertEqual([x['name'] for x in records[0]['exceptions']], ['__cxa_throw', 'objc_exception_throw', '_Unwind_RaiseException'])
                self.assertEqual(records[0]['exceptions'][0]['type_info_name'], 'synthetic_exception')
                self.assertTrue(records[0]['slot_reads'])
                self.assertIn('xsim_camera_model_init', [x['name'] for x in records[0]['calls']])
                self.assertIn('final_stacks', records[0])
                self.assertEqual(len(records[0]['final_frame_chains']), 1)
                chain = records[0]['final_frame_chains'][0]
                self.assertEqual(chain['thread'][0], process.pid if not prefix else int(ready.read_text()))
                self.assertEqual(chain['registers']['rip'], records[0]['rip'])
                self.assertEqual(chain['frames'][0]['fp'], chain['registers']['rbp'])
                self.assertGreater(len(chain['frames']), 1)
                self.assertIn('xsim_camera_model_return', [x['name'] for x in records[0]['calls']])
                self.assertEqual(next(x['rax'] for x in records[0]['calls'] if x['name']=='xsim_runtime_host_initialize'),7)
                if os.environ.get('XSIM_OBSERVER_SYSCALL_TRACE') == '1':
                    self.assertIsNotNone(records[0]['exceptions'][0]['last_linux_syscall_return'])
                self.assertIn('handled=2', output)
                self.assertIn('survived-int3', output)
                if os.environ.get('XSIM_OBSERVER_KEVENT_TRACE') == '1':
                    events = records[0]['kevents']
                    self.assertEqual([x['kind'] for x in events], ['kevent-entry','kevent-return','workloop-deliver','mach-receive'])
                    self.assertEqual(events[0]['changes'][0]['owner_word'],0x12345678)
                    self.assertEqual(events[1]['events'][0]['udata'],events[0]['changes'][0]['udata'])
                    self.assertEqual(events[2]['events'][0]['flags'],0x191)
                    self.assertEqual(events[3]['owner_word'],0x12345678)
                self.assertNotIn('terminated with signal SIGTRAP', observed.stdout)
                # The same tested observer must detach with thread evidence when
                # the observation bound interrupts a live process.
                ready.unlink()
                go.unlink()
                stalled = subprocess.Popen(prefix + [str(binary), str(ready), str(go), 'interrupt'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    deadline = time.monotonic() + 10
                    while not ready.exists() and time.monotonic() < deadline:
                        time.sleep(.01)
                    self.assertTrue(ready.exists())
                    sample = subprocess.run(prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(), '-ex', 'shell touch ' + str(go), '-x', str(observer)], capture_output=True, text=True, timeout=20)
                    self.assertEqual(sample.returncode, 0, sample.stdout + sample.stderr)
                    bounded = [json.loads(line.removeprefix('XSIM_FAULT_RESULT ')) for line in sample.stdout.splitlines() if line.startswith('XSIM_FAULT_RESULT ')][0]
                    self.assertEqual(bounded['outcome'], 'stall-observed', sample.stdout)
                    self.assertIn('final_stacks', bounded)
                    self.assertEqual(len(bounded['final_frame_chains']), 1)
                    chain = bounded['final_frame_chains'][0]
                    self.assertEqual(chain['frames'][0]['fp'], chain['registers']['rbp'])
                    self.assertGreater(len(chain['frames']), 1)
                    self.assertIn('detached', bounded['detach'].lower())
                finally:
                    if stalled.poll() is None:
                        stalled.kill()
                    stalled.communicate()

                # Signal-only mode must add no software breakpoints or watchpoints.
                # Run the same ordinary signals and trap before the actual fault.
                ready.unlink()
                go.unlink()
                signal_only = subprocess.Popen(prefix + [str(binary), str(ready), str(go)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    deadline = time.monotonic() + 10
                    while not ready.exists() and time.monotonic() < deadline:
                        time.sleep(.01)
                    self.assertTrue(ready.exists())
                    sample = subprocess.run(prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                                                     '-ex', "python import os; os.environ['XSIM_OBSERVER_SIGNALS_ONLY']='1'",
                                                     '-ex', 'shell touch ' + str(go), '-x', str(observer)],
                                            capture_output=True, text=True, timeout=20)
                    output, error = signal_only.communicate(timeout=10)
                    self.assertEqual(sample.returncode, 0, sample.stdout + sample.stderr)
                    record = [json.loads(line.removeprefix('XSIM_FAULT_RESULT ')) for line in sample.stdout.splitlines() if line.startswith('XSIM_FAULT_RESULT ')][0]
                    self.assertTrue(record['signals_only'])
                    self.assertEqual(record['armed_breakpoint_count'], 0)
                    self.assertEqual(record['outcome'], 'fault-observed')
                    self.assertEqual(record['signal'], 'SIGSEGV')
                    self.assertEqual(record['exceptions'], [])
                    self.assertEqual(record['calls'], [])
                    self.assertEqual(record['slot_reads'], [])
                    self.assertTrue(record['final_frame_chains'])
                    self.assertIn('handled=2', output)
                    self.assertIn('survived-int3', output)
                    self.assertIn('detached', record['detach'].lower())
                finally:
                    if signal_only.poll() is None:
                        signal_only.kill()
                    signal_only.communicate()

            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()


if __name__ == '__main__':
    unittest.main()
