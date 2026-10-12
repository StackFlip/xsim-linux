/* Verify actual public unique-info identity, loaded executable UUID and
 * same-process exec generation through canonical libSystem providers. */
#include <stdint.h>
#include <stddef.h>
extern int proc_pidinfo(int,int,uint64_t,void *,int),__proc_info(int,int,int,uint64_t,void *,int);
extern int getpid(void),printf(const char *,...),snprintf(char *,size_t,const char *,...);
extern int fflush(void *);
extern int *__error(void),pipe(int *),fork(void),execve(const char *,char *const[],char *const[]),waitpid(int,int *,int),close(int);
extern long read(int,void *,size_t),write(int,const void *,size_t);
extern void _exit(int);
extern char **environ;
extern const void *_NSGetMachExecuteHeader(void);
extern const unsigned char _mh_execute_header[];
struct info {uint8_t uuid[16];uint64_t unique,parent;int32_t version;uint32_t r2;uint64_t r3,r4;};
_Static_assert(sizeof(struct info)==56,"unique-info public ABI");
static int uuid_valid(struct info *info)
{
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;
    if(header!=_mh_execute_header||*(const uint32_t *)header!=0xfeedfacf||
       *(const uint32_t *)(header+12)!=2)return 0;
    for(uint32_t i=0;i<*(const uint32_t *)(header+16);i++){
        if(*(const uint32_t *)cursor==0x1b){for(int j=0;j<16;j++)if(cursor[8+j]!=info->uuid[j])return 0;return 1;}
        cursor+=*(const uint32_t *)(cursor+4);
    }
    return 0;
}
static int query(struct info *info)
{
    int result=proc_pidinfo(getpid(),17,1,info,sizeof(*info));
    printf("actual_pid=%d proc_info_size=%d errno=%d unique=%llu parent=%llu generation=%u mapped_main_uuid=%d\n",getpid(),result,*__error(),(unsigned long long)info->unique,(unsigned long long)info->parent,(uint32_t)info->version,result==56?uuid_valid(info):0);
    fflush(0);
    return result==56&&info->unique&&info->version&&uuid_valid(info)&&!info->r2&&!info->r3&&!info->r4;
}
static uint64_t number(const char *p){uint64_t n=0;while(*p>='0'&&*p<='9')n=n*10+(unsigned)(*p++-'0');return n;}
int main(int argc,char **argv)
{
    struct info first={0},again={0};
    if(!query(&first))return 1;
    if(argc==4){
        if(first.unique!=number(argv[2])||(uint32_t)first.version==(uint32_t)number(argv[3]))return 10;
        int fd=(int)number(argv[1]);if(write(fd,&first,sizeof(first))!=sizeof(first))return 11;
        return close(fd)!=0;
    }
    if(argc!=1)return 2;
    if(!query(&again)||again.unique!=first.unique||again.parent!=first.parent||again.version!=first.version)return 3;
    unsigned char untouched[64];for(unsigned i=0;i<sizeof(untouched);i++)untouched[i]=0x5a;
    *__error()=0;int result=proc_pidinfo(getpid(),17,0,untouched,55);
    if(result||*__error()!=12)return 4;
    for(unsigned i=0;i<sizeof(untouched);i++)if(untouched[i]!=0x5a)return 5;
    *__error()=0;if(proc_pidinfo(getpid(),17,0,(void *)8,56)||*__error()!=14)return 6;
    char name[]="xsim-id-test";
    if(__proc_info(5,getpid(),2,0,name,sizeof(name)))return 7;
    int descriptors[2];if(pipe(descriptors))return 8;
    int child=fork();if(child<0)return 9;
    if(!child){
        close(descriptors[0]);struct info born={0};
        if(!query(&born)||born.unique==first.unique||born.parent!=first.unique||(uint32_t)born.version==(uint32_t)first.version)_exit(12);
        if(write(descriptors[1],&born,sizeof(born))!=sizeof(born))_exit(13);
        char fd[20],unique[32],version[20];snprintf(fd,sizeof(fd),"%d",descriptors[1]);snprintf(unique,sizeof(unique),"%llu",(unsigned long long)born.unique);snprintf(version,sizeof(version),"%u",(uint32_t)born.version);
        char *arguments[]={argv[0],fd,unique,version,0};execve(argv[0],arguments,environ);_exit(14);
    }
    close(descriptors[1]);struct info born={0},executed={0};int status=0;
    if(read(descriptors[0],&born,sizeof(born))!=sizeof(born)||read(descriptors[0],&executed,sizeof(executed))!=sizeof(executed)||close(descriptors[0])||waitpid(child,&status,0)!=child||status)return 15;
    if(born.unique==first.unique||born.parent!=first.unique||executed.unique!=born.unique||executed.parent!=first.unique||executed.version==born.version)return 16;
    printf("registry_process_id_stable_across_exec=1 fork_unique_id_distinct=1 parent_id_actual=1 exec_generation_changes=1 main_executable_uuid_actual=1 short_buffer12_invalid_pointer14=1 original_threadname_fallback=1 child_wait_cleanup=1\n");return 0;
}
