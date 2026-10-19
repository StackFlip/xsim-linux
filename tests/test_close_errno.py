"""The legacy libkernel notification must retain the caller's error cell."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class CloseErrnoTests(unittest.TestCase):
    def test_exported_workqueue_close_notification_preserves_errno(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'fixture.c';binary=Path(tmp)/'fixture'
            source.write_text(r'''
#include <errno.h>
#include <stdlib.h>
int *__error(void) {return &errno;}
static int notified;
void xsim_kqueue_closed_fd(int fd) {if(fd!=17)abort();notified++;errno=2;}
int semaphore_wait(unsigned int port) {(void)port;abort();}
int semaphore_signal(unsigned int port) {(void)port;abort();}
extern void xsim_workqueue_closed_fd(int);
int main(void) {
    int values[]={0,3,34,91};
    for(unsigned int i=0;i<sizeof(values)/sizeof(values[0]);i++) {
        errno=values[i];xsim_workqueue_closed_fd(17);
        if(errno!=values[i])return 1;
    }
    return notified!=4;
}
''')
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-ffunction-sections','-fdata-sections','-I',str(ROOT/'native'),str(source),str(ROOT/'native/workqueue.c'),'-Wl,--gc-sections','-o',str(binary)],check=True)
            result=subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
