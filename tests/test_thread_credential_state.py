"""Group, memberd and settid transitions in the production credential model.

xnu-12377.1.9: setgroups_internal (kern_prot.c:1355-1394), kauth_cred_change_egid
(kern_credential.c:1865-1918), kauth_cred_model_setgroups (:4134-4164) and
kauth_cred_model_setuidgid (:4256-4284).
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ThreadCredentialStateTests(unittest.TestCase):
    def test_groups_memberd_and_settid_model(self):
        compiler = shutil.which('clang-19')
        if not compiler:
            self.skipTest('clang-19 is required for the native credential model')
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            source, program = directory / 'probe.c', directory / 'probe'
            source.write_text(r'''
#include <xsim-credentials.h>
#include <assert.h>
#include <string.h>
static void apply(struct xsim_credentials *s,unsigned op,unsigned a,unsigned b,int result)
{unsigned value=0;struct xsim_credentials before=*s;assert(xsim_credentials_apply(s,op,a,b,&value)==result);if(result)assert(!memcmp(&before,s,sizeof(before)));}
int main(void)
{
 /* A Linux-entered root task: triplets known, the group list unknown. */
 struct xsim_credentials root={{0,0,0},{0,0,0},0,0,{0},XSIM_KAUTH_UID_NONE,0,XSIM_GROUPS_UNKNOWN_AT_ENTRY};
 struct xsim_credentials entry=root;
 apply(&root,XSIM_SETEGID,20,0,0);
 assert(root.gid[1]==20&&root.ngroups==0&&!(root.flags&XSIM_CRED_MEMBERSHIP_KNOWN));
 apply(&root,XSIM_SETEGID,0,0,0);
 assert(root.changed&&root.ngroups==0);

 /* setgroups replaces the list and the effective GID is its first entry. */
 unsigned list[2]={1002,4242};
 struct xsim_credentials known=entry;
 assert(xsim_credentials_setgroups(&known,2,list,XSIM_KAUTH_UID_NONE,XSIM_GROUPS_SETGROUPS)==1);
 assert(known.ngroups==2&&known.groups[0]==1002&&known.groups[1]==4242&&known.gid[1]==1002);
 assert(known.gid[0]==0&&known.gid[2]==0&&known.changed);
 assert(known.flags==(XSIM_CRED_MEMBERSHIP_KNOWN|XSIM_CRED_NOMEMBERD)&&known.gmuid==XSIM_KAUTH_UID_NONE);
 assert(known.group_origin==XSIM_GROUPS_SETGROUPS);
 assert(xsim_credentials_setgroups(&known,2,list,XSIM_KAUTH_UID_NONE,XSIM_GROUPS_SETGROUPS)==0);
 struct xsim_credentials before=known;
 assert(xsim_credentials_setgroups(&known,17,list,XSIM_KAUTH_UID_NONE,XSIM_GROUPS_SETGROUPS)==-22);
 assert(!memcmp(&before,&known,sizeof(known)));

 /* A rotation keeps both members; a new EGID displaces and opts out. */
 apply(&known,XSIM_SETEGID,4242,0,0);
 assert(known.groups[0]==4242&&known.groups[1]==1002&&known.ngroups==2&&known.gid[1]==4242);
 struct xsim_credentials joined=entry;
 assert(xsim_credentials_setgroups(&joined,2,list,501,XSIM_GROUPS_INITGROUPS)==1);
 assert(joined.flags==XSIM_CRED_MEMBERSHIP_KNOWN&&joined.gmuid==501&&joined.group_origin==XSIM_GROUPS_INITGROUPS);
 apply(&joined,XSIM_SETUID,0,0,0);
 assert(joined.gmuid==0);
 apply(&joined,XSIM_SETEGID,7,0,0);
 assert(joined.groups[0]==7&&joined.groups[1]==4242&&(joined.flags&XSIM_CRED_NOMEMBERD)&&joined.gmuid==XSIM_KAUTH_UID_NONE);

 /* Clearing installs [0]: the effective GID becomes 0. */
 assert(xsim_credentials_setgroups(&known,0,0,XSIM_KAUTH_UID_NONE,XSIM_GROUPS_SETGROUPS)==1);
 assert(known.ngroups==1&&known.groups[0]==0&&known.groups[1]==0&&known.gid[1]==0);

 /* settid: one UID and one GID everywhere, the GID as the only group. */
 struct xsim_credentials thread;
 xsim_credentials_setuidgid(&thread,&joined,1001,1002);
 for(int i=0;i<3;i++)assert(thread.uid[i]==1001&&thread.gid[i]==1002);
 assert(thread.ngroups==1&&thread.groups[0]==1002&&thread.group_origin==XSIM_GROUPS_SETTID&&!thread.changed);
 assert(thread.flags==(XSIM_CRED_MEMBERSHIP_KNOWN|XSIM_CRED_NOMEMBERD)&&thread.gmuid==XSIM_KAUTH_UID_NONE);
 struct xsim_credentials participating=entry;
 assert(xsim_credentials_setgroups(&participating,1,list,501,XSIM_GROUPS_INITGROUPS)==1);
 xsim_credentials_setuidgid(&thread,&participating,1001,1002);
 assert(thread.flags==XSIM_CRED_MEMBERSHIP_KNOWN&&thread.gmuid==1001);
 xsim_credentials_setuidgid(&thread,&entry,1001,1002);
 assert(thread.ngroups==1&&!(thread.flags&XSIM_CRED_MEMBERSHIP_KNOWN));

 /* Exec keeps groups, makes saved IDs effective and clears P_SUGID. */
 struct xsim_credentials image=known;
 image.uid[1]=1001;
 xsim_credentials_exec(&image);
 assert(image.uid[2]==1001&&image.gid[2]==image.gid[1]&&!image.changed&&image.ngroups==known.ngroups);
 return 0;
}
''')
            result = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT / 'native'),
                                     str(source), str(ROOT / 'native/darlingserver/credential-state.c'),
                                     '-o', str(program)], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(program)], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
