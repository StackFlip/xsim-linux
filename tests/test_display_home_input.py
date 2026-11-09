"""Private-X input geometry and exact observer-engine signal qualification."""
import tempfile
import unittest
import subprocess
import time
from pathlib import Path
from unittest.mock import patch
from tools import run_display_home_input as task
from tests import test_lsd_registration_observer as fixture

class HomeInputTests(unittest.TestCase):
    def test_private_display_survives_client_disconnect(self):
        import os
        server=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0',
            '480x800x24','-nolisten','tcp','-noreset'],stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,text=True)
        try:
            display=task.private_display(':'+server.stdout.readline().strip())
            for _ in range(3):
                result=subprocess.run(['xwininfo','-root','-tree'],
                    env=dict(os.environ,DISPLAY=display),capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)
                time.sleep(.1)
        finally:
            server.terminate();server.wait(timeout=5);server.stdout.close()

    def test_desktop_never_accepts_real_display(self):
        for value in (':1', ':1.0', 'localhost:1', '', '1'):
            with self.assertRaises(ValueError):task.private_display(value)
        self.assertEqual(task.private_display(':93'), ':93')

    def test_coordinate_mapping_uses_icon_pixels_and_letterbox(self):
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'frame.png'
            im=Image.new('RGB',(1000,2000));ImageDraw.Draw(im).rectangle((750,900,950,1100),fill=(90,90,90));im.save(path)
            result=type('Result',(),dict(stdout='text\tleft\ttop\twidth\theight\nSettings\t780\t1120\t140\t35\n',args=['tesseract']))()
            with patch.object(task.subprocess,'run',return_value=result):row=task.point(path,'Settings')
            self.assertEqual(row['source_point'],[850,1000])
            self.assertEqual(row['point'],[380,400])
            self.assertEqual(row['offset'],[40,0])

    def test_search_fade_is_not_an_app_transition(self):
        from PIL import Image
        before=Image.new('RGB',(100,1000))
        after=before.copy();after.putpixel((50,840),(255,255,255))
        self.assertFalse(task.content_changed(before,after))
        after.putpixel((50,400),(255,255,255))
        self.assertTrue(task.content_changed(before,after))

    def test_exact_engine_signals_trap_fault(self):
        # The production renderer is identical to the qualified clock engine;
        # exercise RT signal, breakpoint trap, fault and detach in that engine.
        with patch.object(fixture,'render',task.clock.engine.render):
            fixture.RegistrationObserverTests().capture('fault')

    @patch.dict(task.os.environ, XSIM_SINGLE_SETTINGS_TAP='0')
    def test_calendar_waits_five_minutes_and_skips_requested_bootstrap(self):
        for elapsed, requested, expected in [(299,False,None),(301,False,'Calendar'),(301,True,None)]:
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);(root/'ui-logs').mkdir()
                if requested:
                    (root/'ui-logs/com.apple.SpringBoard.stderr.log').write_text('Asked to bootstrap app<com.apple.Preferences>')
                controller=task.InputController(root,':93')
                controller.taps=[dict(label='Settings')];controller.last=1000
                with patch.object(task.time,'time',return_value=1000+elapsed):
                    controller.check(True,[dict(kind='cf_delivery')])
                self.assertEqual(controller.pending,expected)

    def test_single_settings_tap_never_falls_back(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(task.os.environ, XSIM_SINGLE_SETTINGS_TAP='1'):
            controller=task.InputController(d, ':93')
            controller.taps=[dict(label='Settings')];controller.last=1
            with patch.object(task.time,'time',return_value=602):
                self.assertEqual(controller.check(True,[dict(kind='cf_delivery')]),'ten-minutes-after-last-tap')
            self.assertIsNone(controller.pending)

    def test_launcher_has_no_mirror(self):
        import inspect
        self.assertNotIn('ffplay',inspect.getsource(task.launch))
        self.assertNotIn(":1",inspect.getsource(task.launch))

    def test_three_persistent_hid_sites(self):
        cfg=task.hid_configuration(dict(pid=4,start_ticks='5'),'/SimulatorHID')
        self.assertEqual(len(cfg['initial']),3)
        self.assertEqual([cfg['stages'][n]['vm'] for n in cfg['initial']],[0x5e3c,0x9b91,0x814d])
        self.assertTrue(all(s['once'] is False for s in cfg['stages'].values()))
        self.assertIn('BP_HARDWARE_BREAKPOINT',task.clock.engine.render(cfg))
