/* Genuine BANK voucher recipes, owned ports and independent Darwin transport.
 * Accounting/persona expectations remain explicit unsupported errors. */
#include "mach_msg2.h"
#include <stddef.h>
extern uint32_t mach_host_self(void),mach_task_self_,bootstrap_port;
extern int _kernelrpc_host_create_mach_voucher(uint32_t,const void *,uint32_t,uint32_t *);
extern int mach_voucher_extract_attr_content(uint32_t,uint32_t,void *,uint32_t *);
extern int mach_voucher_attr_command(uint32_t,uint32_t,uint32_t,const void *,uint32_t,void *,uint32_t *);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t);
extern int bootstrap_register(uint32_t,const char *,uint32_t),bootstrap_look_up(uint32_t,const char *,uint32_t *);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int getpid(void),printf(const char *,...),fflush(void *),sscanf(const char *,const char *,...),strcmp(const char *,const char *);
extern int access(const char *,int),usleep(unsigned int);
extern __attribute__((noreturn)) void _exit(int);
struct recipe {uint32_t key,command,previous,size;};
struct message {struct xsim_mach_header header;uint32_t sender_pid,payload;};
static int create(uint32_t host,uint32_t command,uint32_t previous,uint32_t *voucher)
{
    struct recipe recipe={3,command,previous,0};*voucher=0;
    return _kernelrpc_host_create_mach_voucher(host,&recipe,sizeof(recipe),voucher);
}
static int originator(uint32_t voucher,int32_t *pid)
{
    uint32_t size=sizeof(*pid);
    int result=mach_voucher_attr_command(voucher,3,1,0,0,pid,&size);
    return result || size!=sizeof(*pid)?result?result:99:0;
}
static int roles(uint32_t voucher,uint32_t holder,uint32_t merchant,uint32_t originator,uint32_t proximate)
{
    char data[500]={0};uint32_t size=sizeof(data);unsigned int h=0,m=0,o=0,p=0;
    int result=mach_voucher_extract_attr_content(voucher,3,data,&size);
    printf("actual_bank_metadata=%s",data);fflush(0);
    if(result || !size || sscanf(data,"Bank routing metadata: holder=%u merchant=%u originator=%u proximate=%u;",&h,&m,&o,&p)!=4)return 1;
    return h!=holder||m!=merchant||o!=originator||p!=proximate;
}
static int lifecycle(void)
{
    uint32_t host=mach_host_self(),base=0,processed=0,redeemed=0,copied=0,removed=0,auto_self=0,type=0;
    int result=create(host,610,0,&base);printf("bank_create=%d voucher=%u\n",result,base);fflush(0);
    if(result||!base||mach_port_type(mach_task_self_,base,&type)||!(type&0x10000))return 1;
    int32_t pid=0;if(originator(base,&pid)||pid!=getpid())return 2;
    if(create(host,5,base,&processed)||!processed||roles(processed,getpid(),getpid(),getpid(),getpid()))return 3;
    if(create(host,10,processed,&redeemed)||!redeemed||originator(redeemed,&pid)||pid!=getpid())return 4;
    if(create(host,4,processed,&auto_self)||!auto_self||originator(auto_self,&pid)||pid!=getpid())return 5;
    if(create(host,1,processed,&copied)||!copied||originator(copied,&pid)||pid!=getpid())return 6;
    if(create(host,2,processed,&removed)||removed)return 7;
    uint32_t persona=0;if(create(host,611,processed,&persona)!=46||persona)return 8;
    unsigned char content[500]={0};uint32_t size=sizeof(content);
    if(mach_voucher_attr_command(processed,3,2,0,0,content,&size)!=46)return 9;
    size=1;result=mach_voucher_attr_command(processed,3,1,0,0,content,&size);
    printf("bank_short_result=%d client_size=%u\n",result,size);fflush(0);
    if(result!=3)return 10;
    for(int i=0;i<100;i++) {
        uint32_t temporary=0;
        if(create(host,5,base,&temporary)||!temporary||originator(temporary,&pid)||pid!=getpid()||mach_port_deallocate(mach_task_self_,temporary))return 11;
    }
    if(mach_port_deallocate(mach_task_self_,copied)||mach_port_deallocate(mach_task_self_,auto_self)||mach_port_deallocate(mach_task_self_,redeemed)||mach_port_deallocate(mach_task_self_,processed)||mach_port_deallocate(mach_task_self_,base)||mach_port_deallocate(mach_task_self_,host))return 12;
    printf("actual_holder_pid=%d copy_remove_redeem=1 persona_unsupported46=1 short_buffer3=1 lifecycle100=1 send_right_cleanup=1\n",getpid());fflush(0);return 0;
}
static int orphan(void)
{
    uint32_t host=mach_host_self(),base=0,processed=0;
    if(create(host,610,0,&base)||!base||create(host,5,base,&processed)||!processed||roles(processed,getpid(),getpid(),getpid(),getpid()))return 13;
    printf("unclean_exit_pid=%d abandoned_bank_send_right=%u\n",getpid(),processed);fflush(0);
    _exit(0);
}
static int receiver(const char *name,const char *exit_gate)
{
    uint32_t port=0;
    if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20)||bootstrap_register(bootstrap_port,name,port))return 20;
    printf("READY receiver_pid=%d\n",getpid());fflush(0);
    union {struct message body;unsigned char bytes[256];} storage={0};
    struct message *message=&storage.body;
    int result=mach_msg(message,2|0x800|0x100,0,sizeof(storage),port,10000,0);
    printf("receive=%d voucher=%u payload=%#x sender=%u\n",result,message->header.voucher,message->payload,message->sender_pid);fflush(0);
    if(result||!message->header.voucher||message->payload!=(exit_gate?0x1234abce:0x1234abcd))return 21;
    if(exit_gate) {
        unsigned int attempts=0;
        while(access(exit_gate,0)) {if(++attempts==1000)return 26;usleep(10000);}
        printf("coordinator_observed_donor_exit=1 donor_pid=%u\n",message->sender_pid);fflush(0);
    }
    int32_t holder=0;if(originator(message->header.voucher,&holder)||holder!=(int32_t)message->sender_pid)return 22;
    if(roles(message->header.voucher,message->sender_pid,getpid(),message->sender_pid,message->sender_pid))return 23;
    uint32_t host=mach_host_self(),redeemed=0;
    if(create(host,10,message->header.voucher,&redeemed)||!redeemed)return 24;
    uint32_t received_voucher=message->header.voucher,reply=message->header.remote;
    if(!exit_gate) {
        message->header=(struct xsim_mach_header){.bits=19|(19U<<16),.size=sizeof(*message),.remote=reply,.voucher=redeemed,.id=1002};
        message->payload=0x5678dcba;
        if(mach_msg(message,1,sizeof(*message),0,0,0,0))return 25;
    }
    int cleanup[6]={mach_port_deallocate(mach_task_self_,reply),mach_port_deallocate(mach_task_self_,received_voucher),mach_port_deallocate(mach_task_self_,redeemed),mach_port_deallocate(mach_task_self_,host),bootstrap_register(bootstrap_port,name,0),mach_port_destroy(mach_task_self_,port)};
    printf("receiver_cleanup_results=%d,%d,%d,%d,%d,%d\n",cleanup[0],cleanup[1],cleanup[2],cleanup[3],cleanup[4],cleanup[5]);fflush(0);
    for(int i=0;i<6;i++)if(i!=4&&cleanup[i])return 27;
    /* This host bootstrap domain rejects unregister with NOT_PRIVILEGED1103.
     * The receive right is genuinely destroyed; do not claim unregister. */
    if(cleanup[4]!=0&&cleanup[4]!=1103)return 28;
    printf("real_recipient_redeem=1 holder_preserved=1 receiver_rights_cleanup=1 departed_donor_survivor=%d\n",exit_gate!=0);fflush(0);return 0;
}
static int sender(const char *name,int exit_after_send)
{
    uint32_t destination=0,reply=0,host=mach_host_self(),voucher=0;
    if(bootstrap_look_up(bootstrap_port,name,&destination)||mach_port_allocate(mach_task_self_,1,&reply)||mach_port_insert_right(mach_task_self_,reply,reply,20)||create(host,610,0,&voucher)||!voucher)return 30;
    union {struct message body;unsigned char bytes[256];} storage={0};
    struct message *message=&storage.body;
    *message=(struct message){.header={.bits=19|(20U<<8)|(19U<<16),.size=sizeof(*message),.remote=destination,.local=reply,.voucher=voucher,.id=1001},.sender_pid=(uint32_t)getpid(),.payload=exit_after_send?0x1234abce:0x1234abcd};
    if(mach_msg(message,1,sizeof(*message),0,0,0,0))return 31;
    if(exit_after_send) {printf("actual_sender_pid=%d unclean_exit_after_send=1\n",getpid());fflush(0);_exit(0);}
    *message=(struct message){0};
    if(mach_msg(message,2|0x800|0x100,0,sizeof(storage),reply,10000,0)||message->payload!=0x5678dcba||!message->header.voucher)return 32;
    int32_t holder=0;if(originator(message->header.voucher,&holder)||holder!=getpid())return 33;
    uint32_t redeemed=0;if(create(host,10,message->header.voucher,&redeemed)||!redeemed)return 34;
    if(mach_port_deallocate(mach_task_self_,redeemed)||mach_port_deallocate(mach_task_self_,message->header.voucher)||mach_port_deallocate(mach_task_self_,voucher)||mach_port_deallocate(mach_task_self_,destination)||mach_port_deallocate(mach_task_self_,host)||mach_port_destroy(mach_task_self_,reply))return 35;
    printf("actual_sender_pid=%d cross_process_bank_roundtrip=1 payloads_intact=1 sender_cleanup=1\n",getpid());fflush(0);return 0;
}
int main(int argc,char **argv)
{
    if(argc==1)return lifecycle();
    if(argc==2&&!strcmp(argv[1],"orphan"))return orphan();
    if(argc==4&&!strcmp(argv[1],"receive-survivor"))return receiver(argv[2],argv[3]);
    if(argc!=3)return 40;
    if(!strcmp(argv[1],"receive"))return receiver(argv[2],0);
    if(!strcmp(argv[1],"send"))return sender(argv[2],0);
    if(!strcmp(argv[1],"send-exit"))return sender(argv[2],1);
    return 41;
}
