"""Qualify the non-attaching display launcher before it observes Apple code."""
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DisplayWaitStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='display-wait-')
        cls.addClassCleanup(cls.temp.cleanup)
        cls.directory = Path(cls.temp.name)
        cls.waiter = cls.directory / 'wait-status-exec'
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror',
                        str(ROOT / 'native/display/wait_status_exec.c'), '-o', str(cls.waiter)],
                       check=True, capture_output=True, timeout=20)
        source = cls.directory / 'ordinary-signals-then-fault.c'
        source.write_text('''#include <signal.h>
#include <sys/resource.h>
#include <unistd.h>
static void ordinary(int signo) { (void)signo; }
int main(void) {
    struct rlimit no_core = {0, 0};
    setrlimit(RLIMIT_CORE, &no_core);
    alarm(3);
    signal(SIGRTMIN+1, ordinary);
    signal(SIGTRAP, ordinary);
    raise(SIGRTMIN+1);
    raise(SIGTRAP);
    write(1, "ordinary_signals_delivered=2\\n", 29);
    raise(SIGSEGV);
    return 1;
}
''')
        cls.fixture = cls.directory / 'ordinary-signals-then-fault'
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', str(source), '-o', str(cls.fixture)],
                       check=True, capture_output=True, timeout=20)

    def test_reports_normal_exit(self):
        result = subprocess.run([str(self.waiter), '/bin/sh', '-c', 'exit 7'],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        self.assertIn('raw_status=1792 signal=0 exit_status=7', result.stdout)

    def test_ordinary_signals_then_fault_report_actual_wait_status(self):
        result = subprocess.run([str(self.waiter), str(self.fixture)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 128 + signal.SIGSEGV, result.stdout + result.stderr)
        self.assertIn('ordinary_signals_delivered=2', result.stdout)
        self.assertIn(f'signal={signal.SIGSEGV} exit_status=-1', result.stdout)


if __name__ == '__main__':
    unittest.main()
