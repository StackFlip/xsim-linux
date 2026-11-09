"""Check frozen workloop-only receiving composition and unchanged objects."""
import json
from pathlib import Path
import unittest
from tools import build_workloop_registry_provider as builder
from tools.build_filesystem_identity import sha, verify_snapshot

class WorkloopRegistryProviderTests(unittest.TestCase):
    def test_base_and_frozen_composition(self):
        self.assertEqual(sha(builder.BASE/'snapshot.json'),
            'd6144f0a40f402c7478e299e758290110501ec943487d4a67a1d336a9c755177')
        provider=builder.OUT/'provider'
        verify_snapshot(provider)
        receipt=json.loads((provider/'workloop-registry-provenance.json').read_text())
        self.assertEqual(receipt['changed_objects'],['objects/workloop.o'])
        self.assertGreater(len(receipt['unchanged_objects']),40)
        for name,digest in receipt['unchanged_objects'].items():
            self.assertEqual(sha(builder.OUT/'build'/name),digest)
            self.assertEqual(sha(builder.OBJECTS/name),digest)
        for name,digest in receipt['unchanged_payloads_before_metadata'].items():
            if name=='handoff.json':continue
            self.assertEqual(sha(provider/name),digest)
        self.assertEqual(sha(builder.OUT/'build/source/workloop.c'),receipt['source_sha256'])
