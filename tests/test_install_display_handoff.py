import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import install_display_handoff as installer


class InstallDisplayHandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.snapshot = self.root / 'snapshot'
        bridge = self.snapshot / 'bridge'
        bridge.mkdir(parents=True)
        (bridge / 'ui-bridge-manifest.json').write_text(json.dumps({
            'argv': ['/Volumes/SystemRoot' + installer.OLD + '/sfb-listener'],
            'viewer': installer.OLD + '/xsim-display'}))
        (bridge / 'sfb-listener').write_bytes(b'frozen bridge')
        (bridge / 'sfb-listener').chmod(0o555)
        self.freeze(bridge)
        self.freeze(self.snapshot)
        self.prefix = self.root / 'bootstrap-owned-prefix'
        self.large_patch = patch.object(installer, 'LARGE', self.root)
        self.large_patch.start()
        self.addCleanup(self.large_patch.stop)

    def freeze(self, directory):
        files = {}
        for file in directory.rglob('*'):
            if file.is_file():
                file.chmod(file.stat().st_mode & ~0o222)
                files[str(file.relative_to(directory))] = hashlib.sha256(file.read_bytes()).hexdigest()
        manifest = directory / 'snapshot.json'
        manifest.write_text(json.dumps({'runtime_apple_files_modified': False, 'files': files}))
        manifest.chmod(0o444)

    def test_copy_and_rebase_without_changing_frozen_bytes(self):
        result = installer.install(self.snapshot, self.prefix)
        target = self.prefix.with_name(self.prefix.name + '-bridge')
        self.assertEqual((target / 'sfb-listener').read_bytes(), b'frozen bridge')
        self.assertTrue((target / 'sfb-listener').stat().st_mode & 0o111)
        self.assertFalse((target / 'sfb-listener').stat().st_mode & 0o222)
        plan = json.loads(self.prefix.with_name(self.prefix.name + '-display-launch-plan.json').read_text())['launch_plan']
        self.assertEqual(plan['argv'], ['/Volumes/SystemRoot' + str(target) + '/sfb-listener'])
        self.assertEqual(plan['viewer'], str(target) + '/xsim-display')
        self.assertEqual(result['bridge_snapshot_sha256'], installer.sha256(self.snapshot / 'bridge/snapshot.json'))
        self.assertFalse(self.prefix.exists(), 'installation must not prevent Darling prefix initialization')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            installer.install(self.snapshot, self.prefix)

    def test_tampered_snapshot_is_rejected_before_prefix_creation(self):
        file = self.snapshot / 'bridge/sfb-listener'
        file.chmod(0o644)
        file.write_bytes(b'tampered bridge')
        file.chmod(0o444)
        with self.assertRaisesRegex(ValueError, 'hash differs'):
            installer.install(self.snapshot, self.prefix)
        self.assertFalse(self.prefix.exists())

    def test_escape_and_unowned_prefixes_are_rejected(self):
        for prefix in (self.root / 'kernel-prefix', self.root / 'bootstrap-a/../bootstrap-b', Path('bootstrap-relative')):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                installer.install(self.snapshot, prefix)

    def test_existing_symlink_is_not_followed(self):
        self.prefix.mkdir()
        self.prefix.with_name(self.prefix.name + '-bridge').symlink_to(self.root / 'missing')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            installer.install(self.snapshot, self.prefix)
