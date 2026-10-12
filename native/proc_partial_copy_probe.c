/* Public PROC_PIDUNIQIDENTIFIERINFO copyout across a real protection boundary.
 * Complement each expected byte so copied bytes can be counted exactly. */
#include <stdint.h>
#include <stddef.h>
extern int proc_pidinfo(int,int,uint64_t,void *,int),getpid(void),getpagesize(void);
extern int *__error(void),printf(const char *,...),fflush(void *);
extern void *mmap(void *,size_t,int,int,int,long long);
extern int mprotect(void *,size_t,int),munmap(void *,size_t);
struct unique_info {uint8_t uuid[16];uint64_t unique,parent;int32_t version;uint32_t reserve2;uint64_t reserve3,reserve4;};
_Static_assert(sizeof(struct unique_info)==56,"public unique-info ABI");
int main(void)
{
    struct unique_info control={0};
    *__error()=0;
    int valid=proc_pidinfo(getpid(),17,1,&control,sizeof(control)),valid_errno=*__error();
    printf("valid_buffer_return=%d errno=%d unique=%llu generation=%u\n",valid,valid_errno,(unsigned long long)control.unique,(uint32_t)control.version);fflush(0);
    if(valid!=56||valid_errno||!control.unique||!control.version)return 1;
    int page=getpagesize();if(page<56)return 2;
    unsigned char *mapping=mmap(0,(size_t)page*2,3,0x1002,-1,0);
    if(mapping==(void *)(intptr_t)-1)return 3;
    unsigned char *output=mapping+page-28,*expected=(void *)&control;
    for(unsigned i=0;i<56;i++)output[i]=(unsigned char)(expected[i]^0xff);
    if(mprotect(mapping+page,(size_t)page,0))return 4;
    *__error()=0;
    int result=proc_pidinfo(getpid(),17,1,output,56),error=*__error();
    unsigned prefix=0;
    for(unsigned i=0;i<28;i++)if(output[i]==expected[i])prefix++;
    if(mprotect(mapping+page,(size_t)page,3))return 5;
    unsigned copied=0,unmodified=0,other=0;
    for(unsigned i=0;i<56;i++){
        if(output[i]==expected[i])copied++;
        else if(output[i]==(unsigned char)(expected[i]^0xff))unmodified++;
        else other++;
    }
    int cleaned=munmap(mapping,(size_t)page*2)==0;
    printf("cross_page_requested=56 writable_prefix=28 inaccessible_suffix=28 public_return=%d errno=%d actual_bytes_matching_control=%u writable_prefix_copied=%u untouched_bytes=%u unexpected_bytes=%u protection_restored=1 mapping_cleanup=%d\n",result,error,copied,prefix,unmodified,other,cleaned);fflush(0);
    if(!cleaned||other)return 6;
    if(result!=0||error!=14)return 10;
    printf("cross_page_copyout_reports_EFAULT=1 valid_control_size56=1\n");return 0;
}
