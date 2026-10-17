/* Original logd's tolerated make-entry tuple, with a private-dirty control.
 * A successful SHARE must name the private pages, not the clean file.
 * Returning 46 is recorded as unsupported, never as a backend success.
 */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t),mach_port_deallocate(uint32_t,uint32_t);
extern int mkstemp(char *),unlink(const char *),ftruncate(int,long),close(int);
extern int mprotect(void *,size_t,int),munmap(void *,size_t);
extern void *mmap(void *,size_t,int,int,int,long);
extern int printf(const char *,...),fflush(void *);
enum { REQUEST=56216, ROUNDED=57344 };
static int exercise(int dirty)
{
    char path[]="/private/tmp/xsim-plist-cache-XXXXXX";
    int fd=mkstemp(path);
    if(fd<0||ftruncate(fd,ROUNDED))return 1;
    unsigned char *file=mmap(0,ROUNDED,3,1,fd,0);
    unsigned char *source=mmap(0,ROUNDED,3,2,fd,0);
    if(file==(void *)-1||source==(void *)-1||unlink(path))return 2;
    file[0]=0x22;file[REQUEST-1]=0x44;
    if(dirty){source[0]=0x33;source[REQUEST-1]=0x55;}
    if(mprotect(source,ROUNDED,1))return 3;
    uint64_t size=REQUEST;uint32_t entry=0;
    int result=mach_make_memory_entry_64(mach_task_self_,&size,(uintptr_t)source,0x400001,&entry,0);
    printf("file_private_make_entry dirty=%d task=%u size_in=%d permission=0x400001 parent=0 source=%p result=%d size_out=%llu entry=%u file_first=%u source_first=%u\n",
        dirty,mach_task_self_,REQUEST,source,result,(unsigned long long)size,entry,file[0],source[0]);
    int success=0;
    if(result==0){
        if(!entry||size!=ROUNDED)return 4;
        uint64_t alias=0;
        if(mach_vm_map(mach_task_self_,&alias,ROUNDED,0,1,entry,0,0,1,1,2))return 5;
        volatile const unsigned char *view=(void *)(uintptr_t)alias;
        if(view[0]!=source[0]||view[REQUEST-1]!=source[REQUEST-1])return 6;
        /* XNU SHARE retains the source object even after a protection change. */
        if(mprotect(source,ROUNDED,3))return 7;
        source[0]=0x66;source[REQUEST-1]=0x77;
        if(view[0]!=0x66||view[REQUEST-1]!=0x77||file[0]!=0x22||file[REQUEST-1]!=0x44)return 8;
        if(mach_port_deallocate(mach_task_self_,entry)||munmap(source,ROUNDED))return 9;
        source=0;
        if(view[0]!=0x66||view[REQUEST-1]!=0x77||mach_vm_deallocate(mach_task_self_,alias,ROUNDED))return 10;
        success=1;
    }else if(result!=46||entry||size!=REQUEST)return 11;
    if((source&&munmap(source,ROUNDED))||munmap(file,ROUNDED)||close(fd))return 12;
    printf("file_private_result dirty=%d backend_success=%d truthful_unsupported=%d cleanup=1\n",dirty,success,result==46);
    fflush(0);return 0;
}
int main(void)
{
    int result=exercise(0);return result?result:exercise(1);
}
