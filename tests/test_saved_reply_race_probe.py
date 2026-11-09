"""Qualify the saved-reply race probe: compile, symbols, structure, runner."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import re
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'tools/saved_reply_race_probe.c'
from tools import run_saved_reply_race_probe

class SavedReplyRaceTests(unittest.TestCase):
 def test_probe_compiles(self):
  with tempfile.TemporaryDirectory() as d:
   subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-c',str(SRC),'-o',d+'/p.o'],check=True,capture_output=True)

 def test_tbd_covers_probe_symbols_and_links(self):
  with tempfile.TemporaryDirectory() as d:
   obj=d+'/p.o'
   subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-c',str(SRC),'-o',obj],check=True,capture_output=True)
   nm=subprocess.run(['/usr/lib/llvm-19/bin/llvm-nm',obj],check=True,capture_output=True,text=True).stdout
   undefined={line.split()[-1] for line in nm.splitlines() if ' U ' in line}
   exports=set(re.findall(r'_\w+',run_saved_reply_race_probe.TBD_TEXT))
   exports={e for e in exports if e not in ('x86_64','macos','dyld_stub_binder')}|{'dyld_stub_binder'}
   missing={u for u in undefined if u not in exports and u!='dyld_stub_binder'}
   self.assertFalse(missing,str(missing))
   tbd=Path(d)/'lib.tbd';tbd.write_text(run_saved_reply_race_probe.TBD_TEXT)
   subprocess.run(['/usr/bin/ld64.lld-19','-arch','x86_64','-platform_version','macos','11.0','11.0','-pie','-e','_main','-o',d+'/probe',obj,str(tbd)],check=True,capture_output=True)
   kind=subprocess.run(['file',d+'/probe'],check=True,capture_output=True,text=True).stdout
   self.assertIn('Mach-O 64-bit x86_64 executable',kind)

 def test_probe_structure(self):
  s=SRC.read_text()
  self.assertIn('signal(30,handler)',s)
  self.assertIn('signal(31,handler)',s)
  self.assertIn('kr==14',s)
  self.assertIn('kr==0',s)
  self.assertIn('mach_thread_self',s)
  self.assertIn('mach_port_deallocate',s)
  self.assertIn('usleep(rng()%400)',s)  # nested second signal during handler RPCs
  self.assertIn('spin',s)
  self.assertIn('stop',s)
  self.assertIn('rpc_error',s)
  self.assertEqual(s.count('semaphore_signal(sems[i])'),4)
  for token in ('pthread_kill(waiters[i],30)','pthread_kill(waiters[i],31)','semaphore_wait(sems[a->idx])'):
   self.assertIn(token,s)
  # attempt 1: an uncoordinated killer flood re-interrupted the client's own
  # interrupt handling; rounds must now be barrier-paced per waiter and no
  # killer thread may exist.
  self.assertNotIn('static void* killer',s)
  self.assertIn('round_cnt[a->idx]++',s)
  self.assertIn('await_round',s)
  self.assertIn('round_stalled idx=%d rounds=%u',s)
  # attempt 1 exited 0 with empty stdout because the buffered summary was
  # never flushed; attempt 2 aborted at dyld bind on _stdout, which the
  # runtime's libsystem_c does not export. Every printf site must flush
  # and stdout/setvbuf must not be referenced at all.
  self.assertNotIn('stdout,',s.replace('empty stdout',''))
  self.assertNotIn('setvbuf',s)
  self.assertEqual(s.count('fflush(0);'),4)
  self.assertIn('progress t=%d.%03d',s)
  self.assertIn('done=%d/%d stalled=%d timeout_waits=%u',s)
  # a wedged waiter (lost reply) must not block the summary: waiters are
  # not joined.
  self.assertIn('not joined on purpose',s)
  # waiters must be created before the threads that signal them
  self.assertLess(s.index('args[i].idx=i'),s.index("pthread_create(&sig,0,signaller,0)"))

 def test_runner_cli(self):
  subprocess.run(['python3','-m','tools.run_saved_reply_race_probe','--help'],cwd=ROOT,check=True,capture_output=True)

 def test_runner_pins(self):
  self.assertEqual(run_saved_reply_race_probe.SNAPSHOT[:8],'816d6820')
  self.assertTrue(run_saved_reply_race_probe.PROBE_SRC.exists())

if __name__=='__main__':
 unittest.main()
