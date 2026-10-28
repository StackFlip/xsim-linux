import hashlib
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from observe_display_handshake import find_target
from observe_display_send import Capture
from run_display_owned_server import identity


class HandshakeObserver(unittest.TestCase):
    def test_exact_argv_target_and_lifetime(self):
        target = Path('/proc/self/cmdline').read_bytes().split(b'\0')[0].decode()
        row = find_target(target)
        self.assertIsNotNone(row)
        self.assertEqual(row['birth'], identity(row['pid'])['birth'])
        self.assertIsNone(find_target(target+'-absent'))

    def test_uses_qualified_copy_transport_capture(self):
        import observe_display_handshake
        self.assertIs(observe_display_handshake.Capture, Capture)

    def test_wrapper_signals_fault_detach_and_wait(self):
        import json
        import signal
        import subprocess
        import tempfile
        import time
        from test_display_send_observer import FIXTURE, ROOT
        from observe_display_send import tracers
        ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            d=Path(tmp)
            (d/'fixture.c').write_text(FIXTURE)
            import shutil
            if shutil.which('cc'):
                subprocess.run(['cc','-pthread','-O0',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
            else:
                frozen=ROOT/('fixture-frozen-'+hashlib.sha256(FIXTURE.encode()).hexdigest())
                self.assertEqual((frozen/'fixture.c').read_text(),FIXTURE)
                shutil.copy2(frozen/'fixture',d/'fixture')
            target=subprocess.Popen([str(d/'fixture'),str(d/'go'),str(d/'end'),'fault'],stdout=subprocess.PIPE)
            observer=None
            try:
                self.assertEqual(target.stdout.readline(),b'READY\n')
                observer=subprocess.Popen([sys.executable,str(Path(__file__).resolve().parents[1]/'tools/observe_display_handshake.py'),'--target',str(d/'fixture'),'--output',str(d/'out'),'--arm-log',str(d/'arm')])
                deadline=time.monotonic()+15
                while not (d/'out/armed.json').exists():
                    self.assertIsNone(observer.poll());self.assertLess(time.monotonic(),deadline);time.sleep(.01)
                self.assertFalse((d/'out/selected.json').exists())
                (d/'arm').write_bytes(b'client_main_enter\n')
                deadline=time.monotonic()+15
                while not (d/'out/transport/ready.json').exists():
                    self.assertIsNone(observer.poll())
                    self.assertLess(time.monotonic(),deadline)
                    time.sleep(.01)
                (d/'go').touch()
                self.assertEqual(target.stdout.readline(),b'COUNTS_OK\n')
                (d/'out/stop').touch()
                self.assertEqual(observer.wait(timeout=20),0)
                self.assertFalse(any(tracers(target.pid).values()))
                self.assertTrue(json.loads((d/'out/transport/receipt.json').read_text())['echild'])
                (d/'end').touch()
                self.assertEqual(target.wait(timeout=10),-signal.SIGSEGV)
                with self.assertRaises(ChildProcessError):os.waitpid(observer.pid,os.WNOHANG)
            finally:
                if observer and observer.poll() is None:
                    (d/'out/stop').touch();observer.wait(timeout=20)
                if target.poll() is None:target.kill()
                target.wait();target.stdout.close()

    def test_rewritten_argv_requires_mapped_inode(self):
        from unittest.mock import patch, MagicMock
        proc=Path('/proc/123')
        st=MagicMock(st_ino=99,st_dev=os.makedev(8,1))
        with patch('observe_display_handshake.Path.iterdir',return_value=[proc]), patch('observe_display_handshake.Path.read_bytes',return_value=b'launchd_sim\0config\0'), patch('observe_display_handshake.Path.stat',return_value=st), patch('observe_display_handshake.Path.read_text',return_value='1000-2000 r-xp 0 08:01 99 /original'), patch('observe_display_handshake.identity',return_value={'pid':123,'birth':'1','state':'S'}):
            self.assertEqual(find_target('/Volumes/SystemRoot/overlay/launchd_sim')['pid'],123)
        with patch('observe_display_handshake.Path.iterdir',return_value=[proc]), patch('observe_display_handshake.Path.read_bytes',return_value=b'launchd_sim\0config\0'), patch('observe_display_handshake.Path.stat',return_value=st), patch('observe_display_handshake.Path.read_text',return_value='1000-2000 r-xp 0 08:01 98 /other'):
            self.assertIsNone(find_target('/Volumes/SystemRoot/overlay/launchd_sim'))
