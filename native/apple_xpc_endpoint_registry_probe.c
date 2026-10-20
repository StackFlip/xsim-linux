/* Discovery-only registrar: import a real endpoint send right in a checked
 * Mach descriptor, then publish it through the existing legacy bootstrap. */
#include "display/bootstrap_legacy.h"
#include "apple_xpc_endpoint_handoff.h"
extern uint32_t mach_task_self_,bootstrap_port;
extern int printf(const char *,...),fflush(void *),getpid(void),strcmp(const char *,const char *),snprintf(char *,unsigned long,const char *,...);
extern unsigned getuid(void),geteuid(void);
extern unsigned long long strtoull(const char *,char **,int);
extern int task_for_pid(uint32_t,int,uint32_t *),task_info(uint32_t,int,void *,uint32_t *);
extern int task_get_special_port(uint32_t,int,uint32_t *);
extern int mach_port_deallocate(uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t),bootstrap_register(uint32_t,const char *,uint32_t);
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *),mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern void mach_msg_destroy(void *);
extern int access(const char *,int),usleep(unsigned);
int main(int argc,char **argv)
{
    if(argc==3&&!strcmp(argv[1],"cleanup")) {
        uint32_t context=0;int result=xsim_bootstrap_legacy_user_context(bootstrap_port,&context);
        if(result)return 94;
        char handoff[128];int length=snprintf(handoff,sizeof(handoff),"%s.handoff",argv[2]);
        if(length<0||(unsigned)length>=sizeof(handoff))return 94;
        const char *names[2]={handoff,argv[2]};int failed=0;
        for(unsigned i=0;i<2;i++) {
            uint32_t found=0;int unregistered=bootstrap_register(context,names[i],0);
            int after=xsim_bootstrap_legacy_lookup(context,names[i],&found);
            printf("apple_xpc_exact_name_cleanup name=%s unregister=%d lookup_after=%d actual_send_after=%u\n",names[i],unregistered,after,found);fflush(0);
            if(unregistered||after!=1102||found)failed=1;
            if(found&&mach_port_deallocate(mach_task_self_,found))failed=1;
        }
        return mach_port_deallocate(mach_task_self_,context)||failed?94:0;
    }
    if(argc!=5)return 90;
    uint64_t nonce=strtoull(argv[3],0,10);if(!nonce)return 90;
    char handoff_name[128];int length=snprintf(handoff_name,sizeof(handoff_name),"%s.handoff",argv[1]);
    if(length<0||(unsigned)length>=sizeof(handoff_name))return 90;
    uint32_t context=0,inbox=0,endpoint=0,found=0;int failed=0,registered=0;
    int target=(int)strtoull(argv[4],0,10);uint32_t owner=0,owner_token[8]={0},owner_count=8;
    int result=target>0?task_for_pid(mach_task_self_,target,&owner):4;
    if(!result)result=task_info(owner,15,owner_token,&owner_count);
    if(!result&&(owner_count!=8||owner_token[5]!=(uint32_t)target||!owner_token[7]))result=4;
    if(!result)result=task_get_special_port(owner,4,&context);
    int owner_release=owner?mach_port_deallocate(mach_task_self_,owner):0;
    printf("apple_xpc_registry_context target_pid=%d target_audit_pid=%u version=%u acquired_bootstrap=%u result=%d task_release=%d\n",target,owner_token[5],owner_token[7],context,result,owner_release);fflush(0);
    if(owner_release)result=owner_release;
    if(!result)result=mach_port_allocate(mach_task_self_,1,&inbox);
    if(!result)result=mach_port_insert_right(mach_task_self_,inbox,inbox,20);
    if(!result)result=bootstrap_register(context,handoff_name,inbox);
    printf("READY apple_xpc_registry_pid=%d uid=%u euid=%u context=%u inbox=%u handoff_register=%d name=%s\n",getpid(),getuid(),geteuid(),context,inbox,result,handoff_name);fflush(0);
    if(result){failed=1;goto cleanup;}
    _Alignas(8) unsigned char bytes[256]={0};
    unsigned timeouts=0;
    do {
        result=mach_msg(bytes,2|0x100|(3U<<24),0,sizeof(bytes),inbox,500,0);
        if(result!=0x10004003)break;
        ++timeouts;
    }while(timeouts<200&&access(argv[2],0));
    printf("apple_xpc_registry_receive_timeouts=%u\n",timeouts);fflush(0);
    printf("apple_xpc_registry_receive result=%d\n",result);fflush(0);
    if(result){failed=1;goto cleanup;}
    struct endpoint_handoff *message=(void *)bytes;
    int shape=(message->header.bits&0x80000000U)&&message->header.size==sizeof(*message)&&message->header.id==0x58504345&&message->descriptor_count==1&&message->port.type==0&&message->port.disposition==17&&message->port.name&&message->port.name!=UINT32_MAX&&message->magic==0x58504345;
    printf("apple_xpc_registry_shape bits=0x%x size=%u count=%u descriptor_type=%u received_disposition=%u valid=%d\n",message->header.bits,message->header.size,message->descriptor_count,message->port.type,message->port.disposition,shape);fflush(0);
    if(!shape){mach_msg_destroy(bytes);failed=1;goto cleanup;}
    endpoint=message->port.name;
    struct endpoint_trailer *trailer=(void *)(bytes+sizeof(*message));
    uint32_t task=0,token[8]={0},count=8,type=0;
    result=task_for_pid(mach_task_self_,(int)message->pid,&task);
    if(!result)result=task_info(task,15,token,&count);
    int same=!result&&count==8&&message->pid==(uint32_t)target&&token[5]==message->pid&&token[7]&&message->nonce==nonce&&trailer->type==0&&trailer->size==sizeof(*trailer);
    for(unsigned i=0;i<8;i++)if(token[i]!=trailer->audit[i]||token[i]!=owner_token[i])same=0;
    int type_result=mach_port_type(mach_task_self_,endpoint,&type);
    printf("apple_xpc_registry_audit claimed_pid=%u audit_pid=%u version=%u nonce=%llu task_result=%d actual_audit_match=%d type_result=%d right_type=0x%x\n",message->pid,trailer->audit[5],trailer->audit[7],(unsigned long long)message->nonce,result,same,type_result,type);fflush(0);
    if(task&&mach_port_deallocate(mach_task_self_,task))failed=1;
    if(!same||type_result||!(type&0x10000)||failed){failed=1;goto cleanup;}
    result=bootstrap_register(context,argv[1],endpoint);
    if(!result)registered=1;
    int lookup=result?result:xsim_bootstrap_legacy_lookup(context,argv[1],&found);
    printf("READY apple_xpc_endpoint_registered register=%d lookup=%d imported_send=%u found_send=%u same_task_right=%d\n",result,lookup,endpoint,found,!lookup&&found==endpoint);fflush(0);
    if(result||lookup||found!=endpoint){failed=1;goto cleanup;}
    if(found&&mach_port_deallocate(mach_task_self_,found))failed=1;
    found=0;
    for(unsigned i=0;access(argv[2],0)&&i<2400;i++)usleep(100000);
    if(access(argv[2],0))failed=1;
cleanup:
    if(found&&mach_port_deallocate(mach_task_self_,found))failed=1;
    const char *names[2]={handoff_name,argv[1]};
    for(unsigned i=0;i<2;i++) {
        int unregistered=context?bootstrap_register(context,names[i],0):-1;found=0;
        int after=context?xsim_bootstrap_legacy_lookup(context,names[i],&found):-1;
        printf("apple_xpc_registry_cleanup kind=%s was_endpoint_registered=%d unregister=%d lookup_after=%d actual_send_after=%u\n",i?"endpoint":"handoff",registered,unregistered,after,found);fflush(0);
        if(unregistered||after!=1102||found)failed=1;
        if(found&&mach_port_deallocate(mach_task_self_,found))failed=1;
    }
    int endpoint_release=endpoint?mach_port_deallocate(mach_task_self_,endpoint):0;
    int inbox_destroy=inbox?mach_port_destroy(mach_task_self_,inbox):0;
    int context_release=context?mach_port_deallocate(mach_task_self_,context):0;
    printf("apple_xpc_registry_right_cleanup endpoint_release=%d inbox_destroy=%d context_release=%d\n",endpoint_release,inbox_destroy,context_release);fflush(0);
    return failed||endpoint_release||inbox_destroy||context_release?93:0;
}
