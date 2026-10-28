import unittest
from tools.run_native_lsd_volume_attributes import relocate, BASE, STAGE, PREFIX, D
class ControllerTests(unittest.TestCase):
    def test_own_prefix_and_stage_only(self):
        self.assertEqual(relocate([str(BASE/'device'),str(D/'bprp'),'apple']),[str(STAGE/'device'),str(PREFIX),'apple'])

    def test_overlay_links_keep_original_targets_at_new_depth(self):
        import tempfile
        from pathlib import Path
        from tools.run_native_lsd_volume_attributes import relocate_overlay
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);old=root/'old';new=root/'deeper/new'
            old.mkdir();new.mkdir(parents=True)
            (root/'runtime').mkdir();(old/'sbin').symlink_to('../runtime')
            (new/'sbin').symlink_to('../runtime')
            relocate_overlay(old,new)
            self.assertEqual((new/'sbin').resolve(),root/'runtime')

    def test_expected_snapshot_required_before_container_lifecycle(self):
        from unittest.mock import patch
        from tools import run_native_lsd_volume_attributes as c
        with patch.object(c,'verify_candidate_provider',side_effect=ValueError('snapshot mismatch')) as verify, patch.object(c.r,'run',side_effect=AssertionError('container lifecycle before authentication')):
            with self.assertRaisesRegex(ValueError,'snapshot mismatch'):c.main()
            verify.assert_called_once_with(c.BUILD/'provider',c.PROVIDER_PIN)

    def test_different_self_consistent_snapshot_is_rejected(self):
        import hashlib,json,tempfile
        from pathlib import Path
        from tools.run_native_lsd_volume_attributes import verify_candidate_provider
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);payload=root/'value';payload.write_bytes(b'candidate')
            manifest=root/'snapshot.json'
            manifest.write_text(json.dumps(dict(files={'value':hashlib.sha256(payload.read_bytes()).hexdigest()})))
            payload.chmod(0o444)
            expected=hashlib.sha256(manifest.read_bytes()).hexdigest()
            verify_candidate_provider(root,expected)
            manifest.write_text(json.dumps(dict(kind='another complete snapshot',files={'value':hashlib.sha256(payload.read_bytes()).hexdigest()})))
            with self.assertRaises(AssertionError):verify_candidate_provider(root,expected)
