"""Run the exact reused renderer through real signal/trap/fault qualification."""
import unittest
from unittest.mock import patch
from tools import observe_display_container_error as observer
from tests import test_lsd_registration_observer as fixture

class DisplayContainerErrorTests(fixture.RegistrationObserverTests):
    def setUp(self):
        self.renderer=patch('tests.test_lsd_registration_observer.render',observer.render)
        self.renderer.start();self.addCleanup(self.renderer.stop)

    def test_capture_has_no_inferior_calls_or_software_breakpoints(self):
        text=observer.render(dict())
        self.assertIn('BP_HARDWARE_BREAKPOINT',text)
        self.assertNotIn('gdb.execute("call ',text)
        self.assertIn('SIG35',text)

    def test_authentication_dependency_is_the_checked_site_helper(self):
        from tools.observer_mapped_image import checked_image_site
        self.assertTrue(callable(checked_image_site))

    def test_controller_reaps_debugger_and_preserves_synthetic_fault(self):
        import hashlib,json,subprocess,tempfile,time
        from pathlib import Path
        from tests.test_lsd_registration_observer import SOURCE
        from tools.run_display_owned_server import identity
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            d=Path(tmp);(d/'fixture.c').write_text(SOURCE)
            subprocess.run(['cc','-static','-g','-O0',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
            symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
            c=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['path'],stages=dict(path=dict(vm=symbols['fixture_path'],once=False,capture=dict(path='string(rdx)'))),release_path=str(d/'go'))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),'fault'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                import sys
                code='import json,sys;sys.path.insert(0,sys.argv[5]);from tools import observe_display_container_error as o;o.config=lambda *args:json.loads(sys.argv[4]);o.attach(int(sys.argv[1]),sys.argv[2],10,sys.argv[3])'
                run=subprocess.run([sys.executable,'-c',code,str(child.pid),str(d),identity(child.pid)['birth'],json.dumps(c),str(Path(observer.__file__).parent)],capture_output=True,text=True,timeout=20)
                self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                child.communicate(timeout=3);self.assertEqual(child.returncode,-11)
                row=json.loads((d/'command.json').read_text());self.assertTrue(row['echild'])
                result=(d/'gdb.stdout').read_text();self.assertIn('fault_delivery',result);self.assertIn('"error": null',result)
            finally:
                if child.poll() is None:child.kill()
                child.wait()

    def test_every_capture_image_must_be_mapped_before_attach(self):
        c=dict(image='/main',images=dict(native=dict(image='/native')))
        self.assertFalse(observer.dependencies_mapped(c,'/main'))
        self.assertTrue(observer.dependencies_mapped(c,'/main\n/native'))

    def test_pending_callers_are_captured_before_detach(self):
        script=observer.render({})
        self.assertLess(script.index('thread apply all bt 24'),script.index("gdb.execute('detach'"))

    def test_successful_system_result_arms_continuation_with_four_sites(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            image=Path(tmp)/'System/Library/Frameworks/CoreServices.framework/CoreServices'
            image.parent.mkdir(parents=True);image.write_bytes(b'fixture')
            c=observer.config('lsd',Path(tmp))
        active=set(c['initial'])
        for role in ['result','url_constructed','system_caller','user_entry','user_query','query_result','user_path','user_return','user_consumed']:
            spec=c['stages'][role]
            self.assertIn(role,active)
            active.difference_update(spec.get('remove',[]));active.discard(role)
            active.update(spec.get('static_add',[])+spec.get('add',[]))
            self.assertLessEqual(len(active),4)
        self.assertEqual(c['stages']['result']['vm'],0xc0f9e)
        self.assertEqual(c['stages']['user_query']['vm'],0xc166b)
