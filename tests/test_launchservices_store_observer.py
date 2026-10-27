"""Host-only qualification of the exact selected LaunchServices observer bytes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
import unittest

from tools.observe_launchservices_store import default_config, render_gdb

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path('/mnt/DATA/xsim-linux-cache/bootstrap-launchservices-store-20261024-r29/store-observer-prep')
SOURCE = r'''
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
typedef struct { uint64_t isa, forwarding, flags, value; } Byref;
typedef struct { uint64_t isa,flags; void *invoke,*descriptor; Byref *captures[6]; } Block;
static volatile sig_atomic_t handled;
static void handler(int s) { handled++; }
extern void fixture_create(void*,void*);
extern void fixture_request(void*,void*,char*,void*,Block*);
extern void fixture_completion(Block*,void*,void*,void*,uint64_t,void*);
extern void fixture_dealloc(void*);
__asm__(".text\n.global fixture_create\nfixture_create:\npush %rbx\nmov %rdi,%rax\nmov %rsi,%rbx\n"
".global fixture_created\nfixture_created:\nnop\npop %rbx\nret\n"
".global fixture_request\nfixture_request:\nnop\nret\n"
".global fixture_completion\nfixture_completion:\nnop\nret\n"
".global fixture_dealloc\nfixture_dealloc:\nnop\nret\n");
int main(int argc, char **argv) {
 alarm(25); struct rlimit no_core={0,0};setrlimit(RLIMIT_CORE,&no_core);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);raise(SIGRTMIN+1);__asm__ volatile("int3");
 Byref refs[6];Block original={.invoke=fixture_completion};
 for(int i=0;i<6;i++){refs[i]=(Byref){.forwarding=(uint64_t)&refs[i]};original.captures[i]=&refs[i];}
 Block copied=original; uint8_t connection[0xa0]={0},xpc[0xa0]={0};
 void *xpc_pointer=xpc;memcpy(connection+8,&xpc_pointer,8);
 uint64_t proxy=8, service=9, error=10;
 fixture_create(&connection,&service);
 fixture_request(&connection,0,"getServerStoreNonBlockingWithCompletionHandler:",&proxy,&original);
 fixture_completion(&copied,(void*)1,(void*)2,(void*)3,1,0);
 uint32_t audit[8]={1,2,3,4,5,70,0,120}, lock=123;
 memcpy(xpc+0x68,audit,sizeof(audit));memcpy(xpc+0x58,&lock,4);
 fixture_request(&connection,0,"getServerStoreNonBlockingWithCompletionHandler:",&proxy,&original);
 fixture_completion(&copied,0,0,0,0,&error);
 fixture_dealloc(&connection);
 fixture_create(&connection,&service);
 fixture_request(&connection,0,"getServerStoreNonBlockingWithCompletionHandler:",&proxy,&original);
 fixture_dealloc(&connection);
 printf("handled=%d\n",handled);fflush(stdout);
 if(argc>3 && !strcmp(argv[3],"stall"))while(1)pause();
 __asm__ volatile("movl $1,0");return 0;
}
'''


class LaunchServicesObserverTests(unittest.TestCase):
    def test_four_hardware_sites_and_no_inferior_calls(self):
        script = render_gdb(default_config())
        self.assertIn('StoreCapture', script)
        self.assertIn('hardware_breakpoints=True', script)
        self.assertNotIn('gdb.execute(\'call ', script)
        self.assertIn('XSIM_LS_FIXTURE_CONFIG', script)
        self.assertEqual(len(default_config()['sites']), 4)

    def test_exact_script_copied_block_lifetimes_signals_fault_and_detach(self):
        self.qualify('fault')

    def test_exact_script_bounded_interrupt_detaches(self):
        self.qualify('stall')

    def qualify(self, mode):
        gdb = os.environ.get('XSIM_LS_GDB') or shutil.which('gdb')
        if not gdb:
            self.skipTest('host GDB unavailable; set XSIM_LS_GDB to pinned host wrapper')
        base = Path(os.environ.get('XSIM_LS_QUALIFICATION_ROOT', str(DEFAULT_OUTPUT)))
        base.mkdir(parents=True, exist_ok=True)
        import tempfile
        directory = Path(tempfile.mkdtemp(prefix='qualification-' + mode + '-', dir=base))
        source, binary, script = [directory / n for n in ('fixture.c', 'fixture', 'selected.gdb')]
        ready, go = directory / 'ready', directory / 'go'
        source.write_text(SOURCE)
        commands = []

        def run(label, command, **kwargs):
            tick = time.monotonic()
            result = subprocess.run(command, capture_output=True, text=True, **kwargs)
            (directory / (label + '.stdout')).write_text(result.stdout)
            (directory / (label + '.stderr')).write_text(result.stderr)
            commands.append(dict(label=label, command=command, exit_code=result.returncode,
                                 elapsed_seconds=time.monotonic() - tick))
            return result

        built = run('compile', ['gcc', '-static', '-g', '-O0', '-fno-omit-frame-pointer',
                                  '-o', str(binary), str(source)], timeout=30)
        self.assertEqual(built.returncode, 0, built.stderr)
        nm = run('symbols', ['nm', str(binary)], timeout=10)
        symbols = {line.split()[-1]: int(line.split()[0], 16)
                   for line in nm.stdout.splitlines() if len(line.split()) == 3}
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        config = dict(images={str(binary): dict(path=str(binary), sha256=digest, text_vm=0x400000,
                                                fat_offset=0)}, original_image=str(binary),
                      sites={name: [str(binary), symbols[symbol]] for name, symbol in {
                          'connection_created': 'fixture_created', 'request': 'fixture_request',
                          'completion': 'fixture_completion', 'connection_dealloc': 'fixture_dealloc'}.items()},
                      callback=[str(binary), symbols['fixture_completion']],
                      cached_peer=dict(nsxpc_anchor=[str(binary), symbols['fixture_request']],
                                       audit_anchor=[str(binary), symbols['fixture_created']]),
                      selectors=default_config()['selectors'], max_events=96, qualification_only=True)
        external = os.environ.get('XSIM_LS_SELECTED_SCRIPT')
        script.write_bytes(Path(external).read_bytes() if external else render_gdb(default_config()).encode())
        env = dict(os.environ, XSIM_LS_FIXTURE_CONFIG=json.dumps(config), PYTHONDONTWRITEBYTECODE='1')
        process = subprocess.Popen([str(binary), str(ready), str(go), mode],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        result = None
        try:
            deadline = time.monotonic() + 5
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            # Include GDB startup and arming under load before the fixture stalls.
            # The interrupt/kill bounds and detach assertions remain exercised.
            bound = ['timeout', '--signal=INT', '--kill-after=3', '5'] if mode == 'stall' else []
            command = bound + [gdb, '-q', '-nx', '-batch', '-iex', 'set non-stop off',
                              '-p', ready.read_text(), '-ex', 'shell touch ' + str(go), '-x', str(script)]
            result = run('gdb', command, env=env, timeout=15)
            if mode == 'stall':
                self.assertIsNone(process.poll())
                process.kill()
            out, err = process.communicate(timeout=5)
            (directory / 'fixture.stdout').write_text(out)
            (directory / 'fixture.stderr').write_text(err)
            rows = [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{"')]
            joined = [row for row in rows if row.get('kind') == 'launchservices_store_completion']
            requests = [row for row in rows if row.get('kind') == 'launchservices_store_request']
            self.assertEqual(len(joined), 2, result.stdout + result.stderr)
            self.assertEqual([row['transaction'] for row in joined], [1, 2])
            self.assertEqual([row['result'] for row in joined], ['completion-without-error', 'completion-with-opaque-nserror'])
            self.assertEqual([row['lifetime']['generation'] for row in requests], [1, 1, 2])
            self.assertTrue(requests[0]['cached_peer']['zero_token'])
            self.assertEqual(requests[1]['cached_peer']['cached_audit_pid'], 70)
            self.assertEqual(requests[1]['cached_peer']['cached_audit_version'], 120)
            self.assertEqual(requests[1]['cached_peer']['lock_before'], '7b000000')
            self.assertEqual(len(requests[1]['cached_peer']['authentication']), 2)
            self.assertNotEqual(joined[0]['completion']['address'], requests[0]['completion']['address'])
            self.assertTrue(all(row['monotonic_ns'] > 0 for row in rows))
            self.assertTrue(all(row['callback_processing_end_ns'] >= row['callback_processing_start_ns'] for row in rows))
            finals = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT '))
                      for line in result.stdout.splitlines() if line.startswith('XSIM_LOGGER_RESULT ')]
            self.assertEqual(len(finals), 1, result.stdout + result.stderr)
            final = finals[0]
            self.assertNotIn('arm_errors', final)
            self.assertGreater(final['launchservices_store_summary']['callback_processing_ns_lower_bound'], 0)
            self.assertEqual(final['armed_breakpoint_count'], 4)
            self.assertIn('detached', final['detach'].lower())
            self.assertEqual(len(final['trap_observations']), 1)
            self.assertIn('handled=3', out)
            self.assertEqual(final['launchservices_store_summary']['pending_transactions'], [3])
            self.assertEqual(final['launchservices_store_summary']['unclosed_lifetimes'], [])
            self.assertEqual(final['outcome'], 'stall-observed' if mode == 'stall' else 'fault-observed')
            self.assertEqual(result.returncode, 124 if mode == 'stall' else 0, result.stderr)
            if mode == 'fault':
                self.assertEqual(process.returncode, -signal.SIGSEGV)
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate()
            summary = dict(commands=commands, mode=mode, fixture_sha256=digest,
                           script_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),
                           fixture_override=config, fixture_exit_code=process.returncode,
                           selected_external=external)
            (directory / 'qualification.json').write_text(json.dumps(summary, indent=2) + '\n')


if __name__ == '__main__':
    unittest.main()
