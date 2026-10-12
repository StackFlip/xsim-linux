/* Exercise the supplied Apple host liblaunch_sim against the real child. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_, bootstrap_port;
extern int task_get_special_port(uint32_t,int,uint32_t *);
extern int bootstrap_look_up(uint32_t,const char *,uint32_t *);
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_deallocate(uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t);
extern uint32_t mach_reply_port(void);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern const unsigned char NDR_record[8];
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
extern char *dlerror(void);
extern int dlclose(void *),printf(const char *,...),strcmp(const char *,const char *);
extern void free(void *);
extern unsigned int alarm(unsigned int);
extern int fflush(void *),getpid(void);
struct dl_info {const char *name;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct dl_info *);
static void report(const char *stage,int result,uint32_t port)
{printf("stage=%s result=%d port=%u\n",stage,result,port);fflush(0);}
static void raw_getenv(uint32_t service)
{
    /* Exact unchanged liblaunch_sim's MIG703 request: header24, NDR8,
     * fixed string128. Only this diagnostic adds real bounded receive. */
    union {uint32_t words[128];unsigned char bytes[512];} message={0};
    uint32_t reply=mach_reply_port();
    if(!reply)return;
    message.words[0]=19|(21<<8);message.words[1]=160;message.words[2]=service;
    message.words[3]=reply;message.words[5]=703;
    for(size_t i=0;i<8;++i)message.bytes[24+i]=NDR_record[i];
    const char variable[]="SIMULATOR_ROOT";
    for(size_t i=0;i<sizeof(variable);++i)message.bytes[32+i]=(unsigned char)variable[i];
    int result=mach_msg(&message,1|2|0x10|0x100,160,sizeof(message),reply,5000,0);
    printf("raw_original_getenv_contract transport=%#x reply_id=%u size=%u bits=%#x server_result=%#x\n",result,message.words[5],message.words[1],message.words[0],message.words[8]);fflush(0);
    mach_port_destroy(mach_task_self_,reply);
}
int main(int argc,char **argv)
{
    if(argc!=4)return 64;
    alarm(20);
    uint32_t parent=0,service=0,owned=0,found=0;
    int result=task_get_special_port(mach_task_self_,4,&parent);
    report("parent",result,parent);if(result||!parent)return 1;
    result=bootstrap_look_up(parent,argv[2],&service);
    report("child_service",result,service);
    if(result||!service)return 2;
    raw_getenv(service);
    if(mach_port_deallocate(mach_task_self_,service))return 3;
    void *library=dlopen(argv[1],2);
    if(!library){printf("dlopen_error=%s\n",dlerror());fflush(0);return 4;}
    char *(*getenv_child)(const char *,const char *)=dlsym(library,"launch_sim_getenv");
    int (*register_child)(const char *,const char *,uint32_t)=dlsym(library,"launch_sim_register_endpoint");
    int (*find_child)(const char *,const char *,uint32_t *)=dlsym(library,"launch_sim_find_endpoint");
    int (*unregister_child)(const char *,const char *)=dlsym(library,"launch_sim_unregister_endpoint");
    struct dl_info provenance={0};
    if(!getenv_child||!register_child||!find_child||!unregister_child||!dladdr((void *)getenv_child,&provenance))return 5;
    printf("original_client_image=%s symbol=%s bootstrap=%u actual_parent=%u\n",provenance.name,provenance.symbol,bootstrap_port,parent);fflush(0);
    char *value=getenv_child(argv[2],"SIMULATOR_ROOT");
    printf("child_SIMULATOR_ROOT=%s\n",value?value:"<null>");fflush(0);
    int environment_match=value&&!strcmp(value,argv[3]);free(value);
    if(mach_port_allocate(mach_task_self_,1,&owned)||mach_port_insert_right(mach_task_self_,owned,owned,20))return 7;
    char name[96];extern int snprintf(char *,size_t,const char *,...);
    snprintf(name,sizeof(name),"org.xsim.bootstrap.domain.probe.%d",getpid());
    result=register_child(argv[2],name,owned);report("register",result,owned);
    if(result){mach_port_destroy(mach_task_self_,owned);return 8;}
    result=find_child(argv[2],name,&found);report("find",result,found);
    int mismatch=result||found!=owned;
    if(found&&mach_port_deallocate(mach_task_self_,found))mismatch=1;
    result=unregister_child(argv[2],name);report("unregister",result,0);
    if(result)mismatch=1;
    found=0;result=find_child(argv[2],name,&found);report("find_removed",result,found);
    if(!result||found)mismatch=1;
    if(mach_port_destroy(mach_task_self_,owned)||mach_port_deallocate(mach_task_self_,parent)||dlclose(library))mismatch=1;
    alarm(0);
    printf("real_child_environment=%d real_endpoint_roundtrip=%d cleanup=%d\n",environment_match,!mismatch,!mismatch);fflush(0);
    return mismatch?9:0;
}
