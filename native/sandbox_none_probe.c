/* Genuine platform-7 APIs and actual fork/exec boundaries. This is a
 * component probe; it does not establish original SpringBoard advancement. */
#include <stdint.h>
#include <stdatomic.h>
extern long __linux_syscall(long,long,long,long,long,long,long);
extern int pthread_create(void **,const void *,void *(*)(void *),void *),pthread_join(void *,void **);
extern int printf(const char *,...),fflush(void *),getpid(void),getppid(void),*__error(void);
extern int snprintf(char *,unsigned long,const char *,...);
extern unsigned long long strtoull(const char *,char **,int);
extern int fork(void),waitpid(int,int *,int),pipe(int *),close(int),execve(const char *,char *const *,char *const *),usleep(unsigned);
extern long read(int,void *,unsigned long),write(int,const void *,unsigned long);
extern void _exit(int);
extern char **environ;
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
typedef int (*check_fn)(int,const char *,int,...);
typedef int (*backend_fn)(const char *,int,void *);
typedef int (*rpc_fn)(uint32_t,uint64_t,int32_t,uint64_t,uint64_t,int32_t,uint64_t *);
static check_fn check;
static backend_fn backend;
static rpc_fn rpc;
static long (*raw_fork)(void);
static void (*fork_parent)(void);
struct header {uint64_t result,pid,operation,filter,argument;unsigned char flags,reserved[127];};
static int query(const char *label,int pid,const char *service,int expected,int expected_errno)
{
    *__error()=0;int result=check(pid,"mach-lookup",0x40000002,service),error=*__error();
    printf("%s pid=%d result=%d errno=%d\n",label,pid,result,error);fflush(0);
    return result!=expected || error!=expected_errno;
}
static int self(const char *label)
{
    int failed=query(label,getpid(),"com.apple.runningboard",0,0);
    *__error()=0;int result=check(getpid(),0,0),error=*__error();
    printf("%s confinement result=%d errno=%d\n",label,result,error);fflush(0);
    return failed || result || error;
}
static int negative(const char *label,struct header *argument,const char *policy,int request,int expected)
{
    uint64_t sentinel=0x1122334455667788ULL;argument->result=(uintptr_t)&sentinel;
    *__error()=0;int result=backend(policy,request,argument),error=*__error();
    printf("%s result=%d errno=%d output_unchanged=%d\n",label,result,error,sentinel==0x1122334455667788ULL);fflush(0);
    return result!=-1 || error!=expected || sentinel!=0x1122334455667788ULL;
}
static atomic_int concurrent_failed,concurrent_completed;
static int baseline_seqpacket;
struct actor {int pid,input,output;};
static struct actor unknown_actor(uint64_t token)
{
    int input[2],output[2];if(pipe(input)||pipe(output))return (struct actor){-1,0,0};
    long pid=raw_fork();if(pid<0)return (struct actor){-1,0,0};
    if(!pid) {
        close(input[1]);close(output[0]);char command;uint64_t value=0;
        while(read(input[0],&command,1)==1) {
            int result=-99;
            if(command=='x')_exit(0);
            if(command=='c')result=rpc(3,0,0,0,token,0,&value);
            if(command=='f') {
                int child=fork();
                if(!child) {
                    int actual=(int)__linux_syscall(39,0,0,0,0,0,0);
                    *__error()=0;int status=check(actual,"mach-lookup",0x40000002,"com.apple.runningboard");
                    _exit(status!=-1 || *__error()!=45);
                }
                int status=0;result=child<0 || waitpid(child,&status,0)!=child || status;
            }
            if(command=='q') {
                int actual=(int)__linux_syscall(39,0,0,0,0,0,0);
                *__error()=0;int status=check(actual,"mach-lookup",0x40000002,"com.apple.runningboard");
                result=status<0?-*__error():status;
            }
            if(write(output[1],&result,sizeof(result))!=sizeof(result))_exit(80);
        }
        _exit(81);
    }
    fork_parent();close(input[0]);close(output[1]);return (struct actor){(int)pid,input[1],output[0]};
}
static int actor_command(struct actor actor,char command)
{
    int result=-999;
    if(write(actor.input,&command,1)!=1)return -998;
    if(read(actor.output,&result,sizeof(result))!=sizeof(result))return -997;
    return result;
}
static int actor_finish(struct actor actor)
{
    char command='x';int status=0;
    int sent=(int)write(actor.input,&command,1);close(actor.input);close(actor.output);
    return sent!=1 || waitpid(actor.pid,&status,0)!=actor.pid || status;
}
static int transactions(const char *program)
{
    uint64_t token=0,value=0;int failed=0;
    if(rpc(1,0,0,0,0,0,&token)||!token)return 1;
    struct actor actor=unknown_actor(token);if(actor.pid<0)return 2;
    int before=actor_command(actor,'q'),unknown_fork=actor_command(actor,'f');
    int bound=rpc(2,0,0,0,token,actor.pid,&value);
    int claimed=actor_command(actor,'c'),after=actor_command(actor,'q');
    int rebound=rpc(2,0,0,0,token,actor.pid,&value),replayed=actor_command(actor,'c');
    printf("delegation unknown_before=%d unknown_parent_public_fork=%d bind=%d claim=%d none_after=%d rebind=%d replay=%d\n",before,unknown_fork,bound,claimed,after,rebound,replayed);fflush(0);
    failed|=before!=-45 || unknown_fork || bound || claimed || after || rebound!=-45 || replayed!=-45;
    failed|=query("actual_live_foreign_pid",actor.pid,"com.apple.runningboard",-1,45);
    failed|=actor_finish(actor);
    if(rpc(1,0,0,0,0,0,&token)||!token)return 3;
    actor=unknown_actor(token);if(actor.pid<0)return 4;
    usleep(5200000);
    bound=rpc(2,0,0,0,token,actor.pid,&value);claimed=actor_command(actor,'c');before=actor_command(actor,'q');
    printf("expired_delegation bind=%d claim=%d unknown_self=%d\n",bound,claimed,before);fflush(0);
    failed|=bound!=-45 || claimed!=-45 || before!=-45;failed|=actor_finish(actor);
    unsigned abandoned=0;
    for(unsigned i=0;i<36;i++) {
        if(rpc(1,0,0,0,0,0,&token)||!token){failed=1;break;}
        actor=unknown_actor(token);if(actor.pid<0)return 5;
        if(rpc(2,0,0,0,token,actor.pid,&value)||actor_finish(actor)){failed=1;break;}
        abandoned++;usleep(1000);
    }
    printf("abandoned_bound_child_death_cleanups=%u expected=36\n",abandoned);fflush(0);
    if(failed || abandoned!=36)return 6;
    if(rpc(1,0,0,0,0,0,&token)||!token)return 7;
    actor=unknown_actor(token);if(actor.pid<0)return 8;
    char token_text[32],pid_text[16],input_text[16],output_text[16];
    snprintf(token_text,sizeof(token_text),"%llu",(unsigned long long)token);
    snprintf(pid_text,sizeof(pid_text),"%d",actor.pid);snprintf(input_text,sizeof(input_text),"%d",actor.input);snprintf(output_text,sizeof(output_text),"%d",actor.output);
    char *args[]={(char *)program,"--retired-token",token_text,pid_text,input_text,output_text,0};
    execve(program,args,environ);return 9;
}
static int seqpacket_fds(void)
{
    int count=0;
    for(int fd=0;fd<512;fd++) {
        int type=0;unsigned size=sizeof(type);
        if(!__linux_syscall(55,fd,1,3,(uintptr_t)&type,(uintptr_t)&size,0) && type==5)count++;
    }
    return count;
}
static void *concurrent_forks(void *unused)
{
    (void)unused;
    for(int round=0;round<2;round++) {
        int child=fork();if(child<0){atomic_store(&concurrent_failed,1);return 0;}
        if(!child)_exit(self("concurrent_actual_fork_child") || seqpacket_fds()!=baseline_seqpacket);
        int status;if(waitpid(child,&status,0)!=child || status)atomic_store(&concurrent_failed,1);
        else atomic_fetch_add(&concurrent_completed,1);
    }
    return 0;
}
int main(int argc,char **argv)
{
    void *library=dlopen("/usr/lib/system/libsystem_sandbox.dylib",2);if(!library)return 90;
    check=(check_fn)dlsym(library,"sandbox_check");backend=(backend_fn)dlsym((void *)(intptr_t)-2,"__sandbox_ms");
    rpc=(rpc_fn)dlsym((void *)(intptr_t)-2,"xsim_sandbox_rpc");fork_parent=(void (*)(void))dlsym((void *)(intptr_t)-2,"_mach_fork_parent");
    struct image_info adapter={0},sandbox={0},libc={0};
    if(!check||!backend||!rpc||!fork_parent||!dladdr((const void *)rpc,&adapter)||!dladdr((const void *)check,&sandbox)||!dladdr((const void *)printf,&libc))return 91;
    raw_fork=(long (*)(void))((uintptr_t)adapter.base+XSIM_RAW_FORK_VM);
    printf("sandbox_provider=%s libc_provider=%s adapter_provider=%s raw_fork_vm=0x%llx\n",sandbox.path,libc.path,adapter.path,(unsigned long long)XSIM_RAW_FORK_VM);fflush(0);
    if(argc==6 && argv[1][2]=='r') {
        uint64_t token=strtoull(argv[2],0,10),value=0;
        struct actor actor={(int)strtoull(argv[3],0,10),(int)strtoull(argv[4],0,10),(int)strtoull(argv[5],0,10)};
        int bound=rpc(2,0,0,0,token,actor.pid,&value),unknown=actor_command(actor,'q');
        printf("parent_exec_retires_token bind=%d child_remains_unknown=%d\n",bound,unknown);fflush(0);
        return bound!=-45 || unknown!=-45 || actor_finish(actor) || self("actual_parent_exec_preserves_none");
    }
    if(argc>1 && argv[1][2]=='t')return transactions(argv[0]);
    if(argc>1 && argv[1][2]=='c') {
        baseline_seqpacket=seqpacket_fds();void *threads[8];
        for(int i=0;i<8;i++)if(pthread_create(&threads[i],0,concurrent_forks,0))return 96;
        for(int i=0;i<8;i++)if(pthread_join(threads[i],0))return 97;
        int after=seqpacket_fds();
        printf("actual_concurrent_forks=%d failed=%d seqpacket_fds_before=%d after=%d\n",atomic_load(&concurrent_completed),atomic_load(&concurrent_failed),baseline_seqpacket,after);fflush(0);
        return atomic_load(&concurrent_completed)!=16 || atomic_load(&concurrent_failed) || after!=baseline_seqpacket;
    }
    if(argc>1)return self("actual_exec_child");
    int failed=self("actual_initial_descendant");
    failed|=query("policy_independent_missing_service",getpid(),"com.example.xsim.deliberately.absent",0,0);
    struct header argument={.pid=(uint64_t)getpid(),.operation=(uintptr_t)"mach-lookup",.filter=6,.argument=(uintptr_t)"com.apple.runningboard",.flags=1};
    failed|=negative("unsupported_profile_install",&argument,"Sandbox",1,78);
    failed|=self("after_failed_profile_install");
    failed|=negative("missing_policy",&argument,"xsim-no-such-policy",2,78);
    argument.pid=0x7fffffff;failed|=negative("stale_foreign_pid",&argument,"Sandbox",2,45);argument.pid=(uint64_t)getpid();
    argument.flags=2;failed|=negative("unsupported_flags",&argument,"Sandbox",2,78);argument.flags=1;
    argument.operation=(uintptr_t)"file-read-data";failed|=negative("unsupported_operation",&argument,"Sandbox",2,78);argument.operation=(uintptr_t)"mach-lookup";
    argument.result=1;*__error()=0;int result=backend("Sandbox",2,&argument),error=*__error();
    printf("invalid_unaligned_outptr result=%d errno=%d\n",result,error);failed|=result!=-1 || error!=45;
    argument.result=0x1000;*__error()=0;result=backend("Sandbox",2,&argument);error=*__error();
    printf("invalid_aligned_outptr result=%d errno=%d\n",result,error);failed|=result!=-1 || error!=14;fflush(0);
    int child=fork();if(child<0)return 92;
    if(!child){if(self("actual_public_fork_child"))_exit(1);char *args[]={argv[0],"--exec-child",0};execve(argv[0],args,environ);_exit(2);}
    int status=0;if(waitpid(child,&status,0)!=child || status)failed=1;
    failed|=query("foreign_child_pid",child,"com.apple.runningboard",-1,45);
    long raw=raw_fork();if(raw<0)return 93;
    if(!raw) {
        int actual=(int)__linux_syscall(39,0,0,0,0,0,0);
        printf("raw_fork_actual_pid=%d libc_cached_pid=%d\n",actual,getpid());
        int bad=query("unknown_raw_fork_self",actual,"com.apple.runningboard",-1,45);
        uint64_t token=99;int code=rpc(1,0,0,0,0,0,&token);
        printf("unknown_cannot_delegate code=%d token=%llu\n",code,(unsigned long long)token);fflush(0);
        _exit(bad || code || token);
    }
    fork_parent();if(waitpid((int)raw,&status,0)!=(int)raw || status)failed=1;
    int report[2];if(pipe(report))return 94;
    int actor=fork();if(actor<0)return 95;
    if(!actor) {
        close(report[0]);uint64_t orphan_token=0,value=0;
        if(rpc(1,0,0,0,0,0,&orphan_token)||!orphan_token)_exit(4);
        long orphan=raw_fork();if(orphan<0)_exit(3);
        if(orphan)_exit(0);
        for(int i=0;i<1000 && getppid()!=1;i++)usleep(1000);
        int actual=(int)__linux_syscall(39,0,0,0,0,0,0);
        int claim=rpc(3,0,0,0,orphan_token,0,&value);
        printf("parent_death_retires_token claim=%d\n",claim);fflush(0);
        int bad=getppid()!=1 || claim!=-45 || query("unknown_after_parent_death_reparent",actual,"com.apple.runningboard",-1,45);
        write(report[1],&bad,sizeof(bad));_exit(bad);
    }
    close(report[1]);if(waitpid(actor,&status,0)!=actor || status)failed=1;
    int orphan_bad=99;if(read(report[0],&orphan_bad,sizeof(orphan_bad))!=sizeof(orphan_bad) || orphan_bad)failed=1;close(report[0]);
    failed|=self("parent_state_preserved");
    printf("actual_sandbox_none_self_fork_exec_and_truthful_errors=%d\n",!failed);fflush(0);return failed?1:0;
}
