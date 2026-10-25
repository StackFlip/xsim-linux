import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import bootstrap_mapdb_carrier_receive as receiving


class ReceivingTests(unittest.TestCase):
    def test_fresh_selector_uses_shape_and_selector_not_historical_name(self):
        wire = bytearray(300)
        struct.pack_into('<6I', wire, 0, 0x131513, 300, 999, 777, 0, 0x40000000)
        wire[40:40 + len(receiving.SELECTOR)] = receiving.SELECTOR
        row = dict(stage='copied-user-header', role='request', wire_hex=wire.hex())
        self.assertTrue(receiving.current_request(row))
        wire[0] = 0
        row['wire_hex'] = wire.hex()
        self.assertFalse(receiving.current_request(row))

    def test_complete_readonly_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            p = root / 'payload'
            p.write_bytes(b'evidence')
            manifest = root / 'snapshot.json'
            manifest.write_text(json.dumps(dict(files={'payload': receiving.sha(p)})))
            expected = receiving.sha(manifest)
            p.chmod(0o444)
            manifest.chmod(0o444)
            root.chmod(0o555)
            try:
                self.assertEqual(receiving.verify_frozen(root, expected)['files']['payload'], receiving.sha(p))
                p.chmod(0o644)
                with self.assertRaisesRegex(ValueError, 'read-only'):
                    receiving.verify_frozen(root, expected)
            finally:
                root.chmod(0o755)

    def test_four_sites_preserve_paired_client(self):
        sites = receiving.observer_sites()
        self.assertEqual(len(sites), 4)
        self.assertEqual({s['name'] for s in sites}, {'rpc-send', 'rpc-recv', 'kevent-entry', 'kevent-return'})
