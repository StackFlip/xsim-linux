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

    def test_complete_protocol_parser_preserves_special_and_unmanaged_calls(self):
        with tempfile.TemporaryDirectory(dir=builder.DATA) as work:
            p=Path(work);generator=p/'generator.py'
            generator.write_text('import pathlib,sys\npathlib.Path(sys.argv[1]).write_text("enum calls { dserver_callnum_s2c = 0x52cca11, dserver_callnum_invalid = 0, dserver_callnum_debug = DSERVER_CALL_UNMANAGED_FLAG | 77U, dserver_callnum_main_image_commit = 86U, dserver_callnum_csops_status = 87U, }; ")\n')
            table=builder.protocol_table(generator,p/'generated')
            self.assertEqual(table,dict(s2c=0x52cca11,invalid=0,debug=0x8000004d,main_image_commit=86,csops_status=87))

    def test_public_variant_requires_measured_complete_table(self):
        with tempfile.TemporaryDirectory(dir=builder.DATA) as work:
            p=Path(work);(p/'server-component').mkdir()
            (p/'server-component/receipt.json').write_text('{"exit_code": 0}')
            (p/'server-component/stdout').write_text('mapped_count=-70 mapped_fill=-70')
            with self.assertRaises(ValueError):builder.freeze_public_variant(p/'candidate',p/'adapter',p)
            self.assertFalse((p/'candidate').exists())

    def test_public_adapter_requires_complete_table_before_creating_outputs(self):
        with tempfile.TemporaryDirectory(dir=builder.DATA) as work:
            p=Path(work)
            with self.assertRaises(ValueError):builder.build_adapter(p/'adapter',p/'server',public=True)
            self.assertFalse((p/'adapter').exists())
