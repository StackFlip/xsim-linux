import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class DormantTaskPolicyTests(unittest.TestCase):
    def test_actual_patch_state_and_category_functions(self):
        patch = (ROOT / "native/patches/darlingserver-task-policy-state-v28.patch").read_text()
        # Include unchanged hunk context: function declarations may be context
        # even when their entire bodies change. Removed lines are excluded.
        additions = "\n".join(line[1:] for line in patch.splitlines()
                              if line.startswith(("+", " ")) and not line.startswith("+++"))
        blocks = []
        for name in ("TASK POLICY STATE", "TASK CATEGORY POLICY"):
            begin = additions.index("/* BEGIN XSIM " + name)
            end = additions.index("/* END XSIM " + name + " */", begin)
            blocks.append(additions[begin:end])
        with tempfile.TemporaryDirectory() as temporary:
            directory = pathlib.Path(temporary)
            (directory / "task_policy_functions.inc").write_text("\n".join(blocks))
            binary = directory / "task-policy"
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=undefined", "-fno-sanitize-recover=all",
                            "-I", str(ROOT / "native"), "-I", str(directory),
                            str(ROOT / "tests/task_policy_state_fixture.c"),
                            "-o", str(binary)], check=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("unknown_fails_closed=1", result.stdout)
