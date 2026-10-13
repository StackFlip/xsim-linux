/* Observe the same public short-BSD query used by pinned launchd, alongside
 * real task identity. Report unsupported/failing results without substituting. */
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int proc_pidinfo(int,int,uint64_t,void *,int),getpid(void),printf(const char *,...);
extern int task_for_pid(uint32_t,int,uint32_t *),task_info(uint32_t,int,void *,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
extern int *__error(void);
extern long strtol(const char *,char **,int);
struct short_bsd {
    uint32_t pid,parent,group,status;
    char command[16];
    uint32_t flags,uid,gid,real_uid,real_gid,saved_uid,saved_gid,reserved;
};
_Static_assert(sizeof(struct short_bsd)==64,"published short-BSD process ABI");
static void observe(int pid)
{
    struct short_bsd info={0};*__error()=0;
    int result=proc_pidinfo(pid,13,1,&info,sizeof(info)),error=*__error();
    uint32_t task=0,token[8]={0},count=8;
    int actual=task_for_pid(mach_task_self_,pid,&task);
    if(!actual)actual=task_info(task,15,token,&count);
    printf("public_proc_liveness caller_pid=%d queried_pid=%d short_bsd_result=%d errno=%d actual_pid=%u parent=%u group=%u status=%u command=%.16s flags=%#x credentials=%u,%u,%u,%u,%u,%u task_result=%d audit_count=%u audit=%u,%u,%u,%u,%u,%u,%u,%u\n",
        getpid(),pid,result,error,info.pid,info.parent,info.group,info.status,info.command,info.flags,
        info.uid,info.gid,info.real_uid,info.real_gid,info.saved_uid,info.saved_gid,actual,count,
        token[0],token[1],token[2],token[3],token[4],token[5],token[6],token[7]);
    if(task)mach_port_deallocate(mach_task_self_,task);
}
int main(int argc,char **argv)
{
    if(argc!=2)return 2;
    char *end=0;long pid=strtol(argv[1],&end,10);if(!end||*end||pid<=0||pid>0x7fffffff)return 2;
    observe(getpid());observe((int)pid);return 0;
}
