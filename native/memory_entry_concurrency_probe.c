/* Concurrent public source replacement must not extract the clean file behind
 * a private dirty mapping. A successful share always names the shared file. */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
extern uint32_t mach_task_self_;
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t),mach_port_deallocate(uint32_t,uint32_t);
extern int mkstemp(char *),unlink(const char *),ftruncate(int,long),close(int);
extern void *mmap(void *,size_t,int,int,int,long);
extern int pthread_create(void **,const void *,void *(*)(void *),void *),pthread_join(void *,void **);
extern int printf(const char *,...),fflush(void *);
extern long __linux_syscall(long,long,long,long,long,long,long);
enum { SIZE=0x40000 };
static atomic_int ready,done,failed;
static uint64_t source;
static int shared_fd,private_fd;
static void *mutate(void *unused)
{
    (void)unused;
    atomic_store(&ready,1);
    while(!atomic_load(&done)){
        if(mmap((void *)(uintptr_t)source,SIZE,3,0x12,private_fd,0)!=(void *)(uintptr_t)source){atomic_store(&failed,1);break;}
        ((volatile unsigned char *)(uintptr_t)source)[0]=0x33;
        if(mmap((void *)(uintptr_t)source,SIZE,3,0x11,shared_fd,0)!=(void *)(uintptr_t)source){atomic_store(&failed,2);break;}
    }
    return 0;
}
int main(void)
{
    char sp[]="/private/tmp/xsim-shared-XXXXXX",pp[]="/private/tmp/xsim-private-XXXXXX";
    shared_fd=mkstemp(sp);private_fd=mkstemp(pp);
    if(shared_fd<0||private_fd<0||unlink(sp)||unlink(pp)||ftruncate(shared_fd,SIZE)||ftruncate(private_fd,SIZE))return 1;
    unsigned char *shared=mmap(0,SIZE,3,1,shared_fd,0),*private=mmap(0,SIZE,3,1,private_fd,0);
    if(shared==(void *)-1||private==(void *)-1)return 2;
    shared[0]=0x11;private[0]=0x22;
    void *initial=mmap(0,SIZE,3,1,shared_fd,0);if(initial==(void *)-1)return 3;
    source=(uintptr_t)initial;
    void *thread=0;if(pthread_create(&thread,0,mutate,0))return 4;
    while(!atomic_load(&ready)){}
    int success=0,unsupported=0,wrong=0;
    for(int i=0;i<500;i++){
        uint64_t size=SIZE;uint32_t port=0;
        int result=mach_make_memory_entry_64(mach_task_self_,&size,source,0x400001,&port,0);
        if(result==46){unsupported++;continue;}
        if(result||!port||size!=SIZE){wrong=1;break;}
        uint64_t alias=0;
        if(mach_vm_map(mach_task_self_,&alias,SIZE,0,1,port,0,0,1,1,2)){wrong=2;break;}
        if(((volatile const unsigned char *)(uintptr_t)alias)[0]!=0x11)wrong=3;
        if(mach_vm_deallocate(mach_task_self_,alias,SIZE)||mach_port_deallocate(mach_task_self_,port))wrong=4;
        success++;if(wrong)break;
    }
    atomic_store(&done,1);if(pthread_join(thread,0))return 5;
    printf("concurrent_source_replacement requests=%d share_success=%d private_unsupported=%d wrong=%d writer_error=%d\n",success+unsupported,success,unsupported,wrong,atomic_load(&failed));fflush(0);
    if(mach_vm_deallocate(mach_task_self_,source,SIZE)||mach_vm_deallocate(mach_task_self_,(uintptr_t)shared,SIZE)||mach_vm_deallocate(mach_task_self_,(uintptr_t)private,SIZE)||close(shared_fd)||close(private_fd))return 6;
    return wrong||atomic_load(&failed)||!success||!unsupported;
}
