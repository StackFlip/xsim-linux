/* Two original Apple libxpc peers. Only discovery uses legacy bootstrap;
 * the endpoint objects, default wire, messages and audit accessors are Apple. */
#include "display/xpc_abi.h"
#include "display/bootstrap_legacy.h"
#include "apple_xpc_endpoint_handoff.h"
extern uint32_t mach_task_self_,bootstrap_port;
extern int access(const char *,int),usleep(unsigned);
extern int getpid(void),printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern unsigned getuid(void),geteuid(void);
extern unsigned long long strtoull(const char *,char **,int);
extern void exit(int) __attribute__((noreturn));
extern int task_info(uint32_t,int,void *,uint32_t *),task_for_pid(uint32_t,int,uint32_t *);
extern int mach_port_deallocate(uint32_t,uint32_t),mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int task_get_special_port(uint32_t,int,uint32_t *);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern xpc_object_t xpc_endpoint_create_mach_port_4sim(uint32_t),xpc_retain(xpc_object_t);
extern xpc_connection_t xpc_connection_create_from_endpoint(xpc_object_t);
extern void xpc_dictionary_get_audit_token(xpc_object_t,uint32_t *),xpc_connection_get_audit_token(xpc_connection_t,uint32_t *);
extern int xpc_connection_get_pid(xpc_connection_t);
extern void free(void *);
struct image {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image *);
static xpc_connection_t listener;
static uint32_t exported_port,own_token[8];
static uint64_t nonce;
static unsigned messages;
static int equal(const uint32_t *a,const uint32_t *b)
{for(unsigned i=0;i<8;i++)if(a[i]!=b[i])return 0;return 1;}
static int token_for(int pid,uint32_t token[8])
{
    uint32_t task=0,count=8;
    int result=task_for_pid(mach_task_self_,pid,&task);
    if(!result)result=task_info(task,15,token,&count);
    if(task)mach_port_deallocate(mach_task_self_,task);
    return result || count!=8 || token[5]!=(uint32_t)pid || !token[7];
}
static int identity(void)
{
    struct image xpc={0},libc={0};uint32_t count=8;
    if(!dladdr((const void *)xpc_connection_create,&xpc)||!dladdr((const void *)printf,&libc)||
       task_info(mach_task_self_,15,own_token,&count)||count!=8||own_token[5]!=(uint32_t)getpid()||!own_token[7])return 1;
    printf("apple_xpc_identity pid=%d uid=%u euid=%u audit_pid=%u version=%u xpc=%s libc=%s serializer_override=none\n",getpid(),getuid(),geteuid(),own_token[5],own_token[7],xpc.path,libc.path);fflush(0);return 0;
}
static int discovery(const char *name,uint32_t *port,int owner,const uint32_t expected[8])
{
    int acquired=owner!=getpid();
    uint32_t actual=0,task=acquired?0:mach_task_self_,token[8]={0},count=8;
    int special=acquired?task_for_pid(mach_task_self_,owner,&task):0;
    if(!special)special=task_info(task,15,token,&count);
    if(!special&&(count!=8||token[5]!=(uint32_t)owner||!token[7]||!equal(token,expected)))special=4;
    if(!special)special=task_get_special_port(task,4,&actual);
    int task_release=acquired&&task?mach_port_deallocate(mach_task_self_,task):0;
    printf("apple_xpc_discovery_context global=%u context_owner_pid=%d owner_audit_pid=%u owner_version=%u task_bootstrap=%u result=%d task_release=%d\n",bootstrap_port,owner,token[5],token[7],actual,special,task_release);fflush(0);
    if(special||task_release||!actual||actual==UINT32_MAX){if(actual&&actual!=UINT32_MAX)mach_port_deallocate(mach_task_self_,actual);return special?special:task_release?task_release:4;}
    int lookup=xsim_bootstrap_legacy_lookup(actual,name,port);
    int released=mach_port_deallocate(mach_task_self_,actual);
    printf("apple_xpc_discovery_lookup result=%d context_release=%d\n",lookup,released);fflush(0);
    return lookup?lookup:released;
}
static void non_dictionary(const char *where,xpc_object_t event)
{
    char *description=xpc_copy_description(event);
    printf("apple_xpc_event where=%s type=%p description=%s\n",where,xpc_get_type(event),description?description:"<null>");fflush(0);free(description);
}
static void received(xpc_connection_t peer,xpc_object_t request)
{
    if(xpc_get_type(request)!=&_xpc_type_dictionary){non_dictionary("server-peer",request);return;}
    uint32_t audit[8]={0},queried[8]={0},connection[8]={0};
    xpc_dictionary_get_audit_token(request,audit);xpc_connection_get_audit_token(peer,connection);
    uint64_t supplied=xpc_dictionary_get_uint64(request,"nonce"),pid=xpc_dictionary_get_uint64(request,"pid"),done=xpc_dictionary_get_uint64(request,"done");
    int valid=supplied==nonce && pid>0 && pid<=0x7fffffff && !token_for((int)pid,queried) && equal(audit,queried);
    printf("apple_xpc_received sequence=%u nonce=%llu expected=%llu claimed_pid=%llu audit_pid=%u version=%u task_audit_match=%d connection_pid=%d connection_audit_pid=%u connection_audit_match=%d done=%llu\n",++messages,(unsigned long long)supplied,(unsigned long long)nonce,(unsigned long long)pid,audit[5],audit[7],valid,xpc_connection_get_pid(peer),connection[5],equal(connection,queried),(unsigned long long)done);fflush(0);
    if(!valid)exit(20);
    xpc_object_t reply=xpc_dictionary_create_reply(request);if(!reply)exit(21);
    xpc_dictionary_set_uint64(reply,"nonce",nonce);xpc_dictionary_set_uint64(reply,"pid",(uint64_t)getpid());xpc_dictionary_set_uint64(reply,"done",done);
    xpc_connection_send_message(peer,reply);xpc_release(reply);
    if(done)xpc_connection_send_barrier(peer,^{
        int released=mach_port_deallocate(mach_task_self_,exported_port);
        printf("apple_xpc_server_drained messages=%u registered_array_not_used=1 owned_send_release=%d\n",messages,released);fflush(0);
        xpc_connection_cancel(peer);xpc_connection_cancel(listener);xpc_release(peer);xpc_release(listener);
        exit(released||messages!=2?22:0);
    });
}
static int server(const char *handoff_name,const char *ready_gate)
{
    dispatch_queue_t queue=dispatch_queue_create("org.xsim.apple-xpc.endpoint",0);
    listener=xpc_connection_create(0,queue);if(!listener)return 10;
    xpc_object_t endpoint=xpc_endpoint_create(listener);if(!endpoint)return 11;
    exported_port=xpc_endpoint_copy_listener_port_4sim(endpoint);xpc_release(endpoint);
    uint32_t type=0;
    int type_result=mach_port_type(mach_task_self_,exported_port,&type);
    printf("apple_xpc_listener_export copied_send=%u type_result=%d type=0x%x\n",exported_port,type_result,type);fflush(0);
    if(!exported_port||exported_port==UINT32_MAX||type_result||!(type&0x10000))return 12;
    xpc_connection_set_event_handler(listener,^(xpc_object_t peer){
        if(xpc_get_type(peer)!=&_xpc_type_connection){non_dictionary("listener",peer);return;}
        printf("apple_xpc_listener_callback connection=1 peer_pid=%d\n",xpc_connection_get_pid(peer));fflush(0);
        xpc_retain(peer);xpc_connection_set_target_queue(peer,queue);
        xpc_connection_set_event_handler(peer,^(xpc_object_t request){received(peer,request);});
        xpc_connection_activate(peer);
    });
    xpc_connection_activate(listener);
    printf("READY apple_xpc_exported_pid=%d\n",getpid());fflush(0);
    for(unsigned i=0;access(ready_gate,0)&&i<500;i++)usleep(100000);
    if(access(ready_gate,0))return 15;
    uint32_t inbox=0;
    int lookup=discovery(handoff_name,&inbox,getpid(),own_token);
    printf("apple_xpc_handoff_lookup name=%s result=%d actual_send=%u\n",handoff_name,lookup,inbox);fflush(0);
    if(lookup||!inbox)return 13;
    struct endpoint_handoff handoff={.header={0x80000000U|19,sizeof(handoff),inbox,0,0,0x58504345},.descriptor_count=1,.port={exported_port,0,0,19,0},.pid=(uint32_t)getpid(),.magic=0x58504345,.nonce=nonce};
    int sent=mach_msg(&handoff,1|0x10,sizeof(handoff),0,0,1000,0);
    int released=mach_port_deallocate(mach_task_self_,inbox);
    printf("apple_xpc_handoff_send size=%zu count=1 disposition=19 result=%d inbox_release=%d\n",sizeof(handoff),sent,released);fflush(0);
    if(sent||released)return 14;
    printf("READY apple_xpc_listener_pid=%d actual_exported_send=%u\n",getpid(),exported_port);fflush(0);
    dispatch_main();
}
static int client(const char *name,int expected_pid)
{
    uint32_t port=0,expected[8]={0};
    if(token_for(expected_pid,expected))return 30;
    int lookup=discovery(name,&port,expected_pid,expected);
    printf("apple_xpc_legacy_discovery name=%s lookup=%d actual_send=%u expected_peer=%d\n",name,lookup,port,expected_pid);fflush(0);
    if(lookup||!port)return 31;
    /* Verified original SPI consumes this actual owned send right. */
    xpc_object_t endpoint=xpc_endpoint_create_mach_port_4sim(port);
    xpc_connection_t connection=xpc_connection_create_from_endpoint(endpoint);xpc_release(endpoint);
    if(!connection)return 32;
    xpc_connection_set_event_handler(connection,^(xpc_object_t event){non_dictionary("client",event);});
    xpc_connection_activate(connection);
    for(unsigned done=0;done<2;done++) {
        xpc_object_t request=xpc_dictionary_create(0,0,0);
        xpc_dictionary_set_uint64(request,"nonce",nonce);xpc_dictionary_set_uint64(request,"pid",(uint64_t)getpid());xpc_dictionary_set_uint64(request,"done",done);
        xpc_object_t reply=xpc_connection_send_message_with_reply_sync(connection,request);xpc_release(request);
        if(!reply)return 33;
        if(xpc_get_type(reply)!=&_xpc_type_dictionary){non_dictionary("sync-reply",reply);xpc_release(reply);return 34;}
        uint32_t audit[8]={0},peer_audit[8]={0};xpc_dictionary_get_audit_token(reply,audit);xpc_connection_get_audit_token(connection,peer_audit);
        int valid=xpc_dictionary_get_uint64(reply,"nonce")==nonce && xpc_dictionary_get_uint64(reply,"pid")== (uint64_t)expected_pid && xpc_dictionary_get_uint64(reply,"done")==done && equal(audit,expected);
        printf("apple_xpc_reply done=%u nonce=%llu actual_peer_pid=%llu audit_pid=%u version=%u expected_audit_match=%d connection_pid=%d connection_audit_match=%d\n",done,(unsigned long long)xpc_dictionary_get_uint64(reply,"nonce"),(unsigned long long)xpc_dictionary_get_uint64(reply,"pid"),audit[5],audit[7],valid,xpc_connection_get_pid(connection),equal(peer_audit,expected));fflush(0);xpc_release(reply);
        if(!valid)return 35;
    }
    xpc_connection_cancel(connection);xpc_release(connection);
    printf("apple_xpc_endpoint_roundtrip=1 nonce_replies=2 actual_message_audits_match=1 modern_named_discovery_tested=0\n");fflush(0);return 0;
}
int main(int argc,char **argv)
{
    if(argc<3 || identity())return 90;
    nonce=strtoull(argv[2],0,10);if(!nonce)return 91;
    if(!strcmp(argv[1],"listen")&&argc==5)return server(argv[3],argv[4]);
    if(!strcmp(argv[1],"send")&&argc==5)return client(argv[3],(int)strtoull(argv[4],0,10));
    return 92;
}
