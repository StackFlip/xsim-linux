"""The v46 fileport backend: patch selection, wire contract and live verdict."""

from pathlib import Path
import unittest

from tools import build_afunix_v45_server as v45
from tools import build_fileport_v46_server as v46
from tools import fileport_live_probe as live

ROOT = Path(__file__).resolve().parents[1]


class FileportServerSelectionTests(unittest.TestCase):
    def test_selection_is_v45_sequence_plus_fileport(self):
        selected = v46.patches()
        self.assertEqual(selected[:-1], v45.patches())
        self.assertEqual(selected[-1].name, "darlingserver-fileport-v46.patch")

    def test_rpc_is_appended_after_watchports(self):
        text = v46.FILEPORT_PATCH.read_text()
        generator = text.split("diff --git a/scripts/generate-rpc-wrappers.py")[1].split("diff --git")[0]
        added = [line for line in generator.splitlines() if line.startswith("+") and not line.startswith("+++")]
        removed = [line for line in generator.splitlines() if line.startswith("-") and not line.startswith("---")]
        # Appending keeps every existing call number.
        self.assertEqual(removed, [])
        self.assertTrue(any("('fileport', [" in line for line in added))
        self.assertIn("('value', 'uint64_t')]),\n+ # Appended after watchports", generator)

    def test_server_uses_real_fileport_kobject_and_release(self):
        text = v46.FILEPORT_PATCH.read_text()
        self.assertIn("fileport_alloc((struct fileglob*)file)", text)
        self.assertIn("ipc_port_copyout_send(fileport", text)
        self.assertIn("fileport_port_to_fileglob(", text)
        # The previous stub is replaced by a release that closes the reference.
        self.assertIn("-void fileport_releasefg(struct fileglob* fg) {\n-\tdtape_stub();", text)
        self.assertIn("close(file->fd);", text)


class FileportClientContractTests(unittest.TestCase):
    def test_errors_are_xnu_darwin_values(self):
        source = (ROOT / "native/fileport.c").read_text()
        for line in ("#define DARWIN_EBADF 9", "#define DARWIN_EINVAL 22",
                     "#define DARWIN_EMFILE 24", "#define ANON_INODE_FS_MAGIC 0x09041934L"):
            self.assertIn(line, source)
        # makefd marks the descriptor close-on-exec (XNU FP_CLOEXEC).
        self.assertIn("LINUX_F_SETFD, LINUX_FD_CLOEXEC", source)

    def test_null_only_makefd_is_disabled_with_backend(self):
        source = (ROOT / "native/filesystem.c").read_text()
        self.assertIn("#ifndef XSIM_FILEPORT_BACKEND\nlong xsim_sys_fileport_makefd", source)


def checkpoint(name, held, logger_inodes=("7",)):
    return {"name": name, "objects": {"held": held, "logger_inodes": list(logger_inodes)}}


def obj(kind, identity="0:1"):
    return {"kind": kind, "identity": identity}


class LiveVerdictTests(unittest.TestCase):
    def passing(self):
        logger, sender = obj("logger", "0:7"), obj("sender", "1:2")
        return [
            checkpoint("baseline", {}),
            checkpoint("after-sender-exit", {"server": [logger, sender]}),
            checkpoint("receiver-holds-logger", {"server": [logger, sender], "probe:5": [logger, sender]}),
            checkpoint("recipient-holds-copy", {"server": [logger, sender], "probe:5": [logger, sender],
                                                "probe:9": [logger, sender, logger]}),
            checkpoint("after-recipient-death", {"server": [logger, sender], "probe:5": [logger, sender]}),
            checkpoint("after-abandoned-and-inflight", {"server": [logger, sender], "probe:5": [logger]}),
            checkpoint("after-last-right-descriptor-open", {"probe:5": [logger]}),
            checkpoint("final", {}, ()),
        ]

    def test_complete_lifecycle_passes(self):
        verdict = live.verdict(self.passing(), 0, ["fileport_probe_passed=1"])
        self.assertTrue(verdict["passed"], verdict)

    def test_server_reference_left_after_last_right_fails(self):
        states = self.passing()
        states[6]["objects"]["held"]["server"] = [obj("logger", "0:7")]
        verdict = live.verdict(states, 0, ["fileport_probe_passed=1"])
        self.assertFalse(verdict["last_right_released_descriptor_kept"])
        self.assertFalse(verdict["passed"])

    def test_substituted_descriptor_identity_fails(self):
        states = self.passing()
        states[2]["objects"]["held"]["probe:5"] = [obj("logger", "0:8"), obj("sender", "1:2")]
        self.assertFalse(live.verdict(states, 0, ["fileport_probe_passed=1"])["receiver_descriptor_is_the_server_held_socket"])

    def test_other_run_objects_are_not_attributed(self):
        state = {"fds": [{"pid": 1, "nspid": "1", "fd": 30, "identity": "1:3",
                          "target": "/p/private/tmp/sender-58 (deleted)"},
                         {"pid": 1, "nspid": "1", "fd": 31, "identity": "1:4",
                          "target": "/p/private/tmp/sender-79"}], "unix": {}}
        held = live.classify(state, 1, "logger-79.sock", "79")["held"]["server"]
        self.assertEqual(sorted(o["kind"] for o in held), ["other-run", "sender"])


if __name__ == "__main__":
    unittest.main()
