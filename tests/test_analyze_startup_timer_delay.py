import unittest
from types import SimpleNamespace
from tools.analyze_startup_timer_delay import resolve

class TimerResolutionTests(unittest.TestCase):
    def test_slide_and_nearest_symbol(self):
        image=SimpleNamespace(segments=[SimpleNamespace(address=0x1000,size=0x100)],symbols={'receive':0x1010,'send':0x1080})
        self.assertEqual(resolve(image,0x700000,0x701015),dict(pc='0x701015',vm='0x1015',symbol='receive',offset=5))
        self.assertIsNone(resolve(image,0x700000,0x702000))
        self.assertIsNone(resolve(image,0x700000,0x701001))
