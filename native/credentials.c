/* Typed current-process identity requests to the actual kernel state. */
#include "xsim-credentials.h"
extern uint32_t mach_task_self_,mig_get_reply_port(void),task_self_trap(void);
extern void mig_put_reply_port(uint32_t),mig_dealloc_reply_port(uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern void mach_msg_destroy(void *);
struct credential_header {uint32_t bits,size,remote,local,voucher;int32_t id;};
#pragma pack(push,4)
struct credential_request {struct credential_header header;unsigned char ndr[8];uint32_t operation,first,second;};
struct credential_reply {struct credential_header header;unsigned char ndr[8];int32_t code,result;uint32_t value;};
#pragma pack(pop)
_Static_assert(sizeof(struct credential_request)==44,"typed credential MIG request");
_Static_assert(sizeof(struct credential_reply)==44,"typed credential MIG reply");
static long credentials(uint32_t operation,uint32_t first,uint32_t second)
{
    union {struct credential_request request;struct credential_reply reply;unsigned char bytes[128];} message={0};
    uint32_t port=mig_get_reply_port();
    uint32_t task=mach_task_self_?mach_task_self_:task_self_trap();
    message.request.header=(struct credential_header){19|(21<<8),44,task,port,0,716209};
    message.request.ndr[4]=1;message.request.operation=operation;message.request.first=first;message.request.second=second;
    int result=mach_msg(&message,1|2,44,sizeof(message),port,0,0);
    if(result) {
        if(result==0x10000002||result==0x10000003||result==0x10000010)mig_put_reply_port(port);
        else mig_dealloc_reply_port(port);
        return -5;
    }
    if(message.reply.header.id!=716309||message.reply.header.remote||(message.reply.header.bits&0x80000000U)||
       message.reply.header.size!=44||message.reply.ndr[4]!=1||message.reply.code) {
        mach_msg_destroy(&message);return -45;
    }
    return message.reply.result?message.reply.result:(long)message.reply.value;
}
long xsim_sys_getuid(void){return credentials(XSIM_GETUID,0,0);}
long xsim_sys_geteuid(void){return credentials(XSIM_GETEUID,0,0);}
long xsim_sys_getgid(void){return credentials(XSIM_GETGID,0,0);}
long xsim_sys_getegid(void){return credentials(XSIM_GETEGID,0,0);}
long xsim_sys_setuid(uint32_t uid){return credentials(XSIM_SETUID,uid,0);}
long xsim_sys_seteuid(uint32_t uid){return credentials(XSIM_SETEUID,uid,0);}
long xsim_sys_setgid(uint32_t gid){return credentials(XSIM_SETGID,gid,0);}
long xsim_sys_setegid(uint32_t gid){return credentials(XSIM_SETEGID,gid,0);}
long xsim_sys_setreuid(uint32_t real,uint32_t effective){return credentials(XSIM_SETREUID,real,effective);}
long xsim_sys_setregid(uint32_t real,uint32_t effective){return credentials(XSIM_SETREGID,real,effective);}
