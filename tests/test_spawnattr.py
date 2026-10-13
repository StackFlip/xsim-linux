import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class SpawnAttributeTests(unittest.TestCase):
    def test_storage_and_syscall_rejection_without_fork_or_exec(self):
        with tempfile.TemporaryDirectory() as temporary:
            binary = pathlib.Path(temporary)/"spawnattr"
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-DXSIM_KERNEL_INIT_TEST", "-DXSIM_KERNEL_INIT_SPAWNATTR",
                            "-I", str(ROOT/"native"), str(ROOT/"tests/spawnattr_fixture.c"),
                            str(ROOT/"native/spawnattr.c"), str(ROOT/"native/kernel_init.c"),
                            "-o", str(binary)], check=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("unsupported_before_backend=1", result.stdout)
