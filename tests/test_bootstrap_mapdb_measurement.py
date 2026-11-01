"""Exercise the exact engine/stack expressions through RT+1, int3 and fault."""
import unittest
from unittest.mock import patch
from tests import test_lsd_registration_observer as previous
from tools.measure_bootstrap_mapdb import render, configure

class MapdbMeasurementTests(unittest.TestCase):
    def test_signal_trap_fault_and_stack_capture(self):
        with patch.object(previous, 'render', render):
            previous.RegistrationObserverTests().capture('fault')

    def test_four_sites_during_runloop_receive(self):
        cfg = configure(dict(image='/unused',stages={}), None)
        armed = set(cfg['initial'])
        for role in ('registration_return','registration_log','runloop','receive','receive_return','receive'):
            spec = cfg['stages'][role]
            armed.remove(role)
            armed.update(spec.get('static_add', []) + spec.get('add', []))
            self.assertLessEqual(len(armed), 4)
        self.assertEqual(cfg['stages']['receive']['capture']['port'], 'rdi & 0xffffffff')

    def test_strace_signals_trap_and_fault(self):
        import subprocess, tempfile
        from pathlib import Path
        from tools.measure_bootstrap_mapdb import strace_command
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            d=Path(tmp)
            (d/'fixture.c').write_text('#include <signal.h>\n#include <unistd.h>\nstatic void h(int s){}\nint main(){signal(SIGRTMIN+1,h);signal(SIGTRAP,h);raise(SIGRTMIN+1);__asm__("int3");access("/mapdb-missing-fixture",0);*(volatile int*)0=1;}')
            subprocess.run(['cc','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
            p=subprocess.run(strace_command(d/'trace',[str(d/'fixture')]),capture_output=True,text=True)
            text=(d/'trace').read_text()
            self.assertIn('SIGRT_3',text)
            self.assertIn('SIGTRAP',text)
            self.assertIn('SIGSEGV',text)
            self.assertIn('"/mapdb-missing-fixture", F_OK) = -1 ENOENT',text)
            self.assertNotEqual(p.returncode,0)
