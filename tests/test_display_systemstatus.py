import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from tools import measure_display_render_present as display


class SystemStatusSelectionTests(unittest.TestCase):
    def test_opt_in_preserves_default_services_and_resets(self):
        with patch.object(display, "lifecycle", SimpleNamespace()):
            with patch.dict(os.environ, {'XSIM_DISPLAY_SYSTEMSTATUS': '1'}):
                display.select_lifecycle()
                self.assertIn('com.apple.systemstatusd', display.lifecycle.SERVICE_LABELS)
                self.assertEqual(display.lifecycle.ORIGINAL_SERVICE_LABELS, ('com.apple.systemstatusd',))
            with patch.dict(os.environ, {'XSIM_DISPLAY_SYSTEMSTATUS': '0'}):
                display.select_lifecycle()
                self.assertNotIn('com.apple.systemstatusd', display.lifecycle.SERVICE_LABELS)
                self.assertEqual(display.lifecycle.ORIGINAL_SERVICE_LABELS, ())

    def test_original_job_requires_relative_link_to_runtime_source(self):
        import json
        import plistlib
        from tools import measure_display_mapdb as lifecycle
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'runtime/System/Library/LaunchDaemons/com.apple.systemstatusd.plist'
            source.parent.mkdir(parents=True)
            source.write_bytes(plistlib.dumps({'Label': 'com.apple.systemstatusd'}))
            for config_name in ('configuration', 'ui-configuration'):
                config = root/config_name
                (config/'jobs').mkdir(parents=True)
                (config/'manifest.json').write_text(json.dumps({'runtime_root': str(root/'runtime'), 'generated_files': {}}))
            link = root/'configuration/jobs'/source.name
            link.symlink_to(os.path.relpath(source, link.parent))
            with patch.multiple(lifecycle, ROOT=root, SERVICE_LABELS=('com.apple.systemstatusd',), UI_LABELS=(), ORIGINAL_SERVICE_LABELS=('com.apple.systemstatusd',)):
                lifecycle.validate_composition()
                link.unlink()
                link.symlink_to(source)
                with self.assertRaises(AssertionError):
                    lifecycle.validate_composition()
                link.unlink()
                link.write_bytes(source.read_bytes())
                with self.assertRaises(AssertionError):
                    lifecycle.validate_composition()

    def test_backboard_renewal_does_not_attach_to_live_springboard(self):
        with patch.object(display, 'select_lifecycle'), patch.object(display, 'monitor'), \
                patch.object(display, 'finish_observation'), patch.object(display.lifecycle, 'observe') as observed:
            display.observe(backboard_only=True)
        self.assertEqual(observed.call_args.kwargs['role_pairs'], [('backboardd', 'usr/libexec/backboardd')])
        self.assertFalse(observed.call_args.kwargs['add_mapped_images'])
