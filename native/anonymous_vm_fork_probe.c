/* A debugger releases these owned barriers to force fork into the interval
 * between actual mmap and MADV_DONTFORK. Hardware breakpoints preserve code.
 */
#include <stdint.h>
#include <stdatomic.h>
extern uint32_t mach_task_self_;
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_vm_purgable_control(uint32_t,uint64_t,int,int *);
extern int printf(const char *,...),fflush(void *),__fork(void),waitpid(int,int *,int);
extern int pthread_create(unsigned long *,const void *,void *(*)(void *),void *),pthread_join(unsigned long,void **);
extern void _exit(int);
extern long __linux_syscall(long,long,long,long,long,long,long);
_Atomic int xsim_vm_probe_start,xsim_vm_probe_fork_go,xsim_vm_probe_release;
static _Atomic int allocated;
uint64_t xsim_vm_probe_address=4096;
static void *allocate(void *unused)
{
    (void)unused;
    int result=mach_vm_map(mach_task_self_,&xsim_vm_probe_address,0x40000,0,0x4e000003,0,0,0,3,7,2);
    if(result)return (void *)(uintptr_t)result;
    volatile unsigned char *p=(void *)(uintptr_t)xsim_vm_probe_address;
    p[0]=0x53;p[0x3ffff]=0xa1;
    atomic_store_explicit(&allocated,1,memory_order_release);
    while(!atomic_load_explicit(&xsim_vm_probe_release,memory_order_acquire)){}
    return (void *)(uintptr_t)mach_vm_deallocate(mach_task_self_,xsim_vm_probe_address,0x40000);
}
int main(int argc,char **argv)
{
    (void)argv;if(argc!=2)return 1;
    printf("fork_probe_ready linux_pid=%ld start=%p fork_go=%p address=%p\n",
        __linux_syscall(39,0,0,0,0,0,0),(void *)&xsim_vm_probe_start,
        (void *)&xsim_vm_probe_fork_go,(void *)&xsim_vm_probe_address);fflush(0);
    while(!atomic_load_explicit(&xsim_vm_probe_start,memory_order_acquire)){}
    unsigned long thread=0;
    if(pthread_create(&thread,0,allocate,0))return 2;
    while(!atomic_load_explicit(&xsim_vm_probe_fork_go,memory_order_acquire)){}
    int child=__fork();if(child<0)return 3;
    if(!child){
        unsigned char resident=0;
        long result=__linux_syscall(27,(long)xsim_vm_probe_address,4096,(long)&resident,0,0,0);
        _exit(result==-12?0:4);
    }
    int status=0;if(waitpid(child,&status,0)!=child||status)return 5;
    while(!atomic_load_explicit(&allocated,memory_order_acquire)){}
    volatile unsigned char *p=(void *)(uintptr_t)xsim_vm_probe_address;int state=0x1234;
    if(p[0]!=0x53||p[0x3ffff]!=0xa1||mach_vm_purgable_control(mach_task_self_,xsim_vm_probe_address,1,&state)||state)return 7;
    atomic_store_explicit(&xsim_vm_probe_release,1,memory_order_release);
    void *result=0;if(pthread_join(thread,&result)||result)return 6;
    printf("forced_fork_mapping_absent=1 parent_contents_retained=1 parent_nonvolatile_state_retained=1 actual_child_reaped=1 actual_mapping_cleanup=1\n");
    return 0;
}
