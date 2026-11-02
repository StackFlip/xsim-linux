import json
from pathlib import Path
import tempfile
import unittest
from tools.receive_bootstrap_stat_family import verify
from tools.run_bootstrap_lsd_user_container import sha

class StatFamilyReceivingTests(unittest.TestCase):
    def test_frozen_payload_and_mutation_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'snapshot'
            root.mkdir()
            payload = root / 'provider'
            payload.write_bytes(b'provider')
            manifest = root / 'snapshot.json'
            manifest.write_text(json.dumps(dict(files={'provider': sha(payload)})))
            pin = sha(manifest)
            payload.chmod(0o444)
            manifest.chmod(0o444)
            root.chmod(0o555)
            try:
                verify(root, pin)
                payload.chmod(0o644)
                with self.assertRaises(AssertionError): verify(root, pin)
                payload.write_bytes(b'changed')
                payload.chmod(0o444)
                with self.assertRaises(AssertionError): verify(root, pin)
            finally:
                root.chmod(0o755)
