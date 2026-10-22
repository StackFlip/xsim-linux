"""The diagnostic observer must preserve a refused request and ordinary signals."""
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MemoryEntryObserverTests(unittest.TestCase):
    def test_refusal_forwarding_and_signal_disposition(self):
        cc = shutil.which("cc")
        self.assertIsNotNone(cc)
        source = r'''
#include <stdint.h>
#include <signal.h>
#include <stdlib.h>
#include <unistd.h>
extern void xsim_memory_entry_observer_enable(void);
extern int xsim_fixture_observe_entry(uint32_t, uint64_t *, uint64_t, int, uint32_t *, uint32_t);
static int calls, error_value = 19;
static volatile sig_atomic_t seen;
int *xsim_fixture_errno(void) { return &error_value; }
int mach_make_memory_entry_64(uint32_t task, uint64_t *size, uint64_t address,
                              int permission, uint32_t *object, uint32_t parent) {
    if (task != 259 || !size || *size != 6 || address != 0x123456 ||
        permission != 0x500001 || !object || *object != 0 || parent || error_value != 19) _exit(91);
    ++calls; *size = 0; *object = 0; error_value = 23; return 46;
}
static void ordinary(int signo) {
    if (signo == SIGRTMIN + 1) seen |= 1;
    if (signo == SIGTRAP) seen |= 2;
}
int main(void) {
    struct sigaction action = {0}; action.sa_handler = ordinary;
    sigaction(SIGRTMIN + 1, &action, 0); sigaction(SIGTRAP, &action, 0);
    xsim_memory_entry_observer_enable();
    uint64_t size = 6; uint32_t object = 0;
    int result = xsim_fixture_observe_entry(259, &size, 0x123456, 0x500001, &object, 0);
    if (result != 46 || size || object || calls != 1 || error_value != 23) return 92;
    raise(SIGRTMIN + 1);
#if defined(__x86_64__)
    __asm__ volatile("int3");
#else
    raise(SIGTRAP);
#endif
    if (seen != 3) return 93;
    write(1, "ordinary-signals-preserved\n", 27);
    raise(SIGSEGV);
    return 94;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "fixture.c").write_text(source)
            compile_result = subprocess.run(
                [cc, "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-DXSIM_MEMORY_ENTRY_OBSERVER_TEST",
                 "-Wall", "-Wextra", "-Werror", str(ROOT / "native/display/memory_entry_observer.c"),
                 str(path / "fixture.c"), "-o", str(path / "fixture")], capture_output=True, text=True, timeout=30)
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            result = subprocess.run([str(path / "fixture")], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, -signal.SIGSEGV, result.stdout + result.stderr)
            self.assertIn("phase=entry task=259", result.stdout)
            self.assertIn("size=6 offset=0x123456 permission=0x500001", result.stdout)
            self.assertIn("phase=return result=46 size=0 object=0 errno=23", result.stdout)
            self.assertIn("ordinary-signals-preserved", result.stdout)


if __name__ == "__main__":
    unittest.main()
