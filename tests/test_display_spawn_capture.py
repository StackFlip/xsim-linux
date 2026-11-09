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
