"""Permission failures, saved-ID transitions and exec use the production model."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class CredentialStateTests(unittest.TestCase):
    def test_actual_state_permissions_saved_ids_and_exec(self):
        compiler=shutil.which('clang-19')
        if not compiler:self.skipTest('clang-19 is required for the native credential model')
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary);source=directory/'probe.c';program=directory/'probe'
            source.write_text(r'''
#include <xsim-credentials.h>
#include <assert.h>
#include <string.h>
static void apply(struct xsim_credentials *s,unsigned op,unsigned a,unsigned b,int result)
{unsigned value=123;struct xsim_credentials before=*s;assert(xsim_credentials_apply(s,op,a,b,&value)==result);if(result)assert(!memcmp(&before,s,sizeof(before)));}
int main(void)
{
 struct xsim_credentials root={.uid={0,0,0},.gid={0,0,0}};
 apply(&root,XSIM_SETEUID,1000,0,0);
 assert(root.uid[0]==0&&root.uid[1]==1000&&root.uid[2]==0);
 /* kern_prot.c:805-807 checks real/saved IDs before no-change. */
 apply(&root,XSIM_SETEUID,1000,0,-1);
 apply(&root,XSIM_SETUID,2000,0,-1);
 apply(&root,XSIM_SETGID,2000,0,-1);
 apply(&root,XSIM_SETEUID,0,0,0);
 apply(&root,XSIM_SETGID,10,0,0);apply(&root,XSIM_SETEGID,20,0,0);
 assert(root.gid[0]==10&&root.gid[1]==20&&root.gid[2]==10);
 apply(&root,XSIM_SETEGID,20,0,0);
 apply(&root,XSIM_SETEUID,1000,0,0);
 apply(&root,XSIM_SETEGID,30,0,-1);apply(&root,XSIM_SETEGID,10,0,0);
 struct xsim_credentials child=root;
 xsim_credentials_exec(&child);
 assert(child.uid[0]==0&&child.uid[1]==1000&&child.uid[2]==1000&&!child.changed);
 assert(root.uid[2]==0&&root.changed);
 apply(&root,XSIM_SETEUID,0,0,0);apply(&root,XSIM_SETUID,1000,0,0);
 assert(root.uid[0]==1000&&root.uid[1]==1000&&root.uid[2]==1000);
 apply(&root,XSIM_SETEUID,0,0,-1);apply(&root,XSIM_SETUID,0,0,-1);
 apply(&root,XSIM_SETREUID,2000,UINT32_MAX,-1);
 apply(&root,999,0,0,-45);
 unsigned value=0;assert(!xsim_credentials_apply(&root,XSIM_GETUID,0,0,&value)&&value==1000);
 assert(!xsim_credentials_apply(&root,XSIM_GETEGID,0,0,&value)&&value==10);
 struct xsim_credentials swaps={.uid={1000,2000,3000},.gid={10,20,30}};
 apply(&swaps,XSIM_SETREUID,3000,1000,0);
 assert(swaps.uid[0]==3000&&swaps.uid[1]==1000&&swaps.uid[2]==3000);
 apply(&swaps,XSIM_SETREGID,30,10,0);
 assert(swaps.gid[0]==30&&swaps.gid[1]==10&&swaps.gid[2]==30);
 apply(&swaps,XSIM_SETREUID,UINT32_MAX,UINT32_MAX,0);
 assert(swaps.uid[2]==1000);
 return 0;
}
''')
            result=subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-I',str(ROOT/'native'),
                                   str(source),str(ROOT/'native/darlingserver/credential-state.c'),'-o',str(program)],
                                  text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run([str(program)],text=True,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
