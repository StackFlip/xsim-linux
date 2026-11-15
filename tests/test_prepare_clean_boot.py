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
