import unittest
from pathlib import Path
from unittest.mock import patch
from tools.prepare_clean_boot import prepare_tree

class PreparationTests(unittest.TestCase):
    def test_existing_tree_refused_before_install(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            with patch('subprocess.run') as run:
                with self.assertRaises(FileExistsError):prepare_tree('/unused',Path(root))
                run.assert_not_called()

    def test_prefix_is_initialized_by_darling(self):
        import inspect
        from tools import prepare_clean_boot
        text=inspect.getsource(prepare_clean_boot.prepare_tree)
        self.assertNotIn('prefix.mkdir()',text)

    def test_socket_path_limit_in_bytes(self):
        from tools.prepare_clean_boot import validate_prefix, MAX_PREFIX_BYTES
        self.assertEqual(MAX_PREFIX_BYTES, 65)
        validate_prefix('/' + 'a' * (MAX_PREFIX_BYTES - 1))
        with self.assertRaisesRegex(ValueError, 'limit is 65 bytes'):
            validate_prefix('/' + 'a' * MAX_PREFIX_BYTES)
        with self.assertRaises(ValueError):
            validate_prefix('/' + 'é' * (MAX_PREFIX_BYTES // 2 + 1))

    def test_long_path_refused_before_creating_tree(self):
        import tempfile
        with tempfile.TemporaryDirectory() as parent:
            root = Path(parent) / ('a' * 80)
            with patch('subprocess.run') as run:
                with self.assertRaisesRegex(ValueError, 'launchd socket'):
                    prepare_tree('/unused', root)
                run.assert_not_called()
            self.assertFalse(root.exists())

    def test_service_account_prepared_before_launch(self):
        import inspect
        from tools import prepare_clean_boot
        text=inspect.getsource(prepare_clean_boot.prepare_tree)
        self.assertIn("'DPREFIX='+str(prefix), 'darling', '--help'", text)
        self.assertIn('account = add_account(prefix)', text)
        self.assertLess(text.index("'darling', '--help'"), text.index('account = add_account(prefix)'))

    def test_global_defaults_do_not_disable_ui_initializer(self):
        import inspect
        from tools import prepare_clean_boot
        text=inspect.getsource(prepare_clean_boot.prepare_tree)
        self.assertIn("v['Bootstrap']['Child'].pop('XSIM_RUNTIME_HOST_INIT', None)", text)

    def test_resume_rejects_changed_overlay_link(self):
        import tempfile
        from tools import prepare_clean_boot as subject
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'tree';root.mkdir();runtime=Path(tmp)/'runtime';runtime.mkdir()
            (runtime/'image').write_text('apple')
            for name in ('device','ui-device','overlay'):(root/name).mkdir()
            (root/'overlay/image').symlink_to('/wrong')
            with patch.object(subject,'RT',runtime):
                with self.assertRaisesRegex(ValueError,'overlay link differs'):
                    subject.prepare_tree('/unused',root,resume=True)
