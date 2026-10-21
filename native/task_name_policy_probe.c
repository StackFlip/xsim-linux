/* Public original Sandbox preflight plus actual task-name/right controls. */
#include <stdint.h>
extern int printf(const char *,...),fflush(void *),getpid(void),getppid(void),*__error(void);
extern unsigned getuid(void),geteuid(void);
extern int setuid(unsigned),seteuid(unsigned),setreuid(unsigned,unsigned),fork(void),waitpid(int,int *,int),pipe(int *),close(int),strcmp(const char *,const char *);
extern long read(int,void *,unsigned long),write(int,const void *,unsigned long);
extern void _exit(int);
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
extern uint32_t mach_task_self_;
extern int task_name_for_pid(uint32_t,int,uint32_t *),task_info(uint32_t,int,void *,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
extern long __linux_syscall(long,long,long,long,long,long,long);
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
struct header {uint64_t result,pid,operation,filter,argument;uint8_t flags,reserved[127];};
static int (*check)(int,const char *,int,...),(*backend)(const char *,int,void *);
static int failures;
#define VERIFY(x) do {if(!(x)){printf("FAIL line=%d expression=%s errno=%d\n",__LINE__,#x,*__error());failures++;}fflush(0);} while(0)
static int policy(const char *label,int pid,const char *operation,int flags,int want,int error)
{
 *__error()=0;int r=check(pid,operation,flags,"com.apple.runningboard"),e=*__error();
 printf("policy %s pid=%d result=%d errno=%d\n",label,pid,r,e);fflush(0);VERIFY(r==want&&e==error);return r;
}
static void name(const char *label,uint32_t receiving,int pid,int allowed)
{
 uint32_t right=0;int result=task_name_for_pid(receiving,pid,&right);
 printf("task_name %s caller=%d uid=%u euid=%u target=%d result=%d right=%u\n",label,getpid(),getuid(),geteuid(),pid,result,right);fflush(0);
 if(allowed){VERIFY(!result&&right);uint32_t token[8]={0},count=8;int info=task_info(right,15,token,&count);printf("task_name_audit %s result=%d count=%u pid=%u version=%u\n",label,info,count,token[5],token[7]);VERIFY(!info&&count==8&&token[5]==(uint32_t)pid);VERIFY(!mach_port_deallocate(mach_task_self_,right));}
 else{VERIFY(result!=0);if(right)VERIFY(!mach_port_deallocate(mach_task_self_,right));}
}
static void negative(const char *label,struct header h,int wanted)
{
 uint64_t value=0x1122334455667788ULL;h.result=(uintptr_t)&value;*__error()=0;int r=backend("Sandbox",2,&h),e=*__error();
 printf("backend %s result=%d errno=%d unchanged=%d\n",label,r,e,value==0x1122334455667788ULL);VERIFY(r==-1&&e==wanted&&value==0x1122334455667788ULL);
}
int main(int argc,char **argv)
{
 void *lib=dlopen("/usr/lib/system/libsystem_sandbox.dylib",2);check=dlsym(lib,"sandbox_check");backend=dlsym((void *)(intptr_t)-2,"__sandbox_ms");if(!check||!backend)return 2;
 struct image_info si={0},ki={0};VERIFY(dladdr((void *)check,&si)&&dladdr((void *)backend,&ki));printf("providers sandbox=%s kernel=%s uid=%u euid=%u\n",si.path,ki.path,getuid(),geteuid());fflush(0);
 if(argc>1&&!strcmp(argv[1],"baseline")){policy("exact_original_preflight",getpid(),"mach-task-name",0x40000000,-1,78);return failures?1:0;}
 policy("exact_original_preflight",getpid(),"mach-task-name",0x40000000,0,0);
 policy("lookup_regression",getpid(),"mach-lookup",0x40000002,0,0);
 policy("unsupported_operation",getpid(),"xsim-unsupported",0x40000000,-1,78);
 policy("unsupported_filter",getpid(),"mach-task-name",0x40000002,-1,78);
 policy("unsupported_flags",getpid(),"mach-task-name",0,-1,78);
 policy("foreign_subject",getppid(),"mach-task-name",0x40000000,-1,45);
 struct header h={.pid=(uint64_t)getpid(),.operation=(uintptr_t)"mach-task-name",.flags=1};
 uint64_t value=0x1122334455667788ULL;h.result=(uintptr_t)&value;VERIFY(!backend("Sandbox",2,&h)&&value==0);
 h.argument=1;negative("unexpected_argument",h,78);h.argument=0;h.reserved[0]=1;negative("reserved_nonzero",h,78);h.reserved[0]=0;h.pid=(uint64_t)getppid();negative("foreign_header",h,45);h.pid=(uint64_t)getpid();
 h.result=8;*__error()=0;VERIFY(backend("Sandbox",2,&h)==-1&&*__error()==14);
 name("self",mach_task_self_,getpid(),1);name("missing",mach_task_self_,2147483647,0);name("invalid_receiving",0,getpid(),0);
 if(geteuid()!=0)return 3;
 /* Root parent and real fork target, kept live behind actual pipes. */
 int ready[2],release[2];VERIFY(!pipe(ready)&&!pipe(release));int child=fork();VERIFY(child>=0);
 if(!child){close(ready[0]);close(release[1]);VERIFY(!setuid(1001));char c='r';VERIFY(write(ready[1],&c,1)==1);VERIFY(read(release[0],&c,1)==1);_exit(failures?1:0);}
 close(ready[1]);close(release[0]);char c=0;VERIFY(read(ready[0],&c,1)==1);name("root_foreign_uid",mach_task_self_,child,1);
 int observer=fork();VERIFY(observer>=0);
 if(!observer){VERIFY(!setuid(1001));policy("unconfined_different_credentials",getpid(),"mach-task-name",0x40000000,0,0);name("same_real_effective",mach_task_self_,child,1);name("different_target",mach_task_self_,getppid(),0);_exit(failures?1:0);}
 int st=0;VERIFY(waitpid(observer,&st,0)==observer&&!st);
 observer=fork();VERIFY(observer>=0);if(!observer){VERIFY(!seteuid(1001));name("same_effective_different_real",mach_task_self_,child,0);_exit(failures?1:0);}VERIFY(waitpid(observer,&st,0)==observer&&!st);
 observer=fork();VERIFY(observer>=0);if(!observer){VERIFY(!setreuid(1001,0));VERIFY(!seteuid(1002));name("same_real_different_effective",mach_task_self_,child,0);_exit(failures?1:0);}VERIFY(waitpid(observer,&st,0)==observer&&!st);
 VERIFY(write(release[1],"x",1)==1);VERIFY(waitpid(child,&st,0)==child&&!st);close(ready[0]);close(release[1]);name("dead_target",mach_task_self_,child,0);
 /* Raw provider fork deliberately omits the explicit NONE delegation. */
 struct image_info adapter={0};void (*fork_parent)(void)=dlsym((void *)(intptr_t)-2,"_mach_fork_parent");VERIFY(fork_parent&&dladdr(dlsym((void *)(intptr_t)-2,"xsim_sandbox_rpc"),&adapter));
 long (*raw_fork)(void)=(void *)((uintptr_t)adapter.base+XSIM_RAW_FORK_VM);long raw=raw_fork();VERIFY(raw>=0);
 if(!raw){int actual=(int)__linux_syscall(39,0,0,0,0,0,0);policy("unknown_raw_child",actual,"mach-task-name",0x40000000,-1,45);_exit(failures?1:0);}fork_parent();VERIFY(waitpid((int)raw,&st,0)==raw&&!st);
 printf("task_name_policy_pass=%d failures=%d\n",!failures,failures);return failures?1:0;
}
