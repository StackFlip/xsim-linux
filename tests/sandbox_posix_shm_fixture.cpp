/* Compile the real patched call-2 handler with a bounded memory/registry
 * fixture. Live probes separately exercise actual state and transport. */
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <memory>
#include <mutex>
#include <optional>
#include <shared_mutex>
#include <string>
#include <unordered_map>
struct Process {
 using ID=uint32_t;
 bool _sandboxNone=true,_dead=false,_pendingReplacement=false;
 void* _dtapeTask=this;
 uint32_t pid=83,version=93;
 std::shared_mutex _rwlock;
 uint32_t nsid(){return pid;}
 bool _readOrWriteMemory(bool out,uint64_t p,void*d,size_t n,void*,bool){
  if(p<32)return false;
  if(out)std::memcpy(reinterpret_cast<void*>(p),d,n);
  else std::memcpy(d,reinterpret_cast<void*>(p),n);
  return true;
 }
};
struct Registry {
 std::unordered_map<uint32_t,std::shared_ptr<Process>> tasks;
 std::optional<std::shared_ptr<Process>> lookupEntryByNSID(uint32_t id){
  if(!tasks.count(id))return {};return tasks.at(id);
 }
} registry;
Registry& processRegistry(){return registry;}
int xsim_startup_audit(void*task,uint32_t*pid,uint32_t*version){
 auto p=static_cast<Process*>(task);*pid=p->pid;*version=p->version;return 0;
}
struct Wire {uint64_t result,pid,operation,filter,argument;uint32_t control,reserved,version,pad;};
int call(std::shared_ptr<Process> process,Wire&q,uint64_t&value){
 struct {uint64_t address;} _body{reinterpret_cast<uintptr_t>(&q)};
 int code=0;
 std::shared_lock lock(process->_rwlock);
 // Generated verbatim from sandbox.cpp, including its bounded string reader.
 #include "sandbox-call2.inc"
 return code;
}
int main(){
 auto self=std::make_shared<Process>(),other=std::make_shared<Process>();other->pid=84;other->version=94;
 registry.tasks.emplace(83,self);registry.tasks.emplace(84,other);
 uint64_t out=42,value=0;char path[33]="/readable";
 Wire base{reinterpret_cast<uintptr_t>(&out),83,reinterpret_cast<uintptr_t>("ipc-posix-shm-read-data"),5,
           reinterpret_cast<uintptr_t>(path),1,0,0,0};
 int failures=0,checks=0;
 auto test=[&](const char*label,Wire q,int expected){out=42;value=0;int r=call(self,q,value);
  bool pass=r==-expected&&value==(expected?0:1)&&out==(expected?42:0);++checks;if(!pass)++failures;
  std::printf("%s result=%d value=%llu out=%llu pass=%d\n",label,r,(unsigned long long)value,(unsigned long long)out,pass);};
 test("none",base,0);self->_sandboxNone=false;test("unknown",base,45);self->_sandboxNone=true;
 Wire q=base;q.pid=84;q.version=94;q.control=0x40000001;test("resolved_foreign_none",q,45);
 other->_sandboxNone=false;test("resolved_foreign_unknown",q,45);other->_sandboxNone=true;
 q=base;q.version=92;q.control=0x40000001;test("stale",q,78);q=base;q.pid=100;q.control=0x40000001;test("missing",q,78);
 q=base;q.result=reinterpret_cast<uintptr_t>(&out)+1;test("unaligned",q,45);
 q=base;q.result=8;test("inaccessible",q,14);
 q=base;q.filter=2;test("filter",q,78);q=base;q.control=0;test("flags",q,78);
 q=base;q.reserved=1;test("reserved",q,78);q=base;q.control=0x40000001;q.version=93;test("audit_variant",q,78);
 q=base;q.operation=reinterpret_cast<uintptr_t>("file-read-metadata");test("other_operation",q,78);
 q=base;q.argument=0;test("null_path",q,14);path[0]=0;test("empty_path",base,78);
 std::memset(path,'x',33);path[31]=0;test("max_path",base,0);
 path[31]='x';path[32]=0;test("overlong_path",base,78);
 path[8]=0;
 q=base;q.operation=reinterpret_cast<uintptr_t>("ipc-posix-shm-write-create");test("create",q,0);
 q.operation=reinterpret_cast<uintptr_t>("ipc-posix-shm-write-unlink");test("unlink_unsupported",q,78);
 q.operation=reinterpret_cast<uintptr_t>("ipc-posix-shm-write-data");test("write_data_unsupported",q,78);
 q=base;q.operation=reinterpret_cast<uintptr_t>("file-read-data");q.filter=1;q.control=0x40000003;q.version=93;test("file_read_preserved",q,0);
 q.operation=reinterpret_cast<uintptr_t>("file-write-data");q.control=0x40000012;test("write_preserved",q,0);
 std::printf("checks=%d failures=%d\n",checks,failures);return failures?1:0;
}
