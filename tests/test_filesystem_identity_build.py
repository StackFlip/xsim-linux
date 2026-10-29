import json
from pathlib import Path
import tempfile
import unittest
from tools import build_filesystem_identity as builder
class BuildContractTests(unittest.TestCase):
    def test_rejects_changed_frozen_payload_and_escape(self):
        with tempfile.TemporaryDirectory(dir=builder.DATA) as name:
            p=Path(name);(p/'payload').write_bytes(b'original');(p/'payload').chmod(0o444)
            m={'files':{'payload':builder.sha(p/'payload')}}
            (p/'snapshot.json').write_text(json.dumps(m))
            builder.verify_snapshot(p)
            (p/'payload').chmod(0o644)
            with self.assertRaises(ValueError):builder.verify_snapshot(p)
            m['files']={'../outside':'unused'};(p/'snapshot.json').write_text(json.dumps(m))
            with self.assertRaises(ValueError):builder.verify_snapshot(p)
    def test_wrong_historical_wrapper_refuses(self):
        with self.assertRaises(ValueError):builder.historical(builder.ROOT/'native/darlingserver/filesystem-identity.hpp','0'*64)
