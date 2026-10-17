/* Original logd calls fileport_makefd(MACH_PORT_NULL). Invalid names must
 * return a Darwin error rather than enter the obsolete Darling LKM trap. */
#include <stdint.h>
extern int fileport_makefd(uint32_t), printf(const char *,...), fflush(void *);
extern long syscall(int,...);
extern int *__error(void);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *);
extern int mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int mach_port_destroy(uint32_t,uint32_t);
static int check(uint32_t port, int expected)
{
    *__error()=247;
    int result=fileport_makefd(port), error=*__error();
    printf("fileport_makefd port=%u result=%d errno=%d expected=%d\n",port,result,error,expected);
    fflush(0);
    if(result!=-1||error!=expected)return 1;
    *__error()=247;
    long direct=syscall(431,port);
    error=*__error();
    printf("syscall431 port=%u result=%ld errno=%d expected=%d\n",port,direct,error,expected);
    fflush(0);
    return direct!=-1||error!=expected;
}
int main(void)
{
    printf("original_logd_fileport_makefd_null_begin=1\n");fflush(0);
    if(check(0,22)||check(UINT32_MAX,22)||check(1,45))return 1;
    uint32_t port=0,before=0,after=0;
    if(mach_port_allocate(mach_task_self_,1,&port)||
       mach_port_insert_right(mach_task_self_,port,port,20)||
       mach_port_type(mach_task_self_,port,&before))return 2;
    if(check(port,45)||mach_port_type(mach_task_self_,port,&after)||
       before!=after||(after&0x30000)!=0x30000)return 3;
    if(mach_port_destroy(mach_task_self_,port))return 4;
    printf("actual_non_fileport_right_preserved=1\n");
    printf("invalid_names_rejected=1 unsupported_conversion_preserved=1 descriptors_created=0\n");
    return 0;
}
