import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('resource_build',ROOT/'tools/build_getattrlist_resource_identifier.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
class BuildTests(unittest.TestCase):
    def test_snapshot_rejects_changed_payload_and_unlisted_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'value').write_bytes(b'object');(p/'value').chmod(0o444)
            (p/'snapshot.json').write_text(json.dumps({'files':{'value':b.sha(p/'value')}}))
            pin=b.sha(p/'snapshot.json');b.verify(p,pin)
            (p/'extra').write_bytes(b'unknown')
            with self.assertRaises(AssertionError):b.verify(p,pin)
            (p/'extra').unlink();(p/'value').chmod(0o644);(p/'value').write_bytes(b'changed')
            with self.assertRaises(AssertionError):b.verify(p,pin)

    def test_authenticated_base_parameters_and_escape_refusal(self):
        from inspect import signature
        self.assertEqual(list(signature(b.build).parameters),['out','base_root','pin','build_subdir'])
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(AssertionError):b.build(Path(d)/'out',Path(d),'invalid','../outside')
