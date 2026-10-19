"""Offline rule-10 gate for the system-logger reader observer.

The same gdb script that later attaches to original launchd_sim/logd runs
here against a synthetic host program that raises the run's ordinary
signals (SIGRTMIN+1, a breakpoint trap), walks every logger-reader site and
then faults at a null address. No Apple code is involved.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]

FIXTURE_SITES = {
    'activate_call': [['sym', 'xsim_logger_fixture_activate_call'], ['str-rdi']],
    'activate_return': [['sym', 'xsim_logger_fixture_activate_return']],
    'activate_fail': [['sym', 'xsim_logger_fixture_activate_fail']],
    'empty_fail': [['sym', 'xsim_logger_fixture_empty_fail']],
    'fd_load': [['sym', 'xsim_logger_fixture_fd_load'], ['deref-int-rdi']],
    'invalid_fd': [['sym', 'xsim_logger_fixture_invalid_fd']],
    'setsockopt_return': [['sym', 'xsim_logger_fixture_setsockopt_return']],
    'fcntl_return': [['sym', 'xsim_logger_fixture_fcntl_return']],
    'source_create': [['sym', 'xsim_logger_fixture_source_create']],
    'source_resume': [['sym', 'xsim_logger_fixture_source_resume']],
    'handler_entry': [['sym', 'xsim_logger_fixture_handler']],
    'bind_call': [['sym', 'xsim_logger_fixture_bind_call'], ['sockaddr-rsi']],
    'bind_return': [['sym', 'xsim_logger_fixture_bind_return']],
    'setenv_return': [['sym', 'xsim_logger_fixture_setenv_return']],
    'fd_store': [['sym', 'xsim_logger_fixture_fd_store']],
}
FIXTURE_GLOBALS = {
    'setup_flag': [['sym', 'xsim_logger_fixture_flag', 'byte']],
    'source': [['sym', 'xsim_logger_fixture_source', 'qword']],
    'queue': [['sym', 'xsim_logger_fixture_queue', 'qword']],
}

FIXTURE_SOURCE = r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <stdint.h>
static volatile sig_atomic_t handled;
static void handler(int signal) { handled++; }
char xsim_logger_fixture_flag = 0;
void *xsim_logger_fixture_source = 0, *xsim_logger_fixture_queue = 0;
int xsim_logger_fixture_fd = -1;
__attribute__((noinline)) void xsim_logger_fixture_bind_call(int zero, void *sockaddr) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) int xsim_logger_fixture_bind_return(void) { return 0; }
__attribute__((noinline)) int xsim_logger_fixture_setenv_return(void) { return 0; }
__attribute__((noinline)) void xsim_logger_fixture_fd_store(int fd) { xsim_logger_fixture_fd = fd; }
__attribute__((noinline)) int xsim_logger_fixture_activate_call(const char *name) { __asm__ volatile("" ::: "memory"); return 0; }
__attribute__((noinline)) int xsim_logger_fixture_activate_return(void) { return 0; }
__attribute__((noinline)) void xsim_logger_fixture_activate_fail(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void xsim_logger_fixture_empty_fail(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void xsim_logger_fixture_fd_load(int *fd) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void xsim_logger_fixture_invalid_fd(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) int xsim_logger_fixture_setsockopt_return(void) { return 0; }
__attribute__((noinline)) int xsim_logger_fixture_fcntl_return(void) { return 0; }
__attribute__((noinline)) void *xsim_logger_fixture_source_create(int fd) { return &xsim_logger_fixture_flag; }
__attribute__((noinline)) void xsim_logger_fixture_source_resume(void *source) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline)) void xsim_logger_fixture_handler(void) { __asm__ volatile("" ::: "memory"); }
__asm__(".text\n.globl xsim_logger_fixture_fd_create\nxsim_logger_fixture_fd_create:\n"
        "push %rbp\nmov %rsp, %rbp\nsub $16, %rsp\nmovl $4099, -0xc(%rbp)\nxor %eax, %eax\n"
        ".globl xsim_logger_fixture_fd_create_result\nxsim_logger_fixture_fd_create_result:\n"
        "nop\nleave\nret\n");
int xsim_logger_fixture_fd_create(void);
__asm__(".text\n.globl xsim_logger_fixture_csops\nxsim_logger_fixture_csops:\n"
        "push %rbp\nmov %rsp, %rbp\npush %rbx\nsub $56, %rsp\nmov %rdi, %rbx\n"
        "mov %rsi, -0x30(%rbp)\nmov %rdx, -0x38(%rbp)\nmov %rdx, %rcx\n"
        "mov %rsi, %rdx\nmov $7, %esi\nmov $123, %edi\nlea 0x10(%rbx), %r8\n"
        ".globl xsim_logger_fixture_csops_entry\nxsim_logger_fixture_csops_entry:\nnop\n"
        "lea 0x44(%rbx), %rax\nmovl $34, (%rax)\n"
        ".globl xsim_logger_fixture_errno_store\nxsim_logger_fixture_errno_store:\nnop\n"
        ".globl xsim_logger_fixture_after_free\nxsim_logger_fixture_after_free:\nnop\n"
        "movl $2, (%rax)\n"
        ".globl xsim_logger_fixture_after_close\nxsim_logger_fixture_after_close:\nnop\n"
        "mov $-1, %eax\nmovl $78, 0x40(%rbx)\n"
        ".globl xsim_logger_fixture_csops_return\nxsim_logger_fixture_csops_return:\nnop\n"
        "add $56, %rsp\npop %rbx\nleave\nret\n");
int xsim_logger_fixture_csops(void *task, void *buffer, unsigned long length);
const char xsim_logger_fixture_service[] = "com.example.fixture.render";
__asm__(".text\n.globl xsim_logger_fixture_display\nxsim_logger_fixture_display:\n"
        "push %rbp\nmov %rsp, %rbp\npush %rbx\npush %r14\npush %r13\nsub $0x1a0, %rsp\n"
        "mov %rdi, %rbx\nmov %rsi, %r14\nmov %rsi, -0xb8(%rbp)\nmovsd %xmm0, -0x100(%rbp)\n"
        "movups 0x28(%rdi), %xmm1\nmovups 0x38(%rdi), %xmm2\n"
        "movups %xmm1, -0x58(%rbp)\nmovups %xmm2, -0x48(%rbp)\n"
        "movups %xmm1, -0x80(%rbp)\nmovups %xmm2, -0x70(%rbp)\n"
        "movups %xmm1, -0x1a0(%rbp)\nmovups %xmm2, -0x190(%rbp)\n"
        "movups %xmm1, -0x180(%rbp)\nmovups %xmm2, -0x170(%rbp)\n"
        ".globl xsim_logger_fixture_display_bounds\nxsim_logger_fixture_display_bounds:\nnop\n"
        ".globl xsim_logger_fixture_display_fbs\nxsim_logger_fixture_display_fbs:\nnop\n"
        ".globl xsim_logger_fixture_display_cold\nxsim_logger_fixture_display_cold:\nnop\n"
        "mov %rdx, -0x48(%rbp)\nmov %ecx, -0x4c(%rbp)\n"
        "mov $84, %edi\nlea xsim_logger_fixture_service(%rip), %rsi\nlea -0x28(%rbp), %rdx\nmovl $0, (%rdx)\n"
        ".globl xsim_logger_fixture_ca_lookup_entry\nxsim_logger_fixture_ca_lookup_entry:\nnop\n"
        "movl $1799, (%rdx)\nxor %eax, %eax\n"
        ".globl xsim_logger_fixture_ca_lookup_result\nxsim_logger_fixture_ca_lookup_result:\nnop\n"
        "mov $1799, %r13d\n"
        ".globl xsim_logger_fixture_ca_query\nxsim_logger_fixture_ca_query:\nnop\n"
        "add $0x1a0, %rsp\npop %r13\npop %r14\npop %rbx\npop %rbp\nret\n");
void xsim_logger_fixture_display(void *configuration, double scale, void *mode, const char *list, unsigned length);
__attribute__((noinline)) int xsim_logger_fixture_makefd(unsigned port) { __asm__ volatile("" ::: "memory"); return 8; }
__attribute__((noinline)) static void null_fault(void) { __asm__ volatile("mov $-1, %%rax; movl $1, 0" ::: "rax", "memory"); }
int main(int argc, char **argv) {
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN+1, handler);
    FILE *ready = fopen(argv[1], "w"); fprintf(ready, "%d", getpid()); fclose(ready);
    while (access(argv[2], F_OK)) usleep(10000);
    raise(SIGRTMIN+1); raise(SIGRTMIN+1);
    printf("handled=%d\n", handled); fflush(stdout);
    __asm__ volatile("int3");
    puts("survived-int3"); fflush(stdout);
    char sun[106]; for (int i = 0; i < 106; i++) sun[i] = 0;
    xsim_logger_fixture_bind_call(0, sun);
    xsim_logger_fixture_bind_return();
    xsim_logger_fixture_setenv_return();
    xsim_logger_fixture_fd_store(8);
    xsim_logger_fixture_fd_create();
    xsim_logger_fixture_makefd(4099);
    unsigned char task[72] = {0}, buffer[8];
    for (int i=0; i<32; i++) task[16+i] = i;
    for (int i=0; i<8; i++) buffer[i] = 0xaa;
    xsim_logger_fixture_csops(task, buffer, sizeof(buffer));
    union { unsigned long bits; double value; } infinity = { .bits = 0x7ff0000000000000UL };
    union { unsigned long bits; double value; } nan_scale = { .bits = 0x7ff8000000000001UL };
    double configuration[9] = {0,0,0,0,0,11.25,-2.5,0,0};
    configuration[8] = infinity.value;
    const char display_list[] = "synthetic-display-list";
    xsim_logger_fixture_display(configuration, nan_scale.value, &xsim_logger_fixture_flag,
                                display_list, sizeof(display_list)-1);
    const char *name = "BSDSystemLogger";
    int result = xsim_logger_fixture_activate_call(name);
    if (result) { xsim_logger_fixture_activate_fail(); return 1; }
    result = xsim_logger_fixture_activate_return();
    if (xsim_logger_fixture_fd < 0) { xsim_logger_fixture_empty_fail(); return 1; }
    xsim_logger_fixture_fd_load(&xsim_logger_fixture_fd);
    if (xsim_logger_fixture_fd < 0) { xsim_logger_fixture_invalid_fd(); return 1; }
    xsim_logger_fixture_setsockopt_return();
    xsim_logger_fixture_fcntl_return();
    xsim_logger_fixture_flag = 1;
    xsim_logger_fixture_queue = &xsim_logger_fixture_flag;
    xsim_logger_fixture_source = xsim_logger_fixture_source_create(xsim_logger_fixture_fd);
    xsim_logger_fixture_source_resume(xsim_logger_fixture_source);
    xsim_logger_fixture_handler();
    if (argc > 3) raise(SIGINT);
    null_fault();
}
'''


class LoggerObserverTests(unittest.TestCase):
    def test_logger_sites_signals_and_fault_are_captured_and_detach(self):
        self.assertIsNotNone(shutil.which('gcc'), 'gcc is required for observer regression')
        from tools.observe_logger_reader import render_script
        prefix = [] if shutil.which('gdb') else ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='logger-observer-test-') as tmp:
            directory = Path(tmp).resolve()
            binary = directory / 'signals'
            ready = directory / 'ready'
            go = directory / 'go'
            observer = directory / 'observe.gdb'
            source = directory / 'signals.c'
            source.write_text(FIXTURE_SOURCE)
            compiled = subprocess.run(['gcc', '-g', '-O0', '-static', '-Wl,--allow-multiple-definition', '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            target = dict(original_path=str(binary), original_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                         text_vm=0, text_file_offset=0, fat_offset=0)
            # Image-relative sites (as used for original libxpc) resolve through
            # the fixture's own executable mapping; non-PIE text starts at 0x400000.
            symbols = dict(line.split()[::-2] for line in subprocess.run(['nm', str(binary)], capture_output=True, text=True, check=True).stdout.splitlines() if len(line.split()) == 3)
            sites = dict(FIXTURE_SITES)
            sites['xpc_fd_create_result'] = [['image', '/' + binary.name, int(symbols['xsim_logger_fixture_fd_create_result'], 16), 0x400000, 0], ['deref-int-rbp-0xc']]
            sites['xpc_fileport_makefd_entry'] = [['image', '/' + binary.name, int(symbols['xsim_logger_fixture_makefd'], 16), 0x400000, 0]]
            for suffix in ('entry', 'return'):
                sites['csops_' + suffix] = [['sym', 'xsim_logger_fixture_csops_' + suffix], ['security-csops-frame']]
            sites['errno_store'] = [['sym', 'xsim_logger_fixture_errno_store'], ['remember-errno-rax']]
            sites['after_free'] = [['sym', 'xsim_logger_fixture_after_free'], ['saved-errno']]
            sites['after_close'] = [['sym', 'xsim_logger_fixture_after_close'], ['saved-errno']]
            sites['display_bounds'] = [['sym', 'xsim_logger_fixture_display_bounds'],
                                       ['rect-rbp-0x58', 'sb-display-configuration', 'xmm0-double']]
            sites['display_fbs'] = [['sym', 'xsim_logger_fixture_display_fbs'], ['fbs-display-frame']]
            sites['display_cold'] = [['sym', 'xsim_logger_fixture_display_cold'],
                                     ['rect-rbp-0x80', 'rect-rbp-0x1a0']]
            sites['ca_lookup_entry'] = [['sym', 'xsim_logger_fixture_ca_lookup_entry'], ['ca-server-lookup-entry']]
            sites['ca_lookup_result'] = [['sym', 'xsim_logger_fixture_ca_lookup_result'], ['ca-server-lookup-result']]
            sites['ca_query'] = [['sym', 'xsim_logger_fixture_ca_query'], ['ca-display-query']]
            target['image_sha256'] = {'/' + binary.name: target['original_sha256']}
            render_script(observer, sites, FIXTURE_GLOBALS, target)
            process = subprocess.Popen(prefix + [str(binary), str(ready), str(go)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists(), 'fixture never became ready')
                observed = subprocess.run(prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                                                   '-ex', 'shell touch ' + str(go), '-x', str(observer)],
                                           capture_output=True, text=True, timeout=30)
                output, error = process.communicate(timeout=10)
                if os.environ.get('XSIM_LOGGER_OBSERVER_TEST_TRACE'):
                    print(observed.stdout + observed.stderr + output + error)
                self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
                records = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT ')) for line in observed.stdout.splitlines() if line.startswith('XSIM_LOGGER_RESULT ')]
                self.assertEqual(len(records), 1, observed.stdout)
                record = records[0]
                self.assertEqual(record['outcome'], 'fault-observed', observed.stdout)
                self.assertEqual(record['signal'], 'SIGSEGV')
                self.assertGreater(record['rip'], 0)
                self.assertIn('si_addr = 0x0', observed.stdout)
                self.assertIn('#0', observed.stdout)
                self.assertIn('null_fault', observed.stdout)
                self.assertIn('detached', record['detach'].lower())
                names = [site['name'] for site in record['sites']]
                self.assertEqual(names, ['bind_call', 'bind_return', 'setenv_return', 'fd_store',
                                          'xpc_fd_create_result', 'xpc_fileport_makefd_entry',
                                          'csops_entry', 'errno_store', 'after_free', 'after_close', 'csops_return',
                                          'display_bounds', 'display_fbs', 'display_cold',
                                          'ca_lookup_entry', 'ca_lookup_result', 'ca_query',
                                          'activate_call', 'activate_return', 'fd_load',
                                          'setsockopt_return', 'fcntl_return', 'source_create',
                                          'source_resume', 'handler_entry'])
                self.assertNotIn('activate_fail', names)
                self.assertNotIn('empty_fail', names)
                self.assertNotIn('invalid_fd', names)
                activate = next(site for site in record['sites'] if site['name'] == 'activate_call')
                self.assertEqual(activate['rdi_string'], 'BSDSystemLogger')
                created = next(site for site in record['sites'] if site['name'] == 'xpc_fd_create_result')
                self.assertEqual(created['rbp_minus_0xc_int'], 4099)
                self.assertEqual(created['registers']['rax'] & 0xffffffff, 0)
                makefd = next(site for site in record['sites'] if site['name'] == 'xpc_fileport_makefd_entry')
                self.assertEqual(makefd['registers']['rdi'] & 0xffffffff, 4099)
                entered = next(site for site in record['sites'] if site['name'] == 'csops_entry')
                returned = next(site for site in record['sites'] if site['name'] == 'csops_return')
                self.assertEqual(entered['registers']['rdi'], 123)
                self.assertEqual(entered['registers']['rsi'], 7)
                self.assertEqual(entered['registers']['rdx'], entered['csops_frame']['buffer_address'])
                self.assertEqual(entered['registers']['rcx'], 8)
                self.assertEqual(entered['csops_frame']['buffer_bytes'], 'aa' * 8)
                self.assertEqual(entered['csops_frame']['audit_token'], bytes(range(32)).hex())
                self.assertEqual(entered['csops_frame']['task_errno'], 0)
                self.assertEqual(returned['registers']['rax'] & 0xffffffff, 0xffffffff)
                self.assertEqual(returned['csops_frame']['task_errno'], 78)
                saved = [next(site for site in record['sites'] if site['name'] == name)['errno_cell']
                         for name in ('errno_store', 'after_free', 'after_close')]
                self.assertEqual([cell['value'] for cell in saved], [34, 34, 2])
                self.assertEqual(len({cell['address'] for cell in saved}), 1)
                bounds = next(site for site in record['sites'] if site['name'] == 'display_bounds')
                expected_rect = {'x': 11.25, 'y': -2.5, 'width': 0.0, 'height': 'inf'}
                self.assertEqual(bounds['rect-rbp-0x58']['values'], expected_rect)
                self.assertEqual(bounds['display_configuration']['bounds']['values'], expected_rect)
                self.assertEqual(bounds['xmm0_double']['value'], 'nan')
                self.assertEqual(bounds['display_configuration']['address'], bounds['registers']['rbx'])
                display_frame = next(site for site in record['sites'] if site['name'] == 'display_fbs')['display_frame']
                self.assertNotEqual(display_frame['selected_mode'], 0)
                self.assertEqual(display_frame['selected_mode'], display_frame['display'])
                self.assertEqual(display_frame['point_scale']['value'], 'nan')
                self.assertEqual(display_frame['point_scale']['bytes'], '010000000000f87f')
                self.assertEqual(display_frame['native_bounds']['values'], expected_rect)
                self.assertEqual(display_frame['logical_bounds']['values'], expected_rect)
                cold = next(site for site in record['sites'] if site['name'] == 'display_cold')
                self.assertEqual(cold['rect-rbp-0x80']['values'], expected_rect)
                self.assertEqual(cold['rect-rbp-0x1a0']['bytes'], bounds['rect-rbp-0x58']['bytes'])
                lookup = next(site for site in record['sites'] if site['name'] == 'ca_lookup_entry')['server_lookup']
                result = next(site for site in record['sites'] if site['name'] == 'ca_lookup_result')['server_lookup']
                self.assertEqual(lookup['bootstrap_port'], 84)
                self.assertEqual(lookup['service_name'], 'com.example.fixture.render')
                self.assertEqual(result['output_address'], lookup['output_address'])
                self.assertEqual(result['result'], 0)
                self.assertEqual(result['service_port'], 1799)
                query = next(site for site in record['sites'] if site['name'] == 'ca_query')['display_query']
                self.assertEqual(query['result'], 0)
                self.assertEqual(query['service_port'], 1799)
                self.assertEqual(query['output_length'], len(b'synthetic-display-list'))
                self.assertEqual(bytes.fromhex(query['bytes']), b'synthetic-display-list')
                self.assertFalse(query['truncated'])
                self.assertNotIn('arm_errors', record)
                fd_load = next(site for site in record['sites'] if site['name'] == 'fd_load')
                self.assertEqual(fd_load['rdi_int'], 8)
                bind = next(site for site in record['sites'] if site['name'] == 'bind_call')
                self.assertEqual(len(bytes.fromhex(bind['rsi_sockaddr_raw'])), 106)
                self.assertTrue(record['sites'])
                labels = [sample['label'] for sample in record['globals_samples']]
                self.assertIn('armed', labels)
                self.assertIn('final', labels)
                final = record['globals_samples'][-1]['globals']
                self.assertEqual(final['setup_flag']['value'], 1)
                self.assertNotEqual(final['source']['value'], 0)
                self.assertNotEqual(final['queue']['value'], 0)
                self.assertTrue(record['globals_samples'][-1]['fd_inventory'])
                self.assertIn('handled=2', output)
                self.assertIn('survived-int3', output)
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
                    sample = subprocess.run(prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                                                      '-ex', 'shell touch ' + str(go), '-x', str(observer)],
                                            capture_output=True, text=True, timeout=30)
                    self.assertEqual(sample.returncode, 0, sample.stdout + sample.stderr)
                    bounded = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT ')) for line in sample.stdout.splitlines() if line.startswith('XSIM_LOGGER_RESULT ')][0]
                    self.assertEqual(bounded['outcome'], 'stall-observed', sample.stdout)
                    self.assertIn('final_stacks', bounded)
                    self.assertIn('detached', bounded['detach'].lower())
                finally:
                    if stalled.poll() is None:
                        stalled.kill()
                        stalled.communicate()
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()


if __name__ == '__main__':
    unittest.main()
