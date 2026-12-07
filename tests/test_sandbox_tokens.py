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
 // Measured classes: system-container is issued like system-group; the
 // measured but unnamed classes stay refused as unsupported authority.
 Service classes;std::string container;
 assert(classes.issue(a,b,true,"com.apple.sandbox.system-container","/c",0x30000,1,true,[&](auto& v){container=v;return true;})==0);
 Seen seen;
 assert(classes.consume(b,container,2,[](auto){return true;},&seen)==0);
 assert(seen.klass=="com.apple.sandbox.system-container" && seen.path=="/c" && seen.handle>0 && seen.targeted);
 Seen dropped;assert(classes.release(b,seen.handle,&dropped)==0 && dropped.handle==seen.handle && dropped.klass==seen.klass);
 Seen unknown;assert(classes.release(b,0,&unknown)==-22 && unknown.handle==0 && unknown.klass.empty());
 std::string kept;
 auto keepToken=[&](const std::string& v){kept=v;return true;};
 assert(classes.issue(a,b,true,"com.apple.sandbox.container","/c",0x30000,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[](auto){return true;},&seen)==0 &&
        seen.klass=="com.apple.sandbox.container");
 assert(classes.issue(a,b,true,"com.apple.sandbox.application-group","/g",0x30000,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[](auto){return true;},&seen)==0 &&
        seen.klass=="com.apple.sandbox.application-group");
 assert(classes.issue(a,{},false,"com.apple.app-sandbox.read","/c",0,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[](auto){return true;},&seen)==0 &&
        seen.klass=="com.apple.app-sandbox.read" && !seen.targeted);
 assert(classes.issue(a,{},false,"com.apple.app-sandbox.read","/c",0x42,1,true,keepToken)==0);
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read","/c",0x30000,1,true,keepToken)==0);
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read-write","/c",0x30000,1,true,keepToken)==0);
 assert(classes.issue(a,{},false,"com.apple.app-sandbox.read-write","/c",0x10,1,true,keepToken)==0);
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read-write","/c",0x30010,1,true,keepToken)==0);
 assert(classes.issue(a,b,true,"com.apple.pluginkit.plugin-service","com.apple.Maps.GeneralMapsWidget.xpc",0x30000,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[](auto){return true;},&seen)==0 &&
        seen.klass=="com.apple.pluginkit.plugin-service" && seen.path=="com.apple.Maps.GeneralMapsWidget.xpc");
 // PID-targeted (0x10000, no audit version) extensions bind to target and can be consumed with or without NO_REPORT.
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read","/c",0x10000,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[](auto){return true;},&seen)==0 &&
        seen.klass=="com.apple.app-sandbox.read" && seen.targeted);
 assert(classes.consume(c,kept,2,[](auto){return true;})==-13);
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read","/c",0x10010,1,true,keepToken)==0);
 // Continued refusals on unknown classes, malformed/half-targeted flags, or invalid paths.
 assert(classes.issue(a,b,true,"com.apple.unknown","/c",0x30000,1,true,save)==-13);
 assert(classes.issue(a,{},false,"com.apple.app-sandbox.read","/c",0x10000,1,true,save)==-13);
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read","/c",0x20000,1,true,save)==-13);
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read","/c",0x30100,1,true,save)==-13);
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read","/c",0x42,1,true,save)==-13); // targeted!=true mismatches flags
 assert(classes.issue(a,{},false,"com.apple.app-sandbox.read","/c",0x30000,1,true,save)==-13);
 assert(classes.issue(a,b,true,"com.apple.pluginkit.plugin-service","bad/slash",0x30000,1,true,save)==-13);
 assert(classes.issue(a,b,true,"com.apple.app-sandbox.read","relative",0x30000,1,true,save)==-13);
 // TCC service extensions: file-style ("/") and generic (empty path), untargeted and targeted.
 assert(classes.issue(a,{},false,"com.apple.tcc.kTCCServiceAddressBook","/",0,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[&](auto v){h=v;return true;},&seen)==0 &&
        seen.klass=="com.apple.tcc.kTCCServiceAddressBook" && seen.path=="/" && !seen.targeted &&
        classes.release(b,h)==0);
 assert(classes.issue(a,{},false,"com.apple.tcc.kTCCServiceAddressBook","",0,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[&](auto v){h=v;return true;},&seen)==0 &&
        seen.klass=="com.apple.tcc.kTCCServiceAddressBook" && seen.path.empty() && !seen.targeted &&
        classes.release(b,h)==0);
 assert(classes.issue(a,b,true,"com.apple.tcc.kTCCServiceAddressBook","",0x10000,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[&](auto v){h=v;return true;},&seen)==0 &&
        seen.klass=="com.apple.tcc.kTCCServiceAddressBook" && seen.targeted &&
        classes.release(b,h)==0);
 assert(classes.issue(a,b,true,"com.apple.tcc.kTCCServiceAddressBook","",0x30000,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[&](auto v){h=v;return true;},&seen)==0 &&
        seen.klass=="com.apple.tcc.kTCCServiceAddressBook" && seen.targeted &&
        classes.release(b,h)==0);
 assert(classes.issue(a,{},false,"com.apple.tcc.kTCCServicePhotos","",0,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[&](auto v){h=v;return true;},&seen)==0 &&
        seen.klass=="com.apple.tcc.kTCCServicePhotos" && seen.path.empty() &&
        classes.release(b,h)==0);
 // TCC refusals and unchanged refusal on non-TCC empty paths.
 assert(classes.issue(a,{},false,"com.apple.tcc.kTCCService","",0,1,true,save)==-13);
 assert(classes.issue(a,{},false,"com.apple.tcc.kTCCServiceBad/Slash","",0,1,true,save)==-13);
 assert(classes.issue(a,{},false,"com.apple.tcc.kTCCServiceAddressBook","rel",0,1,true,save)==-13);
 assert(classes.issue(a,{},false,"com.apple.app-sandbox.read","",0,1,true,save)==-13);
 // WebKit Mach and IOKit extension classes (Wave 6.27c).
 assert(classes.issue(a,b,true,"com.apple.webkit.extension.mach","com.apple.WebKit.Networking",0x30000,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[](auto){return true;},&seen)==0 &&
        seen.klass=="com.apple.webkit.extension.mach" && seen.path=="com.apple.WebKit.Networking");
 assert(classes.issue(a,b,true,"com.apple.webkit.extension.mach","bad/slash",0x30000,1,true,save)==-13);
 assert(classes.issue(a,b,true,"com.apple.webkit.extension.mach","",0x30000,1,true,save)==-13);
 assert(classes.issue(a,b,true,"com.apple.webkit.extension.iokit","IOSurfaceRootUserClient",0x30000,1,true,keepToken)==0 &&
        classes.consume(b,kept,2,[](auto){return true;},&seen)==0 &&
        seen.klass=="com.apple.webkit.extension.iokit" && seen.path=="IOSurfaceRootUserClient");
 assert(classes.issue(a,b,true,"com.apple.webkit.extension.iokit","bad/slash",0x30000,1,true,save)==-13);
 assert(classes.issue(a,b,true,"com.apple.webkit.extension.iokit","",0x30000,1,true,save)==-13);
 Seen forged;assert(classes.consume(b,container+"0",2,[](auto){return true;},&forged)==-22 && forged.klass.empty() && forged.handle==0);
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
 std::string fpath=std::string(argv[1])+"/rw.txt";
 FILE* f=fopen(fpath.c_str(),"w");assert(f);fclose(f);
 assert(chmod(fpath.c_str(),0444)==0);
 std::string vfile="/Volumes/SystemRoot"+fpath;
 assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vfile,normalized,false)==0);
 if(geteuid()!=0)assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vfile,normalized,true)==-13);
 assert(chmod(fpath.c_str(),0644)==0);
 assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vfile,normalized,true)==0);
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

 def test_missing_leaf_requires_write_intent_and_writable_parent(self):
  source=r'''
#include "sandbox_token_path.hpp"
#include <cassert>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(int argc,char** argv){
 assert(argc==2);std::string normalized;
 std::string tmpDir=std::string(argv[1])+"/rwparent";
 assert(mkdir(tmpDir.c_str(),0700)==0);
 std::string missing=tmpDir+"/com.apple.WebKit.Networking";
 std::string vmissing="/Volumes/SystemRoot"+missing;
 // Read-only tokens continue returning -ENOENT (-2) when leaf is absent.
 assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vmissing,normalized,false)==-2);
 // Read-write tokens succeed when parent directory exists and is writable.
 normalized.clear();
 assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vmissing,normalized,true)==0);
 assert(normalized==missing);
 // Multi-component missing suffix under writable directory preserves normalized path.
 std::string vdeep="/Volumes/SystemRoot"+missing+"/nested/.";
 normalized.clear();
 assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vdeep,normalized,true)==0);
 assert(normalized==(missing+"/nested"));
 // Traversal components after missing prefix still fail with -EACCES (-13).
 std::string vdotdot="/Volumes/SystemRoot"+missing+"/..";
 assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vdotdot,normalized,true)==-13);
 // Non-directory existing prefix refuses (-EACCES on 0644 traverse check; -EOPNOTSUPP/-45 on 0755 openat ENOTDIR).
 std::string fpath=tmpDir+"/file";
 FILE* f=fopen(fpath.c_str(),"w");assert(f);fclose(f);
 std::string vfchild="/Volumes/SystemRoot"+fpath+"/leaf";
 if(geteuid()!=0)assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vfchild,normalized,true)==-13);
 assert(chmod(fpath.c_str(),0755)==0);
 assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vfchild,normalized,true)==-45);
 // Read-only parent refuses writable missing leaf for non-root credentials with -EACCES (-13).
 assert(chmod(tmpDir.c_str(),0500)==0);
 if(geteuid()!=0)assert(XsimTokens::authorizePath(getpid(),syscall(SYS_gettid),"",vmissing,normalized,true)==-13);
 assert(chmod(tmpDir.c_str(),0700)==0);
}
'''
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/'test.cpp').write_text(source)
   subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-I',str(ROOT/'native'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test'),d],check=True)

class XattrTests(unittest.TestCase):
 def test_size_only_answer_is_not_the_list(self):
  source=r'''
#include "sandbox_token_path.hpp"
#include <cassert>
#include <sys/xattr.h>
int main(int argc,char** argv){
 assert(argc==2);
 // overlayfs: a size-only query counts hidden private names (measured 44 on
 // the container root) while the buffered list is empty.
 auto overlay=[](int,char*,size_t size)->ssize_t{return size?0:44;};
 assert(XsimTokens::visibleXattrs(0,overlay)==0);
 // Non-user namespaces and empty/malformed entries refuse, while user.* is permitted.
 auto checkList=[](const char* data,size_t len){
  return XsimTokens::visibleXattrs(0,[data,len](int,char* b,size_t size)->ssize_t{
   if(!size)return ssize_t(len);
   if(size<len){errno=ERANGE;return -1;}
   memcpy(b,data,len);return ssize_t(len);
  });
 };
 assert(checkList("system.a\0",9)==1);
 assert(checkList("security.foo\0",13)==1);
 assert(checkList("user.ok\0trusted.x\0",18)==1);
 size_t calls=0;
 auto growing=[&](int,char* b,size_t size)->ssize_t{
  ++calls;
  if(size<4096){errno=ERANGE;return -1;}
  memcpy(b,"system.b\0",9);
  return 9;
 };
 assert(XsimTokens::visibleXattrs(0,growing)==1 && calls==3);
 assert(checkList("user.a\0user.foo\0",16)==0);
 assert(checkList("user.\0",6)==1);
 auto huge=[](int,char*,size_t)->ssize_t{errno=ERANGE;return -1;};
 assert(XsimTokens::visibleXattrs(0,huge)==-1);
 auto broken=[](int,char*,size_t)->ssize_t{errno=EIO;return -1;};
 assert(XsimTokens::visibleXattrs(0,broken)==-1);
 int fd=open(argv[1],O_RDONLY|O_DIRECTORY);assert(fd>=0);
 assert(XsimTokens::visibleXattrs(fd)==0);
 if(fsetxattr(fd,"user.xsim","1",1,0)==0)assert(XsimTokens::visibleXattrs(fd)==0);
 close(fd);
}
'''
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/'test.cpp').write_text(source);(p/'dir').mkdir()
   subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-I',str(ROOT/'native'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
   subprocess.run([str(p/'test'),str(p/'dir')],check=True)

class CompatibilityTests(unittest.TestCase):
 def test_existing_query_dispatch_is_unchanged(self):
  # The entire old implementation after our new dispatch is byte-identical.
  import hashlib
  parent=pathlib.Path('/mnt/DATA/xsim-linux-cache/rb1/server-sig/src/sandbox.cpp').read_text()
  current=pathlib.Path('/mnt/DATA/xsim-linux-cache/rb1/server-sbx-claude/src/sandbox.cpp').read_text()
  marker='  if(!code && (policy!="Sandbox" || _body.request!=2))code=-78;'
  self.assertEqual(hashlib.sha256(parent[parent.index(marker):].encode()).digest(),
                   hashlib.sha256(current[current.index(marker):].encode()).digest())
