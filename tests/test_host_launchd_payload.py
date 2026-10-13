import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.prepare_bootstrap_provider import host_launchd_payload


class HostLaunchdPayloadTests(unittest.TestCase):
    def test_legacy_snapshot_requires_no_host_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(host_launchd_payload(Path(directory), {'files': {}}))

    def test_undeclared_host_binary_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'host-launchd').write_bytes(b'host')
            with self.assertRaises(ValueError):
                host_launchd_payload(root, {'files': {}})

    def test_declared_capability_and_bytes_are_both_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / 'host-launchd'
            image.write_bytes(b'host')
            digest = hashlib.sha256(image.read_bytes()).hexdigest()
            info = root / 'host-launchd-provenance.json'
            metadata = {'source_commit': 'e947f0d5a3c6bba27e3631d9bf0da2a9840e6894',
                        'host_launchd_sha256': digest,
                        'capabilities': {'importance_watch': False}}
            info.write_text(json.dumps(metadata))
            files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (image, info)}
            image.chmod(0o444)
            info.chmod(0o444)
            self.assertTrue(host_launchd_payload(root, {'files': files}))
            info.chmod(0o644)
            metadata['capabilities']['importance_watch'] = True
            info.write_text(json.dumps(metadata))
            info.chmod(0o444)
            files[info.name] = hashlib.sha256(info.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                host_launchd_payload(root, {'files': files})
