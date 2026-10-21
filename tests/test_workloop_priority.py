"""A refused Linux nice hint preserves actual scheduling and can run work."""
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]

class WorkloopPriorityTests(unittest.TestCase):
    def test_real_permission_refusal_and_other_errors(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            source = Path(tmp) / 'fixture.c'
            binary = Path(tmp) / 'fixture'
            source.write_text(r'''
#include <errno.h>
#include <sys/resource.h>
#include <unistd.h>
#include "workloop_priority.h"
int main(void) {
    if(getuid()==0 && setuid(65534))return 1;
    if(setpriority(PRIO_PROCESS,0,19))return 2;
    errno=0;int result=setpriority(PRIO_PROCESS,0,12);
    if(result!=-1 || errno!=EACCES)return 3;
    if(xsim_workloop_nice_error(-errno))return 4;
    if(getpriority(PRIO_PROCESS,0)!=19)return 5;
    if(xsim_workloop_nice_error(-EPERM)!=EPERM)return 6;
    if(xsim_workloop_nice_error(-ESRCH)!=ESRCH)return 7;
    if(xsim_workloop_nice_error(-EINVAL)!=EINVAL)return 8;
    if(xsim_workloop_nice_error(0))return 9;
    return 0;
}
''')
            subprocess.run(['cc','-Wall','-Wextra','-Werror','-I',str(ROOT/'native'),str(source),'-o',str(binary)],check=True)
            result = subprocess.run([str(binary)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
