/* Public server-wide range allocation across genuine Darwin tasks/threads. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_generate_activity_id(uint32_t,int,uint64_t *);
extern int printf(const char *,...),fflush(void *),pipe(int *),fork(void),close(int),waitpid(int,int *,int);
extern long read(int,void *,size_t),write(int,const void *,size_t);
extern void _exit(int);
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *),pthread_join(pthread_t,void **);
struct range {uint64_t first;int count,result;};
static struct range concurrent[4][8];
static void *worker(void *argument)
{
    unsigned index=(unsigned)(uintptr_t)argument;
    for(unsigned i=0;i<8;i++) {
        struct range *range=&concurrent[index][i];range->count=2;
        range->result=mach_generate_activity_id(mach_task_self_,range->count,&range->first);
    }
    return 0;
}
#ifdef XSIM_ACTIVITY_SIMULATOR
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
static int provenance(void)
{
    struct image_info kernel={0},libc={0};
    if(!dladdr((const void *)mach_generate_activity_id,&kernel)||!dladdr((const void *)printf,&libc))return 1;
    const unsigned char *header=libc.base,*cursor=header+32;int uuid=0,simulator=0;
    uint32_t count=*(const uint32_t *)(header+16);
    static const unsigned char expected[16]={0xf4,0xaa,0x8b,0x6f,0xd3,0x34,0x33,0xae,0x9a,0x49,0x1b,0x6f,0x37,0xf1,0x22,0x4b};
    for(uint32_t i=0;i<count;i++) {
        if(*(const uint32_t *)cursor==0x1b){uuid=1;for(unsigned j=0;j<16;j++)if(cursor[8+j]!=expected[j])uuid=0;}
        cursor+=*(const uint32_t *)(cursor+4);
    }
    header=_NSGetMachExecuteHeader();cursor=header+32;count=*(const uint32_t *)(header+16);
    for(uint32_t i=0;i<count;i++){if(*(const uint32_t *)cursor==0x32&&*(const uint32_t *)(cursor+8)==7)simulator=1;cursor+=*(const uint32_t *)(cursor+4);}
    printf("main_platform7=%d genuine_apple_libc_uuid=%d activity_provider=%s libc=%s\n",simulator,uuid,kernel.path,libc.path);fflush(0);
    return !simulator||!uuid;
}
#endif
int main(void)
{
#ifdef XSIM_ACTIVITY_SIMULATOR
    if(provenance())return 20;
#endif
    uint64_t first=0,next=0;
    int result=mach_generate_activity_id(mach_task_self_,4,&first);
    if(result||!first)return 1;
    result=mach_generate_activity_id(mach_task_self_,1,&next);
    printf("real_range4=%llu next_range1=%llu result=%d\n",(unsigned long long)first,(unsigned long long)next,result);fflush(0);
    if(result||next<first+4)return 2;
    for(int count=-1;count<=17;count+=count<0?1:17) {
        uint64_t unchanged=0xfeed1234;
        result=mach_generate_activity_id(mach_task_self_,count,&unchanged);
        printf("invalid_count=%d result=%d output=%llx\n",count,result,(unsigned long long)unchanged);fflush(0);
        if(result!=4||unchanged!=0xfeed1234)return 3;
    }
    result=mach_generate_activity_id(mach_task_self_,1,(void *)8);
    printf("actual_invalid_output_result=%d\n",result);fflush(0);
    if(!result)return 4;
    int descriptors[2];if(pipe(descriptors))return 5;
    int child=fork();if(child<0)return 6;
    if(!child) {
        close(descriptors[0]);struct range range={.count=16};
        range.result=mach_generate_activity_id(mach_task_self_,range.count,&range.first);
        int failed=write(descriptors[1],&range,sizeof(range))!=sizeof(range);
        close(descriptors[1]);_exit(failed?7:0);
    }
    close(descriptors[1]);struct range child_range={0};
    long received=read(descriptors[0],&child_range,sizeof(child_range));close(descriptors[0]);
    int status=-1;if(waitpid(child,&status,0)!=child||status||received!=sizeof(child_range))return 7;
    uint64_t after=0;result=mach_generate_activity_id(mach_task_self_,1,&after);
    printf("actual_child=%d range16=%llu result=%d subsequent_parent=%llu wait_status=%d\n",child,(unsigned long long)child_range.first,child_range.result,(unsigned long long)after,status);fflush(0);
    if(child_range.result||child_range.first<next+1||result||after<child_range.first+16)return 8;
    pthread_t threads[4];
    for(unsigned i=0;i<4;i++)if(pthread_create(&threads[i],0,worker,(void *)(uintptr_t)i))return 9;
    for(unsigned i=0;i<4;i++)if(pthread_join(threads[i],0))return 10;
    struct range *ranges=&concurrent[0][0];
    for(unsigned i=0;i<32;i++) {
        if(ranges[i].result||ranges[i].first<after+1)return 11;
        for(unsigned j=0;j<i;j++)if(ranges[i].first<ranges[j].first+2&&ranges[j].first<ranges[i].first+2)return 12;
    }
    printf("server_wide_fork_ranges=1 concurrent_thread_ranges=32 overlaps=0 actual_waitpid_and_join_cleanup=1\n");fflush(0);
    return 0;
}
