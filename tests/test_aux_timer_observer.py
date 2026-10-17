"""Exercise the actual observer signal policy before an Apple-process attach."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.aux_timer_observer import SIGNAL_POLICY


class AuxTimerObserverTest(unittest.TestCase):
    def test_signals_breakpoint_and_fault(self):
        container = os.environ.get("XSIM_OBSERVER_TEST_CONTAINER")
        gdb = shutil.which("gdb")
        if not gdb and not container:
            self.skipTest("gdb unavailable; set XSIM_OBSERVER_TEST_CONTAINER for offline container test")
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root / ".cache/large") as directory:
            work = Path(directory).resolve()
            source = work / "synthetic.c"
            source.write_text('''#include <signal.h>
#include <stdio.h>
static void ordinary(int sig) { puts("ordinary-signal-delivered"); }
__attribute__((noinline)) void marker(void) { puts("after-breakpoint"); }
int main(void) {
  setbuf(stdout, NULL);
  signal(SIGRTMIN+1, ordinary);
  raise(SIGRTMIN+1);
  raise(SIGTRAP);
  puts("after-program-trap");
  marker();
  *(volatile int *)0 = 1;
}
''')
            binary = work / "synthetic"
            subprocess.run(["gcc", "-g", "-O0", str(source), "-o", str(binary)], check=True)
            script = work / "observer.gdb"
            script.write_text(SIGNAL_POLICY + '''break marker
commands
silent
printf "observer-breakpoint\\n"
continue
end
run
info registers rip
bt
quit
''')
            command = (["docker", "exec", "--user", "root", container, "gdb"] if container else [gdb])
            result = subprocess.run(command + ["-nx", "-batch", "-x", str(script), str(binary)],
                                    text=True, capture_output=True, timeout=20)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            for marker in ("ordinary-signal-delivered", "after-program-trap", "observer-breakpoint",
                           "after-breakpoint", "received signal SIGSEGV", "main"):
                self.assertIn(marker, output)


if __name__ == "__main__":
    unittest.main()
