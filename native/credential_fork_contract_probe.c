/* Synthetic live fork contract. Literal protocol operations are independent
 * of implementation constants. No original executable is launched. Public
 * fork/vfork/spawn use the original libraries; raw controls deliberately stop
 * between registration and admission to test the private credential boundary.
 */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
extern int printf(const char*,...),fflush(void*),*__error(void);
extern int fork(void),vfork(void),waitpid(int,int*,int),getpid(void),setuid(uint32_t);
extern int setreuid(uint32_t,uint32_t),setregid(uint32_t,uint32_t),proc_pidinfo(int,int,uint64_t,void*,int);
extern uint32_t getuid(void),getgid(void);
extern int pthread_setugid_np(uint32_t,uint32_t),pthread_getugid_np(uint32_t*,uint32_t*);
extern int pthread_create(void**,const void*,void*(*)(void*),void*),pthread_join(void*,void**);
extern int posix_spawn(int*,const char*,const void*,const void*,char*const*,char*const*);
extern char***_NSGetEnviron(void);
extern void* dlsym(void*,const char*);
extern long __linux_syscall(long,long,long,long,long,long,long);
extern uint32_t mach_task_self_,mig_get_reply_port(void),task_self_trap(void),mach_reply_port(void);
extern int mach_msg(void*,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_port_mod_refs(uint32_t,uint32_t,uint32_t,int32_t);
extern void mig_dealloc_reply_port(uint32_t),mach_msg_destroy(void*);
extern void _exit(int);
static int checks,failures,fresh;
static long linux_call(long n,long a,long b,long c,long d)
{return __linux_syscall(n,a,b,c,d,0,0);}
static void pause_ms(int ms){struct {long sec,nsec;} t={ms/1000,(ms%1000)*1000000};linux_call(35,(uintptr_t)&t,0,0,0);}
static void check(const char*name,int pass,long a,long b)
{checks++;failures+=!pass;printf("fork_contract name=%s pass=%d a=%ld b=%ld\n",name,pass,a,b);fflush(0);}
#pragma pack(push,4)
struct header{uint32_t bits,size,remote,local,voucher;int32_t id;};
struct request{struct header h;unsigned char ndr[8];uint32_t op,first,second;uint64_t address,extra;};
struct reply{struct header h;unsigned char ndr[8];int32_t code,result;uint32_t value;};
#pragma pack(pop)
static int rpc(int typed,uint32_t operation,uint32_t first,uint64_t address,uint32_t*value)
{
    union{struct request q;struct reply r;unsigned char bytes[128];}m={0};
    uint32_t task=fresh?task_self_trap():mach_task_self_,port=fresh?mach_reply_port():mig_get_reply_port();
    m.q.h=(struct header){19|(21<<8),typed?44:60,task,port,0,typed?716209:716210};
    m.q.ndr[4]=1;m.q.op=operation;m.q.first=first;m.q.address=address;
    int result=mach_msg(&m,1|2|0x10|0x100,typed?44:60,sizeof(m),port,1000,0);
    if(!result&&(m.r.h.id!=(typed?716309:716310)||m.r.code)){mach_msg_destroy(&m);result=-1001;}
    else if(result)result=-1000;
    else{result=m.r.result;if(value)*value=m.r.value;}
    if(fresh){mach_port_mod_refs(task,port,1,-1);mach_port_mod_refs(task,task,0,-1);}
    else if(result==-1000)mig_dealloc_reply_port(port);
    return result;
}
static int child_status(int pid)
{int s=-1,r;do r=waitpid(pid,&s,0);while(r<0&&*__error()==4);return r==pid&&!(s&127)?(s>>8)&255:-1;}
static int no_override(void){uint32_t u=0,g=0;*__error()=0;return pthread_getugid_np(&u,&g)==-1&&*__error()==3;}
static int same(const char*a,const char*b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static uint64_t worker_token;
static int read_bounded(int,void*,unsigned);
static _Atomic int worker_stage;
static int other_child,other_gate[2];
static void*forking_other_thread(void*unused)
{
    (void)unused;long(*raw_fork)(void)=dlsym((void*)(intptr_t)-2,"xsim_sys_fork");
    int child=raw_fork?(int)raw_fork():-1;
    if(!child){char command=0;read_bounded(other_gate[0],&command,1);linux_call(231,0,0,0,0);__builtin_trap();}
    other_child=child;atomic_store(&worker_stage,1);
    for(unsigned i=0;i<5000&&atomic_load(&worker_stage)!=2;i++)pause_ms(1);
    return 0;
}
static void*wrong_thread(void*unused)
{(void)unused;int claim=rpc(0,24,0,worker_token,0),retire=rpc(0,25,0,worker_token,0);return(void*)(intptr_t)(claim==-1&&retire==-1);}
struct raw_report{int claim,getter,setuid,settid,replay;uint32_t uid;};
static int read_bounded(int fd,void*bytes,unsigned size)
{struct{int fd;short events,revents;}p={fd,1,0};return linux_call(7,(uintptr_t)&p,1,10000,0)>0&&linux_call(0,fd,(uintptr_t)bytes,size,0)==size;}
static void raw_registration(int delayed)
{
    uint64_t token=0;int prepared=rpc(0,23,0,(uintptr_t)&token,0);
    check("raw_control_prepared",prepared==0&&token,prepared,delayed);
    int gate[2],report[2];
    if(linux_call(293,(uintptr_t)gate,02000000,0,0)||linux_call(293,(uintptr_t)report,02000000,0,0)){check("raw_control_pipes",0,0,0);return;}
    long(*raw_fork)(void)=dlsym((void*)(intptr_t)-2,"xsim_sys_fork");
    int child=raw_fork?(int)raw_fork():-1;
    if(!child){
        fresh=1;linux_call(3,gate[1],0,0,0);linux_call(3,report[0],0,0,0);
        char signal=0;struct raw_report r={0};
        if(!read_bounded(gate[0],&signal,1))linux_call(231,120,0,0,0);
        r.claim=rpc(0,24,0,token,0);r.getter=rpc(1,0,0,0,&r.uid);r.setuid=rpc(1,4,0,0,0);
        r.settid=rpc(0,17,0,0,0);r.replay=rpc(0,24,0,token,0);
        linux_call(1,report[1],(uintptr_t)&r,sizeof(r),0);
        linux_call(231,0,0,0,0);__builtin_trap();
    }
    linux_call(3,gate[0],0,0,0);linux_call(3,report[1],0,0,0);
    if(child<=0){check("raw_control_fork",0,child,0);return;}
    if(delayed)pause_ms(5500);
    int bind=rpc(0,27,(uint32_t)child,token,0);
    char signal=1;linux_call(1,gate[1],(uintptr_t)&signal,1,0);
    struct raw_report r={0};int received=read_bounded(report[0],&r,sizeof(r));
    if(!received)linux_call(62,child,9,0,0);
    int status=child_status(child);
    check(delayed?"expired_registration_refused":"registered_child_claims_once",
          received&&status==0&&(delayed?(bind==-1&&r.claim==-35&&r.getter==-45&&r.setuid==-45&&r.settid==-45):
          (bind==-35&&r.claim==0&&r.getter==0&&r.uid==1001&&r.setuid==-1&&r.settid==-1&&r.replay==-1)),bind,r.claim);
    int ack=rpc(0,27,(uint32_t)child,token,0); /* Child may already have died. */
    printf("raw_registration delayed=%d child=%d bind=%d claim=%d getter=%d uid=%u setuid=%d settid=%d replay=%d after_exit_bind=%d status=%d\n",
           delayed,child,bind,r.claim,r.getter,r.uid,r.setuid,r.settid,r.replay,ack,status);fflush(0);
    rpc(0,25,0,token,0);linux_call(3,gate[1],0,0,0);linux_call(3,report[0],0,0,0);
}
int main(int argc,char**argv)
{
    if(argc==2&&same(argv[1],"child"))return getuid()==1001&&getgid()==1002&&no_override()?0:98;
    uint32_t before[16]={0},after[16]={0};
    int bsd=proc_pidinfo(getpid(),13,0,before,sizeof(before));
    int uid_none=setreuid(0xffffff9bu,0xffffffffu),gid_none=setregid(0xffffffffu,0xffffff9bu);
    int bsd_after=proc_pidinfo(getpid(),13,0,after,sizeof(after));
    check("literal_no_change_setters",uid_none==0&&gid_none==0&&getuid()==0&&getgid()==0,uid_none,gid_none);
    check("no_change_preserves_sugid",bsd==64&&bsd_after==64&&(before[8]&0x100u)==(after[8]&0x100u),before[8],after[8]);
    check("override_setup",pthread_setugid_np(1001,1002)==0,getuid(),getgid());
    uint64_t tokens[16]={0};int n=0;
    for(unsigned i=0;i<16;i++)n+=rpc(0,23,0,(uintptr_t)&tokens[i],0)==0&&tokens[i];
    check("actual_capacity",n==16,n,16);
    *__error()=0;int pid=fork(),e=*__error();if(!pid)_exit(99);
    check("fork_preparation_eagain",pid==-1&&e==35,pid,e);if(pid>0)child_status(pid);
    *__error()=0;pid=vfork();e=*__error();if(!pid)_exit(99);
    check("vfork_preparation_eagain",pid==-1&&e==35,pid,e);if(pid>0)child_status(pid);
    char*args[]={argv[0],"child",0};pid=717;*__error()=12;int spawn=posix_spawn(&pid,argv[0],0,0,args,*_NSGetEnviron());e=*__error();
    check("spawn_preparation_eagain",spawn==35&&pid==717&&e==12,spawn,e);if(!spawn)child_status(pid);
    for(unsigned i=0;i<16;i++)rpc(0,25,0,tokens[i],0);
    check("caller_after_refused_forks",getuid()==1001&&getgid()==1002,getuid(),getgid());
    pid=vfork();if(!pid)_exit(getuid()==1001&&getgid()==1002&&no_override()?0:99);
    check("vfork_inherits_caller",pid>0&&child_status(pid)==0,pid,0);
    pid=717;spawn=posix_spawn(&pid,argv[0],0,0,args,*_NSGetEnviron());
    check("spawn_inherits_caller_through_exec",spawn==0&&pid>0&&child_status(pid)==0,spawn,pid);
    raw_registration(0);raw_registration(1);
    uint64_t other_token=0;rpc(0,23,0,(uintptr_t)&other_token,0);
    int pipes=linux_call(293,(uintptr_t)other_gate,02000000,0,0)==0;
    void*other_thread=0;int other_created=pipes?pthread_create(&other_thread,0,forking_other_thread,0):-1;
    for(unsigned i=0;i<5000&&!atomic_load(&worker_stage);i++)pause_ms(1);
    int other_bind=other_child>0?rpc(0,27,(uint32_t)other_child,other_token,0):-1000;
    check("child_of_other_thread_refused",other_created==0&&other_child>0&&other_bind==-1,other_bind,other_child);
    char release=1;if(pipes)linux_call(1,other_gate[1],(uintptr_t)&release,1,0);
    atomic_store(&worker_stage,2);if(!other_created)pthread_join(other_thread,0);
    if(other_child>0)check("other_thread_child_reaped",child_status(other_child)==0,other_child,0);
    if(pipes){linux_call(3,other_gate[0],0,0,0);linux_call(3,other_gate[1],0,0,0);}
    rpc(0,25,0,other_token,0);
    check("root_override_revert",pthread_setugid_np(0xffffff9bu,0xffffff9bu)==0,0,0);
    check("root_retained_override",pthread_setugid_np(0,0)==0,0,0);
    rpc(0,23,0,(uintptr_t)&worker_token,0);
    int own=rpc(0,27,(uint32_t)getpid(),worker_token,0);
    check("bind_own_process_refused",own==-1,own,0);
    void*thread=0,*value=0;int created=pthread_create(&thread,0,wrong_thread,0);
    check("sibling_claim_and_retire_refused",created==0&&pthread_join(thread,&value)==0&&value==(void*)1,(long)(intptr_t)value,created);
    check("permanent_process_drop",setuid(501)==0,0,0);
    int claim=rpc(0,24,0,worker_token,0);*__error()=0;int regain=setuid(0);e=*__error();
    check("parent_cannot_reclaim_pre_drop_root",claim==-1&&regain==-1&&e==1,claim,e);
    rpc(0,25,0,worker_token,0);
    printf("fork_contract checks=%d failed=%d\n",checks,failures);fflush(0);return failures?1:0;
}
