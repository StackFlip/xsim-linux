/* Public original libc CS_OPS_STATUS against an actual separately held task.
 * The probe is deliberately unclassified; a receipt allows it to query only.
 */
#include <stdint.h>
#include <stddef.h>
#include "elfcalls.h"
extern int printf(const char *,...),fflush(void *),getpid(void),usleep(unsigned);
extern int strcmp(const char *,const char *),snprintf(char *,size_t,const char *,...);
extern int execve(const char *,char *const *,char *const *);
extern long strtol(const char *,char **,int);
extern int csops(int,unsigned,void *,size_t),csops_audittoken(int,unsigned,void *,size_t,const void *);
extern int *__error(void);
extern uint32_t mach_task_self_;
extern int task_for_pid(uint32_t,int,uint32_t *),task_info(uint32_t,int,void *,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
static unsigned failures;
static void check(const char *name,int target,unsigned op,void *out,size_t size,const void *token,int audited,int expected,int flags_expected) {
    uint32_t before=out&&(uintptr_t)out>4096?*(uint32_t*)out:0;
    *__error()=0;
    int r=audited?csops_audittoken(target,op,out,size,token):csops(target,op,out,size);
    int error=*__error();uint32_t after=out&&(uintptr_t)out>4096?*(uint32_t*)out:0;
    int pass=expected? r==-1&&error==expected&&before==after : r==0&&(!out||after==(uint32_t)flags_expected);
    printf("status_case=%s target=%d result=%d errno=%d before=%#x after=%#x pass=%d\n",name,target,r,error,before,after,pass);fflush(0);
    if(!pass)failures++;
}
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

struct rpc_header {uint32_t number;int32_t pid,tid;uint32_t architecture;};
struct status_call {struct rpc_header header;int32_t target;uint32_t operation;uint64_t output,size,audit;_Bool audited;};
struct checkin_call {struct rpc_header header;_Bool forked;uint64_t stack;int32_t pipe;};
struct linux_iovec {void *data;uint64_t length;};
struct linux_msghdr {const void *name;uint32_t name_length,padding;struct linux_iovec *iov;uint64_t iov_length;void *control;uint64_t control_length;uint32_t flags,padding2;};
struct linux_control {uint64_t length;int32_t level,type,fd,padding;};
struct linux_pollfd {int32_t fd;int16_t events,revents;};
_Static_assert(sizeof(struct status_call)==56,"STATUS RPC ABI");
_Static_assert(sizeof(struct checkin_call)==40,"Checkin RPC ABI");
static long (*linux_call)(long,...);
static const struct elf_calls *callbacks;
static void raw(const char *name,void *packet,size_t size,int fd,int expected) {
 struct rpc_header *header=packet;
 struct linux_iovec data={packet,size};
 struct linux_control control={20,1,1,fd,0};
 struct linux_msghdr message={.name=callbacks->dserver_socket_address(),.name_length=110,.iov=&data,.iov_length=1,.control=fd>=0?&control:0,.control_length=fd>=0?24:0};
 int socket=callbacks->dserver_per_thread_socket();
 long sent=linux_call(46,socket,&message,0);struct linux_pollfd wait={socket,1,0};long ready=linux_call(7,&wait,1,3000);
 struct {uint32_t number;int32_t code;} reply={0};data.data=&reply;data.length=sizeof(reply);struct linux_msghdr incoming={.iov=&data,.iov_length=1};
 long received=ready==1?linux_call(47,socket,&incoming,0):-1;
 int pass=sent==(long)size&&received==8&&reply.number==header->number&&reply.code==expected;
 printf("raw_status_case=%s send=%ld receive=%ld code=%d pass=%d\n",name,sent,received,reply.code,pass);fflush(0);if(!pass)failures++;
}

static int old_mm_retainer(void *argument) {
 int *ready=argument;char byte=1;linux_call(3,ready[0]);
 if(linux_call(1,ready[1],&byte,1)!=1)linux_call(60,91);
 linux_call(3,ready[1]);for(;;)linux_call(34);return 0;
}
static int lifecycle(int argc,char **argv,char **env,int target,uint32_t *token,void *libc) {
 uint32_t own[8]={0},count=8,out=0xa5a5a5a5;
 if(task_info(mach_task_self_,15,own,&count)||count!=8)return 7;
 if(!strcmp(argv[2],"raw")) {
  int retainer=(int)strtol(argv[4],0,10);unsigned old=(unsigned)strtol(argv[3],0,10);
  int alive=linux_call(62,retainer,0)==0;
  check("raw_same_loader_after_checkin",target,0,&out,4,token,1,45,0);
  int same=own[7]==old;linux_call(62,retainer,9);int status=0;long reaped=linux_call(61,retainer,&status,0,0);
  printf("raw_same_loader_surviving_old_mm=%d audit_unchanged=%d retainer_pid=%d reaped=%ld signal_status=%d lifecycle_pass=%d\n",alive,same,retainer,reaped,status,alive&&same&&reaped==retainer&&!failures);fflush(0);
  return !alive||!same||reaped!=retainer||failures?8:0;
 }
 if(!strcmp(argv[2],"tracked")) {
  if(argc!=4)return 7;unsigned old=(unsigned)strtol(argv[3],0,10);
  check("tracked_exec_fresh_current_main",target,0,&out,4,token,1,0,0x24000000);
  int changed=own[7]!=old;printf("tracked_exec_audit_before=%u after=%u replaced=%d\n",old,own[7],changed);fflush(0);if(!changed||failures)return 8;
  int ready[2];if(linux_call(22,ready))return 9;
  void *stack=(void*)linux_call(9,0,65536,3,0x22,-1,0);if(stack==(void*)-1)return 9;
  int (*clone_fn)(int(*)(void*),void*,int,void*,...)=(void*)callbacks->dlsym(libc,"clone");if(!clone_fn)return 9;
  int child=clone_fn(old_mm_retainer,(char*)stack+65536,0x100|17,ready);
  if(child<0)return 9;linux_call(3,ready[1]);char byte=0;if(linux_call(0,ready[0],&byte,1)!=1)return 9;linux_call(3,ready[0]);
  char pid[32],version[32],socketenv[160],rootenv[4352];snprintf(pid,sizeof(pid),"%d",child);snprintf(version,sizeof(version),"%u",own[7]);
  const char *address=callbacks->dserver_socket_address();snprintf(socketenv,sizeof(socketenv),"__mldr_sockpath=%s",address+2);
  char *newenv[512];unsigned n=0;for(;env[n]&&n<508;n++)newenv[n]=env[n];if(env[n])return 9;newenv[n++]=socketenv;
  for(unsigned i=0;env[i];i++) {
   const char *key="DYLD_ROOT_PATH=";unsigned k=0;while(key[k]&&env[i][k]==key[k])k++;
   if(key[k])continue;const char *root=env[i]+k;const char *prefix="/Volumes/SystemRoot";k=0;while(prefix[k]&&root[k]==prefix[k])k++;
   if(!prefix[k])root+=k;snprintf(rootenv,sizeof(rootenv),"__mldr_DYLD_ROOT_PATH=%s",root);newenv[n++]=rootenv;break;
  }
  newenv[n]=0;
  char *args[]={"mldr","/usr/libexec/darling/usr/local/bin/csops_status_probe_sim",argv[1],"raw",version,pid,0};
  printf("raw_same_loader_exec_begin retainer_pid=%d old_audit=%u\n",child,own[7]);fflush(0);
  linux_call(59,"/usr/libexec/darling/usr/libexec/darling/mldr",args,newenv);
  linux_call(62,child,9);linux_call(61,child,0,0,0);return 10;
 }
 if(strcmp(argv[2],"life"))return 7;
 check("before_failed_exec",target,0,&out,4,token,1,0,0x24000000);
 int fds[2];if(linux_call(22,fds))return 9;
 struct {struct rpc_header header;int32_t pipe;_Bool macho;} checkout={.header={2,getpid(),getpid(),2},.pipe=0,.macho=1};
 raw("actual_checkout_before_failed_linux_exec",&checkout,sizeof(checkout),fds[0],0);
 out=0xa5a5a5a5;check("unresolved_exec_denies",target,0,&out,4,token,1,45,0);
 char *missing[]={"/xsim-definitely-missing-image",0};long result=linux_call(59,missing[0],missing,env);
 int *(*linux_errno)(void)=(void*)callbacks->dlsym(libc,"__errno_location");int error=linux_errno?*linux_errno():0;
 char failure=1;long written=linux_call(1,fds[1],&failure,1);linux_call(3,fds[0]);linux_call(3,fds[1]);usleep(100000);
 count=8;uint32_t after[8]={0};int ar=task_info(mach_task_self_,15,after,&count);
 out=0xa5a5a5a5;check("failed_exec_original_association_preserved",target,0,&out,4,token,1,0,0x24000000);
 int same=!ar&&count==8&&after[5]==own[5]&&after[7]==own[7];
 printf("failed_linux_exec_return=%ld errno=%d listener_failure_written=%ld audit_preserved=%d\n",result,error,written,same);fflush(0);
 if(result!=-1||error!=2||written!=1||!same||failures)return 11;
 char version[32];snprintf(version,sizeof(version),"%u",own[7]);
 char *next[]={argv[0],argv[1],"tracked",version,0};
 printf("tracked_exec_begin old_audit=%u\n",own[7]);fflush(0);execve(argv[0],next,env);return 12;
}

int main(int argc,char **argv,char **env,char **apple) {
    (void)env;callbacks=(const struct elf_calls*)callback_pointer(apple);if(!callbacks)return 6;
    void *libc=callbacks->dlopen("/usr/lib/x86_64-linux-gnu/libc.so.6");if(!libc)return 6;
    linux_call=(long(*)(long,...))callbacks->dlsym(libc,"syscall");if(!linux_call)return 6;
    if(argc<2||argc>5)return 2;int target=(int)strtol(argv[1],0,10);uint32_t task=0,token[8]={0},count=8;
    if(task_for_pid(mach_task_self_,target,&task)||task_info(task,15,token,&count)||count!=8)return 3;
    printf("status_probe_pid=%d target=%d audit_pid=%u audit_generation=%u\n",getpid(),target,token[5],token[7]);fflush(0);
    if(argc>=3){if(mach_port_deallocate(mach_task_self_,task))return 7;return lifecycle(argc,argv,env,target,token,libc);}
    struct image_info plain={0},auditedImage={0};
    dladdr((void*)csops,&plain);dladdr((void*)csops_audittoken,&auditedImage);
    printf("public_plain_image=%s address=%p public_audit_image=%s address=%p\n",plain.path,(void*)csops,auditedImage.path,(void*)csops_audittoken);fflush(0);
    uint32_t out=0xa5a5a5a5;
    printf("status_fd_window_before=1\n");fflush(0);usleep(3000000);
    struct status_call nullAudit={.header={87,getpid(),getpid(),2},.target=target,.output=(uintptr_t)&out,.size=4,.audited=1};
    raw("audit_null_direct",&nullAudit,sizeof(nullAudit),-1,-22);
    check("cross_public",target,0,&out,4,0,0,0,0x24000000);
    out=0xa5a5a5a5;check("cross_audit",target,0,&out,4,token,1,0,0x24000000);
    out=0xa5a5a5a5;check("size_zero_copies_four",target,0,&out,0,token,1,0,0x24000000);
    check("null_output",target,0,0,0,token,1,0,0);
    out=0xa5a5a5a5;token[5]++;check("wrong_pid",target,0,&out,4,token,1,3,0);token[5]--;
    token[7]++;check("wrong_generation",target,0,&out,4,token,1,3,0);token[7]--;
    check("public_null_audit_uses_plain_status",target,0,&out,4,0,1,0,0x24000000);
    out=0xa5a5a5a5;check("inaccessible_audit",target,0,&out,4,(void*)1,1,14,0);
    check("inaccessible_output",target,0,(void*)1,4,token,1,14,0);
    out=0xa5a5a5a5;check("unknown_operation",target,1,&out,4,token,1,45,0);
    out=0xa5a5a5a5;check("missing_target",0x7fffffff,0,&out,4,0,0,3,0);
    out=0xa5a5a5a5;check("unclassified_self",0,0,&out,4,0,0,45,0);
    int fd=(int)linux_call(2,"/proc/self/exe",0,0);if(fd<0)return 6;
    for(unsigned i=0;i<12;i++) {
        struct status_call call={.header={87,getpid(),getpid(),2},.target=target,.output=(uintptr_t)&out,.size=4,.audit=(uintptr_t)token,.audited=1};
        out=0xa5a5a5a5;
        if(i%4==0){call.header.pid=call.header.tid=target;raw("foreign_header",&call,sizeof(call),-1,-3);}
        if(i%4==1){call.header.tid=0x7fffffff;raw("unknown_thread",&call,sizeof(call),-1,-3);}
        if(i%4==2)raw("short_body",&call,sizeof(struct rpc_header),-1,-22);
        if(i%4==3)raw("extra_descriptor",&call,sizeof(call),fd,-22);
        if(out!=0xa5a5a5a5)failures++;
    }
    linux_call(3,fd);
    check("target_survives_foreign_packets",target,0,&out,4,token,1,0,0x24000000);
    printf("status_fd_window_after=1\n");fflush(0);usleep(3000000);
    struct checkin_call checkin={.header={1,getpid(),getpid(),2},.pipe=-1};
    raw("actual_duplicate_main_checkin",&checkin,sizeof(checkin),-1,0);
    out=0xa5a5a5a5;check("caller_retired_by_checkin",target,0,&out,4,token,1,45,0);
    callbacks->dlclose(libc);
    int cleanup=mach_port_deallocate(mach_task_self_,task);
    printf("csops_status_probe_pass=%d failures=%u task_cleanup=%d\n",!failures&&!cleanup,failures,cleanup);fflush(0);
    return failures||cleanup?4:0;
}
