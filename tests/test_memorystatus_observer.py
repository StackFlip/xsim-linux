"""Qualify the same capture callback before attaching to original Apple code."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from observer_fixture import observer_prefix
from tools.memorystatus_observer import script


class MemorystatusObserverTest(unittest.TestCase):
    def test_signals_arguments_and_fault(self):
        if not shutil.which('gdb') and not os.environ.get('XSIM_OBSERVER_TEST_CONTAINER'):
            self.skipTest('gdb unavailable; set the owned observer container')
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root / '.cache/large') as temporary:
            work = Path(temporary).resolve()
            source = work / 'synthetic.c'
            source.write_text('''#include <signal.h>
#include <stdio.h>
#include <stdint.h>
static void ordinary(int sig) { (void)sig; puts("ordinary-signal-delivered"); }
__attribute__((noinline)) static void request(uint32_t command, int pid,
    uint32_t flags, void *buffer, unsigned long size) {
  (void)command; (void)pid; (void)flags; (void)buffer; (void)size;
  __asm__ volatile("mov $440, %eax\\n.globl observer_site\\nobserver_site: nop");
}
int main(void) {
  char buffer[16] = "unchanged";
  setbuf(stdout, NULL);
  signal(SIGRTMIN+1, ordinary);
  raise(SIGRTMIN+1);
  raise(SIGTRAP);
  puts("after-program-trap");
  raise(SIGSTOP);
  raise(SIGCONT);
  puts("after-holder-signals");
  request(9, 81, 17, buffer, sizeof buffer);
  printf("after-breakpoint buffer=%s\\n", buffer);
  *(volatile int *)0 = 1;
}
''')
            binary = work / 'synthetic'
            subprocess.run(['cc', '-g', '-O0', str(source), '-o', str(binary)], check=True)
            observer = work / 'observer.gdb'
            observer.write_text(script(fixture=True).replace('{binary}', str(binary)))
            command = observer_prefix(default_container='xsim-native-aux') + [
                'gdb', '-nx', '-batch', '-x', str(observer)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=20)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            for marker in ('ordinary-signal-delivered', 'after-program-trap',
                           'after-holder-signals',
                           'after-breakpoint buffer=unchanged', 'received signal SIGSEGV', 'rip'):
                self.assertIn(marker, output)
            calls = [json.loads(line.split('XSIM_MEMORYSTATUS_CALL ', 1)[1])
                     for line in output.splitlines() if line.startswith('XSIM_MEMORYSTATUS_CALL ')]
            self.assertEqual(len(calls), 1, output)
            self.assertEqual({key:calls[0][key] for key in
                             ('syscall','command','pid','flags','buffersize')},
                             dict(syscall=440, command=9, pid=81, flags=17, buffersize=16))
            if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                saved = Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE']) / 'memorystatus'
                saved.mkdir(parents=True, exist_ok=True)
                for name in ('synthetic.c', 'observer.gdb'):
                    (saved/name).write_bytes((work/name).read_bytes())
                (saved/'output.txt').write_text(output)
