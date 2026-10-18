"""The v45 server is the accepted v44 patch sequence plus only the /v alias."""

from pathlib import Path
import unittest

from tools import build_afunix_v45_server as v45
from tools import prepare_native_server as preparation

ROOT = Path(__file__).resolve().parents[1]
# Patch identities recorded by the accepted v44 server build (ELF 16698759).
V44_SERVER_PATCH_COUNT = 27
V44_LAST_PATCH = "darlingserver-named-entry-serialization-v41.patch"


class AfunixServerSelectionTests(unittest.TestCase):
    def test_selection_is_v44_sequence_plus_alias(self):
        selected = v45.patches()
        names = [patch.name for patch in selected]
        self.assertEqual(len(names), V44_SERVER_PATCH_COUNT + 1)
        self.assertEqual(names[V44_SERVER_PATCH_COUNT - 1], V44_LAST_PATCH)
        self.assertEqual(names[-1], "darlingserver-afunix-prefix-alias-v45.patch")
        self.assertNotIn("darlingserver-signal-knote.patch", names)
        expected = [patch for patch in preparation.PATCHES
                    if patch.name != "darlingserver-signal-knote.patch"]
        self.assertEqual(selected[:-1], expected)

    def test_alias_patch_is_scoped_to_overlay_mount(self):
        text = v45.ALIAS_PATCH.read_text()
        added = [line[1:] for line in text.splitlines()
                 if line.startswith("+") and not line.startswith("+++")]
        code = "\n".join(line for line in added if not line.strip().startswith("//"))
        # Only a non-recursive bind of the prefix to /v; failure is a warning.
        self.assertIn('mount(prefix, "/v", NULL, MS_BIND, NULL)', code)
        self.assertNotIn("MS_REC", code)
        self.assertNotIn("exit(", code)
        self.assertIn("mount_ok:", text)
        self.assertEqual(text.count("@@ "), 1)

    def test_kernel_source_reports_xnu_datagram_errors(self):
        source = (ROOT / "native/afunix.c").read_text()
        self.assertIn("#define DARWIN_ENOBUFS 55", source)
        self.assertIn("#define DARWIN_EAGAIN 35", source)
        # The per-call non-waiting flag never changes descriptor status flags.
        self.assertNotIn("__linux_syscall(72,fd,4", source)


if __name__ == "__main__":
    unittest.main()
