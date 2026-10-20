/* Public caller/context diagnostics. No job mutation or bootstrap override. */
#include "display/bootstrap_legacy.h"
extern uint32_t mach_task_self_,bootstrap_port;
extern int getpid(void),printf(const char *,...),fflush(void *),usleep(unsigned),*__error(void);
extern unsigned getuid(void),geteuid(void);
extern int task_info(uint32_t,int,void *,uint32_t *),task_get_special_port(uint32_t,int,uint32_t *);
extern int bootstrap_parent(uint32_t,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
extern int proc_pidinfo(int,int,uint64_t,void *,int);
extern int vproc_mig_swap_integer(uint32_t,uint32_t,uint32_t,int64_t,int64_t *);
struct short_info {uint32_t pid,ppid,pgid,status;char command[16];uint32_t flags,uid,gid,ruid,rgid,svuid,svgid,reserved;};
_Static_assert(sizeof(struct short_info)==64,"XNU proc_bsdshortinfo ABI");
struct image {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image *);
int main(void)
{
    int pid=getpid();uint32_t audit[8]={0},count=8,bootstrap=0,context=0,parent=0;
    struct image image={0};int audit_result=task_info(mach_task_self_,15,audit,&count);
    printf("caller_identity pid=%d uid=%u euid=%u audit_result=%d count=%u audit=%u,%u,%u,%u,%u,%u,%u,%u over_darwin_pid_limit=%d\n",pid,getuid(),geteuid(),audit_result,count,audit[0],audit[1],audit[2],audit[3],audit[4],audit[5],audit[6],audit[7],pid>=100000);fflush(0);
    if(dladdr((const void *)bootstrap_parent,&image))printf("context_api_image=%s\n",image.path);
    if(dladdr((const void *)proc_pidinfo,&image))printf("proc_api_image=%s\n",image.path);
    fflush(0);usleep(750000); /* Permit an independent live NSpid/start snapshot. */
    struct short_info info={0};*__error()=0;
    int proc_result=proc_pidinfo(pid,13,1,&info,sizeof(info)),proc_errno=*__error();
    printf("caller_proc_info flavor=13 result=%d errno=%d actual_pid=%u parent_pid=%u status=%u command=%.*s\n",proc_result,proc_errno,info.pid,info.ppid,info.status,16,info.command);
    *__error()=0;int special=task_get_special_port(mach_task_self_,4,&bootstrap),special_errno=*__error();
    printf("caller_bootstrap global=%u actual=%u result=%d errno=%d\n",bootstrap_port,bootstrap,special,special_errno);fflush(0);
    *__error()=0;int lookup=special?special:xsim_bootstrap_legacy_user_context(bootstrap,&context),lookup_errno=*__error();
    printf("caller_mig418 result=%d errno=%d actual_context=%u\n",lookup,lookup_errno,context);fflush(0);
    *__error()=0;int parent_result=special?special:bootstrap_parent(bootstrap,&parent),parent_errno=*__error();
    printf("caller_bootstrap_parent result=%d errno=%d actual_parent=%u\n",parent_result,parent_errno,parent);fflush(0);
    int64_t manager_pid=-1,manager_uid=-1;
    int manager_pid_result=context?vproc_mig_swap_integer(context,0,4,0,&manager_pid):-1;
    int manager_uid_result=context?vproc_mig_swap_integer(context,0,3,0,&manager_uid):-1;
    printf("caller_context_manager pid_result=%d pid=%lld uid_result=%d uid=%lld\n",manager_pid_result,(long long)manager_pid,manager_uid_result,(long long)manager_uid);fflush(0);
    int bootstrap_release=bootstrap?mach_port_deallocate(mach_task_self_,bootstrap):0;
    int context_release=context?mach_port_deallocate(mach_task_self_,context):0;
    int parent_release=parent?mach_port_deallocate(mach_task_self_,parent):0;
    printf("caller_right_cleanup bootstrap=%d context=%d parent=%d\n",bootstrap_release,context_release,parent_release);fflush(0);
    return audit_result||count!=8||audit[5]!=(uint32_t)pid||!audit[7]||proc_result!=(int)sizeof(info)||info.pid!=(uint32_t)pid||special||lookup||parent_result||manager_pid_result||manager_uid_result||bootstrap_release||context_release||parent_release?1:0;
}
