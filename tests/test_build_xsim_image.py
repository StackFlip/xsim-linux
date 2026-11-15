import tempfile
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from tools.build_xsim_image import build


class ImageTests(unittest.TestCase):
    def test_failed_source_build_refused_before_docker(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d,'receipt.json').write_text(json.dumps({'status':'failed'}))
            with patch('subprocess.run') as run:
                with self.assertRaisesRegex(ValueError,'did not succeed'):
                    build(d,'unused')
                run.assert_not_called()

    def test_changed_stage_refused_before_docker(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d,'darling/stage/core/file'); p.parent.mkdir(parents=True); p.write_text('changed')
            Path(d,'receipt.json').write_text(json.dumps({'status':'ok','outputs':{'darling/stage/core/file':{'sha256':'bad'}}}))
            with patch('subprocess.run') as run:
                with self.assertRaisesRegex(ValueError,'stage changed'):
                    build(d,'unused')
                run.assert_not_called()
