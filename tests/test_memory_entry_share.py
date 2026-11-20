"""Share-flavour permission decision of mach_make_memory_entry_64 (server
duct-tape/src/memory-entry-share.h, mirrored in native/). No Apple code runs."""
import pathlib
import subprocess
import tempfile
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
PROGRAM = r'''
#include "memory_entry_share.h"
#include <assert.h>
int main(void) {
 unsigned g = 99;
 /* libxpc xpc_shmem_create_readonly: READ|IS_MASK|VM_SHARE (measured 0x400041). */
 assert(xsim_share_flags_supported(0x400041));
 assert(xsim_share_flags_supported(0x400001) && xsim_share_flags_supported(0x500003));
 assert(!xsim_share_flags_supported(0x200041));          /* COPY is not SHARE */
 assert(!xsim_share_flags_supported(0x420001));          /* NAMED_CREATE etc. still refused */
 assert(!xsim_share_flags_supported(0x400001 | 0x080000)); /* NAMED_REUSE */
 assert(!xsim_share_flags_supported(0x000041));
 /* Mask: grant what the region has; nothing left is a protection failure. */
 assert(xsim_share_grant(0x400041, 1, &g) && g == 1);
 assert(xsim_share_grant(0x400043, 1, &g) && g == 1);    /* RW asked, R region: R */
 assert(xsim_share_grant(0x400043, 3, &g) && g == 3);
 g = 99; assert(!xsim_share_grant(0x400042, 1, &g) && g == 99);
 /* Without mask the old exact rule is unchanged. */
 assert(xsim_share_grant(0x400001, 1, &g) && g == 1);
 assert(!xsim_share_grant(0x400003, 1, &g));
 assert(xsim_share_grant(0x400003, 7, &g) && g == 3);
 return 0;
}
'''


class ShareTests(unittest.TestCase):
    def test_mask_and_flags(self):
        server = pathlib.Path('/mnt/DATA/xsim-linux-cache/rb1/server-sbx-claude/duct-tape/src/memory-entry-share.h')
        if server.exists():
            self.assertEqual(server.read_bytes(), (ROOT / 'native/memory_entry_share.h').read_bytes())
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / 't.c').write_text(PROGRAM)
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT / 'native'),
                            str(p / 't.c'), '-o', str(p / 't')], check=True)
            subprocess.run([str(p / 't')], check=True)


if __name__ == '__main__':
    unittest.main()
