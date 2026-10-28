"""Qualify the exception observer: signals, both throws, modeled NSException, fault."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from observer_fixture import observer_prefix, observer_path, signal_status

ROOT = Path(__file__).resolve().parents[1]


class BootstrapExceptionObserverTests(unittest.TestCase):
    def test_selector_ignores_its_own_command_text(self):
        """The mapping-based selector the round uses never matches command text."""
        sys.path.insert(0, str(ROOT))
        from tools.bootstrap_signal_target import targets
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for pid, mapping in ((1, '/usr/bin/python3'), (2, '/RuntimeRoot/usr/libexec/backboardd')):
                p = root / str(pid)
                p.mkdir()
                (p / 'stat').write_text(str(pid) + ' (fixture) S ' + ' '.join(['0'] * 18 + ['123']))
                (p / 'status').write_text('TracerPid:\t0\n')
                (p / 'cmdline').write_bytes(b'python3\0-c\0find /RuntimeRoot/usr/libexec/backboardd')
                (p / 'maps').write_text('400000-401000 r-xp 00000000 00:01 2 ' + mapping + '\n')
            self.assertEqual([r['pid'] for r in targets('/RuntimeRoot/usr/libexec/backboardd', root)], [2])

    def test_throws_and_fault(self):
        base = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT / '.cache/large')).resolve()
        saved = Path(tempfile.mkdtemp(prefix='exception-', dir=base))
        source, binary, ready, go = [saved / n for n in ('fixture.cpp', 'fixture', 'ready', 'go')]
        source.write_text(r'''
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <stdexcept>

// Modeled Objective-C exception, mirroring the class_ro_t read path verified from
// original libobjc's objc_debug_class_getNameRaw: bits at cls+0x20 (positive branch
// uses bits & 0xf007ffffffffff8 directly as the class_ro_t base), name at ro+0x18,
// ivar list at ro+0x30 with entsize 32, and the constant-string layout the observer
// decodes (flags +0x8, length +0xc, bytes pointer +0x10).
struct FakeRO {
    unsigned long long pad0[3];       // 0x00..0x17
    const char *name;                 // 0x18
    unsigned long long base_methods;  // 0x20
    unsigned long long base_protocols;// 0x28
    struct FakeIvarList *ivars;       // 0x30
};
struct FakeIvar {
    unsigned int *offset;
    const char *name;
    const char *type;
    unsigned int alignment;
    unsigned int size;
};
struct FakeIvarList {
    unsigned int entsize;
    unsigned int count;
    FakeIvar entries[2];
};
struct FakeClass {
    unsigned long long isa;
    unsigned long long superclass;    // 0x08: nil
    unsigned long long cache[2];      // 0x10..0x1f
    unsigned long long bits;          // 0x20: positive, points at FakeRO
};
struct FakeString {
    unsigned long long isa;
    unsigned int flags;               // 0x08
    unsigned int length;              // 0x0c
    const char *bytes;                // 0x10
};
struct FakeException {
    FakeClass *isa;                   // 0x00
    FakeString *name;                 // 0x08
    FakeString *reason;               // 0x10
};

static const char class_name_text[] = "XSIMModeledException";
static FakeIvarList g_ivars;
static FakeRO g_ro;
static FakeClass g_class;
static FakeString g_name = {0, 0x7c8, 4, "name"};
static FakeString g_reason = {0, 0x7c8, 20, "xsim modeled reason"};
static FakeException g_exception;
static unsigned int g_name_offset = 8;
static unsigned int g_reason_offset = 16;

static volatile sig_atomic_t handled;
static void handler(int s) { handled++; }
__attribute__((noinline)) void fixture_objc_exception_throw(void *object) {
    // The observer breakpoints this entry with rdi = exception object; the modeled
    // throw only exercises the observer's reads, so the body stays trivial.
    printf("modeled throw object=%p\n", object);
    fflush(stdout);
}
__attribute__((noinline)) void fault(void) { *(volatile int *)0 = 1; }

int main(int argc, char **argv) {
    g_ivars.entsize = 32;
    g_ivars.count = 2;
    g_ivars.entries[0] = {&g_name_offset, "name", "", 3, 8};
    g_ivars.entries[1] = {&g_reason_offset, "reason", "", 3, 8};
    g_ro.name = class_name_text;
    g_ro.ivars = &g_ivars;
    g_class.bits = (unsigned long long)&g_ro;
    g_exception = {&g_class, &g_name, &g_reason};
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN+1, handler);
    signal(SIGTRAP, handler);
    FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
    while(access(argv[2],F_OK)) usleep(10000);
    raise(SIGRTMIN+1);raise(SIGRTMIN+1);__asm__ volatile("int3");
    printf("handled=%d\n",handled);fflush(stdout);
    try {
        throw std::runtime_error("xsim cxx reason");
    } catch (const std::runtime_error &e) {
        printf("caught %s\n", e.what());
    }
    fixture_objc_exception_throw(&g_exception);
    fault();
}
''')
        build = ['g++', '-static', '-pthread', '-g', '-O0', '-no-pie', '-fno-omit-frame-pointer',
                 '-o', str(binary), str(source)]
        compiled = subprocess.run(build, capture_output=True, text=True, timeout=60)
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        symbols = subprocess.run(['nm', str(binary)], capture_output=True, text=True, timeout=30)
        self.assertEqual(symbols.returncode, 0, symbols.stderr)
        addresses = {}
        for line in symbols.stdout.splitlines():
            parts = line.split()
            if len(parts) == 3 and ('fixture_objc_exception_throw' in parts[2] or parts[2] == '__cxa_throw'):
                addresses[parts[2]] = int(parts[0], 16)
        self.assertIn('__cxa_throw', addresses, symbols.stdout)
        self.assertEqual(len(addresses), 2, addresses)
        objc_address = addresses[next(k for k in addresses if 'fixture_objc_exception_throw' in k)]
        prefix = observer_prefix()
        command = prefix + [str(binary), str(ready), str(go)]
        with (saved / 'fixture.stdout').open('w') as out, (saved / 'fixture.stderr').open('w') as err:
            process = subprocess.Popen(command, stdout=out, stderr=err)
        try:
            until = time.monotonic() + 10
            while not ready.exists() and time.monotonic() < until:
                time.sleep(.02)
            self.assertTrue(ready.exists(), 'fixture never became ready')
            pid = ready.read_text().strip()
            start = subprocess.check_output(prefix + ['python3', '-c',
                "from pathlib import Path;s=Path('/proc/%s/stat').read_text();print(s[s.rindex(')')+2:].split()[19])" % pid], text=True).strip()
            config = dict(starttime=start,
                          sites=dict(objc_throw=dict(kind='absolute', suffix=str(binary), address=objc_address),
                                     cxa_throw=dict(kind='absolute', suffix=str(binary), address=addresses['__cxa_throw'])),
                          modeled_exception={'class': 'XSIMModeledException', 'ivar_names': ['name', 'reason']},
                          backtrace_frames=16, max_throws=16, max_seconds=20)
            observe = observer_prefix(environment={'XSIM_EXCEPTION_CONFIG': json.dumps(config)}) + [
                'gdb', '-q', '-nx', '-batch', '-p', pid, '-ex', 'shell touch ' + str(go),
                '-x', observer_path('tools/bootstrap_exception_observer.py')]
            tick = time.monotonic()
            result = subprocess.run(observe, capture_output=True, text=True, timeout=40)
            (saved / 'gdb.stdout').write_text(result.stdout)
            (saved / 'gdb.stderr').write_text(result.stderr)
            row = json.loads(next(l.removeprefix('XSIM_EXCEPTION_RESULT ') for l in result.stdout.splitlines()
                                  if l.startswith('XSIM_EXCEPTION_RESULT ')))
            record = dict(command=observe, exit_code=result.returncode, elapsed_seconds=time.monotonic() - tick,
                          build=dict(command=build, exit_code=compiled.returncode,
                                     stdout=compiled.stdout, stderr=compiled.stderr),
                          symbols=addresses,
                          observer_sha256=hashlib.sha256((ROOT / 'tools/bootstrap_exception_observer.py').read_bytes()).hexdigest(),
                          fixture_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                          binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(), result=row)
            (saved / 'record.json').write_text(json.dumps(record, indent=2) + '\n')
            self.assertEqual(result.returncode, 0, result.stderr[:4000])
            self.assertEqual(row['outcome'], 'fault-observed', json.dumps(row)[:2000])
            self.assertEqual(row['armed_breakpoint_count'], 2, row.get('sites'))
            self.assertEqual(row['throw_count'], 2)
            self.assertEqual([r['signal'] for r in row['signals']], ['SIGTRAP', 'SIGSEGV'])
            self.assertIn('detached', row['detach'].lower())
            by_site = {r['site']: r for r in row['throws']}
            self.assertEqual(set(by_site), {'objc_throw', 'cxa_throw'})
            cxx = by_site['cxa_throw']['exception']
            self.assertIn('runtime_error', cxx['type_name'], cxx)
            objc = by_site['objc_throw']['exception']
            self.assertEqual(objc['class_chain'][0]['name'], 'XSIMModeledException', objc)
            self.assertEqual(objc['ivar_offsets'], {'name': 8, 'reason': 16}, objc)
            self.assertEqual(objc['strings']['name']['constant_layout']['length'], 4, objc['strings'])
            self.assertEqual(objc['strings']['name']['ascii_attempt'], 'name', objc['strings'])
            self.assertEqual(objc['strings']['reason']['ascii_attempt'], 'xsim modeled reason', objc['strings'])
            for throw in row['throws']:
                frames = [f for f in throw['frames'] if f.get('image')]
                self.assertTrue(frames, throw['frames'])
                self.assertTrue(all(f['image'] == 'fixture' for f in frames[:2]), throw['frames'])
                self.assertGreaterEqual(len(throw['frames']), 2, throw['frames'])
            fault = row['signals'][1]
            self.assertEqual(fault['site']['image'], 'fixture', fault['site'])
            self.assertIn('fault_address', fault)
            self.assertEqual(fault['site']['authenticated']['sha256'], record['binary_sha256'])
            self.assertTrue(fault['frames'], fault['frames'])
            self.assertEqual(fault['frames'][0]['image'], 'fixture', fault['frames'])
            snapshot = row['signals'][0]
            self.assertEqual(snapshot['site']['authenticated']['sha256'], record['binary_sha256'])
            process.wait(timeout=5)
            self.assertEqual(process.returncode, signal_status(signal.SIGSEGV))
            self.assertIn('handled=3', (saved / 'fixture.stdout').read_text())
            self.assertIn('caught xsim cxx reason', (saved / 'fixture.stdout').read_text())
            self.assertIn('modeled throw object=', (saved / 'fixture.stdout').read_text())
            (saved / 'qualification.json').write_text(json.dumps(dict(passed=True, **record), indent=2) + '\n')
            print('EXCEPTION_QUALIFICATION ' + str(saved), flush=True)
        finally:
            if process.poll() is None:
                if ready.exists():
                    subprocess.run(prefix + ['kill', '-KILL', ready.read_text().strip()], capture_output=True, timeout=5)


if __name__ == '__main__':
    unittest.main()
