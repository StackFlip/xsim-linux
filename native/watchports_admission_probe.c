/* Public unsupported-policy admission and authenticated watched-child binding.
 * Count/prepare/bind/abort RPCs observe and exercise the actual owned backend. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t),task_get_special_port(uint32_t,int,uint32_t *);
extern int posix_spawnattr_init(void *),posix_spawnattr_destroy(void *),posix_spawnattr_setflags(void *,short);
extern int posix_spawnattr_setprocesstype_np(void *,int),posix_spawnattr_set_importancewatch_port_np(void *,int,uint32_t *);
extern int posix_spawnattr_set_qos_clamp_np(const void *,uint64_t),posix_spawnattr_setspecialport_np(void *,uint32_t,int);
extern int posix_spawnattr_setsigdefault(void *,const uint32_t *),posix_spawnattr_setsigmask(void *,const uint32_t *);
extern int posix_spawn_file_actions_init(void *),posix_spawn_file_actions_destroy(void *),posix_spawn_file_actions_adddup2(void *,int,int);
extern int posix_spawn_file_actions_addclose(void *,int),posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int pipe(int *),close(int),read(int,void *,unsigned long),write(int,const void *,unsigned long),waitpid(int,int *,int);
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *),getpid(void),getppid(void),*__error(void);
extern void *dlsym(void *,const char *);
extern char **environ;
typedef int (*rpc_fn)(uint32_t,uint64_t,const uint32_t *,uint32_t,int32_t,uint64_t *);
static rpc_fn rpc;
#ifdef XSIM_SIMULATOR
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
static int original_libc(void) {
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
static int io(int fd,void *data,size_t size,int writing) {
    size_t done=0;
    while(done<size) {
        int n=writing?write(fd,(char *)data+done,size-done):read(fd,(char *)data+done,size-done);
        if(n<0&&*__error()==4)continue;
        if(n<=0)return -1;
        done+=(size_t)n;
    }
    return 0;
}
struct report {uint64_t state;int pid,parent;};
int main(int argc,char **argv) {
#ifdef XSIM_SIMULATOR
    if(!original_libc())return 90;
#endif
    rpc=(rpc_fn)dlsym((void *)(intptr_t)-2,"xsim_watchports_rpc");if(!rpc)return 91;
    const char *mode=argc>1?argv[1]:"apptype";
    if(!strcmp(mode,"child")) {
        struct report r={.pid=getpid(),.parent=getppid()};char command=0;
        if(rpc(5,0,0,0,0,&r.state)||r.state!=5||io(91,&r,sizeof(r),1)||io(92,&command,1,0)||command!='X')return 92;
        return 0;
    }
    if(!strcmp(mode,"unexpected-exec"))return 93;
    int watched=!strcmp(mode,"watched-child"),pid=-1,result=0;
    uint32_t ports[5]={0},before=0,after=0,defaults=UINT32_MAX,mask=0;
    uint64_t state=0,token=0,ignored=0;
    if(rpc(5,0,0,0,0,&state)||state||task_get_special_port(mach_task_self_,4,&before))return 1;
    for(int i=0;i<5;i++)if(mach_port_allocate(mach_task_self_,1,&ports[i])||mach_port_insert_right(mach_task_self_,ports[i],ports[i],20))return 2;
    void *attr=0,*files=0;
    if(posix_spawnattr_init(&attr)||posix_spawn_file_actions_init(&files)||
       posix_spawnattr_setprocesstype_np(&attr,!strcmp(mode,"apptype")?0x600:0x400)||
       posix_spawnattr_setflags(&attr,!strcmp(mode,"flags")?0x400d:0x400c)||
       posix_spawnattr_setsigdefault(&attr,&defaults)||posix_spawnattr_setsigmask(&attr,&mask)||
       posix_spawnattr_set_importancewatch_port_np(&attr,5,ports))return 3;
    if(!strcmp(mode,"qos")){if(posix_spawnattr_set_qos_clamp_np(&attr,1))return 4;}
    else if(!strcmp(mode,"mixed")){if(posix_spawnattr_setspecialport_np(&attr,ports[0],4))return 5;}
    else if(!watched&&strcmp(mode,"apptype")&&strcmp(mode,"flags"))return 6;
    int output[2]={-1,-1},command[2]={-1,-1};
    if(watched) {
        /* Prepare first: the eventual watched child is newer than this token. */
        if(rpc(1,0,ports,5,0,&token)||!token||pipe(output)||pipe(command))return 7;
        if(posix_spawn_file_actions_adddup2(&files,output[1],91)||posix_spawn_file_actions_adddup2(&files,command[0],92))return 8;
        int fds[]={output[0],output[1],command[0],command[1]};
        for(int i=0;i<4;i++)if(posix_spawn_file_actions_addclose(&files,fds[i]))return 9;
    }
    char *arguments[]={argv[0],watched?"child":"unexpected-exec",0};
    result=posix_spawn(&pid,argv[0],&files,&attr,arguments,environ);
    printf("actual_admission mode=%s spawn_result=%d child=%d\n",mode,result,pid);fflush(0);
    if(posix_spawn_file_actions_destroy(&files)||posix_spawnattr_destroy(&attr))return 10;
    if(watched) {
        if(result||pid<1)return 11;
        close(output[1]);close(command[0]);struct report r={0};
        if(io(output[0],&r,sizeof(r),0)||r.pid!=pid||r.parent!=getpid()||r.state!=5)return 12;
        int bind=rpc(2,token,0,0,pid,&ignored),abort=rpc(4,token,0,0,0,&ignored);
        printf("actual_watched_child=%d actual_watches=%llu existing_watch_bind=%d token_abort=%d\n",pid,(unsigned long long)r.state,bind,abort);fflush(0);
        if(bind!=-1||abort)return 13;
        char done='X';int status=-1;
        if(io(command[1],&done,1,1)||waitpid(pid,&status,0)!=pid||status)return 14;
        close(output[0]);close(command[1]);
    } else if(result!=45||pid!=-1)return 15;
    if(rpc(5,0,0,0,0,&state)||state||task_get_special_port(mach_task_self_,4,&after)||after!=before)return 16;
    printf("mode=%s parent_Task4_unchanged=1 remaining_watch_and_transaction_state=%llu\n",mode,(unsigned long long)state);fflush(0);
    if(before&&mach_port_deallocate(mach_task_self_,before))return 17;
    if(after&&mach_port_deallocate(mach_task_self_,after))return 18;
    for(int i=0;i<5;i++)if(mach_port_destroy(mach_task_self_,ports[i]))return 19;
    return 0;
}
