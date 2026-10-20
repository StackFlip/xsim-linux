"""Reject caller-created verifier captures before emitting server inputs."""
import json
from pathlib import Path
import tempfile
import unittest

from tools.compile_main_verdict import compile_record


class CompileMainVerdictTests(unittest.TestCase):
    def test_unapproved_capture_cannot_emit_accepted_record(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            # A self-consistent manifest and caller-created ACCEPT cannot become
            # the independently approved frozen verifier result.
            (folder/'snapshot.json').write_text(json.dumps({
                'runtime_apple_files_modified': False, 'files': {},
                'verdict': 'ACCEPT', 'policy_sha256': '0'*64}))
            output = folder/'main-verdict.hpp'
            with self.assertRaisesRegex(ValueError, 'Unapproved verifier capture'):
                compile_record(folder, output)
            self.assertFalse(output.exists())
