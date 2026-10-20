"""Qualify ordinary signals, a breakpoint and fault before a real stack attach."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from observer_fixture import observer_prefix
from tools.aux_stack_observer import script


class AuxStackObserverTest(unittest.TestCase):
    def test_signals_breakpoint_and_fault(self):
        if not shutil.which('gdb') and not os.environ.get('XSIM_OBSERVER_TEST_CONTAINER'):
            self.skipTest('gdb unavailable; set XSIM_OBSERVER_TEST_CONTAINER to the owned container')
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root / '.cache/large') as temporary:
            work = Path(temporary).resolve()
            source = work / 'synthetic.c'
            source.write_text('''#include <signal.h>
#include <stdio.h>
static void ordinary(int sig) { (void)sig; puts("ordinary-signal-delivered"); }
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
            binary = work / 'synthetic'
            subprocess.run(['cc', '-g', '-O0', str(source), '-o', str(binary)], check=True)
            observer = work / 'observer.gdb'
            observer.write_text(script(fixture=True))
            command = observer_prefix(default_container='xsim-native-aux') + [
                'gdb', '-nx', '-batch', '-x', str(observer), str(binary)]
            # observer_prefix returns [] when GDB is installed on the host.
            result = subprocess.run(command, capture_output=True, text=True, timeout=20)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            for marker in ('ordinary-signal-delivered', 'after-program-trap',
                           'observer-breakpoint', 'after-breakpoint',
                           'received signal SIGSEGV', 'main', 'rip',
                           'XSIM_STACK_MEMORY', 'XSIM_STACK_FRAME'):
                self.assertIn(marker, output)
            if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                saved = Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE']) / 'aux-stack'
                saved.mkdir(parents=True, exist_ok=True)
                (saved / 'synthetic.c').write_text(source.read_text())
                (saved / 'observer.gdb').write_text(observer.read_text())
                (saved / 'output.txt').write_text(output)
