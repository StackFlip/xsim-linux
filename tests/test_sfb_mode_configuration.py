"""Reject display metadata that does not describe its profile and Qt output."""
import hashlib
import json
from pathlib import Path
import plistlib
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SFBModeConfigurationTests(unittest.TestCase):
    def test_selected_profile_and_measured_refresh_must_match(self):
        from tools.freeze_sfb_mode_addon import checked_configuration
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='sfb-mode-config-') as tmp:
            directory = Path(tmp)
            profile = directory / 'synthetic-profile.plist'
            profile.write_bytes(plistlib.dumps(dict(mainScreenWidth=640, mainScreenHeight=960,
                                                   mainScreenScale=2.0, modelIdentifier='synthetic-device')))
            configuration = dict(device_profile=str(profile),
                                 device_profile_sha256=hashlib.sha256(profile.read_bytes()).hexdigest(),
                                 width=640, height=960, preferred_ui_scale=2,
                                 refresh_source='QScreen::refreshRate', refresh_available=True,
                                 refresh_hz=59.94, refresh_centihz=5994, pixel_format='BGRA', colorspace=1, hdr=0)
            path = directory / 'configuration.json'
            path.write_text(json.dumps(configuration))
            self.assertEqual(checked_configuration(path)['model_identifier'], 'synthetic-device')
            for field, value in [('width', 641), ('device_profile_sha256', '0' * 64),
                                 ('preferred_ui_scale', 2.0), ('refresh_available', False),
                                 ('refresh_hz', 60.0), ('refresh_centihz', 0), ('pixel_format', 'HDR')]:
                with self.subTest(field=field):
                    path.write_text(json.dumps(dict(configuration, **{field: value})))
                    with self.assertRaises(ValueError):
                        checked_configuration(path)


if __name__ == '__main__':
    unittest.main()
