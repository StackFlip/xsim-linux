import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from observe_display_registration_request import header, read_memory, sample
from run_display_owned_server import identity
from test_display_memory_warning_observer import FIXTURE as BASE_FIXTURE
FIXTURE=BASE_FIXTURE.replace('int main(int argc,char**argv){','static unsigned msg[6]={0x1513,24,123,456,0,789};\nint main(int argc,char**argv){printf("%p\\n",(void*)msg);fflush(stdout);')
ROOT=Path('/mnt/DATA/xsim-linux-cache/display-registration-request-20261028-r1')

class PassiveRequest(unittest.TestCase):
 def _reap_fixture(self, target):
  if target.poll() is None: target.kill()
  target.wait(timeout=10)
  if target.stdout is not None: target.stdout.close()

 def test_signal_counts_natural_fault_and_no_helper(self):
  ROOT.mkdir(exist_ok=True)
  with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
   d=Path(tmp);(d/'fixture.c').write_text(FIXTURE)
   if shutil.which('cc'):
    subprocess.run(['cc','-pthread',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
   else:
    frozen=ROOT/'fixture-frozen';self.assertEqual((frozen/'fixture.c').read_text(),FIXTURE)
    self.assertEqual(hashlib.sha256((frozen/'fixture').read_bytes()).hexdigest(),json.loads((frozen/'manifest.json').read_text())['sha256']);shutil.copy2(frozen/'fixture',d/'fixture')
   for observed in (False,True):
    for fault in (False,True):
     gate=d/f'gate-{observed}-{fault}';leaf=d/'memory_warning_simulation';leaf.touch()
     target=subprocess.Popen([str(d/'fixture'),str(gate),str(leaf)]+(['fault'] if fault else []),stdout=subprocess.PIPE)
     self.addCleanup(self._reap_fixture,target)
     address=int(target.stdout.readline(),16)
     if observed:
      row=sample(target.pid,identity(target.pid)['birth'],address,24)
      self.assertEqual(row['header'],dict(bits=0x1513,size=24,remote=123,local=456,voucher=0,id=789))
      self.assertNotIn(identity(target.pid)['state'],('T','t','Z','X'))
      with self.assertRaises(ValueError):sample(target.pid,'wrong-birth',address,24)
     gate.touch();stdout,_=target.communicate(timeout=10)
     self.assertEqual(stdout,b'COUNTS_OK\n');self.assertEqual(target.returncode,-signal.SIGILL if fault else 0)
     with self.assertRaises(ChildProcessError):os.waitpid(target.pid,os.WNOHANG)
 def test_memory_bounds(self):
  for size in (0,65537):
   with self.assertRaises(ValueError):read_memory(os.getpid(),1,size)
 def test_transport_frame_and_receive_only(self):
  from observe_display_registration_request import transport_frames,pending_sample
  from unittest.mock import patch
  import struct
  frame=struct.pack('<IIIIQiIIIIIQ',38,60,60,0,0x1234,0x314002,0,4096,0xa03,0,0,0)
  stack=frame+b'\0'*16
  parsed=transport_frames(stack,0x1000,60,60)
  self.assertEqual(len(parsed),1);self.assertEqual(parsed[0]['send_size'],0)
  self.assertEqual(transport_frames(frame,0x1000,60,60),parsed)
  self.assertFalse(transport_frames(stack,0x1000,61,60))
  with patch('observe_display_registration_request.Path.read_text',side_effect=['47 0 0 0 0 0 0 0x1000 0x1','1000-2000 rw-p 0 0 0']),patch('observe_display_registration_request.read_memory',return_value=stack),patch('observe_display_registration_request.sample',return_value={'header':{'id':1023}}):
   row=pending_sample(1,'birth',60,60)
  self.assertIsNone(row['outgoing_header']);self.assertIsNone(row['outgoing_bytes'])
 def test_bounded_log_refuses_replacement(self):
  from observe_display_registration_request import BoundedLog
  with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
   p=Path(tmp)/'log';p.write_bytes(b'history\n');log=BoundedLog(p)
   with p.open('ab') as f:f.write(b'fresh\n')
   self.assertEqual(log.read(),['fresh'])
   p.rename(p.with_suffix('.old'));p.write_bytes(b'other\n')
   with self.assertRaisesRegex(ValueError,'rotated'):log.read()
