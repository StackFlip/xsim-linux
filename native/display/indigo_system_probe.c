/* Stage the original SimulatorClient -> SimHIDSystem -> IOHIDEventSystem
 * consumer route. The final callback observes real events but is not an app. */
#include "apple_image.h"
#include "hid_host_compat.h"
extern void *dlopen(const char *,int), *dlsym(void *,const char *);
extern const char *dlerror(void), *getenv(const char *);
extern int printf(const char *,...), fflush(void *);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t,int,uint32_t *), mach_port_deallocate(uint32_t,uint32_t);
extern int bootstrap_look_up(uint32_t,const char *,uint32_t *);
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *), CFRelease(const void *);
extern const void *kCFRunLoopDefaultMode;
extern int CFRunLoopRunInMode(const void *,double,unsigned char);
extern int usleep(unsigned);

static unsigned (*event_type)(const void *);
static long (*event_integer)(const void *,uint32_t);
static double (*event_float)(const void *,uint32_t);
static _Atomic unsigned observed;
static uint32_t observe_event(void *target,void *refcon,void *sender,void *event)
{
    (void)refcon;
    if(target!=&observed || !event) return 0;
    unsigned type=event_type(event), bit=0;
    if(type==3 && event_integer(event,0x30000)==7 && event_integer(event,0x30001)==4) {
        long down=event_integer(event,0x30002); bit=down?1:2;
        printf("Original HID-system callback keyboard: page7 usage4 down=%ld sender=%p\n",down,sender);
    } else if(type==11) {
        bit=4;
        printf("Original HID-system callback digitizer: x=%f y=%f range=%ld touch=%ld sender=%p\n",
               event_float(event,0xb0000),event_float(event,0xb0001),
               event_integer(event,0xb0008),event_integer(event,0xb0009),sender);
    }
    if(bit) { __c11_atomic_fetch_or(&observed,bit,__ATOMIC_RELEASE); fflush(0); }
    return 0;
}
static int equal(const char *a,const char *b)
{ if(!a || !b) return 0; while(*a && *a==*b) { ++a; ++b; } return *a==*b; }
int main(int argc,char **argv)
{
    if(argc!=5 && argc!=6) {
        printf("Usage: indigo-system-probe <original-SimulatorClient> <original-IOKit> <SimulatorHID-framework-bundle> <host-adapter> [--parent-host-domain]\n"); return 2;
    }
    if(argc==6 && !equal(argv[5],"--parent-host-domain")) return 2;
    if(!equal(getenv("SIMULATOR_HID_SYSTEM_MANAGER"),argv[3])) return 2;
    printf("Original HID consumer component entered main; application input=false\n"); fflush(0);
    void *pool=objc_autoreleasePoolPush();
    void *client=dlopen(argv[1],2), *io=dlopen(argv[2],2), *adapter=dlopen(argv[4],2);
    unsigned char (*spawn)(void *)=client?dlsym(client,"IndigoHIDSystemSpawnLoopback"):0;
    void *(*create)(const void *)=io?dlsym(io,"IOHIDEventSystemCreate"):0;
    unsigned char (*open_system)(void *,void *,void *,void *,uint32_t)=io?dlsym(io,"IOHIDEventSystemOpen"):0;
    void (*set_callback)(void *,void *,void *,void *)=io?dlsym(io,"IOHIDEventSystemSetCallback"):0;
    void (*close_system)(void *,uint32_t)=io?dlsym(io,"IOHIDEventSystemClose"):0;
    int (*use_parent)(uint32_t)=adapter?dlsym(adapter,"xsim_hid_host_use_parent_port"):0;
    void (*clear_parent)(void)=adapter?dlsym(adapter,"xsim_hid_host_clear_parent_port"):0;
    event_type=io?dlsym(io,"IOHIDEventGetType"):0;
    event_integer=io?dlsym(io,"IOHIDEventGetIntegerValue"):0;
    event_float=io?dlsym(io,"IOHIDEventGetFloatValue"):0;
    if(!spawn || !create || !open_system || !close_system || !set_callback || !use_parent || !clear_parent ||
       !event_type || !event_integer || !event_float ||
       !xsim_apple_image_uuid(spawn,"1a696fea8dad3a52bab993d2c1b75c0f") ||
       !xsim_apple_image_uuid(create,"1bf481cdb4ff359bbeeee9ec17c6ef3c")) {
        printf("Original HID consumer provider check failed: %s\n",dlerror()); return 3;
    }
    uint32_t bootstrap=0,parent=0;
    if(task_get_special_port(mach_task_self_,4,&bootstrap) || !bootstrap) return 4;
    int result=0;
    if(argc==6) { parent=bootstrap; bootstrap=0; }
    else result=bootstrap_look_up(bootstrap,"com.apple.CoreSimulator.host.bootstrap_port",&parent);
    if(bootstrap) mach_port_deallocate(mach_task_self_,bootstrap);
    if(result || !parent) { printf("Original child parent-host lookup failed: %d\n",result); return 4; }
    result=use_parent(parent);
    mach_port_deallocate(mach_task_self_,parent);
    if(result) return 4;
    printf("Original HID consumer UUIDs verified; actual parent bootstrap configured\n"); fflush(0);
    void *system=create(0);
    printf("Original IOHIDEventSystemCreate returned %p\n",system); fflush(0);
    if(!system) { clear_parent(); return 5; }
    unsigned char opened=open_system(system,0,0,0,0);
    printf("Original IOHIDEventSystemOpen returned %u\n",opened); fflush(0);
    if(!opened) { CFRelease(system); clear_parent(); return 6; }
    set_callback(system,observe_event,&observed,0);
    unsigned char spawned=spawn(system);
    printf("Original SimulatorClient spawned original SimHIDSystem: %u\n",spawned); fflush(0);
    if(spawned) for(unsigned i=0;i<200 && __c11_atomic_load(&observed,__ATOMIC_ACQUIRE)!=7;++i) {
        printf("Original HID wait iteration=%u mask=%u runloop before\n",i,__c11_atomic_load(&observed,__ATOMIC_ACQUIRE)); fflush(0);
        int runloop_result=CFRunLoopRunInMode(kCFRunLoopDefaultMode,0.05,1);
        printf("Original HID wait iteration=%u mask=%u runloop after result=%d\n",i,__c11_atomic_load(&observed,__ATOMIC_ACQUIRE),runloop_result); fflush(0);
        printf("Original HID wait iteration=%u mask=%u usleep before\n",i,__c11_atomic_load(&observed,__ATOMIC_ACQUIRE)); fflush(0);
        int sleep_result=usleep(50000);
        printf("Original HID wait iteration=%u mask=%u usleep after result=%d\n",i,__c11_atomic_load(&observed,__ATOMIC_ACQUIRE),sleep_result); fflush(0);
    }
    unsigned seen=__c11_atomic_load(&observed,__ATOMIC_ACQUIRE);
    printf("Original HID cleanup begin callbacks mask=%u\n",seen); fflush(0);
    printf("Original HID cleanup remove_callback before\n"); fflush(0);
    set_callback(system,0,0,0);
    printf("Original HID cleanup remove_callback after\n"); fflush(0);
    printf("Original HID cleanup close_system before\n"); fflush(0);
    close_system(system,0);
    printf("Original HID cleanup close_system after\n"); fflush(0);
    printf("Original HID cleanup release_system before\n"); fflush(0);
    CFRelease(system);
    printf("Original HID cleanup release_system after\n"); fflush(0);
    printf("Original HID cleanup clear_parent before\n"); fflush(0);
    clear_parent();
    printf("Original HID cleanup clear_parent after\n"); fflush(0);
    printf("Original HID cleanup pool_pop before\n"); fflush(0);
    objc_autoreleasePoolPop(pool);
    printf("Original HID cleanup pool_pop after\n"); fflush(0);
    printf("Original HID consumer callbacks mask=%u; local event-system closed; original manager uses process lifetime; application input=false\n",seen); fflush(0);
    return spawned && seen==7?0:7;
}
