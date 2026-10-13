"""Reject changed or writable handoffs before any display process can launch."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("display_provenance", Path(__file__).resolve().parents[1] / "tools/verify_display_provenance.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DisplaySnapshotBoundaryTests(unittest.TestCase):
    def test_changed_readonly_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            payload = root / "provider"
            payload.write_bytes(b"changed handoff")
            payload.chmod(0o444)
            snapshot = root / "snapshot.json"
            snapshot.write_text(json.dumps({"files": {"provider": hashlib.sha256(b"original handoff").hexdigest()}}))
            snapshot.chmod(0o444)
            with self.assertRaisesRegex(ValueError, "Changed or writable"):
                module.frozen(snapshot)

    def test_writable_payload_is_rejected_even_when_hash_matches(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            payload = root / "provider"
            payload.write_bytes(b"handoff")
            snapshot = root / "snapshot.json"
            snapshot.write_text(json.dumps({"files": {"provider": hashlib.sha256(payload.read_bytes()).hexdigest()}}))
            snapshot.chmod(0o444)
            with self.assertRaisesRegex(ValueError, "Changed or writable"):
                module.frozen(snapshot)

    def test_snapshot_cannot_escape_its_frozen_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            snapshot = Path(folder) / "snapshot.json"
            snapshot.write_text(json.dumps({"files": {"../provider": "0"*64}}))
            snapshot.chmod(0o444)
            with self.assertRaisesRegex(ValueError, "Unsafe snapshot entry"):
                module.frozen(snapshot)
