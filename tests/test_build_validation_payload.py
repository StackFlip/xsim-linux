import json
from pathlib import Path
import tempfile
import unittest
from tools.build_validation_payload import freeze
from tools.build_xsim import sha
class ValidationPayloadTests(unittest.TestCase):
    def test_frozen_copy_rejects_changed_input(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);s=root/'s';s.mkdir();(s/'tool').write_bytes(b'tool');(s/'tool').chmod(0o755)
            (s/'snapshot.json').write_text(json.dumps({'files':{'tool':sha(s/'tool')}}));pin=sha(s/'snapshot.json')
            freeze(s,root/'out',pin)
            self.assertEqual(sha(root/'out/tool'),sha(s/'tool'))
            self.assertEqual((root/'out/tool').stat().st_mode&0o777,0o555)
            self.assertEqual((root/'out').stat().st_mode&0o777,0o555)
            (root/'out').chmod(0o755)
            (s/'tool').write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError,'file changed'):freeze(s,root/'bad',pin)

    def test_binding_keeps_legacy_paths_private_and_read_only(self):
        from unittest.mock import patch
        from tools.build_validation_payload import bind_commands
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'validators').mkdir();target=root/'tool';target.mkdir();(target/'snapshot.json').write_text('{}')
            pin=sha(target/'snapshot.json')
            (root/'validators/bindings.json').write_text(json.dumps([dict(source='/legacy/tool',target=str(target),snapshot_sha256=pin)]))
            with patch('tools.build_validation_payload.VALIDATORS',{'test':('/legacy/tool',pin)}):
                commands=bind_commands(root)
            self.assertEqual(commands[0][-2:],[str(target),'/legacy/tool'])
            self.assertIn('remount,bind,ro',commands[1])
