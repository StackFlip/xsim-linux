"""Exercise bounded offline decompilation without executing the imported image."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class DecompileSymbolRangesTest(unittest.TestCase):
    def test_branching_host_function_and_original_bytes(self):
        ghidra = shutil.which("ghidra-analyzeHeadless")
        compiler = shutil.which("cc")
        nm = shutil.which("nm")
        if not all((ghidra, compiler, nm)):
            self.skipTest("Ghidra, cc and nm are required for offline decompilation")
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="xsim-decompile-ranges-") as temporary:
            root = Path(temporary)
            source = root / "fixture.c"
            binary = root / "fixture"
            source.write_text(
                "__attribute__((noinline)) int specimen(int x) {\n"
                "  if (x < 0) return x - 17;\n"
                "  return x * 3 + 9;\n"
                "}\nint main(void) { return specimen(5); }\n"
            )
            subprocess.run([compiler, "-O0", "-fstack-protector-all", "-fno-pie", "-no-pie", str(source),
                            "-o", str(binary)], check=True, capture_output=True)
            symbols = subprocess.check_output([nm, "-S", str(binary)], text=True)
            entry = next(line.split() for line in symbols.splitlines()
                         if line.split()[-1] == "specimen")
            start, size = int(entry[0], 16), int(entry[1], 16)
            digest = hashlib.sha256(binary.read_bytes()).hexdigest()
            # Ghidra rejects dot-prefixed components in project paths. Expose
            # this same directory through a numeric descriptor path; artifacts
            # still reside on the filesystem selected by TMPDIR.
            project_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            self.addCleanup(os.close, project_fd)
            result = subprocess.run(
                [ghidra, f"/proc/self/fd/{project_fd}", "analysis", "-import", str(binary),
                 "-noanalysis", "-readOnly", "-deleteProject", "-scriptPath",
                 str(repo / "tools"), "-postScript", "DecompileSymbolRanges.java",
                 f"0x{start:x}:0x{start + size - 1:x}"],
                text=True, capture_output=True, timeout=180, pass_fds=(project_fd,),
            )
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0, output)
            self.assertIn("FUNCTION specimen", output)
            self.assertIn("if (", output)
            self.assertIn("return", output)
            self.assertNotIn("Decompile failed:", output)
            self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(), digest)


if __name__ == "__main__":
    unittest.main()
