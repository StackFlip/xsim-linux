/* The original logd allocation has maximum READ|WRITE rather than ALL.
 * Check that Linux itself refuses EXEC, including after a real entry handoff. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t),mach_port_deallocate(uint32_t,uint32_t);
extern int mprotect(void *,size_t,int),printf(const char *,...),fflush(void *),fork(void),waitpid(int,int *,int),*__error(void);
extern void _exit(int);
extern long __linux_syscall(long,long,long,long,long,long,long);
enum { SIZE=0x40000,PAGE=4096 };
static int count_shm_maps(void)
{
 static char bytes[0x10000];
 long fd=__linux_syscall(257,-100,(long)"/proc/self/maps",0,0,0,0);
 if(fd<0)return -1;
 int count=0;long used;
 while((used=__linux_syscall(0,fd,(long)bytes,sizeof(bytes),0,0,0))>0)
  for(long i=0;i+9<=used;i++){
   const char name[]="/dev/shm/";int equal=1;
   for(int j=0;j<9;j++)if(bytes[i+j]!=name[j])equal=0;
   count+=equal;
  }
 __linux_syscall(3,fd,0,0,0,0,0);return used<0?-1:count;
}
int main(void)
{
 uint64_t filesystem[16]={0};
 long stat=__linux_syscall(137,(long)"/dev/shm",(long)filesystem,0,0,0,0);
 printf("linux_backing_mount statfs=%ld type=0x%llx flags=0x%llx noexec=%d\n",stat,(unsigned long long)filesystem[0],(unsigned long long)filesystem[10],!!(filesystem[10]&8));fflush(0);
 if(stat||!(filesystem[10]&8))return 15;
 int original_maps=count_shm_maps();
 long protected_slot=__linux_syscall(9,0,PAGE,3,0x22,-1,0);
 if(original_maps<0||protected_slot<0)return 16;
 *(uint64_t *)(uintptr_t)protected_slot=0;
 if(__linux_syscall(10,protected_slot,PAGE,1,0,0,0))return 17;
 for(int i=0;i<140;i++)if(mach_vm_map(mach_task_self_,(void *)(uintptr_t)protected_slot,SIZE,0,0x4e000001,0,0,0,3,3,2)!=1)return 18;
 int rollback_maps=count_shm_maps();
 if(rollback_maps!=original_maps||__linux_syscall(11,protected_slot,PAGE,0,0,0,0))return 19;
 printf("readonly_copyout_failure1=140 actual_shm_mapping_count_before=%d after=%d\n",original_maps,rollback_maps);fflush(0);
 uint64_t before=0,after=0;__linux_syscall(14,2,0,(long)&before,8,0,0);
 uint64_t source=0;*__error()=247;
 int result=mach_vm_map(mach_task_self_,&source,SIZE,0,0x4e000001,0,0,0,3,3,2);
 printf("original_logd_maximum_rw result=%d address=0x%llx errno=%d\n",result,(unsigned long long)source,*__error());fflush(0);
 if(result||!source||source%PAGE||*__error()!=247)return 1;
 volatile unsigned char *p=(void *)(uintptr_t)source;
 for(size_t i=0;i<SIZE;i++)if(p[i])return 2;
 p[0]=0x53;p[SIZE-1]=0xa1;
 long raw=__linux_syscall(10,(long)source,SIZE,7,0,0,0);
 int pub=mprotect((void *)(uintptr_t)source,SIZE,7),error=*__error();
 if(raw!=-13||pub!=-1||error!=13)return 3;
 if(mprotect((void *)(uintptr_t)source,SIZE,1)||mprotect((void *)(uintptr_t)source,SIZE,3))return 4;
 int child=fork();if(child<0)return 5;
 if(!child){unsigned char resident=0;_exit(__linux_syscall(27,(long)source,PAGE,(long)&resident,0,0,0)==-12?0:6);}
 int status=0;if(waitpid(child,&status,0)!=child||status)return 7;
 uint64_t size=SIZE,alias=0;uint32_t entry=0;
 if(mach_make_memory_entry_64(mach_task_self_,&size,source,0x400001,&entry,0)||size!=SIZE||!entry)return 8;
 if(mach_vm_map(mach_task_self_,&alias,SIZE,0,1,entry,0,0,1,1,2))return 9;
 volatile const unsigned char *q=(void *)(uintptr_t)alias;
 p[1]=0x99;if(q[0]!=0x53||q[1]!=0x99||q[SIZE-1]!=0xa1)return 10;
 long alias_exec=__linux_syscall(10,(long)alias,SIZE,5,0,0,0);
 long alias_write=__linux_syscall(10,(long)alias,SIZE,3,0,0,0);
 if(alias_exec!=-13||alias_write!=-13)return 11;
 if(mach_vm_deallocate(mach_task_self_,source,SIZE)||mach_port_deallocate(mach_task_self_,entry))return 12;
 if(q[0]!=0x53||q[1]!=0x99||q[SIZE-1]!=0xa1)return 13;
 if(mach_vm_deallocate(mach_task_self_,alias,SIZE))return 14;
 __linux_syscall(14,2,0,(long)&after,8,0,0);
 printf("zero_fill_actual=1 linux_execute_denied=%ld darwin_execute=%d errno=%d read_then_rw=1 fork_mapping_absent=1 named_entry_live_sharing=1 alias_linux_execute_denied=%ld alias_linux_write_denied=%ld source_and_port_released_before_read=1 signal_mask_preserved=%d\n",raw,pub,error,alias_exec,alias_write,before==after);fflush(0);
 return before!=after;
}
