/* Real task identity must be stable within an image and change on fork/exec. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int task_info(uint32_t,int,void *,uint32_t *),getpid(void);
extern uint32_t getuid(void),geteuid(void),getgid(void),getegid(void);
extern int setuid(uint32_t),setgid(uint32_t);
extern int pipe(int *),fork(void),execv(const char *,char *const *),close(int),waitpid(int,int *,int);
extern long read(int,void *,size_t),write(int,const void *,size_t);
extern void _exit(int);
extern int dprintf(int,const char *,...),snprintf(char *,size_t,const char *,...),strcmp(const char *,const char *);
extern unsigned long strtoul(const char *,char **,int);
#define printf(...) dprintf(2,__VA_ARGS__)
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
static int provenance(void)
{
    struct image_info libc={0},kernel={0};
    if(!dladdr((const void *)dprintf,&libc)||!dladdr((const void *)task_info,&kernel))return 1;
    const unsigned char *header=libc.base,*cursor=header+32;
    uint32_t count=*(const uint32_t *)(header+16);int uuid=0,platform=0;
    static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
    for(uint32_t i=0;i<count;i++) {
        uint32_t kind=*(const uint32_t *)cursor,size=*(const uint32_t *)(cursor+4);
        if(kind==0x1b){uuid=1;for(unsigned j=0;j<16;j++)if(cursor[8+j]!=expected[j])uuid=0;}
        cursor+=size;
    }
    header=_NSGetMachExecuteHeader();cursor=header+32;count=*(const uint32_t *)(header+16);
    for(uint32_t i=0;i<count;i++) {
        uint32_t kind=*(const uint32_t *)cursor,size=*(const uint32_t *)(cursor+4);
        if(kind==0x32&&*(const uint32_t *)(cursor+8)==7)platform=1;
        cursor+=size;
    }
    printf("main_platform7=%d genuine_apple_libc_uuid=%d libc=%s task_info=%s\n",platform,uuid,libc.path,kernel.path);
    return !platform||!uuid;
}
struct identity {uint32_t token[8],pid,stage;};
static int identity(struct identity *out,uint32_t stage)
{
    uint32_t count=8;
    *out=(struct identity){.pid=(uint32_t)getpid(),.stage=stage};
    int result=task_info(mach_task_self_,15,out->token,&count);
    if(result||count!=8||out->token[5]!=out->pid||!out->token[7])return 1;
    if(out->token[1]!=geteuid()||out->token[2]!=getegid()||out->token[3]!=getuid()||out->token[4]!=getgid())return 4;
    if(out->token[0]!=UINT32_MAX||out->token[6]!=0)return 5;
    struct identity repeated={0};count=8;
    if(task_info(mach_task_self_,15,repeated.token,&count)||count!=8)return 2;
    for(unsigned i=0;i<8;i++)if(repeated.token[i]!=out->token[i])return 3;
    return 0;
}
static int transfer(int fd,void *buffer,size_t size,int sending)
{
    unsigned char *bytes=buffer;
    while(size) {
        long amount=sending?write(fd,bytes,size):read(fd,bytes,size);
        if(amount<=0||(size_t)amount>size)return 1;
        bytes+=amount;size-=(size_t)amount;
    }
    return 0;
}
int main(int argc,char **argv)
{
    struct identity own;
    if(provenance())return 11;
    int initial=identity(&own,0);
    printf("actual_self_identity_result=%d pid=%u token_pid=%u pidversion=%u\n",initial,own.pid,own.token[5],own.token[7]);
    if(initial)return 1;
    printf("token_euid=%u egid=%u ruid=%u rgid=%u audit_id_unset=%u audit_session_unset=%u\n",own.token[1],own.token[2],own.token[3],own.token[4],own.token[0],own.token[6]);
    if(argc==4&&!strcmp(argv[1],"exec-child")) {
        int fd=(int)strtoul(argv[2],0,10);
        uint32_t prior=(uint32_t)strtoul(argv[3],0,10);
        own.stage=2;
        if(own.token[7]==prior||transfer(fd,&own,sizeof(own),1))return 2;
        close(fd);return 0;
    }
    if(argc!=1)return 3;
    if(setuid(getuid())||setgid(getgid()))return 12;
    struct identity unchanged;if(identity(&unchanged,0)||unchanged.token[7]!=own.token[7])return 13;
    printf("actual_parent_pid=%u pidversion=%u same_image_stable=1\n",own.pid,own.token[7]);
    int descriptors[2];if(pipe(descriptors))return 4;
    int child=fork();if(child<0)return 5;
    if(!child) {
        close(descriptors[0]);struct identity born;
        if(identity(&born,1)||born.pid==own.pid||born.token[7]==own.token[7]||transfer(descriptors[1],&born,sizeof(born),1))_exit(6);
        char fd[24],generation[24];
        if(snprintf(fd,sizeof(fd),"%d",descriptors[1])<0||snprintf(generation,sizeof(generation),"%u",born.token[7])<0)_exit(7);
        char *arguments[]={argv[0],"exec-child",fd,generation,0};
        execv(argv[0],arguments);_exit(8);
    }
    close(descriptors[1]);struct identity born={0},executed={0};
    int result=transfer(descriptors[0],&born,sizeof(born),0)||transfer(descriptors[0],&executed,sizeof(executed),0);
    close(descriptors[0]);int status=-1;
    int waited=waitpid(child,&status,0);
    printf("actual_child_pid=%d fork_pidversion=%u exec_pidversion=%u waitpid=%d status=%d\n",child,born.token[7],executed.token[7],waited,status);
    if(result||waited!=child||status||born.stage!=1||executed.stage!=2||born.pid!=(uint32_t)child||executed.pid!=born.pid||born.token[7]==own.token[7]||executed.token[7]==born.token[7])return 9;
    struct identity after;if(identity(&after,0)||after.token[7]!=own.token[7])return 10;
    printf("real_fork_identity_distinct=1 real_exec_same_pid_new_version=1 parent_identity_preserved=1\n");
    return 0;
}
