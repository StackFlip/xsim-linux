/* Component controls through the original Sandbox library and real RPC.
 * Raw fork deliberately omits the wrapper's NONE delegation. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char*,...),fflush(void*),getpid(void),*__error(void);
extern int fork(void),waitpid(int,int*,int),pipe(int*),close(int),execve(const char*,char*const*,char*const*);
extern int open(const char*,int,...);
extern long read(int,void*,size_t),write(int,const void*,size_t);
extern void _exit(int);
extern char **environ;
extern void *dlopen(const char*,int),*dlsym(void*,const char*);
extern long __linux_syscall(long,long,long,long,long,long,long);
extern int task_info(uint32_t,int,void*,uint32_t*);
extern uint32_t mach_task_self_;
typedef struct {uint32_t val[8];} audit_token_t;
extern int sandbox_check(int,const char*,int,...);
struct header {uint64_t result,pid,operation,filter,argument;uint32_t control,reserved,version,pad;};
_Static_assert(sizeof(struct header)==56,"original audit header size");
_Static_assert(offsetof(struct header,version)==48,"original audit version offset");
static int (*rpc)(uint32_t,uint64_t,int32_t,uint64_t,uint64_t,int32_t,uint64_t*);
static int failures,checks;
static const uint64_t sentinel=0x1122334455667788ULL;
static void check(int good) {++checks;if(!good)++failures;}
static audit_token_t own_token(void) {
 audit_token_t t={{0}};uint32_t count=8;
 int r=task_info(mach_task_self_,15,t.val,&count);
 check(!r&&count==8&&t.val[5]==(uint32_t)getpid()&&t.val[7]);return t;
}
static struct header request(audit_token_t t,const char*path) {
 return (struct header){.pid=t.val[5],.operation=(uintptr_t)"ipc-posix-shm-read-data",.filter=5,
   .argument=(uintptr_t)path,.control=1,.version=0};
}
static void raw_case(const char*label,struct header q,int wanted,int call) {
 _Alignas(8) unsigned char bytes[16];
 for(unsigned i=0;i<sizeof(bytes);++i)bytes[i]=0xa5;
 uint64_t answer=sentinel,value=0;q.result=(uintptr_t)&answer;
 if(call==-1)q.result=(uintptr_t)(bytes+1);
 int r=rpc(0,(uintptr_t)"Sandbox",call<0?2:call,(uintptr_t)&q,0,0,&value);
 int good=r==-wanted&&value==(wanted?0:1)&&answer==(wanted?sentinel:0);
 if(call==-1)for(unsigned i=0;i<sizeof(bytes);++i)good=good&&bytes[i]==0xa5;
 check(good);
 printf("raw_case label=%s result=%d value=%llu answer=0x%llx expected=%d pass=%d\n",
   label,r,(unsigned long long)value,(unsigned long long)answer,wanted,good);fflush(0);
}
static void self_cases(const char*label,const char*path) {
 audit_token_t t=own_token();
 printf("identity label=%s pid=%u version=%u\n",label,t.val[5],t.val[7]);fflush(0);
 *__error()=0;
 int r=sandbox_check(getpid(),"ipc-posix-shm-read-data",0x40000011,path),e=*__error();
 check(r==0&&e==0);
 printf("public_case label=%s result=%d errno=%d pass=%d\n",label,r,e,r==0&&e==0);fflush(0);
 raw_case(label,request(t,path),0,2);
}
int main(int argc,char**argv) {
 if(argc!=3)return 2;
 void*lib=dlopen("/usr/lib/system/libsystem_sandbox.dylib",2);
 rpc=dlsym((void*)(intptr_t)-2,"xsim_sandbox_rpc");if(!lib||!rpc)return 3;
 /* Policy-only name fixture; no shm existence is claimed. */
 if(argv[1][0]=='e'){self_cases("public_fork_exec_none",argv[2]);goto done;}
 self_cases("self_none",argv[2]);
 audit_token_t t=own_token();struct header q=request(t,argv[2]);
 raw_case("unaligned_output",q,45,-1);
 q.operation=(uintptr_t)"file-read-metadata";raw_case("unsupported_operation",q,78,2);
 q=request(t,argv[2]);q.filter=0;raw_case("wrong_filter",q,78,2);
 q=request(t,argv[2]);q.control=0;raw_case("wrong_flags",q,78,2);
 q=request(t,argv[2]);q.reserved=1;raw_case("reserved_word",q,78,2);
 q=request(t,"");raw_case("empty_path",q,78,2);
 char longpath[33];for(unsigned i=0;i<sizeof(longpath);++i)longpath[i]='x';
 longpath[31]=0;q=request(t,longpath);raw_case("31_byte_path",q,0,2);
 longpath[31]='x';longpath[32]=0;raw_case("32_byte_path",q,78,2);
 q=request(t,argv[2]);q.argument=0;raw_case("null_path",q,14,2);
 q=request(t,argv[2]);q.control=0x40000001;q.version=t.val[7];raw_case("audit_self_variant",q,78,2);
 q=request(t,argv[2]);q.operation=(uintptr_t)"ipc-posix-shm-write-create";raw_case("create_none",q,0,2);
 *__error()=0;int cr=sandbox_check(getpid(),"ipc-posix-shm-write-create",0x40000011,argv[2]);check(cr==0&&*__error()==0);
 q=request(t,argv[2]);raw_case("profile_install",q,78,0);
 self_cases("after_failed_profile",argv[2]);
 /* A wrapper fork has a current real token; query it from the parent to
  * exercise a resolved NONE foreign subject rather than a made-up token. */
 int p[2],gate[2];if(pipe(p)||pipe(gate))return 4;
 int child=fork();check(child>=0);
 if(!child){close(p[0]);close(gate[1]);audit_token_t ct=own_token();
   if(write(p[1],&ct,sizeof(ct))!=sizeof(ct))_exit(5);
   char b;if(read(gate[0],&b,1)!=1)_exit(6);
   char*args[]={argv[0],"exec",argv[2],0};execve(argv[0],args,environ);_exit(7);}
 close(p[1]);close(gate[0]);audit_token_t ct={{0}};
 check(read(p[0],&ct,sizeof(ct))==sizeof(ct));
 check(ct.val[5]==(uint32_t)child&&ct.val[7]!=0);
 q=request(ct,argv[2]);q.control=0x40000001;q.version=ct.val[7];
 raw_case("cross_process_live_none_token",q,45,2);
 char b='x';check(write(gate[1],&b,1)==1);close(p[0]);close(gate[1]);
 int status=-1;check(waitpid(child,&status,0)==child&&status==0);
 /* A raw child is imported UNKNOWN even though its parent is NONE. Its
  * authenticated caller gate precedes audit resolution, so no task_info
  * from the deliberately unregistered raw-fork Mach context is needed. */
 long raw=__linux_syscall(57,0,0,0,0,0,0);check(raw>=0);
 if(!raw){failures=checks=0;struct header u=request(t,argv[2]);
   u.pid=(uint32_t)__linux_syscall(39,0,0,0,0,0,0);
   raw_case("unknown_self",u,45,2);
   uint64_t cookie=99;int r=rpc(1,0,0,0,0,0,&cookie);check(!r&&!cookie);
   printf("unknown_cannot_delegate result=%d cookie=%llu failures=%d\n",r,(unsigned long long)cookie,failures);fflush(0);
   __linux_syscall(231,failures?1:0,0,0,0,0,0);}
 status=-1;check(__linux_syscall(61,raw,(uintptr_t)&status,0,0,0,0)==raw&&status==0);
 self_cases("parent_state_preserved",argv[2]);
done:
 printf("sandbox_posix_shm_probe_done checks=%d failures=%d\n",checks,failures);fflush(0);return failures?1:0;
}
