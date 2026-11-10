#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/syscall.h>
#include "remap-tree.h"
typedef int kern_return_t;
typedef int vm_prot_t;
typedef int vm_inherit_t;
typedef int boolean_t;
typedef int dtape_memory_flags_t;
typedef uint64_t mach_vm_offset_t, mach_vm_size_t, vm_map_address_t;
enum {KERN_SUCCESS=0,KERN_INVALID_ADDRESS=1,KERN_PROTECTION_FAILURE=2,KERN_NO_SPACE=3,
 KERN_INVALID_ARGUMENT=4,KERN_FAILURE=5,KERN_RESOURCE_SHORTAGE=6,KERN_NOT_SUPPORTED=46};
enum {VM_FLAGS_FIXED=0,VM_FLAGS_ANYWHERE=1,VM_FLAGS_OVERWRITE=0x4000,
 VM_FLAGS_RETURN_DATA_ADDR=0x100000,VM_FLAGS_ALIAS_MASK=0xff000000};
enum {VM_PROT_NONE=0,VM_PROT_READ=1,VM_PROT_WRITE=2,VM_PROT_EXECUTE=4,VM_PROT_ALL=7};
enum {VM_INHERIT_SHARE=0,VM_INHERIT_COPY=1,VM_INHERIT_NONE=2,TRUE=1,FALSE=0};
enum {dtape_memory_flag_fixed=1,dtape_memory_flag_overwrite=2,dtape_memory_flag_none=0};
enum {dtape_memory_protection_read=1,dtape_memory_protection_write=2,dtape_memory_protection_execute=4};
#define mach_vm_round_page(a) (((a)+4095)&~4095ULL)
#define mach_vm_trunc_page(a) ((a)&~4095ULL)
typedef struct {int refcount,memfd; uint64_t size;} dtape_map_shared_descriptor_t;
typedef struct dtape_map_shared_entry {
 RB_ENTRY(dtape_map_shared_entry) link;
 uint64_t address,size,page_offset;
 dtape_map_shared_descriptor_t *descriptor;
} dtape_map_shared_entry_t;
RB_HEAD(dtape_map_shared_entry_head,dtape_map_shared_entry);
struct task {void *context;};
typedef struct map {
 struct dtape_map_shared_entry_head shared_entries;
 int shared_entry_lock;
 uint64_t max_offset;
 struct task *dtape_task;
} *vm_map_t,dtape_map_t;
typedef struct {uint64_t start_address,page_count,map_offset;int protection;bool shared;} dtape_memory_region_info_t;
typedef struct {void *data;uint64_t size;} *vm_map_copy_t;
static void os_ref_init(int *p,void *unused) {*p=1;}
static void os_ref_retain(int *p) {++*p;}
static int os_ref_release(int *p) {return --*p;}
#define dtape_mutex_lock(p) ((void)0)
#define dtape_mutex_unlock(p) ((void)0)
#define dtape_named_vm_lock(p) ((void)0)
#define dtape_named_vm_unlock(p) ((void)0)
#define dtape_named_overlap(m,a,n) 0
#define dtape_stub_safe(s) ((void)0)
#define dtape_stub_unsafe(s) abort()
#define dtape_log_error(s) ((void)0)
static int region(void *ctx,uintptr_t a,dtape_memory_region_info_t *r) {
 FILE *f=fopen("/proc/self/maps","r");assert(f);char line[1024],perms[5];unsigned long start,end,offset;
 while(fgets(line,sizeof(line),f)) if(sscanf(line,"%lx-%lx %4s %lx",&start,&end,perms,&offset)==4&&start<=a&&a<end) {
  *r=(dtape_memory_region_info_t){start,(end-start)/4096,offset,
   (perms[0]=='r'?1:0)|(perms[1]=='w'?2:0)|(perms[2]=='x'?4:0),perms[3]=='s'};
  fclose(f);return 1;
 }
 fclose(f);return 0;
}
static uint64_t dtape_byte_count_to_page_count_round_up(uint64_t n) {return (n+4095)/4096;}
static uint64_t dtape_byte_count_to_page_count_round_down(uint64_t n) {return n/4096;}
static uintptr_t map_file(void *ctx,int fd,size_t pages,int prot,uintptr_t hint,size_t off,int flags) {
 void *p=mmap((void*)hint,pages*4096,prot,MAP_SHARED|((flags&1)?((flags&2)?MAP_FIXED:MAP_FIXED_NOREPLACE):0),fd,off*4096);
 return p==MAP_FAILED?0:(uintptr_t)p;
}
static uintptr_t allocate(void *ctx,size_t pages,int prot,uintptr_t hint,int flags) {
 void *p=mmap((void*)hint,pages*4096,prot,MAP_PRIVATE|MAP_ANONYMOUS|((flags&1)?((flags&2)?MAP_FIXED:MAP_FIXED_NOREPLACE):0),-1,0);
 return p==MAP_FAILED?0:(uintptr_t)p;
}
static int release(void *ctx,uintptr_t a,size_t n) {return munmap((void*)a,n*4096);}
static kern_return_t copyinmap(vm_map_t m,uintptr_t a,void *b,size_t n) {memcpy(b,(void*)a,n);return 0;}
static int vm_map_copyin(vm_map_t m,uintptr_t a,uint64_t n,int destroy,vm_map_copy_t *out) {
 *out=malloc(sizeof(**out));(*out)->size=n;(*out)->data=malloc(n);memcpy((*out)->data,(void*)a,n);return 0;
}
static void vm_map_copy_discard(vm_map_copy_t c) {free(c->data);free(c);}
static int vm_map_copy_overwrite(vm_map_t m,uintptr_t a,vm_map_copy_t c,uint64_t n,int x) {
 memcpy((void*)a,c->data,n);vm_map_copy_discard(c);return 0;
}
/* Added hooks exercise the exact target-side implementation. */
/* BACKEND */
#define __linux_syscall(n,a,b,c,d,e,f) syscall_raw(n,(long)(a),(long)(b),(long)(c),(long)(d),(long)(e),(long)(f))
static long syscall_raw(long n,long a,long b,long c,long d,long e,long f) {
 long result=syscall(n,a,b,c,d,e,f);return result==-1?-errno:result;
}
#include "native/remap_mmap.h"
static int remap_info(void *ctx,uintptr_t a,dtape_memory_region_info_t *r,int *max,int *inherit) {
 if(!region(ctx,a,r))return 1;
 FILE *f=fopen("/proc/self/smaps","r");assert(f);char line[1024];bool selected=false;unsigned long start,end;
 *max=0;*inherit=1;
 while(fgets(line,sizeof(line),f)) {
  if(sscanf(line,"%lx-%lx",&start,&end)==2)selected=start<=a&&a<end;
  if(selected&&!strncmp(line,"VmFlags:",8)) {
   *max=(strstr(line," mr ")?1:0)|(strstr(line," mw ")?2:0)|(strstr(line," me ")?4:0);
   if(strstr(line," sh "))*inherit=0;if(strstr(line," dc "))*inherit=2;
   fclose(f);return 0;
  }
 }
 fclose(f);return 46;
}
static int remap_file(void *ctx,int fd,size_t pages,int prot,uintptr_t hint,size_t off,int flags,int copy,int inherit,uintptr_t *out) {
 int linux_flags=MAP_SHARED|((flags&1)?((flags&2)?MAP_FIXED:MAP_FIXED_NOREPLACE):0);
 if(copy&&inherit!=VM_INHERIT_SHARE)prot|=XSIM_REMAP_COPY;if(inherit==2)prot|=XSIM_REMAP_NONE;
 long result=xsim_remap_mmap(hint,pages*4096,prot,linux_flags,fd,off*4096);
 if(result<0&&result>=-4095) {
  if(result==-EEXIST||result==-ENOMEM)return 3;
  if(result==-EACCES||result==-EPERM)return 2;
  if(result==-EINVAL)return 4;
  return 5;
 }
 *out=result;return 0;
}
static struct {
 int (*task_get_memory_region_info)(void*,uintptr_t,dtape_memory_region_info_t*);
 uintptr_t (*task_map_file)(void*,int,size_t,int,uintptr_t,size_t,int);
 uintptr_t (*task_allocate_pages)(void*,size_t,int,uintptr_t,int);
 int (*task_free_pages)(void*,uintptr_t,size_t);
 int (*task_remap_info)(void*,uintptr_t,dtape_memory_region_info_t*,int*,int*);
 int (*task_remap_file)(void*,int,size_t,int,uintptr_t,size_t,int,int,int,uintptr_t*);
} hooks,*dtape_hooks=&hooks;
/* HELPERS */
/* REMAP */
static struct task task;
static struct map map;
static unsigned char *reserve(size_t n) {void *p=mmap(NULL,n,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);assert(p!=MAP_FAILED);return p;}
static int remap(uint64_t *a,uint64_t n,unsigned char *src,int flags,int copy,int inherit,int *cur,int *max) {
 return mach_vm_remap_external(&map,a,n,0,flags,&map,(uintptr_t)src,copy,cur,max,inherit);
}
static void growth(void) {
 size_t mib=1024*1024;unsigned char *old=reserve(mib),*arena=reserve(4*mib);
 old[0]=13;old[mib-1]=17;arena[3*mib]=29;uint64_t target=(uintptr_t)arena;int cur=-1,max=-1;
 assert(remap(&target,mib,old,VM_FLAGS_OVERWRITE,0,VM_INHERIT_NONE,&cur,&max)==0);
 assert(target==(uintptr_t)arena);assert(cur==3&&max==7);
 assert(arena[0]==13&&arena[mib-1]==17&&arena[3*mib]==29);
 for(size_t i=mib-4096;i<mib+4096;i++)arena[i]=0x5a;
 arena[0x122008]=42;assert(arena[0x122008]==42&&old[mib-1]==0x5a);
 old[2]=31;assert(arena[2]==31);arena[3]=47;assert(old[3]==47);
 pid_t child=fork();assert(child>=0);
 if(!child){unsigned char v;_exit(mincore(arena,4096,&v)<0&&errno==ENOMEM?0:1);}
 int status;assert(waitpid(child,&status,0)==child&&status==0);
 puts("growth: fixed address, 4 MiB reservation tail, boundary write and bidirectional sharing pass");
}
static void modes(void);
static void errors(void);
int main(int argc,char **argv) {
 assert(argc==2);RB_INIT(&map.shared_entries);map.dtape_task=&task;map.max_offset=0x7ffffffff000;
 hooks.task_get_memory_region_info=region;hooks.task_map_file=map_file;
 hooks.task_allocate_pages=allocate;hooks.task_free_pages=release;
 hooks.task_remap_info=remap_info;hooks.task_remap_file=remap_file;
 if(!strcmp(argv[1],"growth"))growth();else if(!strcmp(argv[1],"modes"))modes();else errors();
 return 0;
}
static void check_inheritance(unsigned char *p,int inherit) {
 pid_t child=fork();assert(child>=0);
 if(!child) {
  unsigned char vector;
  if(inherit==VM_INHERIT_NONE)_exit(mincore(p,4096,&vector)==-1&&errno==ENOMEM?0:1);
  *p=81;_exit(0);
 }
 int status;assert(waitpid(child,&status,0)==child&&status==0);
}
static void modes(void) {
 unsigned char *source=reserve(8192);source[0]=17;source[4096]=23;
 uint64_t a=1;int cur,max;
 assert(remap(&a,8192,source,VM_FLAGS_ANYWHERE,0,VM_INHERIT_SHARE,&cur,&max)==0);
 assert(a!=(uintptr_t)source&&cur==3&&max==7);check_inheritance((void*)a,VM_INHERIT_SHARE);assert(source[0]==81);
 uint64_t b=0;assert(remap(&b,8192,source,VM_FLAGS_ANYWHERE,1,VM_INHERIT_COPY,&cur,&max)==0);
 ((unsigned char*)b)[0]=47;assert(source[0]==81);check_inheritance((void*)b,VM_INHERIT_COPY);assert(*(unsigned char*)b==47);
 uint64_t shared_copy=0;assert(remap(&shared_copy,8192,source,VM_FLAGS_ANYWHERE,1,VM_INHERIT_SHARE,&cur,&max)==0);
 check_inheritance((void*)shared_copy,VM_INHERIT_SHARE);assert(*(unsigned char*)shared_copy==81);
 *(unsigned char*)shared_copy=32;assert(source[0]==81);
 unsigned char *fixed=reserve(16384);fixed[8192]=51;uint64_t c=(uintptr_t)fixed;
 assert(remap(&c,8192,source,VM_FLAGS_OVERWRITE,1,VM_INHERIT_NONE,&cur,&max)==0);
 assert(c==(uintptr_t)fixed&&fixed[8192]==51);check_inheritance(fixed,VM_INHERIT_NONE);
 assert(mprotect(source,8192,PROT_READ)==0);uint64_t d=0;
 assert(remap(&d,8192,source,VM_FLAGS_ANYWHERE,1,VM_INHERIT_NONE,&cur,&max)==0&&cur==1&&max==7);
 dtape_memory_region_info_t info;assert(region(NULL,d,&info)&&info.protection==1);
 uint64_t e=0;assert(mach_vm_remap_external(&map,&e,32,0,VM_FLAGS_ANYWHERE|VM_FLAGS_RETURN_DATA_ADDR,&map,(uintptr_t)source+4090,1,&cur,&max,2)==0);
 assert((e&4095)==4090&&*(unsigned char*)(e+6)==23);
 puts("modes: anywhere, copy isolation, source protection, data address, NONE/SHARE/COPY fork inheritance pass");
}
static void errors(void) {
 unsigned char *source=reserve(16384),*target=reserve(16384);source[0]=33;target[0]=47;
 uint64_t a=(uintptr_t)target;int cur,max;
 assert(remap(&a,16384,source,VM_FLAGS_FIXED,0,2,&cur,&max)==KERN_NO_SPACE);
 assert(a==(uintptr_t)target&&target[0]==47);
 assert(remap(&a,0,source,0,0,2,&cur,&max)==4);
 assert(remap(&a,4096,source,0,0,8,&cur,&max)==4);
 assert(remap(&a,4096,source,0,0,1,&cur,&max)==46);
 assert(mach_vm_remap_external(NULL,&a,4096,0,0,&map,(uintptr_t)source,0,&cur,&max,2)==4);
 assert(mach_vm_remap_external(&map,&a,4096,8191,0,&map,(uintptr_t)source,0,&cur,&max,2)==((a&8191)?3:46));
 uint64_t alias=0;assert(remap(&alias,16384,source,1,0,0,&cur,&max)==0);
 unsigned char *other=reserve(4096);*other=91;uint64_t middle=alias+4096;
 assert(remap(&middle,4096,other,VM_FLAGS_OVERWRITE,0,2,&cur,&max)==0);
 assert(*(unsigned char*)middle==91&&*(unsigned char*)alias==33);
 source[8192]=62;assert(*(unsigned char*)(alias+8192)==62);
 uint64_t tail=0;assert(remap(&tail,4096,(void*)(alias+8192),1,0,0,&cur,&max)==0);
 *(unsigned char*)tail=72;assert(source[8192]==72);
 /* No-access source fails before changing target. */
 assert(mprotect(other,4096,PROT_NONE)==0);a=(uintptr_t)target;
 assert(remap(&a,4096,other,VM_FLAGS_OVERWRITE,0,2,&cur,&max)==46&&target[0]==47);
 puts("errors: collision, invalid tuple, mask, protection and partial-overwrite descriptor offsets pass");
}
