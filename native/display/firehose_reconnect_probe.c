/* Exercise Apple's reconnect metadata allocator, then the exact memory-entry
 * request made by libdispatch +0x29e41. This is a component diagnostic, not
 * backboardd or a replacement logging service. The private entry is called only
 * after checking its original image UUID and instruction bytes.
 */
#include <stdint.h>
#include <stddef.h>
#include "apple_image.h"
extern uint32_t mach_task_self_;
extern int printf(const char *, ...), fflush(void *);
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_port_deallocate(uint32_t,uint32_t);
extern long __linux_syscall(long,long,long,long,long,long,long);
extern void _os_log_impl(void *,void *,uint8_t,const char *,uint8_t *,uint32_t);

static void source_mapping(const char *label,uint64_t address)
{
    char bytes[65536];
    long fd=__linux_syscall(257,-100,(long)"/proc/self/maps",0,0,0,0);
    if(fd<0){printf("%s maps_open=%ld\n",label,fd);return;}
    size_t used=0;
    for(;;){
        long n=__linux_syscall(0,fd,(long)(bytes+used),sizeof(bytes)-used-1,0,0,0);
        if(n<=0)break;
        used+=(size_t)n;bytes[used]=0;
        char *p=bytes,*line=p;
        for(;*p;p++)if(*p=='\n'){
            *p=0;char *q=line;uint64_t lo=0,hi=0;
            for(;(*q>='0'&&*q<='9')||(*q>='a'&&*q<='f');q++)
                lo=lo*16+(*q<='9'?*q-'0':*q-'a'+10);
            if(*q=='-')q++;
            for(;(*q>='0'&&*q<='9')||(*q>='a'&&*q<='f');q++)
                hi=hi*16+(*q<='9'?*q-'0':*q-'a'+10);
            if(lo<=address&&address<hi){
                printf("%s source_map=%s\n",label,line);
                __linux_syscall(3,fd,0,0,0,0,0);return;
            }
            line=p+1;
        }
        used=(size_t)(p-line);
        for(size_t i=0;i<used;i++)bytes[i]=line[i];
        if(used==sizeof(bytes)-1)break;
    }
    __linux_syscall(3,fd,0,0,0,0,0);
    printf("%s source_map=not-found\n",label);
}

int main(void)
{
    struct xsim_dl_info info={0};
    if(!xsim_apple_image_uuid(_os_log_impl,"411712bb8b373dde87967cb3339575e9")||
        !dladdr(_os_log_impl,&info))return 10;
    const unsigned char *entry=(const unsigned char *)info.base+0x79fe;
    const unsigned char prologue[]={0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53};
    for(size_t i=0;i<sizeof(prologue);i++)if(entry[i]!=prologue[i])return 11;
    printf("original_libtrace=%s base=%p reconnect_entry=%p uuid_verified=1 prologue_verified=1 linux_pid=%ld\n",
        info.path,info.base,entry,__linux_syscall(39,0,0,0,0,0,0));fflush(0);

    uint64_t first=0x1000,first_size=0x40000;
    uint32_t first_port=0;
    int first_map=mach_vm_map(mach_task_self_,&first,first_size,0,0x4e000003,0,0,0,3,7,2);
    int first_share=first_map?-1:mach_make_memory_entry_64(mach_task_self_,&first_size,first,0x400001,&first_port,0);
    printf("initial_firehose_control map=%d make_entry=%d address=%#llx size=%#llx port=%u\n",
        first_map,first_share,(unsigned long long)first,(unsigned long long)first_size,first_port);
    if(!first_map)source_mapping("initial_firehose_control",first);
    int first_release=first_port?mach_port_deallocate(mach_task_self_,first_port):0;
    int first_unmap=first_map?0:mach_vm_deallocate(mach_task_self_,first,0x40000);
    printf("initial_firehose_cleanup release=%d deallocate=%d\n",first_release,first_unmap);fflush(0);
    if(first_map||first_share||!first_port||first_release||first_unmap)return 12;

    uint64_t metadata=0,size=0;
    int (*original_reconnect_info)(uint64_t *,uint64_t *)=(void *)entry;
    int allocated=original_reconnect_info(&metadata,&size);
    printf("original_reconnect_info result=%d source=%#llx size=%#llx\n",allocated,
        (unsigned long long)metadata,(unsigned long long)size);fflush(0);
    if(allocated||!metadata||!size)return 13;
    source_mapping("reconnect_metadata",metadata);
    uint64_t requested=size;uint32_t port=0;
    int shared=mach_make_memory_entry_64(mach_task_self_,&size,metadata,0x400001,&port,0);
    printf("reconnect_metadata_make_entry result=%d target=%u size_before=%#llx size_after=%#llx permission=0x400001 parent=0 port=%u\n",
        shared,mach_task_self_,(unsigned long long)requested,(unsigned long long)size,port);
    int released=port?mach_port_deallocate(mach_task_self_,port):0;
    int unmapped=mach_vm_deallocate(mach_task_self_,metadata,requested);
    printf("reconnect_metadata_cleanup release=%d deallocate=%d\n",released,unmapped);fflush(0);
    if(released||unmapped)return 14;
    return shared;
}
