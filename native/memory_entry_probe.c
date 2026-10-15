/* The public failure gate recreates logd's deleted private file mapping.
 * A negative result must leave both caller state and real backing untouched. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...),fflush(void *),mkstemp(char *),close(int),unlink(const char *);
extern long write(int,const void *,size_t);
extern void *malloc(size_t),*mmap(void *,size_t,int,int,int,long);
extern void free(void *);
extern int munmap(void *,size_t);
extern uint32_t mach_task_self_;
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_destroy(uint32_t,uint32_t);
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
#ifdef XSIM_SIMULATOR
static int original_libc(void) {
 struct image_info image={0};static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
 if(!dladdr((const void *)printf,&image))return 0;
 const unsigned char *header=image.base,*cursor=header+32;
 if(*(const uint32_t *)header!=0xfeedfacfU)return 0;
 for(uint32_t i=0;i<*(const uint32_t *)(header+16);i++) {
  uint32_t kind=*(const uint32_t *)cursor,size=*(const uint32_t *)(cursor+4);
  if(size<8)return 0;
  if(kind==0x1b){for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])return 0;return 1;}
  cursor+=size;
 }
 return 0;
}
#endif
int main(void) {
#ifdef XSIM_SIMULATOR
 if(!original_libc())return 90;
#endif
 const size_t bytes=56216;unsigned char *pattern=malloc(bytes);if(!pattern)return 1;
 for(size_t i=0;i<bytes;i++)pattern[i]=(unsigned char)(i*17+31);
 char path[]="/private/tmp/xsim-memory-entry-XXXXXX";int fd=mkstemp(path);if(fd<0)return 2;
 if(unlink(path)||write(fd,pattern,bytes)!=(long)bytes)return 3;
 unsigned char *mapping=mmap(0,bytes,1,2,fd,0);if(mapping==(void *)-1||close(fd))return 4;
 uint64_t size=bytes;uint32_t entry=0xfedcba98;
 int result=mach_make_memory_entry_64(mach_task_self_,&size,(uintptr_t)mapping,0x400001,&entry,0);
 printf("actual_make_entry result=%d size=%llu entry=%u mapping=%p deleted_private_file=1\n",result,(unsigned long long)size,entry,(void *)mapping);fflush(0);
 /* MIG error replies omit out parameters. Verify public caller sentinels. */
 if(result!=46||size!=bytes||entry!=0xfedcba98)return 5;
 for(int anywhere=0;anywhere<2;anywhere++) {
  uint64_t address=anywhere?0:(uintptr_t)mapping,original=address;
  result=mach_vm_map(mach_task_self_,&address,4096,0,anywhere,0,0,0,3,3,1);
  printf("actual_vm_map result=%d anywhere=%d address=%llx unchanged=%d\n",result,anywhere,(unsigned long long)address,address==original);fflush(0);
  if(result!=46||address!=original)return 6;
 }
 for(size_t i=0;i<bytes;i++)if(mapping[i]!=pattern[i])return 7;
 uint32_t port=0;int allocated=mach_port_allocate(mach_task_self_,1,&port);
 int destroyed=allocated?allocated:mach_port_destroy(mach_task_self_,port);
 printf("actual_followup_rpc allocate=%d destroy=%d port=%u mapping_bytes_unchanged=%lu\n",allocated,destroyed,port,(unsigned long)bytes);fflush(0);
 if(allocated||destroyed||!port)return 8;
 if(munmap(mapping,bytes))return 9;free(pattern);return 0;
}
