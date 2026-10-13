/* Original public spawn APIs; actual distinct receive queues identify which
 * send right reaches the child. Numeric port names are not compared across
 * task namespaces. Modes: 0 inherit, 1 spawn, 2 SETEXEC, 3 null-spawn,
 * 4 null-SETEXEC, 5 invalid-spawn, 6 invalid-SETEXEC. */
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t);
extern int task_get_special_port(uint32_t,int,uint32_t *),task_set_special_port(uint32_t,int,uint32_t);
extern int mach_msg(void *,unsigned,unsigned,unsigned,uint32_t,unsigned,uint32_t);
extern int posix_spawnattr_init(void *),posix_spawnattr_setflags(void *,short),posix_spawnattr_setspecialport_np(void *,uint32_t,int),posix_spawnattr_destroy(void *);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int fork(void),waitpid(int,int *,int),printf(const char *,...),fflush(void *),getpid(void),atoi(const char *);
extern void _exit(int);
extern char **environ;
struct message {uint32_t bits,size,remote,local,voucher;int id;uint32_t magic,pid;char trailer[64];};
static int child(void)
{
    uint32_t port=0;int r=task_get_special_port(mach_task_self_,4,&port);
    struct message m={.bits=19,.size=32,.remote=port,.id=7419,.magic=0x54a419,.pid=(uint32_t)getpid()};
    int sent=port?mach_msg(&m,1,32,0,0,0,0):0;
    printf("child pid=%d getTask4=%d port=%u actual_send=%d\n",getpid(),r,port,sent);fflush(0);
    if(port)mach_port_deallocate(mach_task_self_,port);
    return r||sent;
}
static int receive(uint32_t port)
{
    struct message m={0};int r=mach_msg(&m,2|0x100,0,sizeof(m),port,0,0);
    if(r==0x10004003)return 0;
    if(r||m.magic!=0x54a419||m.id!=7419)return -1;
    return 1;
}
int main(int argc,char **argv)
{
    if(argc>1&&argv[1][0]=='c')return child();
    int mode=argc>1?atoi(argv[1]):0,setexec=mode==2||mode==4||mode==6||mode==8;
    uint32_t old=0,a=0,b=0,after=0;
    if(task_get_special_port(mach_task_self_,4,&old)||mach_port_allocate(mach_task_self_,1,&a)||mach_port_insert_right(mach_task_self_,a,a,20)||mach_port_allocate(mach_task_self_,1,&b)||mach_port_insert_right(mach_task_self_,b,b,20)||task_set_special_port(mach_task_self_,4,a))return 1;
    void *attr=0;int r=posix_spawnattr_init(&attr);uint32_t supplied=(mode==5||mode==6)?0xfffffff3U:(mode==3||mode==4)?0:b;
    if(!r&&mode&&mode!=9&&!setexec)r=posix_spawnattr_setspecialport_np(&attr,supplied,4);
    if(!r&&setexec)r=posix_spawnattr_setflags(&attr,0x40);
    if(r)return 2;
    char *args[]={argv[0],"child",0};int pid=-1,status=-1,spawn_result=-99;
    if(setexec) {
        pid=fork();if(pid<0)return 3;
        if(!pid) {
            /* Obtain an actual right in this caller's namespace, then clear
             * Task4 for the positive case so applying the action is observable. */
            uint32_t own=0;if(task_get_special_port(mach_task_self_,4,&own))_exit(4);
            uint32_t value=mode==6?0xfffffff3U:mode==4?0:own;
            if((mode==2||mode==8)&&task_set_special_port(mach_task_self_,4,0))_exit(6);
            if(posix_spawnattr_setspecialport_np(&attr,value,4))_exit(5);
            int result=posix_spawn(0,mode==8?"/xsim-missing-spawn-target":argv[0],0,&attr,args,environ);
            uint32_t restored=0;int got=task_get_special_port(mach_task_self_,4,&restored);
            printf("SETEXEC returned=%d prior=%u after=%u get=%d\n",result,own,restored,got);fflush(0);
            if(restored)mach_port_deallocate(mach_task_self_,restored);
            if(own)mach_port_deallocate(mach_task_self_,own);
            _exit(mode==6&&result==22&&!got&&restored==own?22:mode==8&&result==2&&!got&&!restored?2:12);
        }
        spawn_result=0;
    } else spawn_result=posix_spawn(&pid,(mode==7||mode==9)?"/xsim-missing-spawn-target":argv[0],0,&attr,args,environ);
    if(task_get_special_port(mach_task_self_,4,&after))return 6;
    int unchanged=after==a;if(after)mach_port_deallocate(mach_task_self_,after);
    if(!spawn_result&&waitpid(pid,&status,0)!=pid)return 7;
    int got_a=receive(a),got_b=receive(b);
    printf("mode=%d requested=%u spawn_result=%d child_status=%d receive_A=%d receive_B=%d parent_unchanged=%d\n",mode,supplied,spawn_result,status,got_a,got_b,unchanged);fflush(0);
    if(task_set_special_port(mach_task_self_,4,old)||posix_spawnattr_destroy(&attr)||mach_port_destroy(mach_task_self_,a)||mach_port_destroy(mach_task_self_,b))return 8;
    if(old)mach_port_deallocate(mach_task_self_,old);
    if(!unchanged)return 9;
#ifdef XSIM_EXPECT_SCOPED_SUPPORT
    if(mode==1||mode==3||mode==5||mode==7)return spawn_result==45&&pid==-1&&got_a==0&&got_b==0?0:10;
#endif
    if(mode==9)return spawn_result==2&&got_a==0&&got_b==0?0:10;
    if(mode==0)return spawn_result||status||got_a!=1||got_b;
    if(mode==1)return spawn_result||status||got_a||got_b!=1?10:0;
    if(mode==2)return spawn_result||status||got_a!=1||got_b?10:0;
    if(mode==3||mode==4)return spawn_result||status||got_a||got_b?10:0;
    if(mode==5)return spawn_result==22&&got_a==0&&got_b==0?0:10;
    if(mode==7)return spawn_result==2&&got_a==0&&got_b==0?0:10;
    if(mode==8)return status==2*256&&got_a==0&&got_b==0?0:10;
    return status==22*256&&got_a==0&&got_b==0?0:10;
}
