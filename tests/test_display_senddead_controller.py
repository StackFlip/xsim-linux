"""Pin the original SFB sites and the owned lifecycle selection."""
import unittest
from tools import observer_mapped_image
from tools.run_display_senddead import IMAGE, INIT, OVERLAY, PREFIX, SHA, SITES
from xsim.macho import MachO
import hashlib

class SendDeadControllerTests(unittest.TestCase):
    def test_original_named_sites(self):
        # This is the same read-only image used by the live observer.
        data=IMAGE.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),SHA)
        image=MachO(data)
        self.assertEqual([image.symbols[s['symbol']]+s.get('offset',0) for s in SITES],
                         [0xa93b,0xa9d8,0xaa00])
        self.assertEqual(image.symbols[INIT],0xa892)
        self.assertEqual(PREFIX.name,'display-ofd-r7-prefix')
        self.assertEqual(OVERLAY.name,'display-state-control-r3-overlay')
