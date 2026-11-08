import pathlib
import subprocess
import tempfile
import unittest
from tools.observe_native_getcwd import record


class SystemStatusLookupTests(unittest.TestCase):
    def test_probe_reports_success_absence_and_release_failure(self):
        source = pathlib.Path(__file__).resolve().parents[1] / 'tools/probe_systemstatus_lookup.c'
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            mock = root / 'mock.c'
            mock.write_text('''#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/syscall.h>
int open(const char *p,int flags,...) {
 if(flags!=0x601)abort();
 return syscall(SYS_openat,AT_FDCWD,p,O_WRONLY|O_CREAT|O_TRUNC,0600);
}
uint32_t bootstrap_port=42,mach_task_self_=43;
int bootstrap_look_up(uint32_t b,const char *s,uint32_t *p) {
 if(b!=42||strcmp(s,"com.apple.systemstatus.publisher")) abort();
 if(getenv("ABSENT"))return 1102; *p=99; return 0;
}
int mach_port_deallocate(uint32_t t,uint32_t p) {
 if(t!=43||p!=99)abort(); return getenv("RELEASE_FAIL")?1:0;
}
''')
            program = root / 'probe'
            record(root, 'compile', ['cc', str(source), str(mock), '-o', str(program)]).check_returncode()
            for env, status, output in [({}, 0, 'lookup=0 port=99'),
                    ({'ABSENT': '1'}, 1, 'lookup=1102 port=0'),
                    ({'RELEASE_FAIL': '1'}, 1, 'lookup=0 port=99')]:
                result = subprocess.run([str(program)], env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, status)
                self.assertIn(output, result.stdout)
            receipt = root / 'result.txt'
            result = subprocess.run([str(program), str(receipt)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertIn('lookup=0 port=99', receipt.read_text())
