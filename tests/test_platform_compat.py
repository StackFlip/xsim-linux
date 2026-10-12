import pathlib
import signal
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class PlatformCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.binary = pathlib.Path(cls.directory.name) / "platform-contract"
        fixture = pathlib.Path(cls.directory.name) / "fixture.c"
        fixture.write_text(r'''
#include "platform_compat.h"
#include <stdarg.h>
#include <stdio.h>
void __libplatform_init(void) {}
void _simple_dprintf(int fd, const char *format, ...) {
    (void)fd; va_list args; va_start(args,format); vfprintf(stderr,format,args); va_end(args);
}
void _simple_vdprintf(int fd, const char *format, va_list args) {
    (void)fd; vfprintf(stderr,format,args);
}
int main(int argc, const char **argv) {
    if (argc > 1) {
        const char *apple[] = {argv[1], NULL};
        xsim_platform_config_init(apple);
        return os_security_config_get() != 0;
    }
    uint64_t words[13] = {0};
    if (_platform_memcmp_zero_aligned8(NULL,0)) return 1;
    for (unsigned int length=1; length<=13; length++) {
        if (_platform_memcmp_zero_aligned8(words,length*8)) return 2;
        for (unsigned int index=0; index<length; index++) {
            words[index]=(uint64_t)1<<63;
            if (_platform_memcmp_zero_aligned8(words,length*8)!=1) return 3;
            words[index]=0;
        }
    }
    _os_log_simple(NULL,NULL,NULL,0,16,"contract","number=%d string=%s",42,"readback");
    return 0;
}
''')
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-DXSIM_PLATFORM_PFZ_POINTER_DELTA=0", "-I", str(ROOT / "native"),
                        str(fixture), str(ROOT / "native/platform_compat.c"),
                        "-o", str(cls.binary)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_fixture(self, *arguments):
        return subprocess.run([str(self.binary), *arguments], capture_output=True, text=True)

    def test_zero_comparison_and_formatted_log(self):
        result = self.run_fixture()
        self.assertEqual(result.returncode, 0)
        self.assertIn("type=16 subsystem=contract: number=42 string=readback", result.stderr)

    def test_absent_or_zero_config_has_no_enabled_policies(self):
        for value in ["other=0x1", "security_config=0x0", "security_config=0x0000"]:
            with self.subTest(value=value):
                self.assertEqual(self.run_fixture(value).returncode, 0)

    def test_requested_protections_fail_instead_of_being_advertised(self):
        result = self.run_fixture("security_config=0x1")
        self.assertEqual(result.returncode, -signal.SIGABRT)
        self.assertIn("unsupported", result.stderr)

    def test_malformed_or_overflowing_config_fails(self):
        for value in ["security_config=0", "security_config=0x", "security_config=0xg",
                      "security_config=0x10000000000000000"]:
            with self.subTest(value=value):
                self.assertEqual(self.run_fixture(value).returncode, -signal.SIGABRT)
