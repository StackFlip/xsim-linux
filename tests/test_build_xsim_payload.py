from pathlib import Path
import json
import tempfile
import unittest
from tools.build_xsim_payload import compose
from tools.build_xsim import sha

class PayloadTests(unittest.TestCase):
    def test_frozen_payload_receipt_and_services(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('display/wire','display/shmem','display/IOSurface.framework','viewer'):
                (root/name).mkdir(parents=True)
            (root/'viewer/xsim-display').write_text('viewer')
            (root/'display/sfb-listener').write_text('listener')
            for name in ('bootstrap-host-rendezvous','bootstrap-numeric-exec','bootstrap-runtime-launch'):
                (root/'display'/name).write_text('helper')
            compose(root)
            kit=root/'host-kit'
            receipt=json.loads((kit/'snapshot.json').read_text())
            for name,digest in receipt['files'].items():
                self.assertEqual(sha(kit/name),digest)
                self.assertEqual((kit/name).stat().st_mode & 0o222,0)
            specs=json.loads((kit/'bridge/ui-bridge-manifest.json').read_text())
            self.assertEqual(len(specs['host_processes_in_order']),3)
