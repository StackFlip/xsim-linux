/* Exercise the actual client gate with Linux fork/socket descriptors. The RPC
 * fixture shares only transaction observations, never emulates policy support. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <sys/syscall.h>
#include "sandbox.h"
struct records {atomic_int next,claimed,canceled;int bound[128];};
static struct records *records;
static const char *mode;
long __linux_syscall(long n,long a,long b,long c,long d,long e,long f)
{long result=syscall(n,a,b,c,d,e,f);return result<0?-errno:result;}
int xsim_sandbox_rpc(uint32_t operation,uint64_t policy,int32_t request,uint64_t address,uint64_t token,int32_t pid,uint64_t *value)
{
    (void)policy;(void)request;(void)address;
    if(operation==1){if(!strcmp(mode,"prepare-failed"))return -45;*value=!strcmp(mode,"unsupported")?0:(uint64_t)(atomic_fetch_add(&records->next,1)+1);return 0;}
    if(!token || token>=128)return -45;
    if(operation==2){records->bound[token]=pid;return !strcmp(mode,"refused")?-45:0;}
    if(operation==3){if(records->bound[token]!=getpid())return -45;records->claimed++;return 0;}
    if(operation==4){records->canceled++;return 0;}
    return -78;
}
/* The credential hooks see the same per-fork state in both processes. */
static __thread const void *credential_key;
void xsim_credential_fork_prepare(const void *key){credential_key=key;}
void xsim_credential_fork_finish(const void *key,long result){if(key!=credential_key)abort();(void)result;}
static pthread_mutex_t fork_lock=PTHREAD_MUTEX_INITIALIZER;
static int count_fds(void){int count=0;for(int i=0;i<256;i++)count+=fcntl(i,F_GETFD)!=-1;return count;}
static void *concurrent(void *unused) {
    (void)unused;
    for(int round=0;round<4;round++) {
        struct xsim_sandbox_fork state;xsim_sandbox_fork_prepare(&state);
        pthread_mutex_lock(&fork_lock);xsim_sandbox_fork_arm(&state);
        pid_t child=fork();xsim_sandbox_fork_after(&state,child);pthread_mutex_unlock(&fork_lock);
        if(!child){int bad=count_fds()!=4;xsim_sandbox_fork_finish(&state,0);pthread_mutex_lock(&fork_lock);xsim_sandbox_fork_retire(&state);pthread_mutex_unlock(&fork_lock);_exit(bad || count_fds()!=3);}
        if(child<0)return (void *)1;
        xsim_sandbox_fork_finish(&state,child);pthread_mutex_lock(&fork_lock);xsim_sandbox_fork_retire(&state);pthread_mutex_unlock(&fork_lock);
        int status;if(waitpid(child,&status,0)!=child || status)return (void *)1;
    }
    return 0;
}
int main(int argc,char **argv)
{
    if(argc!=2)return 2;
    mode=argv[1];
    records=mmap(0,4096,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if(records==MAP_FAILED)return 3;
    if(!strcmp(mode,"concurrent")){
        pthread_t threads[8];for(int i=0;i<8;i++)if(pthread_create(&threads[i],0,concurrent,0))return 10;
        for(int i=0;i<8;i++){void *result;if(pthread_join(threads[i],&result)||result)return 11;}
        printf("actual_concurrent_forks=32 claims=%d parent_fds=%d child_unrelated_gate_fds=0\n",records->claimed,count_fds());
        return records->claimed!=32 || count_fds()!=3;
    }
    struct xsim_sandbox_fork state;xsim_sandbox_fork_prepare(&state);xsim_sandbox_fork_arm(&state);
    if(!strcmp(mode,"fork-failed")) {
        xsim_sandbox_fork_finish(&state,-12);xsim_sandbox_fork_retire(&state);
        if(records->canceled!=1 || fcntl(state.gate[0],F_GETFD)!=-1 || errno!=EBADF || fcntl(state.gate[1],F_GETFD)!=-1 || errno!=EBADF)return 4;
        return 0;
    }
    pid_t child=fork();if(child<0)return 5;
    if(!child){xsim_sandbox_fork_after(&state,0);xsim_sandbox_fork_finish(&state,0);xsim_sandbox_fork_retire(&state);_exit(0);}
    xsim_sandbox_fork_after(&state,child);
    if(!strcmp(mode,"eof"))xsim_sandbox_fork_retire(&state);
    else {xsim_sandbox_fork_finish(&state,child);xsim_sandbox_fork_retire(&state);}
    int status;if(waitpid(child,&status,0)!=child || status)return 6;
    int expected=!strcmp(mode,"success");
    printf("mode=%s bound=%d claimed=%d canceled=%d\n",mode,records->bound[1],records->claimed,records->canceled);
    return records->claimed!=expected;
}
