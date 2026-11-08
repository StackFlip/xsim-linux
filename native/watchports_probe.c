/* Genuine public ordinary spawn and real watch lifetime observations.
 * Only the adapter's count diagnostic is private; no result is substituted. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t);
extern int task_get_special_port(uint32_t,int,uint32_t *);
extern int mach_msg(void *,unsigned,unsigned,unsigned,uint32_t,unsigned,uint32_t);
struct right_message {uint32_t bits,size,remote,local,voucher;int id;uint32_t count;
    struct {uint32_t name,pad;uint16_t pad2;uint8_t disposition,type;} port;char trailer[64];};
_Static_assert(offsetof(struct right_message,trailer)==40,"Mach port message layout");
extern int posix_spawnattr_init(void *),posix_spawnattr_destroy(void *),posix_spawnattr_setflags(void *,short);
extern int posix_spawnattr_setprocesstype_np(void *,int),posix_spawnattr_set_importancewatch_port_np(void *,int,uint32_t *);
extern int posix_spawnattr_setsigdefault(void *,const uint32_t *),posix_spawnattr_setsigmask(void *,const uint32_t *);
extern int posix_spawn_file_actions_init(void *),posix_spawn_file_actions_destroy(void *);
extern int posix_spawn_file_actions_adddup2(void *,int,int),posix_spawn_file_actions_addclose(void *,int);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int pipe(int *),close(int),read(int,void *,unsigned long),write(int,const void *,unsigned long);
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *),atoi(const char *);
extern int getpid(void),getppid(void),fork(void),waitpid(int,int *,int),execve(const char *,char *const *,char *const *);
extern void _exit(int) __attribute__((noreturn));
extern void *dlsym(void *,const char *);
extern int *__error(void);
extern char **environ;
typedef void (*handler_t)(int);
extern handler_t signal(int,handler_t);
typedef int (*watch_rpc_t)(uint32_t,uint64_t,const uint32_t *,uint32_t,int32_t,uint64_t *);
#ifndef XSIM_WATCH_APPTYPE
#define XSIM_WATCH_APPTYPE 0x400
#endif
#ifndef XSIM_WATCH_COUNT
#define XSIM_WATCH_COUNT 5
#endif
#ifdef XSIM_WATCH_ROLE
extern int posix_spawnattr_set_darwin_role_np(void *,uint64_t);
extern int task_policy_get(uint32_t,int,int *,unsigned *,int *);
static int role_check(watch_rpc_t rpc) {
    int role=-1,def=0;unsigned count=1;uint64_t app=99,importance=99;
    int error=task_policy_get(mach_task_self_,1,&role,&count,&def);
    if(error || count!=1 || role!=7 || rpc(9,0,0,0,0,&app) ||
       rpc(10,0,0,0,0,&importance) || app!=5 || importance!=11)return 1;
    printf("actual_child_role=%d apptype=%llu importance=%llu\n",role,
           (unsigned long long)app,(unsigned long long)importance);fflush(0);return 0;
}
#endif
static watch_rpc_t rpc;
#ifdef XSIM_SIMULATOR
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
static int original_libc(void)
{
    struct image_info image={0};static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
    if(!dladdr((const void *)printf,&image))return 0;
    const unsigned char *header=image.base,*cursor=header+32;
    if(*(const uint32_t *)header!=0xfeedfacfU)return 0;
    uint32_t commands=*(const uint32_t *)(header+16);
    for(uint32_t i=0;i<commands;i++) {
        uint32_t kind=*(const uint32_t *)cursor,size=*(const uint32_t *)(cursor+4);
        if(size<8)return 0;
        if(kind==0x1b){for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])return 0;return 1;}
        cursor+=size;
    }
    return 0;
}
#endif
struct report {uint32_t magic,pid,parent,count,pending;int detail;};
static int io(int fd,void *buffer,size_t size,int writing)
{
    size_t done=0;
    while(done<size) {
        int n=writing?write(fd,(char *)buffer+done,size-done):read(fd,(char *)buffer+done,size-done);
        if(n<0&&*__error()==4)continue;
        if(n<=0)return -1;
        done+=(size_t)n;
    }
    return 0;
}
static int counts(uint32_t *count,uint32_t *pending)
{
    uint64_t value=0;int error=rpc(5,0,0,0,0,&value);
    *count=(uint32_t)value;*pending=(uint32_t)(value>>32);
    return error;
}
static int report(int expected,int detail)
{
    struct report r={.magic=0x77544348,.pid=(uint32_t)getpid(),.parent=(uint32_t)getppid(),.detail=detail};
    #ifdef XSIM_WATCH_ROLE
    if(role_check(rpc))return 52;
#endif
    if(counts(&r.count,&r.pending))return 41;
    printf("actual_child pid=%u parent=%u watches=%u pending=%u expected=%d detail=%d\n",r.pid,r.parent,r.count,r.pending,expected,detail);fflush(0);
    if(io(91,&r,sizeof(r),1))return 42;
    return r.count!=(uint32_t)expected||r.pending?43:0;
}
static int child(int argc,char **argv)
{
    if(argc!=4)return 40;
    const char *mode=argv[2];int expected=atoi(argv[3]);
    uint32_t count=0,pending=0;
    if(counts(&count,&pending)||count!=(uint32_t)expected||pending)return 44;
    #ifdef XSIM_WATCH_ROLE
    if(role_check(rpc))return 52;
#endif
    if(!strcmp(mode,"exec")) {
        char *next[]={argv[0],"child","again",argv[3],0};
        printf("before_real_exec pid=%d watches=%u\n",getpid(),count);fflush(0);
        execve(argv[0],next,environ);return 45;
    }
    if(!strcmp(mode,"fork")) {
        int pid=fork(),status=-1;if(pid<0)return 46;
        if(!pid) {
            uint32_t own=99,transactions=99;int error=counts(&own,&transactions);
            printf("ordinary_fork_child pid=%d watches=%u pending=%u rpc=%d\n",getpid(),own,transactions,error);fflush(0);
            _exit(error||own||transactions?47:0);
        }
        if(waitpid(pid,&status,0)!=pid||status)return 48;
        return report(expected,1);
    }
    if(!strcmp(mode,"signal")) {
        handler_t prior=signal(30,(handler_t)(intptr_t)1);
        if(prior!=(handler_t)0)return 49;
        return report(expected,2);
    }
    if(!strcmp(mode,"hold")) {
        int error=report(expected,3);if(error)return error;
        char command=0;if(io(92,&command,1,0)||(command!='C'&&command!='0'))return 50;
        error=report(command=='0'?0:expected,4);if(error)return error;
        if(io(92,&command,1,0)||command!='X')return 51;
        return 0;
    }
    return report(expected,!strcmp(mode,"again")?5:0);
}
struct child_process {int pid,output,command;};
static int start(const char *program,const char *mode,uint32_t *ports,int count,int expected,struct child_process *child)
{
    int output[2],command[2];void *attr=0,*files=0;
    if(pipe(output)||pipe(command)||posix_spawnattr_init(&attr)||posix_spawn_file_actions_init(&files))return -1;
    uint32_t defaults=~(uint32_t)0,mask=0;
    int error=posix_spawnattr_setprocesstype_np(&attr,XSIM_WATCH_APPTYPE);
    #ifdef XSIM_WATCH_ROLE
    if(!error)error=posix_spawnattr_set_darwin_role_np(&attr,XSIM_WATCH_ROLE);
#endif
    if(!error)error=posix_spawnattr_setflags(&attr,0x400c);
    if(!error)error=posix_spawnattr_setsigdefault(&attr,&defaults);
    if(!error)error=posix_spawnattr_setsigmask(&attr,&mask);
    if(!error)error=posix_spawnattr_set_importancewatch_port_np(&attr,count,ports);
    if(!error)error=posix_spawn_file_actions_adddup2(&files,output[1],91);
    if(!error)error=posix_spawn_file_actions_adddup2(&files,command[0],92);
    int fds[]={output[0],output[1],command[0],command[1]};
    for(int i=0;i<4&&!error;i++)if(fds[i]!=91&&fds[i]!=92)error=posix_spawn_file_actions_addclose(&files,fds[i]);
    char expected_string[2]={(char)('0'+expected),0};
    char *arguments[]={(char *)program,"child",(char *)mode,expected_string,0};
    child->pid=-1;
    if(!error)error=posix_spawn(&child->pid,program,&files,&attr,arguments,environ);
    int cleanup=posix_spawn_file_actions_destroy(&files)|posix_spawnattr_destroy(&attr);
    close(output[1]);close(command[0]);child->output=output[0];child->command=command[1];
    printf("actual_public_spawn mode=%s result=%d child=%d requested_count=%d cleanup=%d\n",mode,error,child->pid,count,cleanup);fflush(0);
    return cleanup?-2:error;
}
static int receive(struct child_process *child,int expected,int detail)
{
    struct report r={0};
    if(io(child->output,&r,sizeof(r),0))return 1;
    printf("received_child_report pid=%u parent=%u watches=%u pending=%u detail=%d expected_watches=%d\n",r.pid,r.parent,r.count,r.pending,r.detail,expected);fflush(0);
    return r.magic!=0x77544348||r.pid!=(uint32_t)child->pid||r.parent!=(uint32_t)getpid()||r.count!=(uint32_t)expected||r.pending||r.detail!=detail;
}
static int finish(struct child_process *child,int expected_status)
{
    int status=-1;close(child->output);close(child->command);
    if(child->pid<=0)return expected_status==-1?0:1;
    int reaped=waitpid(child->pid,&status,0);
    printf("actual_reap pid=%d returned=%d status=%d expected=%d\n",child->pid,reaped,status,expected_status);fflush(0);
    return reaped!=child->pid||status!=expected_status;
}
int main(int argc,char **argv)
{
#ifdef XSIM_SIMULATOR
    if(!original_libc())return 91;
    printf("genuine_Apple_libc_UUID_verified=1 pid=%d\n",getpid());fflush(0);
#endif
    rpc=(watch_rpc_t)dlsym((void *)(intptr_t)-2,"xsim_watchports_rpc");
    if(!rpc){printf("watchports diagnostic absent\n");return 90;}
    if(argc>1&&!strcmp(argv[1],"child"))return child(argc,argv);
    const char *mode=argc>1?argv[1]:"five";
    uint32_t ports[XSIM_WATCH_COUNT]={0},names[XSIM_WATCH_COUNT],before=0,after=0,count=99,pending=99;
    if(counts(&count,&pending)||count||pending||task_get_special_port(mach_task_self_,4,&before))return 1;
    for(int i=0;i<XSIM_WATCH_COUNT;i++) {
        if(mach_port_allocate(mach_task_self_,1,&ports[i])||mach_port_insert_right(mach_task_self_,ports[i],ports[i],20))return 2;
        names[i]=ports[i];
    }
    int n=XSIM_WATCH_COUNT,expected=XSIM_WATCH_COUNT,expected_error=0,detail=0;
    const char *child_mode="plain";const char *program=argv[0];
    handler_t old_handler=(handler_t)0;
    if(!strcmp(mode,"null-dead")){names[1]=0;names[2]=UINT32_MAX;expected=3;}
    else if(!strcmp(mode,"duplicate")){for(int i=1;i<XSIM_WATCH_COUNT;i++)names[i]=names[0];expected=1;}
    else if(!strcmp(mode,"invalid")){names[XSIM_WATCH_COUNT-1]=0xfffffff3U;expected_error=22;}
    else if(!strcmp(mode,"exec")){child_mode="exec";detail=5;}
    else if(!strcmp(mode,"fork")){child_mode="fork";detail=1;}
    else if(!strcmp(mode,"signal")){child_mode="signal";detail=2;old_handler=signal(30,(handler_t)(intptr_t)1);if(old_handler==(handler_t)(intptr_t)-1)return 3;}
    else if(!strcmp(mode,"failed-exec-preserves")||!strcmp(mode,"replacement")||!strcmp(mode,"port-death")||!strcmp(mode,"receive-move")){child_mode="hold";detail=3;}
    else if(strcmp(mode,"five"))return 4;
    struct child_process live={0};int error=start(program,child_mode,names,n,expected,&live);
    if(error!=expected_error)return 5;
    if(!error&&receive(&live,expected,detail))return 6;
    if(!strcmp(mode,"failed-exec-preserves")) {
        struct child_process failed={0};int result=start("/xsim-watchports-missing-target","plain",names,n,expected,&failed);
        if(result!=2||finish(&failed,failed.pid>0?127*256:-1))return 7;
        char command='C';if(io(live.command,&command,1,1)||receive(&live,XSIM_WATCH_COUNT,4))return 8;
        command='X';if(io(live.command,&command,1,1))return 9;
        printf("failed_exec_preserves_existing_watch_owner=1\n");
    }
    if(!strcmp(mode,"replacement")) {
        struct child_process replacement={0};
        if(start(program,"hold",names,n,XSIM_WATCH_COUNT,&replacement)||receive(&replacement,XSIM_WATCH_COUNT,3))return 17;
        char command='0';if(io(live.command,&command,1,1)||receive(&live,0,4))return 18;
        command='X';if(io(live.command,&command,1,1))return 19;
        command='C';if(io(replacement.command,&command,1,1)||receive(&replacement,XSIM_WATCH_COUNT,4))return 20;
        command='X';if(io(replacement.command,&command,1,1)||finish(&replacement,0))return 21;
        printf("actual_replacement_previous_owner_zero=1 replacement_owner_requested_count=1\n");
    }
    if(!strcmp(mode,"port-death")) {
        for(int i=0;i<XSIM_WATCH_COUNT;i++){if(mach_port_destroy(mach_task_self_,ports[i]))return 22;ports[i]=0;}
        char command='0';if(io(live.command,&command,1,1)||receive(&live,0,4))return 23;
        command='X';if(io(live.command,&command,1,1))return 24;
        printf("actual_watched_port_destruction_owner_zero=1\n");
    }
    if(!strcmp(mode,"receive-move")) {
        uint32_t queue=0;
        if(mach_port_allocate(mach_task_self_,1,&queue)||mach_port_insert_right(mach_task_self_,queue,queue,20))return 25;
        for(int i=0;i<XSIM_WATCH_COUNT;i++) {
            struct right_message message={.bits=0x80000013,.size=40,.remote=queue,.id=7463,.count=1,.port={.name=ports[i],.disposition=16}};
            if(mach_msg(&message,1,40,0,0,0,0)||mach_port_deallocate(mach_task_self_,ports[i]))return 26;
            ports[i]=0;
        }
        char command='0';if(io(live.command,&command,1,1)||receive(&live,0,4))return 27;
        for(int i=0;i<XSIM_WATCH_COUNT;i++) {
            struct right_message message={0};
            if(mach_msg(&message,2|0x100,0,sizeof(message),queue,1000,0)||message.id!=7463||message.count!=1||!message.port.name||mach_port_destroy(mach_task_self_,message.port.name))return 28;
        }
        if(mach_port_destroy(mach_task_self_,queue))return 29;
        command='X';if(io(live.command,&command,1,1))return 30;
        printf("actual_receive_rights_queued=5 owner_zero_before_receive=1 actual_received_rights_destroyed=5\n");
    }
    if(finish(&live,error?-1:0))return 10;
    if(!strcmp(mode,"signal")) {
        if(signal(30,(handler_t)(intptr_t)1)!=(handler_t)(intptr_t)1)return 11;
        if(signal(30,old_handler)==(handler_t)(intptr_t)-1)return 12;
        printf("ignored_parent_unchanged=1 requested_exec_child_default=1\n");
    }
    if(task_get_special_port(mach_task_self_,4,&after)||after!=before||counts(&count,&pending)||count||pending)return 13;
    printf("mode=%s parent_Task4_unchanged=1 parent_watches=%u parent_transactions=%u\n",mode,count,pending);fflush(0);
    if(before&&mach_port_deallocate(mach_task_self_,before))return 14;
    if(after&&mach_port_deallocate(mach_task_self_,after))return 15;
    for(int i=0;i<XSIM_WATCH_COUNT;i++)if(ports[i]&&mach_port_destroy(mach_task_self_,ports[i]))return 16;
    return 0;
}
