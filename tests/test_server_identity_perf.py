"""Compile the actual Message implementation and check cached wire credentials."""
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE=Path('/mnt/DATA/xsim-linux-cache/pf3/server')

class ServerIdentityTests(unittest.TestCase):
    @unittest.skipUnless(SOURCE.exists(), 'performance worktree unavailable')
    def test_credentials_and_explicit_overrides(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'test.cpp').write_text('''
#include <darlingserver/message.hpp>
#include <unistd.h>
#include <cassert>
int main() {
 for (int i=0;i<200;++i) {
  DarlingServer::Message m;
  assert(m.pid()==getpid() && m.uid()==getuid() && m.gid()==getgid());
  m.setPID(123); m.setUID(456); m.setGID(789);
  assert(m.pid()==123 && m.uid()==456 && m.gid()==789);
 }
}
''')
            subprocess.run(['g++','-std=c++17','-O2','-I'+str(SOURCE/'internal-include'),str(SOURCE/'src/message.cpp'),str(root/'test.cpp'),'-o',str(root/'test')],check=True,capture_output=True)
            subprocess.run([str(root/'test')],check=True)

    def test_send_address_empty_matches_scalar_for_every_byte(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            # Exercise the actual sendMany address decision using a syscall spy.
            (root/'test.cpp').write_text('''
#include <darlingserver/message.hpp>
#include <cassert>
#include <cerrno>
static bool expectedEmpty;
extern "C" int sendmmsg(int, mmsghdr* msgs, unsigned int n, int) {
 assert(n==1);
 assert((msgs[0].msg_hdr.msg_name==nullptr)==expectedEmpty);
 assert((msgs[0].msg_hdr.msg_namelen==0)==expectedEmpty);
 return 1;
}
int main() {
 for(int pos=-1;pos<108;++pos) for(int value=1;value<256;++value) {
  sockaddr_un address{}; address.sun_family=AF_UNIX;
  if(pos>=0) address.sun_path[pos]=value;
  expectedEmpty=pos<0;
  DarlingServer::Message m; m.setAddress(DarlingServer::Address(address));
  DarlingServer::MessageQueue q; q.push(std::move(m)); q.sendMany(-1);
 }
}
''')
            subprocess.run(['g++','-std=c++17','-O2','-I'+str(SOURCE/'internal-include'),str(SOURCE/'src/message.cpp'),str(root/'test.cpp'),'-o',str(root/'test')],check=True,capture_output=True)
            subprocess.run([str(root/'test')],check=True)
