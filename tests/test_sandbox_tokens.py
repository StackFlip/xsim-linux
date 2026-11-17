"""Native service fixtures; no Apple process is launched."""
import pathlib
import subprocess
import tempfile
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
PROGRAM=r'''
#include "sandbox_tokens.hpp"
#include <cassert>
#include <thread>
#include <atomic>
#include <sys/mman.h>
#include <sys/uio.h>
#include <unistd.h>
using namespace XsimTokens;
int main(){
 Identity a{1,1,1,10,1},b{2,1,2,20,1},c{3,1,3,20,2};
 Service s(4,8);std::string t;uint64_t h=0,h2=0;
 auto save=[&](const std::string& v){t=v;return true;};
 auto issue=[&](bool auth=true){return s.issue(a,b,true,"com.apple.sandbox.system-group","/path",0x30000,1,auth,save);};
 assert(issue(false)==-13);assert(issue()==0);assert(t.size()<0x800 && t!="invalid");
 assert(s.consume(c,t,2,[&](uint64_t){return true;})==-13); // pid reuse
 auto stale=b;stale.generation++;
 assert(s.consume(stale,t,2,[&](uint64_t){return true;})==-13);
 auto altered=t;altered.back()^=1;
 assert(s.consume(b,altered,2,[&](uint64_t){return true;})==-22);
 Service restarted;assert(restarted.consume(b,t,2,[&](uint64_t){return true;})==-22);
 assert(s.consume(b,t,2,[&](uint64_t v){h=v;return true;})==0 && h>0);
 assert(s.consume(b,t,2,[&](uint64_t v){h2=v;return true;})==0 && h2>h);
 assert(s.release(a,h)==-13); // fork child owns no parent handle
 std::atomic<int> winners{0};auto release=[&]{if(s.release(b,h)==0)++winners;};
 std::thread x(release),y(release);x.join();y.join();assert(winners==1);
 assert(s.release(b,h)==-22);s.retire(b.birth);assert(s.release(b,h2)==-22);
 assert(s.consume(b,t,2,[&](uint64_t){return true;})==-22);
 assert(issue()==0);assert(s.consume(b,t,600001,[&](uint64_t){return true;})==-22);
 Service cap(1,1);std::string token;
 auto keep=[&](const std::string& v){token=v;return true;};
 assert(cap.issue(a,b,true,"com.apple.sandbox.system-group","/path",0x30000,1,true,[](auto&){return false;})==-14);
 assert(cap.issue(a,b,true,"com.apple.sandbox.system-group","/path",0x30000,1,true,keep)==0);
 assert(cap.issue(a,b,true,"com.apple.sandbox.system-group","/path",0x30000,1,true,keep)==-12);
 assert(cap.consume(b,token,2,[](auto){return false;})==-14);
 assert(cap.consume(b,token,2,[&](uint64_t v){h=v;return true;})==0);
 assert(cap.consume(b,token,2,[](auto){return true;})==-12);
 assert(cap.release(b,h)==0);
 assert(!outputShape(4090,87));assert(!outputShape(0,8));assert(!outputShape(UINT64_MAX-2,8));assert(outputShape(4096,87));
 // Byte fixtures mirror the unchanged x86_64 library's stack stores.
 uint64_t slots[]={11,0,22,0x30000,33,20,1};IssueWire wire{};memcpy(&wire,slots,56);
 assert(wire.klass==11 && wire.path==22 && wire.output==33 && wire.pid==20 && wire.version==1);
 ConsumeWire consume{11,87,33};assert(consume.output==33 && consume.length==87);
 ReleaseWire drop{h,0,0};assert(drop.handle==h && drop.reserved1==0);
 assert(s.issue(a,b,true,"unknown","/path",0x30000,1,true,save)==-13);
 assert(s.issue(a,b,true,"com.apple.sandbox.system-group","/path",2,1,true,save)==-13);
 Service freeToken;std::string freeWire;
 assert(freeToken.issue(a,{},false,"com.apple.sandbox.system-group","/path",0,1,true,[&](auto& v){freeWire=v;return true;})==0);
 assert(freeToken.consume(b,freeWire,2,[&](auto v){h=v;return true;})==0);
 assert(freeToken.consume(c,freeWire,2,[](auto){return true;})==-13);
 auto* memory=static_cast<char*>(mmap(nullptr,8192,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0));
 assert(memory!=MAP_FAILED);memset(memory,0x5a,4096);assert(mprotect(memory+4096,4096,PROT_NONE)==0);
 Service buffers(1,1);
 auto writeAt=[&](char* dest,const std::string& value){
  if(!outputShape(reinterpret_cast<uintptr_t>(dest),value.size()+1))return false;
  iovec local{const_cast<char*>(value.c_str()),value.size()+1},remote{dest,value.size()+1};
  return process_vm_writev(getpid(),&local,1,&remote,1,0)==ssize_t(value.size()+1);
 };
 assert(buffers.issue(a,b,true,"com.apple.sandbox.system-group","/path",0x30000,1,true,[&](auto& v){return writeAt(memory+4080,v);})==-14);
 for(int i=4080;i<4096;i++)assert(memory[i]==0x5a); // no partial publication
 assert(buffers.issue(a,b,true,"com.apple.sandbox.system-group","/path",0x30000,1,true,[&](auto& v){return writeAt(memory+4096,v);})==-14);
 assert(buffers.issue(a,b,true,"com.apple.sandbox.system-group","/path",0x30000,1,true,[&](auto& v){return writeAt(memory,v);})==0);
 munmap(memory,8192);

}
'''
class TokenTests(unittest.TestCase):
 def test_native_lifecycle(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/'test.cpp').write_text(PROGRAM)
   subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-pthread','-I',str(ROOT/'native'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test')],check=True)

class PathTests(unittest.TestCase):
 def test_real_credentials_and_permissions(self):
  source=r'''
#include "sandbox_token_path.hpp"
#include <cassert>
#include <sys/syscall.h>
int main(int argc,char** argv){
 assert(argc==2);std::string normalized;
 std::string path="/Volumes/SystemRoot"+std::string(argv[1]);
 assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",path,normalized)==0);
 assert(normalized==argv[1]);
 assert(chmod(argv[1],0000)==0);
 if(geteuid()!=0)assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",path,normalized)==-13);
 assert(chmod(argv[1],0700)==0);
 XsimSandboxCall12::OperatingCredential c{};struct stat st{};st.st_uid=10;st.st_gid=20;st.st_mode=0700;
 c.uid[3]=11;c.gid[3]=21;
 assert(XsimTokens::pathPermission(c,st,4)==-13);
 c.uid[3]=10;assert(XsimTokens::pathPermission(c,st,5)==0);
 c.uid[3]=11;c.groups[0]=20;c.groupCount=1;st.st_mode=0750;
 assert(XsimTokens::pathPermission(c,st,5)==0);
}
'''
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/'test.cpp').write_text(source)
   subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-I',str(ROOT/'native'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test'),d],check=True)

class CompatibilityTests(unittest.TestCase):
 def test_existing_query_dispatch_is_unchanged(self):
  # The entire old implementation after our new dispatch is byte-identical.
  import hashlib
  parent=pathlib.Path('/mnt/DATA/xsim-linux-cache/rb1/server-sig/src/sandbox.cpp').read_text()
  current=pathlib.Path('/mnt/DATA/xsim-linux-cache/rb1/server-sbx/src/sandbox.cpp').read_text()
  marker='  if(!code && (policy!="Sandbox" || _body.request!=2))code=-78;'
  self.assertEqual(hashlib.sha256(parent[parent.index(marker):].encode()).digest(),
                   hashlib.sha256(current[current.index(marker):].encode()).digest())
