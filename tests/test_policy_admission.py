"""Exercise actual dormant admission/target source with controlled dependencies."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PolicyAdmissionTests(unittest.TestCase):
    def test_retained_operations_and_mutation_order(self):
        patch = (ROOT / 'native/patches/darlingserver-policy-admission-v29.patch').read_text()
        with tempfile.TemporaryDirectory() as temporary:
            tree = Path(temporary)
            # New-file hunks contain the complete production modules. Existing
            # Process/Thread integration is compiled separately with pinned headers.
            for chunk in patch.split('--- /dev/null\n')[1:]:
                lines = chunk.splitlines(True)
                relative = lines[0].removeprefix('+++ b/').strip()
                content = []
                for line in lines[2:]:
                    if line.startswith('--- '):
                        break
                    if line.startswith('+'):
                        content.append(line[1:])
                output = tree / relative
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(''.join(content))
            include = tree / 'internal-include'
            for name in ('duct-tape.h', 'utility.hpp', 'process.hpp', 'thread.hpp', 'duct-tape/thread-policy.h'):
                output = include / 'darlingserver' / name
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text('#include "policy_admission_stubs.hpp"\n')
            (include / 'poll.h').write_text(
                'using nfds_t = unsigned long;\n'
                'struct pollfd { int fd; short events; short revents; };\n'
                '#define POLLIN 1\n'
                'extern "C" int poll(pollfd*, nfds_t, int);\n')
            command = ['c++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', '-pthread',
                       '-fsanitize=undefined', '-fno-sanitize-recover=all',
                       '-I' + str(include), '-I' + str(ROOT / 'tests'),
                       str(tree / 'src/policy-admission.cpp'), str(tree / 'src/policy-target.cpp'),
                       str(ROOT / 'tests/policy_admission_fixture.cpp'), '-o', str(tree / 'fixture')]
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(tree / 'fixture')], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
