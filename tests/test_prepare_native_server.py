"""Keep native rebuild inputs pinned without overwriting local modifications."""

import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import prepare_native_server as preparation


class PreparationTests(unittest.TestCase):
    def test_recorded_patch_is_repeatable_and_rejects_additional_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()

            def git(*arguments):
                return subprocess.run(["git", "-C", str(source), *arguments], check=True,
                                      capture_output=True, text=True).stdout

            git("init", "--quiet")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "commit.gpgsign", "false")
            (source / "kernel.c").write_text("before\n")
            git("add", "kernel.c")
            git("commit", "--quiet", "-m", "Baseline")
            revision = git("rev-parse", "HEAD").strip()
            (source / "kernel.c").write_text("after\n")
            recorded = root / "fix.patch"
            recorded.write_text(git("diff", "--binary", "HEAD"))
            git("add", "kernel.c")
            (source / "kernel.c").write_text("after\nsecond patch\n")
            second = root / "second.patch"
            second.write_text(git("diff", "--binary"))
            git("restore", "--staged", "kernel.c")
            (source / "kernel.c").write_text("before\n")

            preparation.verify_repository(source, revision)
            preparation.apply_expected_patches(source, [recorded])
            preparation.apply_expected_patches(source, [recorded, second])
            preparation.apply_expected_patches(source, [recorded, second], verify_only=True)
            self.assertEqual((source / "kernel.c").read_text(), "after\nsecond patch\n")
            (source / "kernel.c").write_text("after\nunrecorded change\n")
            with self.assertRaisesRegex(ValueError, "local modifications differ"):
                preparation.apply_expected_patches(source, [recorded, second])
            self.assertIn("unrecorded change", (source / "kernel.c").read_text())
            with self.assertRaisesRegex(ValueError, "expected revision"):
                preparation.verify_repository(source, "0" * 40)

    def test_support_hash_failure_preserves_existing_file_and_does_not_fetch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "support.c"
            file.write_bytes(b"local modification")
            expected = hashlib.sha256(b"official source").hexdigest()
            with patch.object(preparation, "SUPPORT_FILES", {"support.c": expected}), \
                    patch.object(preparation.urllib.request, "urlopen") as request:
                with self.assertRaisesRegex(ValueError, "SHA-256 differs"):
                    preparation.prepare_support(root)
                request.assert_not_called()
            self.assertEqual(file.read_bytes(), b"local modification")


if __name__ == "__main__":
    unittest.main()
