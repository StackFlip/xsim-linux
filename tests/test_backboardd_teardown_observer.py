"""Teardown observer qualification: real signals, traps, fault and exit while attached."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from tools import observe_backboardd_teardown as observer

SOURCE = r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <pthread.h>
static volatile sig_atomic_t handled;
static void handler(int s){handled++;}
struct event {uint64_t ident;int16_t filter;uint16_t flags;int32_t qos;uint64_t udata;uint32_t fflags,xflags;int64_t data;uint64_t ext[4];};
struct port {char pad[0x18];void *queue;};
struct system {char pad[0x60];struct port *port;};
static uint64_t unote[8]={1,0x12345678};
static struct event e={77,-8,0x181,0,(uint64_t)unote};
static struct system hid;
static struct port live;
static char *mode, *stage;
__attribute__((noinline)) long xsim_sys_kevent_id(uint64_t id,struct event *c,long nc,struct event *o,long no,long a,long b,long flags){asm volatile("":::"memory");return 0;}
__attribute__((noinline)) void xsim_fixture_deliver(uint64_t *id,struct event **arena,int *count){asm volatile("":::"memory");}
__attribute__((noinline)) void xsim_fixture_mach_receive(void *u,long a,void *msg){asm volatile("":::"memory");}
__attribute__((noinline)) struct system *xsim_fixture_hid_create(void *allocator){asm volatile("":::"memory");return &hid;}
__attribute__((noinline)) void *xsim_fixture_port_set_queue(struct port *p,void *q){return *(void *volatile *)&p->queue;}
__attribute__((noinline)) void xsim_fixture_port_destroy(struct port *p){asm volatile("":::"memory");}
__attribute__((noinline)) void xsim_fixture_hid_close(struct system *s){xsim_fixture_port_set_queue(s->port,0);}
__attribute__((noinline)) void xsim_fixture_hid_release(struct system *s){if(s->port)xsim_fixture_port_destroy(s->port);}
static void terminate(int s){
 xsim_fixture_hid_release(&hid);xsim_fixture_port_destroy(&live);
 printf("handled=%d teardown\n",handled);fflush(stdout);_exit(0);
}
static void *worker(void *unused){
 raise(SIGRTMIN+1);raise(SIGTRAP);asm volatile("int3");
 xsim_sys_kevent_id(42,&e,1,0,0,0,0,0x20401);e.flags=0x182;
 xsim_sys_kevent_id(42,&e,1,0,0,0,0,0x20401);
 uint64_t id=42;struct event *arena=&e;int count=1;
 xsim_fixture_deliver(&id,&arena,&count);
 if(mode[0]=='f')unote[1]=0;
 xsim_fixture_mach_receive(unote,0,unote);e.flags=2;
 xsim_sys_kevent_id(42,&e,1,0,0,0,0,0x20401);
 xsim_fixture_hid_create(0);xsim_fixture_port_set_queue(&live,(void*)1);
 printf("handled=%d\n",handled);fflush(stdout);
 if(mode[0]=='f')xsim_fixture_hid_close(&hid);
 FILE *f=fopen(stage,"w");fclose(f);
 return 0;
}
int main(int argc,char **argv){
 struct rlimit core={0,0};setrlimit(RLIMIT_CORE,&core);
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);signal(SIGTERM,terminate);
 mode=argv[3];stage=argv[4];
 FILE *f=fopen(argv[1],"w");fprintf(f,"ready");fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 pthread_t t;pthread_create(&t,0,worker,0);pthread_join(t,0);
 while(1)pause();
}
'''


class TeardownObserverTests(unittest.TestCase):
    def test_renderer_injections_present_once(self):
        text = observer.renderer()
        self.assertEqual(text.count('gdb.events.exited.connect(exited)'), 1)
        self.assertIn("*HID.get('fixture', {}).items()):", text)
        self.assertIn('not is_iokit', text)
        compile(text[text.index('python\n') + 7:text.rindex('end\n')], 'renderer', 'exec')

    def test_iokit_spec_names_close_and_null_port_sites(self):
        spec = observer.hid_spec()
        self.assertEqual(spec['sites']['_IOHIDEventSystemClose'], 'hid-close')
        self.assertEqual(spec['sites']['_IONotificationPortSetDispatchQueue'], 'port-set-queue')
        self.assertEqual(spec['port_field'], 0x60)
        self.assertNotIn('fixture', spec)

    def test_no_exit_after_boundary_is_unobserved(self):
        armed = [dict(kind=k) for k in observer.HID_KINDS]
        result = observer.classify_hidwake([], dict(armed=armed, outcome='stall-observed', exit=None), 10.0)
        self.assertEqual(result['verdict'], 'unobserved')
        self.assertEqual(observer.classify_udata([], {})['verdict'], 'unobserved')

    def test_teardown_exit_without_close_is_verified(self):
        final, records, boundary = self.capture('teardown')
        hid = observer.classify_hidwake(records, final, boundary)
        self.assertEqual(hid['verdict'], 'verified', hid)
        self.assertEqual(hid['teardown_counts']['hid-release'], 1)
        self.assertEqual(hid['teardown_counts']['port-destroy'], 1)
        self.assertEqual(hid['counts']['hid-close'], 0)
        self.assertEqual(final['exit']['exit_code'], 0)
        udata = observer.classify_udata(records, final)
        self.assertEqual(udata['verdict'], 'verified', udata)

    def test_null_port_close_fault_fails_both(self):
        final, records, boundary = self.capture('fault')
        self.assertEqual(final['outcome'], 'fault-observed')
        hid = observer.classify_hidwake(records, final, boundary)
        self.assertEqual(hid['verdict'], 'fails', hid)
        self.assertTrue(hid['null_port_set_queue'])
        self.assertEqual(hid['close_calls'][0]['port_field'], '0000000000000000')
        self.assertEqual(observer.classify_udata(records, final)['verdict'], 'fails')

    def capture(self, mode):
        root = observer.STORAGE / 'synthetic'
        root.mkdir(parents=True, exist_ok=True)
        d = Path(tempfile.mkdtemp(prefix=mode + '-', dir=root))
        (d / 'fixture.c').write_text(SOURCE)
        # The HID entry sites must resolve from a loaded shared object by name,
        # not from symbols compiled into the executable.
        start = SOURCE.index('__attribute__((noinline)) long xsim_sys_kevent_id')
        end = SOURCE.index('static void terminate')
        functions = SOURCE[start:end]
        declarations = '\n'.join(line.split('{', 1)[0].replace('__attribute__((noinline)) ', '') + ';'
                                 for line in functions.splitlines() if line.startswith('__attribute__'))
        executable = SOURCE[:start] + declarations + '\n' + SOURCE[end:]
        library = SOURCE[:start] + functions
        (d / 'fixture.c').write_text(executable)
        (d / 'sites.c').write_text(library)
        pin = hashlib.sha256((executable + library).encode()).hexdigest()
        artifact = Path('/mnt/DATA/xsim-linux-cache/teardown-observer-fixtures') / pin
        if shutil.which('cc'):
            result = subprocess.run(['cc', '-shared', '-fPIC', '-g', '-O0', '-o',
                                     str(d / 'libsites.so'), str(d / 'sites.c')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run(['cc', '-g', '-O0', '-pthread', '-no-pie', '-o',
                                     str(d / 'fixture'), str(d / 'fixture.c'), '-L' + str(d),
                                     '-lsites', '-Wl,-rpath,$ORIGIN'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            artifact.mkdir(parents=True, exist_ok=True)
            if not (artifact / 'fixture').exists():
                shutil.copyfile(d / 'libsites.so', artifact / 'libsites.so')
                (artifact / 'libsites.so').chmod(0o555)
                shutil.copyfile(d / 'fixture', artifact / 'fixture')
                (artifact / 'fixture').chmod(0o555)
                (artifact / 'manifest.json').write_text(json.dumps(dict(
                    source_sha256=pin, binary_sha256=observer.base.sha(d / 'fixture'),
                    library_sha256=observer.base.sha(d / 'libsites.so'))))
                (artifact / 'manifest.json').chmod(0o444)
        else:
            manifest = json.loads((artifact / 'manifest.json').read_text())
            self.assertEqual(manifest['source_sha256'], pin)
            self.assertEqual(manifest['binary_sha256'], observer.base.sha(artifact / 'fixture'))
            self.assertEqual(manifest['library_sha256'], observer.base.sha(artifact / 'libsites.so'))
            shutil.copyfile(artifact / 'libsites.so', d / 'libsites.so')
            shutil.copyfile(artifact / 'fixture', d / 'fixture')
            (d / 'fixture').chmod(0o555)
        (d / 'observer.gdb').write_text(observer.renderer())
        child = subprocess.Popen([str(d / 'fixture'), str(d / 'ready'), str(d / 'go'), mode, str(d / 'stage')],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        debugger = None
        try:
            deadline = time.monotonic() + 3
            while not (d / 'ready').exists() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue((d / 'ready').exists())
            command = [str(observer.r3.DEBUGGER), '-q', '-nx', '-batch', '-iex', 'set non-stop off',
                       '-p', str(child.pid), '-x', str(d / 'observer.gdb')]
            started = time.time()
            debugger = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                env=dict(os.environ, XSIM_UNOTE_FIXTURE_RELEASE=str(d / 'go'), PYTHONPATH=str(observer.ROOT),
                         XSIM_UNOTE_DELIVER_SITE='{}', XSIM_TEARDOWN_HID=json.dumps(observer.hid_spec(True))))
            boundary = None
            if mode == 'teardown':
                deadline = time.monotonic() + 8
                while not (d / 'stage').exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue((d / 'stage').exists())
                boundary = time.time()
                child.send_signal(signal.SIGTERM)
            stdout, stderr = debugger.communicate(timeout=15)
            (d / 'gdb.stdout').write_text(stdout)
            (d / 'gdb.stderr').write_text(stderr)
            (d / 'receipt.json').write_text(json.dumps(dict(
                command=command, exit_code=debugger.returncode, elapsed_seconds=time.time() - started,
                observer_sha256=observer.base.sha(Path(observer.__file__)),
                renderer_sha256=observer.base.sha(d / 'observer.gdb'),
                apple_image_sha256=None, provider_snapshot_sha256=None)))
            self.assertEqual(debugger.returncode, 0, stdout + stderr)
            records, final = observer.r3.parse_renderer_output(stdout)
            self.assertIsNotNone(final, stdout + stderr)
            self.assertEqual(final['exceptions'], [], stdout)
            self.assertNotIn('observer-error', final.get('reason', ''))
            self.assertEqual(set(observer.HID_KINDS), {a['kind'] for a in final['armed']
                                                     if a['kind'] in observer.HID_KINDS})
            self.assertIn('libsites.so', final['initial_maps'])
            self.assertIn('SIGTRAP', [s['signal'] for s in final.get('signals', [])])
            out, err = child.communicate(timeout=5)
            (d / 'fixture.stdout').write_text(out)
            (d / 'terminal.json').write_text(json.dumps(dict(returncode=child.returncode)))
            self.assertTrue(out.startswith('handled=3\n'), out)
            if mode == 'teardown':
                self.assertEqual(final['outcome'], 'incomplete')
                self.assertEqual(final['reason'], 'process-exited-without-fault')
                self.assertIn('SIGTERM', [s['signal'] for s in final['signals']])
                self.assertIn('teardown', out)
                self.assertEqual(child.returncode, 0)
            else:
                self.assertIn('detached', final['detach'].lower())
                self.assertEqual(child.returncode, -signal.SIGSEGV)
            return final, final['kevents'], boundary if boundary is not None else started
        finally:
            if debugger and debugger.poll() is None:
                debugger.kill()
                debugger.communicate()
            if child.poll() is None:
                child.kill()
            child.communicate()


if __name__ == '__main__':
    unittest.main()
