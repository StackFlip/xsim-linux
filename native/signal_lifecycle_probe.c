/* Source-owned public signal controls. Compile-only until separately authorized.
 * No interposition, debugger, private syscall helper or deliberate memory fault. */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
struct action { void (*handler)(int); uint32_t mask; int flags; };
typedef struct _opaque_pthread_t *thread_t;
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *),atoi(const char *);
extern int snprintf(char *,size_t,const char *,...);
extern int sigaction(int,const struct action *,struct action *),sigprocmask(int,const uint32_t *,uint32_t *);
extern int pthread_sigmask(int,const uint32_t *,uint32_t *),pthread_kill(thread_t,int);
extern thread_t pthread_self(void);
extern int pthread_create(thread_t *,const void *,void *(*)(void *),void *),pthread_join(thread_t,void **);
extern int getpid(void),getppid(void),getpgid(int),setpgid(int,int),kill(int,int),fork(void),waitpid(int,int *,int);
extern int pipe(int *),close(int),fcntl(int,int,...),usleep(unsigned),execve(const char *,char *const *,char *const *);
extern long read(int,void *,unsigned long),write(int,const void *,unsigned long);
extern int *__error(void);
extern void _exit(int) __attribute__((noreturn));
extern char **environ;
extern int posix_spawnattr_init(void *),posix_spawnattr_destroy(void *),posix_spawnattr_setflags(void *,short);
extern int posix_spawnattr_setprocesstype_np(void *,int),posix_spawnattr_setspecialport_np(void *,uint32_t,int);
extern int posix_spawn_file_actions_init(void *),posix_spawn_file_actions_destroy(void *),posix_spawn_file_actions_addclose(void *,int);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t,int,uint32_t *),mach_port_allocate(uint32_t,int,uint32_t *);
extern int mach_port_insert_right(uint32_t,uint32_t,uint32_t,int),mach_port_get_refs(uint32_t,uint32_t,int,uint32_t *);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t);
struct image {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image *);
#define TERM 15
#define STOP 17
#define TSTP 18
#define CONT 19
#define USR1 30
#define USR2 31
#define BIT(s) (UINT32_C(1)<<((s)-1))
_Static_assert(ATOMIC_INT_LOCK_FREE==2,"handler counters must not use locks");
static atomic_uint delivered,handler_mask,handler_error,term_hits,stop_hits,cont_hits;
static int owned[2]={-1,-1};
static int original(void) {
    struct image im={0};
    if(!dladdr((const void *)sigaction,&im))return 0;
    printf("public_sigaction image=%s pid=%d\n",im.path,getpid());fflush(0);
#ifdef XSIM_SIMULATOR
    static const unsigned char uuid[16]={XSIM_APPLE_LIBC_UUID};
    const unsigned char *h=im.base,*p=h+32;
    if(*(const uint32_t *)h!=0xfeedfacfU)return 0;
    for(uint32_t i=0;i<*(const uint32_t *)(h+16);i++) {
        uint32_t n=*(const uint32_t *)(p+4);if(n<8)return 0;
        if(*(const uint32_t *)p==0x1b){for(unsigned j=0;j<16;j++)if(p[8+j]!=uuid[j])return 0;return 1;}
        p+=n;
    }
    return 0;
#else
    return 1;
#endif
}
static void caught(int signal) {
    uint32_t mask=0;
    if(signal!=USR1||sigprocmask(3,0,&mask))atomic_store(&handler_error,1);
    atomic_store(&handler_mask,mask);atomic_fetch_add(&delivered,1);
}
static void sentinel(int signal) {
    if(signal==TERM)atomic_fetch_add(&term_hits,1);
    else if(signal==TSTP)atomic_fetch_add(&stop_hits,1);
    else if(signal==CONT)atomic_fetch_add(&cont_hits,1);
}
static int io(int fd,void *buffer,size_t size,int writing) {
    size_t done=0;
    for(unsigned tries=0;tries<10000&&done<size;tries++) {
        long n=writing?write(fd,(char *)buffer+done,size-done):read(fd,(char *)buffer+done,size-done);
        if(n>0)done+=(size_t)n;
        else if(n==0||(*__error()!=4&&*__error()!=35))return -1;
        else usleep(1000);
    }
    return done==size?0:-1;
}
static int channel(int fds[2]) {
    return pipe(fds)||fcntl(fds[0],4,4)||fcntl(fds[1],4,4);
}
static void retire(int pid) {
    for(unsigned i=0;i<2;i++)if(owned[i]==pid)owned[i]=-1;
}
static int wait_event(int pid,int options,int *status) {
    for(unsigned i=0;i<10000;i++) {
        int result=waitpid(pid,status,options|1);
        if(result==pid){
            /* Darwin stopped and continued statuses both have low byte 127.
             * Every other consumed status is terminal and retires authority. */
            if((*status&255)!=127)retire(pid);
            printf("darwin_wait pid=%d options=%d status=%d\n",pid,options,*status);fflush(0);return 0;}
        if(result<0&&*__error()!=4){if(*__error()==10)retire(pid);return -1;}
        usleep(1000);
    }
    return -1;
}
static int reap(int index,int expected) {
    int status=-1;
    if(wait_event(owned[index],0,&status))return -1;
    return owned[index]<0&&status==expected?0:-1;
}
static int cleanup(void) {
    int failed=0;
    for(unsigned i=0;i<2;i++)if(owned[i]>0) {
        /* Only exact still-owned child IDs; never zero or a group target. */
        int status=-1;
        kill(owned[i],CONT);kill(owned[i],9);
        if(wait_event(owned[i],0,&status)||owned[i]>0)failed=1;
    }
    return failed;
}
static int sentinel_mask(uint32_t *actual) {
    uint32_t signals=BIT(TERM)|BIT(TSTP)|BIT(CONT);
    return sigprocmask(2,&signals,0)||sigprocmask(3,0,actual)||(*actual&signals);
}
static int returned_case(int worker) {
    uint32_t saved=0,blocked=BIT(USR1)|BIT(USR2),actual=0,baseline=0;
    if(pthread_sigmask(3,0,&saved))return 10;
    baseline=(saved|BIT(USR1))&~BIT(USR2);
    if(pthread_sigmask(3,&baseline,0))return 10;
    atomic_store(&delivered,0);atomic_store(&handler_error,0);
    for(unsigned i=1;i<=2;i++) {
        if(worker?pthread_kill(pthread_self(),USR1):kill(getpid(),USR1))return 11;
        if(atomic_load(&delivered)!=i-1)return 12;
        uint32_t one=BIT(USR1);
        if(pthread_sigmask(2,&one,0))return 13;
        for(unsigned j=0;j<2000&&atomic_load(&delivered)!=i;j++)usleep(1000);
        if(atomic_load(&delivered)!=i||atomic_load(&handler_error)||
           (atomic_load(&handler_mask)&blocked)!=blocked||pthread_sigmask(3,0,&actual)||
           actual!=(baseline&~BIT(USR1)))return 14;
        if(pthread_sigmask(1,&one,0))return 15;
    }
    if(pthread_sigmask(3,&saved,0)||pthread_sigmask(3,0,&actual)||actual!=saved)return 16;
    printf("caught_return worker=%d count=%u handler_mask=0x%x restored_mask=0x%x continuation=1\n",worker,atomic_load(&delivered),atomic_load(&handler_mask),actual);fflush(0);
    return 0;
}
static void *worker(void *unused){(void)unused;return (void *)(intptr_t)returned_case(1);}
static int caught_case(void) {
    struct action before={0},installed={caught,BIT(USR2),0},actual={0};
    if(sigaction(USR1,0,&before)||sigaction(USR1,&installed,0)||sigaction(USR1,0,&actual))return 17;
    printf("action_readback flags=0x%x requested_flags=0 flag_parity=%d\n",actual.flags,!actual.flags);fflush(0);
    if(actual.handler!=caught||actual.mask!=installed.mask)return 18;
    int result=returned_case(0);if(result)return result;
    uint32_t mask=BIT(USR1),saved=0;thread_t t;void *reply=0;
    if(pthread_sigmask(1,&mask,&saved)||pthread_create(&t,0,worker,0)||pthread_join(t,&reply)||reply)return 19;
    if(pthread_sigmask(3,&saved,0)||sigaction(USR1,&before,0))return 20;
    return 0;
}
struct report {int pid,parent,group;unsigned term,stop,cont;int default_term,default_stop;uint32_t mask;};
static struct report report(void){return (struct report){getpid(),getppid(),getpgid(0),atomic_load(&term_hits),atomic_load(&stop_hits),atomic_load(&cont_hits),0,0,0};}
static int isolate(int stopping) {
    struct action action={sentinel,0,0};
    if(setpgid(0,0)||sigaction(TERM,&action,0)||sigaction(TSTP,&action,0)||sigaction(CONT,&action,0))return 30;
    uint32_t actual_mask=0;
    int group=getpgid(0);if(group<=0||fcntl(0,4,4)||sentinel_mask(&actual_mask))return 31;
    printf("group_ready parent=%d pgid=%d require_G=1 mask=0x%x\n",getpid(),group,actual_mask);fflush(0);
    char release=0;if(io(0,&release,1,0)||release!='G')return 31;
    int reply[2],command[2];if(channel(reply)||channel(command))return 32;
    owned[0]=fork();if(owned[0]<0)return 33;
    if(!owned[0]) {
        close(reply[0]);close(command[1]);struct report r=report();char c=0;
        if(sentinel_mask(&r.mask))_exit(34);
        if(io(reply[1],&r,sizeof(r),1)||io(command[0],&c,1,0)||c!='Q')_exit(34);
        r=report();if(io(reply[1],&r,sizeof(r),1))_exit(35);_exit(0);
    }
    close(reply[1]);close(command[0]);struct report r={0};int result=36;
    if(io(reply[0],&r,sizeof(r),0)||r.pid!=owned[0]||r.parent!=getpid()||r.group!=group||(r.mask&(BIT(TERM)|BIT(TSTP)|BIT(CONT))))goto done;
    int target_reply[2],target_command[2];
    if(channel(target_reply)||channel(target_command))goto done;
    owned[1]=fork();if(owned[1]<0)goto done;
    if(!owned[1]) {
        close(target_reply[0]);close(target_command[1]);struct action def={0};uint32_t mask=BIT(TERM)|BIT(TSTP)|BIT(CONT);
        if(sigaction(TERM,&def,0)||sigaction(TSTP,&def,0)||sigprocmask(2,&mask,0))_exit(37);
        struct action term_action={0},stop_action={0};
        if(sigaction(TERM,0,&term_action)||sigaction(TSTP,0,&stop_action))_exit(37);
        struct report ready=report();char c=0;
        if(sentinel_mask(&ready.mask))_exit(37);
        ready.default_term=term_action.handler==0;ready.default_stop=stop_action.handler==0;
        if(io(target_reply[1],&ready,sizeof(ready),1)||io(target_command[0],&c,1,0)||c!='X')_exit(38);
        ready=report();if(io(target_reply[1],&ready,sizeof(ready),1))_exit(39);_exit(0);
    }
    close(target_reply[1]);close(target_command[0]);
    if(io(target_reply[0],&r,sizeof(r),0)||r.pid!=owned[1]||r.parent!=getpid()||r.group!=group||!r.default_term||!r.default_stop||(r.mask&(BIT(TERM)|BIT(TSTP)|BIT(CONT))))goto target_done;
    printf("isolation_ready parent=%d sibling=%d target=%d pgid=%d stopping=%d public_default_TERM=1 public_default_TSTP=1\n",getpid(),owned[0],owned[1],group,stopping);fflush(0);
    /* A supervisor outside this group records all three Linux identities
     * before H. This is required to recover a collateral-stop failure. */
    release=0;if(io(0,&release,1,0)||release!='H')goto target_done;
    if(kill(owned[1],stopping?TSTP:TERM))goto target_done;
    if(stopping) {
        int status=-1;
        if(wait_event(owned[1],2,&status)||status!=((STOP<<8)|127)||kill(owned[1],CONT))goto target_done;
        if(wait_event(owned[1],16,&status)||status!=((CONT<<8)|127))goto target_done;
        char c='X';if(io(target_command[1],&c,1,1)||io(target_reply[0],&r,sizeof(r),0)||r.pid!=owned[1])goto target_done;
        if(reap(1,0))goto target_done;
    } else if(reap(1,TERM))goto target_done;
    {char c='Q';if(io(command[1],&c,1,1)||io(reply[0],&r,sizeof(r),0)||r.pid!=owned[0]||r.group!=group||r.term||r.stop||r.cont||reap(0,0))goto target_done;}
    if(atomic_load(&term_hits)||atomic_load(&stop_hits)||atomic_load(&cont_hits))goto target_done;
    printf("isolation_pass parent=%d group=%d stopping=%d sibling_reaped=1 target_reaped=1 parent_hits=0 sibling_hits=0\n",getpid(),group,stopping);fflush(0);result=0;
target_done:close(target_reply[0]);close(target_command[1]);
done:close(reply[0]);close(command[1]);return result;
}
static int lifecycle(const char *program) {
    struct action caught_action={caught,0,0},ignored={(void (*)(int))(intptr_t)1,0,0};uint32_t mask=BIT(USR2),saved=0;
    if(sigaction(USR1,&caught_action,0)||sigaction(USR2,&ignored,0)||sigprocmask(1,&mask,&saved))return 50;
    owned[0]=fork();if(owned[0]<0)return 51;
    if(!owned[0]) {
        struct action a={0};uint32_t actual=0;
        if(sigaction(USR1,0,&a)||a.handler!=caught||sigprocmask(3,0,&actual)||!(actual&mask))_exit(52);
        char pid[24];snprintf(pid,sizeof(pid),"%d",getpid());char *args[]={(char *)program,"exec-child",pid,0};
        execve(program,args,environ);_exit(53);
    }
    if(reap(0,0))return 54;
    struct action a={0};uint32_t actual=0;
    if(sigaction(USR1,0,&a)||a.handler!=caught||sigprocmask(3,0,&actual)||actual!=(saved|mask))return 55;
    if(sigprocmask(3,&saved,0))return 56;
    printf("fork_exec_pass parent=%d inherited_caught=1 exec_caught_reset=1 ignored_preserved=1 mask_preserved=1 reaped=1\n",getpid());fflush(0);return 0;
}
static int policy(const char *program) {
    void *attr=0,*files=0;int fd[2],pid=-1;uint32_t before=0,after=0,port=0,refs=0,refs_after=0;
    if(pipe(fd)||task_get_special_port(mach_task_self_,4,&before)||mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))return 60;
    if(posix_spawnattr_init(&attr)||posix_spawn_file_actions_init(&files)||posix_spawnattr_setflags(&attr,0x40)||posix_spawnattr_setprocesstype_np(&attr,0x400)||posix_spawnattr_setspecialport_np(&attr,port,4)||posix_spawn_file_actions_addclose(&files,fd[1])||mach_port_get_refs(mach_task_self_,port,0,&refs))return 61;
    int self=getpid();char *args[]={(char *)program,"unexpected-exec",0};
    int error=posix_spawn(&pid,program,&files,&attr,args,environ);
    if(error!=45||pid!=-1||getpid()!=self||fcntl(fd[1],1)<0||task_get_special_port(mach_task_self_,4,&after)||after!=before||mach_port_get_refs(mach_task_self_,port,0,&refs_after)||refs_after!=refs)return 62;
    if(posix_spawnattr_destroy(&attr)||posix_spawn_file_actions_destroy(&files))return 63;
    if(before)mach_port_deallocate(mach_task_self_,before);if(after)mach_port_deallocate(mach_task_self_,after);
    if(mach_port_destroy(mach_task_self_,port)||close(fd[0])||close(fd[1]))return 64;
    int child=-1;char *plain[]={(char *)program,"spawn-child",0};
    if(posix_spawn(&child,program,0,0,plain,environ)||child<=0)return 65;
    owned[0]=child;if(reap(0,0)||caught_case())return 66;
    uint32_t live=0;
    if(mach_port_allocate(mach_task_self_,1,&live)||mach_port_insert_right(mach_task_self_,live,live,20)||mach_port_get_refs(mach_task_self_,live,0,&refs)||refs!=1||mach_port_destroy(mach_task_self_,live))return 67;
    printf("zero_policy_spawn child=%d reaped=1 subsequent_signal=1 subsequent_Mach=1\n",child);fflush(0);
    printf("apptype_refusal pid=%d error=45 child=-1 parent_fd_open=1 Task4_unchanged=1 send_urefs_unchanged=1\n",self);fflush(0);return 0;
}
int main(int argc,char **argv) {
    if(!original())return 90;
    if(argc==3&&!strcmp(argv[1],"exec-child")) {
        struct action a={0},b={0};uint32_t mask=0;
        if(getpid()!=atoi(argv[2])||sigaction(USR1,0,&a)||a.handler||sigaction(USR2,0,&b)||b.handler!=(void (*)(int))(intptr_t)1||sigprocmask(3,0,&mask)||!(mask&BIT(USR2)))return 91;
        printf("exec_child pid=%d caught_default=1 ignored=1 mask=0x%x\n",getpid(),mask);fflush(0);return 0;
    }
    if(argc==2&&!strcmp(argv[1],"spawn-child")){printf("spawn_child pid=%d parent=%d\n",getpid(),getppid());fflush(0);return 0;}
    if(argc!=2)return 92;
    int result=!strcmp(argv[1],"caught")?caught_case():!strcmp(argv[1],"term")?isolate(0):!strcmp(argv[1],"stop")?isolate(1):!strcmp(argv[1],"exec")?lifecycle(argv[0]):!strcmp(argv[1],"policy")?policy(argv[0]):93;
    int clean=cleanup();printf("signal_case mode=%s result=%d cleanup=%d parent=%d\n",argv[1],result,clean,getpid());fflush(0);
    return clean?94:result;
}
