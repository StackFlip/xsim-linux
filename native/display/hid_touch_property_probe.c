/* Original SimulatorClient creates the original virtual touch service. Drive
 * its public IOHIDServiceSetProperty callback without changing an Apple image.
 * --occupied holds a separate original framebuffer connection, as the render
 * server does before BackBoard updates persistent GraphicsOrientation. */
#include "apple_image.h"
#include "bootstrap_legacy.h"
extern void *dlopen(const char *,int), *dlsym(void *,const char *);
extern const char *getenv(const char *);
extern int printf(const char *,...), fflush(void *), strcmp(const char *,const char *), usleep(unsigned);
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *);
extern void CFShow(const void *), CFRelease(const void *);
extern long CFArrayGetCount(const void *);
extern const void *CFArrayGetValueAtIndex(const void *,long);
extern const void *CFStringCreateWithCString(const void *,const char *,unsigned);
extern const void *CFNumberCreate(const void *,int,const void *);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t,int,uint32_t *), mach_port_deallocate(uint32_t,uint32_t);

int main(int argc,char **argv)
{
    int occupied=argc==2 && !strcmp(argv[1],"--occupied");
    if(argc!=1 && !occupied) return 2;
    void *pool=objc_autoreleasePoolPush();
    void *client=dlopen("/System/Library/PrivateFrameworks/SimulatorClient.framework/SimulatorClient",2);
    void *io=dlopen("/System/Library/Frameworks/IOKit.framework/IOKit",2);
    void *sfb=dlopen(getenv("SIMULATOR_FRAMEBUFFER_FRAMEWORK"),2);
    unsigned char (*spawn)(void *)=client?dlsym(client,"IndigoHIDSystemSpawnLoopback"):0;
    void *(*create)(const void *)=io?dlsym(io,"IOHIDEventSystemCreate"):0;
    unsigned char (*open_system)(void *,void *,void *,void *,uint32_t)=io?dlsym(io,"IOHIDEventSystemOpen"):0;
    const void *(*services)(void *,const void *)=io?dlsym(io,"IOHIDEventSystemCopyServices"):0;
    unsigned char (*conforms)(const void *,uint32_t,uint32_t)=io?dlsym(io,"IOHIDServiceConformsTo"):0;
    unsigned char (*set)(const void *,const void *,const void *)=io?dlsym(io,"IOHIDServiceSetProperty"):0;
    void (*set_server)(uint32_t)=sfb?dlsym(sfb,"_SFBSetServerPort"):0;
    const void *(*connection_create)(const void *,const void *)=sfb?dlsym(sfb,"SFBConnectionCreate"):0;
    unsigned char (*connect)(const void *,const void **)=sfb?dlsym(sfb,"SFBConnectionConnect"):0;
    int (*use_parent)(uint32_t)=dlsym((void *)(intptr_t)-2,"xsim_hid_host_use_parent_port");
    void (*clear_parent)(void)=dlsym((void *)(intptr_t)-2,"xsim_hid_host_clear_parent_port");
    if(!spawn || !create || !open_system || !services || !conforms || !set || !set_server || !connection_create || !connect || !use_parent || !clear_parent ||
       !xsim_apple_image_uuid(spawn,"1a696fea8dad3a52bab993d2c1b75c0f") ||
       !xsim_apple_image_uuid(set,"1bf481cdb4ff359bbeeee9ec17c6ef3c") ||
       !xsim_apple_image_uuid(connect,"2558e10ed0373bedabcdf81a7285e6c9")) return 3;
    uint32_t bootstrap=0,port=0;
    if(task_get_special_port(mach_task_self_,4,&bootstrap)) return 4;
    if(use_parent(bootstrap)) return 4;
    int lookup=xsim_bootstrap_legacy_lookup(bootstrap,"com.apple.CoreSimulator.SimFramebufferServer",&port);
    mach_port_deallocate(mach_task_self_,bootstrap);
    if(lookup || !port) return 4;
    set_server(port); mach_port_deallocate(mach_task_self_,port);
    const void *owner=0;
    if(occupied) {
        const void *name=CFStringCreateWithCString(0,"XsimPropertyOwner",0x08000100),*error=0;
        owner=connection_create(0,name); CFRelease(name);
        unsigned char connected=owner && connect(owner,&error);
        printf("hid_property existing_connection=%u\n",connected); fflush(0);
        if(!connected) { if(error) CFShow(error); return 5; }
    }
    void *system=create(0);
    if(!system || !open_system(system,0,0,0,0) || !spawn(system)) return 6;
    const void *array=services(system,0);
    long count=array?CFArrayGetCount(array):0;
    printf("hid_property original_services=%ld occupied=%d\n",count,occupied); fflush(0);
    const void *touch=0;
    for(long i=0;i<count;++i) {
        const void *service=CFArrayGetValueAtIndex(array,i);
        if(conforms(service,13,4)) { touch=service; CFShow(service); }
    }
    if(!touch) return 7;
    const void *key=CFStringCreateWithCString(0,"GraphicsOrientation",0x08000100);
    int orientation=0;
    const void *value=CFNumberCreate(0,9,&orientation);
    printf("hid_property ready key=GraphicsOrientation value_type=CFNumber value=%d original_touch=%p\n",orientation,touch); fflush(0);
    /* A bounded window for read-only mapped-file authentication by the owner. */
    usleep(3000000);
    unsigned char accepted=set(touch,key,value);
    printf("hid_property returned=%u assertion_passed=1 orientation_applied_claimed=0\n",accepted); fflush(0);
    CFRelease(value); CFRelease(key); CFRelease(array);
    /* Original SimulatorHID's manager uses process lifetime. */
    if(owner) CFRelease(owner);
    set_server(0);
    clear_parent();
    objc_autoreleasePoolPop(pool);
    return 0;
}
