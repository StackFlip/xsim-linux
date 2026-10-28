/* Acquire host authority without publishing an unauthenticated endpoint. */
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t,int,uint32_t *);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int mach_port_deallocate(uint32_t,uint32_t);
extern int bootstrap_look_up(uint32_t,const char *,uint32_t *);
extern int task_info(uint32_t,int,void *,uint32_t *);
extern void *dlopen(const char *,int), *dlsym(void *,const char *);
extern int printf(const char *,...), fflush(void *),getpid(void),getuid(void),geteuid(void);
extern unsigned alarm(unsigned);
struct image_info { const char *name; void *base; const char *symbol; void *address; };
extern int dladdr(const void *,struct image_info *);
static const char *services[]={"com.apple.IOSurface.Remote","com.apple.CoreSimulator.SimFramebufferServer","IndigoHIDRegistrationPort"};
int main(void) {
    alarm(30);
    uint32_t audit[8]={0},count=8,parent=0,root=0,type=0;
    int a=task_info(mach_task_self_,15,audit,&count);
    printf("identity pid=%d uid=%d euid=%d audit_result=%d count=%u token=",getpid(),getuid(),geteuid(),a,count);
    for(unsigned i=0;i<8;i++)printf("%u,",audit[i]);
    printf("\n");fflush(0);
    if(a || count!=8 || getuid() || geteuid() || audit[1] || audit[3] || audit[5]!=(unsigned)getpid() || !audit[7])return 77;
    int e=task_get_special_port(mach_task_self_,4,&parent);
    printf("special result=%d right=%u\n",e,parent);fflush(0);
    if(e || !parent)return 1;
    void *h=dlopen("/usr/lib/system/liblaunch.dylib",2);
    int (*context)(uint32_t,uint32_t,uint32_t *)=h?dlsym(h,"vproc_mig_lookup_per_user_context"):0;
    struct image_info info={0};
    if(!context || !dladdr((const void *)context,&info))return 2;
    printf("context_api image=%s base=%p address=%p\n",info.name,info.base,(void *)context);fflush(0);
    e=context(parent,0,&root);
    printf("context requested_uid=0 result=%d right=%u\n",e,root);fflush(0);
    if(e || !root)return 3;
    e=mach_port_type(mach_task_self_,root,&type);
    printf("context_type result=%d type=%u\n",e,type);fflush(0);
    int failed=e || !(type&0x10000);
    for(unsigned i=0;i<3;i++) {
        uint32_t port=0,t=0;
        e=bootstrap_look_up(root,services[i],&port);
        int te=port?mach_port_type(mach_task_self_,port,&t):-1;
        printf("managed name=%s result=%d right=%u type_result=%d type=%u\n",services[i],e,port,te,t);fflush(0);
        if(e || !port || te || !(t&0x10000))failed=1;
        if(port && mach_port_deallocate(mach_task_self_,port))failed=1;
    }
    printf("acquisition_complete managed_authority=%d registration_attempted=0\n",!failed);fflush(0);
    if(mach_port_deallocate(mach_task_self_,root))failed=1;
    if(mach_port_deallocate(mach_task_self_,parent))failed=1;
    alarm(0);return failed?4:0;
}
