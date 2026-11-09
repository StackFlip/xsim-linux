import unittest
from tools.run_display_spawn_capture import selected

class DisplaySpawnCaptureTests(unittest.TestCase):
    def test_exact_proxy_and_settings_label(self):
        self.assertTrue(selected(b'xpcproxy_sim\0UIKitApplication:com.apple.Preferences[abcd][rb-legacy]\0'))
        for argv in (b'xpcproxy_sim\0UIKitApplication:com.apple.Spotlight[abcd][rb-legacy]\0',
                     b'other\0UIKitApplication:com.apple.Preferences[abcd][rb-legacy]\0',
                     b'xpcproxy_sim\0UIKitApplication:com.apple.PreferencesSpoof[abcd][rb-legacy]\0',
                     b'xpcproxy_sim\0'):
            self.assertFalse(selected(argv))

    def test_half_minute_frame_schedule(self):
        from tools.capture_display_frames import Schedule
        s = Schedule(30)
        self.assertTrue(s.due(0,False))
        self.assertFalse(s.due(29,False))
        self.assertTrue(s.due(30,False))
        with self.assertRaises(ValueError): Schedule(0)

    def test_configuration_ignores_kernel_pseudo_mappings(self):
        from unittest.mock import patch
        from tools.run_display_spawn_capture import configuration, PROXY_SHA
        maps = "1000-2000 r-xp 00000000 00:00 0 /owned/libxsim_kernel_base.dylib\n2000-3000 r-xp 00004000 00:00 0 /original/xpcproxy_sim\n3000-4000 r-xp 00000000 00:00 0 [vdso]\n4000-5000 r-xp 00000000 00:00 0 /missing/native/library\n"
        with patch('pathlib.Path.is_file',lambda p: not str(p).startswith('/missing')), patch('pathlib.Path.read_bytes',return_value=b'\xca\xfe\xba\xbe'), patch('tools.run_display_spawn_capture.sha',return_value=PROXY_SHA):
            cfg = configuration(42,'123',maps,0x7e10)
            pinned = configuration(42,'123',maps,0x7e10,{'/missing/native/library': 'a'*64})
        self.assertEqual(len(cfg['images']),2)
        self.assertEqual(pinned['images']['/missing/native/library']['sha256'],'a'*64)
        self.assertEqual(cfg['stages']['request']['vm'],0x7e10)
        self.assertTrue(cfg['stages']['result']['finish'])
        self.assertNotIn('static_add',cfg['stages']['result'])

    def test_invoke_signature_signals_and_fault(self):
        from unittest.mock import patch
        from tests import test_systemstatus_spawn_observer as fixture
        from tools.run_display_spawn_capture import invoke_stages
        source = fixture.SOURCE.replace(
            'long spawn(int *pid,', 'long spawn(void *backend,int *pid,').replace(
            'spawn(0,"/original/xpcproxy_sim",', 'spawn(0,0,"/original/xpcproxy_sim",')
        with patch.object(fixture,'SOURCE',source), patch.object(fixture,'stages',invoke_stages):
            fixture.SpawnObserverTests('test_request_return_signals_and_fault').test_request_return_signals_and_fault()
