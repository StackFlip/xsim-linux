from pathlib import Path
import tempfile
import unittest

from tools.freeze_capture import freeze
from tools.run_simulator_bootstrap import verify_snapshot


class FreezeCaptureTests(unittest.TestCase):
    def test_frozen_snapshot_passes_shared_verification_and_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "evidence"
            (source / "nested").mkdir(parents=True)
            (source / "nested/a.json").write_text("{}")
            (source / "b.txt").write_text("b")
            single = root / "inventory.json"
            single.write_text("[]")
            result = freeze("capture-v1", "test-kind", [source, single], large=root / "large", extra={"note": "x"})
            manifest = verify_snapshot(root / "large/capture-v1")
            self.assertEqual(result["files"], 3)
            self.assertEqual(set(manifest["files"]), {"evidence/nested/a.json", "evidence/b.txt", "inventory.json"})
            self.assertEqual(manifest["kind"], "test-kind")
            self.assertEqual(manifest["note"], "x")
            self.assertEqual((root / "large/capture-v1/evidence/b.txt").stat().st_mode & 0o222, 0)
            self.assertEqual(single.read_text(), "[]")
            with self.assertRaises(FileExistsError):
                freeze("capture-v1", "test-kind", [single], large=root / "large")
            with self.assertRaisesRegex(ValueError, "does not exist"):
                freeze("capture-v2", "test-kind", [root / "missing"], large=root / "large")


if __name__ == "__main__":
    unittest.main()
