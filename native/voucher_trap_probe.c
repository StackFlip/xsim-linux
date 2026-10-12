/* Genuine MIG voucher allocation, stored data, error and send-right cleanup. */
#include <stdint.h>
extern uint32_t mach_host_self(void),mach_task_self_;
extern int _kernelrpc_host_create_mach_voucher(uint32_t,const void *,uint32_t,uint32_t *);
extern int mach_voucher_extract_attr_content(uint32_t,uint32_t,void *,uint32_t *);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
extern int printf(const char *,...),fflush(void *);
#ifdef XSIM_VOUCHER_TRAP_INSTALLED
extern int host_create_mach_voucher_trap(uint32_t,const void *,uint32_t,uint32_t *);
#define create host_create_mach_voucher_trap
#else
#define create _kernelrpc_host_create_mach_voucher
#endif
int main(void)
{
    uint32_t host=mach_host_self(),voucher=0xffffffff,type=0;
    int result=create(host,0,0,&voucher);
    printf("empty_recipe=%d voucher=%u\n",result,voucher);fflush(0);
    if(result || voucher)return 1;
    uint32_t recipe[]={7,211,0,4,0xfeed1234};
    result=create(host,recipe,sizeof(recipe),&voucher);
    printf("user_data_recipe=%d voucher=%u\n",result,voucher);fflush(0);
    if(result || !voucher)return 2;
    if(mach_port_type(mach_task_self_,voucher,&type) || !(type&0x10000))return 3;
    uint32_t content=0,size=sizeof(content);
    result=mach_voucher_extract_attr_content(voucher,7,&content,&size);
    printf("real_send_right=%#x extract=%d size=%u value=%#x\n",type,result,size,content);fflush(0);
    if(result || size!=4 || content!=0xfeed1234)return 4;
    if(mach_port_deallocate(mach_task_self_,voucher))return 5;
    voucher=0;
    result=create(host,recipe,1,&voucher);
    printf("truncated_recipe=%d voucher=%u\n",result,voucher);fflush(0);
    if(result!=4 || voucher)return 6;
    uint32_t bank[]={3,610,0,0};voucher=0;
    result=create(host,bank,sizeof(bank),&voucher);
    printf("bank_create_backend=%d voucher=%u\n",result,voucher);fflush(0);
    if(voucher && mach_port_deallocate(mach_task_self_,voucher))return 7;
    return mach_port_deallocate(mach_task_self_,host);
}
