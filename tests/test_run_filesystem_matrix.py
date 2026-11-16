import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.run_filesystem_matrix import verify

class VerificationTests(unittest.TestCase):
    def test_modified_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'payload').write_bytes(b'original')
            (p/'receipt.json').write_text(json.dumps({'outputs':{'payload':{'sha256':hashlib.sha256(b'original').hexdigest()}}}))
            self.assertEqual(verify(p)['records'],1)
            (p/'payload').write_bytes(b'changed')
            with self.assertRaises(ValueError):verify(p)
