#include "xsim_rpc_ids.h"
/* Actual postguest RPC refusal controls through mldr's unchanged applep ABI. */
#include <stdint.h>
#include <stddef.h>
#include "elfcalls.h"
extern int printf(const char *,...), fflush(void *), getpid(void), getppid(void), usleep(unsigned);
extern uint32_t mach_task_self_;
extern int task_info(uint32_t,int,void *,uint32_t *);
extern int execve(const char *,char *const *,char *const *), *__error(void);
struct rpc_header { uint32_t number; int32_t pid,tid; uint32_t architecture; };
struct rpc_call { struct rpc_header header; int32_t image; uint32_t padding; uint64_t offset,size,address; };
struct rpc_reply { uint32_t number; int32_t code; uint64_t epoch; uint32_t pid,version,closed,padding; };
struct linux_iovec { void *data; uint64_t length; };
struct linux_msghdr { const void *name; uint32_t name_length,padding; struct linux_iovec *iov;
    uint64_t iov_length; void *control; uint64_t control_length; uint32_t flags,padding2; };
struct linux_control { uint64_t length; int32_t level,type,fd,padding; };
struct linux_pollfd { int32_t fd; int16_t events,revents; };
_Static_assert(sizeof(struct rpc_call)==48,"appended RPC call ABI");
_Static_assert(sizeof(struct rpc_reply)==32,"appended RPC reply ABI");
_Static_assert(sizeof(struct linux_msghdr)==56,"Linux x86_64 msghdr ABI");
static uintptr_t callback_pointer(char **apple){
    const char key[]="elf_calls=";
    for(unsigned i=0;i<256&&apple&&apple[i];i++){
        const char *p=apple[i];unsigned k=0;while(k<10&&p[k]==key[k])k++;
        if(k!=10)continue;p+=10;if(p[0]=='0'&&p[1]=='x')p+=2;
        uintptr_t value=0;unsigned n=0;
        while(*p&&n<16){unsigned d;if(*p>='0'&&*p<='9')d=*p-'0';
            else if(*p>='a'&&*p<='f')d=*p-'a'+10;
            else if(*p>='A'&&*p<='F')d=*p-'A'+10;else return 0;
            value=value*16+d;p++;n++;}
        return *p||!n||(value&7)?0:value;
    }return 0;
}
int main(int argc,char **argv,char **env,char **apple){
    (void)argc;(void)argv;
    const struct elf_calls *table=(const struct elf_calls*)callback_pointer(apple);
    if(!table||!table->dserver_per_thread_socket||!table->dserver_socket_address)return 1;
    void *libc=table->dlopen("/usr/lib/x86_64-linux-gnu/libc.so.6");
    if(!libc)return 2;
    long (*linux_call)(long,...)=(long(*)(long,...))table->dlsym(libc,"syscall");
    if(!linux_call)return 3;
    uint32_t before[8]={0},count=8,after[8]={0};
    int task_before=task_info(mach_task_self_,15,before,&count);
    printf("startup_late_probe_begin pid=%d audit_status=%d audit_version=%u\n",getpid(),task_before,before[7]);fflush(0);
    int socket=table->dserver_per_thread_socket();
    int fd=(int)linux_call(2,"/proc/self/exe",0,0);
    if(socket<0||fd<0)return 4;
    const void *address=table->dserver_socket_address();
    printf("startup_fd_window_before=1\n");fflush(0);usleep(3000000);
    unsigned failures=0;
    for(unsigned i=0;i<12;i++){
        struct rpc_call call={.header={XSIM_RPC_MAIN_IMAGE_COMMIT,getpid(),getpid(),2},.image=0,.size=4096,.address=0x100000000};
        if(i%3==1)call.header.pid=call.header.tid=1; /* foreign header, actual SCM owner stays self */
        if(i%3==2)call.header.tid=0x7fffffff; /* unknown hint never creates/attaches a Thread */
        struct linux_iovec data={&call,i%3==2?sizeof(struct rpc_header):sizeof(call)};
        struct linux_control control={.length=20,.level=1,.type=1,.fd=fd};
        struct linux_msghdr message={.name=address,.name_length=110,.iov=&data,.iov_length=1,.control=&control,.control_length=24};
        long expected_send=data.length;
        long sent=linux_call(46,socket,&message,0);
        struct linux_pollfd wait={socket,1,0};
        long ready=linux_call(7,&wait,1,3000);
        struct rpc_reply reply={0};data.data=&reply;data.length=sizeof(reply);
        struct linux_msghdr incoming={.iov=&data,.iov_length=1};
        long received=ready==1?linux_call(47,socket,&incoming,0):-1;
        int expected=i%3==0?-114:-1; /* EALREADY or authenticated malformed EPERM */
        int pass=sent==expected_send&&received==sizeof(reply)&&reply.number==XSIM_RPC_MAIN_IMAGE_COMMIT&&reply.closed==1&&
            reply.code==expected&&!reply.epoch&&!reply.pid&&!reply.version;
        printf("late_round=%u send=%ld receive=%ld status=%d closed=%u epoch=%llu pass=%d\n",i,sent,received,reply.code,reply.closed,(unsigned long long)reply.epoch,pass);fflush(0);
        if(!pass)failures++;
    }
    printf("startup_fd_window_after=1\n");fflush(0);usleep(3000000);
    linux_call(3,fd);
    char *args[]={"/xsim-intentionally-missing-exec",0};
    *__error()=0;int failed=execve(args[0],args,env),exec_error=*__error();
    count=8;int task_after=task_info(mach_task_self_,15,after,&count);
    int same=!task_before&&!task_after&&before[5]==after[5]&&before[7]==after[7];
    printf("failed_exec_return=%d errno=%d audit_generation_unchanged=%d\n",failed,exec_error,same);
    int pass=!failures&&failed==-1&&exec_error==2&&same;
    printf("startup_late_probe_pass=%d\n",pass);fflush(0);
    table->dlclose(libc);return pass?0:5;
}
