/* Exact original firehose tuple, real page lifecycle and Linux fork absence.
 * These controls test our backend, not a Simulator boot or rendered frame.
 */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_vm_purgable_control(uint32_t,uint64_t,int,int *);
extern int printf(const char *,...),fflush(void *),fork(void),waitpid(int,int *,int),munmap(void *,size_t);
extern void *mmap(void *,size_t,int,int,int,int64_t);
extern int *__error(void);
extern void _exit(int);
extern long __linux_syscall(long,long,long,long,long,long,long);
static int allocate(uint64_t *address)
{
    return mach_vm_map(mach_task_self_,address,0x40000,0,0x4e000003,0,0,0,3,7,2);
}
int main(void)
{
    uint64_t address=4096;*__error()=247;
    int result=allocate(&address);
    printf("original_firehose_tuple result=%d address=0x%llx errno=%d\n",result,(unsigned long long)address,*__error());fflush(0);
    if(result||!address||address%4096||*__error()!=247)return 1;
    volatile unsigned char *p=(void *)(uintptr_t)address;
    for(size_t i=0;i<0x40000;i++)if(p[i])return 2;
    p[0]=0x53;p[0x20000]=0x78;p[0x3ffff]=0xa1;
    int state=0x71625344;
    if(mach_vm_purgable_control(mach_task_self_,address,1,&state)||state||*__error()!=247)return 3;
    state=1;
    if(mach_vm_purgable_control(mach_task_self_,address,0,&state)!=46||state!=1)return 4;
    if(mach_vm_purgable_control(mach_task_self_,address,1,(int *)8)!=1)return 5;
    if(p[0]!=0x53||p[0x20000]!=0x78||p[0x3ffff]!=0xa1)return 6;
    int child=fork();if(child<0)return 7;
    if(!child){
        unsigned char resident=0;int child_state=0x1234;
        long absent=__linux_syscall(27,(long)address,4096,(long)&resident,0,0,0);
        int untracked=mach_vm_purgable_control(mach_task_self_,address,1,&child_state);
        _exit(absent==-12&&untracked==46&&child_state==0x1234?0:8);
    }
    int status=0;if(waitpid(child,&status,0)!=child||status)return 9;
    if(p[0]!=0x53||p[0x20000]!=0x78||p[0x3ffff]!=0xa1)return 10;
    if(mach_vm_deallocate(mach_task_self_,address,0x40000))return 11;
    state=0x1234;
    if(mach_vm_purgable_control(mach_task_self_,address,1,&state)!=46||state!=0x1234)return 12;
    unsigned char resident=0;
    if(__linux_syscall(27,(long)address,4096,(long)&resident,0,0,0)!=-12)return 13;
    for(int i=0;i<140;i++){
        address=4096;if(allocate(&address))return 14;
        if(i&1){if(munmap((void *)(uintptr_t)address,0x40000))return 15;}
        else if(mach_vm_deallocate(mach_task_self_,address,0x40000))return 16;
        state=0x1234;
        if(mach_vm_purgable_control(mach_task_self_,address,1,&state)!=46||state!=0x1234)return 17;
    }
    address=4096;if(allocate(&address))return 24;
    p=(void *)(uintptr_t)address;p[0]=0x69;
    if(mmap((void *)(uintptr_t)address,0x40000,3,0x12,-1,0)!=(void *)-1)return 25;
    state=0x1234;
    if(mach_vm_purgable_control(mach_task_self_,address,1,&state)||state||p[0]!=0x69)return 26;
    if(mmap((void *)(uintptr_t)address,0x40000,3,0x1012,-1,0)!=(void *)(uintptr_t)address)return 27;
    state=0x1234;
    if(mach_vm_purgable_control(mach_task_self_,address,1,&state)!=46||state!=0x1234||p[0])return 28;
    if(munmap((void *)(uintptr_t)address,0x40000))return 29;
    for(int mode=0;mode<5;mode++){
        /* v40: a named entry is a real object now, so the unsupported-object
         * case uses a valid non-entry port (the task port). */
        address=4096;
        result=mach_vm_map(mode==0?0:mach_task_self_,&address,0x40000,mode==4?4095:0,
            0x4e000003,mode==1?mach_task_self_:0,0,mode==2,3,mode==3?5:7,2);
        if(result!=46||address!=4096)return 18;
    }
    address=4096;
    int bogus=mach_vm_map(mach_task_self_,&address,0x40000,0,0x4e000003,42,0,0,3,7,2);
    printf("bogus_object_name42 result=%#x address_unchanged=%d\n",bogus,address==4096);fflush(0);
    if(!bogus||address!=4096)return 31;
    if(allocate((uint64_t *)8)!=1)return 19;
    /* A read-only but readable output forces allocation then copyout rollback. */
    long readonly=__linux_syscall(9,0,4096,3,0x22,-1,0);
    if(readonly<0)return 20;
    *(uint64_t *)(uintptr_t)readonly=4096;
    if(__linux_syscall(10,readonly,4096,1,0,0,0))return 21;
    if(allocate((uint64_t *)(uintptr_t)readonly)!=1)return 22;
    if(__linux_syscall(11,readonly,4096,0,0,0,0))return 23;
    printf("zero_fill_actual=1 nonvolatile_contents_preserved=1 state_change46_unchanged=1 fork_mapping_absent=1 parent_contents_intact=1 deallocate_unmapped=1 munmap_registry_retired=1 lifecycle140=1 failed_fixed_map_state_preserved=1 successful_fixed_map_state_retired=1 unsupported_tuple46_unchanged=1 invalid_pointer1=1 readonly_copyout_rollback=1\n");
    return 0;
}
