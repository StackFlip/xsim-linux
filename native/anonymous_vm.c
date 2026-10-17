/* Self-task anonymous mappings for the observed firehose allocation.
 * XNU xnu-12377.1.9 vm_map.c:3322-3383 gives each purgeable allocation its
 * own initially NONVOLATILE object. Only that initial state is implemented;
 * state changes require a reclamation backend and return NOT_SUPPORTED.
 * VM_INHERIT_NONE is backed by actual Linux MADV_DONTFORK, never ignored.
 * v40: the pages belong to an actual Linux memory file (memfd) mapped
 * shared, so a later MAP_MEM_VM_SHARE named entry (vm_memory_entry.c:742-751)
 * can share those very pages with another task instead of copying them. The
 * descriptor is closed right after mapping; the mapping keeps the file alive.
 * A named entry is mapped by the server into this task's address space; the
 * adapter applies the requested VM_INHERIT_NONE itself with MADV_DONTFORK.
 */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
extern long __linux_syscall(long,long,long,long,long,long,long);
extern uint32_t mach_task_self_;
extern int xsim_original_mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int xsim_original_mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern long xsim_original_sys_fork(void),xsim_original_sys_mmap(void *,size_t,int,int,int,int64_t);
extern long xsim_original_sys_munmap(void *,size_t);
enum { K_INVALID_ADDRESS=1,K_RESOURCE_SHORTAGE=6,K_NOT_SUPPORTED=46 };
enum { SYS_CLOSE=3,SYS_MMAP=9,SYS_MPROTECT=10,SYS_MUNMAP=11,SYS_MADVISE=28,SYS_GETPID=39,
       SYS_FTRUNCATE=77,SYS_MEMFD_CREATE=319,MFD_CLOEXEC=1,MAP_SHARED=1,MADV_DONTFORK=10,
       VM_INHERIT_SHARE=0,VM_INHERIT_COPY=1,VM_INHERIT_NONE=2 };
enum { PAGE=4096,COUNT=128 };
struct object { uint64_t address,size;int pid,purgeable; };
struct iovec { void *base;size_t size; };
static struct object objects[COUNT];
/* A fork child inherits this word but has a different real Linux PID. It
 * can clear a copied parent lock without waiting for a nonexistent thread.
 * The DONTFORK mappings themselves are absent from that child.
 */
static atomic_uint lock_pid;
static unsigned int lock(void)
{
    unsigned int pid=(unsigned int)__linux_syscall(39,0,0,0,0,0,0);
    for(;;){
        unsigned int owner=0;
        if(atomic_compare_exchange_weak_explicit(&lock_pid,&owner,pid,
                    memory_order_acquire,memory_order_relaxed))break;
        if(owner!=pid)atomic_compare_exchange_strong_explicit(&lock_pid,&owner,0,
                    memory_order_relaxed,memory_order_relaxed);
    }
    for(int i=0;i<COUNT;i++)if(objects[i].pid!=(int)pid)objects[i]=(struct object){0};
    return pid;
}
static void unlock(void){atomic_store_explicit(&lock_pid,0,memory_order_release);}
static int copy_memory(void *local,uint64_t remote,size_t size,int write)
{
    struct iovec here={local,size},there={(void *)(uintptr_t)remote,size};
    long pid=__linux_syscall(39,0,0,0,0,0,0);
    return __linux_syscall(write?311:310,pid,(long)&here,1,(long)&there,1,0)==(long)size;
}
static int overlaps(uint64_t a,uint64_t size,const struct object *o)
{
    return o->size&&a<o->address+o->size&&o->address<a+size;
}
static void forget(uint64_t address,uint64_t size)
{
    if(size>UINT64_MAX-address)size=UINT64_MAX-address;
    for(int i=0;i<COUNT;i++)if(overlaps(address,size,&objects[i]))objects[i]=(struct object){0};
}
int xsim_mach_vm_map(uint32_t task,uint64_t *address,uint64_t size,uint64_t mask,
    int flags,uint32_t object,uint64_t offset,int copy,int current,int maximum,int inheritance)
{
    /* Other operations retain the checked existing implementation. The new
     * path accepts only a tuple whose whole mapping policy has a backend.
     * max=ALL imposes no extra restriction on later protection changes.
     */
    if(task!=mach_task_self_)return K_NOT_SUPPORTED;
    if(object){
        /* A named entry is mapped by the server (vm_map.c:4182-4199 checks)
         * as an actual Linux shared mapping, which fork children inherit:
         * VM_INHERIT_SHARE. NONE is applied here with MADV_DONTFORK under the
         * same fork lock; COPY has no backend and stays unsupported.
         */
        if(copy||(inheritance!=VM_INHERIT_SHARE&&inheritance!=VM_INHERIT_NONE))return K_NOT_SUPPORTED;
        if(!size||size>INT64_MAX-PAGE)return K_NOT_SUPPORTED;
        uint64_t rounded=(size+PAGE-1)&~(uint64_t)(PAGE-1),mapped=0;
        lock();
        int result=xsim_original_mach_vm_map(task,address,size,mask,flags,object,offset,copy,current,maximum,VM_INHERIT_SHARE);
        if(result){unlock();return result;}
        if(!copy_memory(&mapped,(uintptr_t)address,sizeof(mapped),0)){unlock();return K_INVALID_ADDRESS;}
        if(inheritance==VM_INHERIT_NONE&&__linux_syscall(SYS_MADVISE,(long)mapped,(long)rounded,MADV_DONTFORK,0,0,0)){
            __linux_syscall(SYS_MUNMAP,(long)mapped,(long)rounded,0,0,0,0);unlock();return K_NOT_SUPPORTED;
        }
        forget(mapped,rounded);
        unlock();return 0;
    }
    if(offset||copy)return K_NOT_SUPPORTED;
    if(inheritance!=2){
        return xsim_original_mach_vm_map(task,address,size,mask,flags,object,offset,copy,current,maximum,inheritance);
    }
    if(mask||maximum!=7||current<0||(current&~7)||
       ((uint32_t)flags&~0xff000003U)||!(flags&1)||!size||size>INT64_MAX-PAGE)return K_NOT_SUPPORTED;
    uint64_t hint=0;
    if(!copy_memory(&hint,(uintptr_t)address,sizeof(hint),0))return K_INVALID_ADDRESS;
    uint64_t rounded=(size+PAGE-1)&~(uint64_t)(PAGE-1);
    unsigned int pid=lock();int slot=-1;
    for(int i=0;i<COUNT;i++)if(!objects[i].size){slot=i;break;}
    if(slot<0){unlock();return K_RESOURCE_SHORTAGE;}
    /* Zero-filled pages of a fresh anonymous memory file, mapped shared. */
    long fd=__linux_syscall(SYS_MEMFD_CREATE,(long)"xsim-anonymous",MFD_CLOEXEC,0,0,0,0);
    if(fd<0){unlock();return K_RESOURCE_SHORTAGE;}
    if(__linux_syscall(SYS_FTRUNCATE,fd,(long)rounded,0,0,0,0)){
        __linux_syscall(SYS_CLOSE,fd,0,0,0,0,0);unlock();return K_RESOURCE_SHORTAGE;
    }
    long allocated=__linux_syscall(SYS_MMAP,(long)(hint&~(uint64_t)(PAGE-1)),(long)rounded,current,MAP_SHARED,fd,0);
    __linux_syscall(SYS_CLOSE,fd,0,0,0,0,0);
    if(allocated<0&&allocated>=-4095){unlock();return K_RESOURCE_SHORTAGE;}
    if(__linux_syscall(SYS_MADVISE,allocated,(long)rounded,MADV_DONTFORK,0,0,0)){
        __linux_syscall(SYS_MUNMAP,allocated,(long)rounded,0,0,0,0);unlock();return K_NOT_SUPPORTED;
    }
    uint64_t result=(uint64_t)allocated;
    if(!copy_memory(&result,(uintptr_t)address,sizeof(result),1)){
        __linux_syscall(SYS_MUNMAP,allocated,(long)rounded,0,0,0,0);unlock();return K_INVALID_ADDRESS;
    }
    /* A new actual mapping can reuse a range that a raw unmap removed. */
    forget(result,rounded);
    objects[slot]=(struct object){result,rounded,(int)pid,(flags&2)!=0};
    unlock();return 0;
}
int xsim_mach_vm_deallocate(uint32_t task,uint64_t address,uint64_t size)
{
    int (*call)(uint32_t,uint64_t,uint64_t)=xsim_original_mach_vm_deallocate;
    if(task!=mach_task_self_)return call(task,address,size);
    lock();
    for(int i=0;i<COUNT;i++)if(overlaps(address,size,&objects[i])){
        if(address!=objects[i].address||size>UINT64_MAX-(PAGE-1)||
           ((size+PAGE-1)&~(uint64_t)(PAGE-1))!=objects[i].size){unlock();return K_NOT_SUPPORTED;}
        long result=__linux_syscall(11,(long)address,(long)objects[i].size,0,0,0,0);
        if(!result)objects[i]=(struct object){0};
        unlock();return result?K_INVALID_ADDRESS:0;
    }
    unlock();return call(task,address,size);
}
long xsim_sys_munmap(void *address,size_t size)
{
    lock();long result=xsim_original_sys_munmap(address,size);
    if(!result&&size)forget((uintptr_t)address,size);
    unlock();return result;
}
long xsim_sys_mmap(void *address,size_t size,int protection,int flags,int fd,int64_t offset)
{
    lock();long result=xsim_original_sys_mmap(address,size,protection,flags,fd,offset);
    /* In particular, a successful MAP_FIXED replacement is a new object.
     * Failed replacements retain the existing mapping and its state record.
     */
    if(result>=0&&size)forget((uintptr_t)result,size);
    unlock();return result;
}
long xsim_sys_fork(void)
{
    /* This is the actual checked fork entry, also used by vfork and spawn.
     * Fork cannot snapshot the interval between mmap and MADV_DONTFORK.
     * Child-side helpers may reacquire the copied lock using the new PID.
     */
    lock();long result=xsim_original_sys_fork();unlock();return result;
}
int xsim_mach_vm_purgable_control(uint32_t task,uint64_t address,int control,int *state)
{
    /* No unsupported operation reaches the legacy aborting server stub. */
    if(task!=mach_task_self_||control!=1)return K_NOT_SUPPORTED;
    lock();int found=0;
    for(int i=0;i<COUNT;i++)if(objects[i].purgeable&&objects[i].size&&
        objects[i].address<=address&&address<objects[i].address+objects[i].size){found=1;break;}
    if(!found){unlock();return K_NOT_SUPPORTED;}
    int actual=0;
    int result=copy_memory(&actual,(uintptr_t)state,sizeof(actual),1)?0:K_INVALID_ADDRESS;
    unlock();return result;
}
