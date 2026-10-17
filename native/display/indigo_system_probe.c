/* Stage the original SimulatorClient -> SimHIDSystem -> IOHIDEventSystem
 * consumer route. The final callback observes real events but is not an app. */
#include "apple_image.h"
#include "mach_transport_trace_fixture.h"
#include "hid_host_compat.h"
#include "signal_close_record.h"
#ifdef XSIM_LINUX_PROCESS_IDENTITY
#include "linux_process_identity.h"
#endif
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
#ifdef XSIM_HID_RUNLOOP_ACTIVITY_TRACE
extern void *pthread_self(void), *CFRunLoopGetCurrent(void);
extern uint32_t pthread_mach_thread_np(void *);
extern int pthread_main_np(void);
extern uint64_t mach_absolute_time(void);
struct observer_context {
    long version;
    void *info;
    const void *(*retain)(const void *);
    void (*release)(const void *);
    const void *(*description)(const void *);
};
_Static_assert(sizeof(struct observer_context)==40,"public x86_64 observer context ABI");
extern void *CFRunLoopObserverCreate(const void *,unsigned long,unsigned char,long,
                                    void (*)(void *,unsigned long,void *),struct observer_context *);
extern void CFRunLoopAddObserver(void *,void *,const void *);
extern unsigned char CFRunLoopContainsObserver(void *,void *,const void *);
extern void CFRunLoopObserverInvalidate(void *);
static _Atomic unsigned long long activity_total, activity_counts[6];
static _Atomic unsigned callback_identity_count;
static const unsigned long activity_bits[6]={1,2,4,32,64,128};
static void activity_summary(void)
{
    printf("HID runloop activity totals=%llu entry=%llu before_timers=%llu before_sources=%llu before_wait=%llu after_wait=%llu exit=%llu mask=%u\n",
           __c11_atomic_load(&activity_total,__ATOMIC_RELAXED),
           __c11_atomic_load(&activity_counts[0],__ATOMIC_RELAXED),
           __c11_atomic_load(&activity_counts[1],__ATOMIC_RELAXED),
           __c11_atomic_load(&activity_counts[2],__ATOMIC_RELAXED),
           __c11_atomic_load(&activity_counts[3],__ATOMIC_RELAXED),
           __c11_atomic_load(&activity_counts[4],__ATOMIC_RELAXED),
           __c11_atomic_load(&activity_counts[5],__ATOMIC_RELAXED),
           __c11_atomic_load(&observed,__ATOMIC_ACQUIRE));
    fflush(0);
}
static void activity_callback(void *observer,unsigned long activity,void *info)
{
    (void)observer; (void)info;
    unsigned long long count=__c11_atomic_fetch_add(&activity_total,1,__ATOMIC_RELAXED)+1;
    for(unsigned i=0;i<6;++i) if(activity&activity_bits[i])
        __c11_atomic_fetch_add(&activity_counts[i],1,__ATOMIC_RELAXED);
    if(count<=32) {
        printf("HID runloop activity count=%llu activity=0x%lx thread_port=%u main=%d ticks=%llu mask=%u\n",
               count,activity,pthread_mach_thread_np(pthread_self()),pthread_main_np(),
               (unsigned long long)mach_absolute_time(),__c11_atomic_load(&observed,__ATOMIC_ACQUIRE));
        fflush(0);
    }
    /* Counts continue after 32 details; power-of-two reports bound output. */
    if(count==32 || (count>32 && !(count&(count-1)))) activity_summary();
}
#endif

#ifdef XSIM_HID_PUBLIC_STOP_CONTROL
#ifndef XSIM_HID_RUNLOOP_ACTIVITY_TRACE
#error Public stop control requires runloop activity diagnostics
#endif
extern const void *CFRetain(const void *);
extern void CFRunLoopStop(void *);
static void *stop_runloop;
static _Atomic unsigned stop_requested, stop_completed, runloop_call_active;
static void stop_after_callbacks(void)
{
    if(__c11_atomic_load(&observed,__ATOMIC_ACQUIRE)!=7 ||
       __c11_atomic_exchange(&stop_requested,1,__ATOMIC_ACQ_REL)) return;
    printf("HID public-stop entry mask=7 thread_port=%u main=%d ticks=%llu runloop_call_active=%u before_wait_count=%llu after_wait_count=%llu\n",
           pthread_mach_thread_np(pthread_self()),pthread_main_np(),(unsigned long long)mach_absolute_time(),
           __c11_atomic_load(&runloop_call_active,__ATOMIC_ACQUIRE),
           __c11_atomic_load(&activity_counts[3],__ATOMIC_RELAXED),
           __c11_atomic_load(&activity_counts[4],__ATOMIC_RELAXED)); fflush(0);
    CFRunLoopStop(stop_runloop);
    printf("HID public-stop return thread_port=%u ticks=%llu\n",
           pthread_mach_thread_np(pthread_self()),(unsigned long long)mach_absolute_time()); fflush(0);
    __c11_atomic_store(&stop_completed,1,__ATOMIC_RELEASE);
}
#endif

#ifdef XSIM_HID_CLOSE_FIELD_READBACK
#ifndef XSIM_HID_CLOSE_SIGNAL_RECORD
#error Close field readback requires the close signal recorder fixture
#endif
/* Read-only observation of one private pointer field in our own process.
 * The original IOHIDEventSystemClose (unslid 0x2fe06 in IOKit UUID
 * 1bf481cd...) loads 0x60 of the system object at 0x2fe87 and passes it as
 * the notification port to IONotificationPortSetDispatchQueue. Printing that
 * field at each lifecycle point shows whether anything ever assigns it. */
static void readback_close_field(const char *phase,void *system,void *close_fn)
{
    struct xsim_dl_info info={0};
    unsigned long unslid=(dladdr(close_fn,&info) && info.base)?(unsigned long)((uintptr_t)close_fn-(uintptr_t)info.base):0;
    void *value=*(void **)((char *)system+0x60);
    printf("hid_close_field phase=%s system=%p close_unslid=0x%lx iokit_uuid_verified=%d offset=0x60 value=%p\n",
           phase,system,unslid,xsim_apple_image_uuid(close_fn,"1bf481cdb4ff359bbeeee9ec17c6ef3c"),value);
    fflush(0);
}
#define XSIM_CLOSE_FIELD(phase) readback_close_field(phase,system,(void *)close_system)
#else
#define XSIM_CLOSE_FIELD(phase) ((void)0)
#endif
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
    if(bit) {
        __c11_atomic_fetch_or(&observed,bit,__ATOMIC_RELEASE);
#ifdef XSIM_HID_RUNLOOP_ACTIVITY_TRACE
        unsigned identity_index=__c11_atomic_fetch_add(&callback_identity_count,1,__ATOMIC_RELAXED);
        if(identity_index<16) printf("HID callback identity index=%u thread_port=%u main=%d ticks=%llu mask=%u\n",
            identity_index,pthread_mach_thread_np(pthread_self()),pthread_main_np(),
            (unsigned long long)mach_absolute_time(),__c11_atomic_load(&observed,__ATOMIC_ACQUIRE));
#endif
        fflush(0);
#ifdef XSIM_HID_PUBLIC_STOP_CONTROL
        stop_after_callbacks();
#endif
    }
    return 0;
}
static int equal(const char *a,const char *b)
{ if(!a || !b) return 0; while(*a && *a==*b) { ++a; ++b; } return *a==*b; }
int main(int argc,char **argv)
{
#ifdef XSIM_LINUX_PROCESS_IDENTITY
    if(xsim_linux_process_identity("hid")) return 14;
#endif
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
#ifdef XSIM_HID_PUBLIC_STOP_CONTROL
    if(!xsim_apple_image_uuid(CFRunLoopStop,"73bd3cb3ff29306daae06aae91a1d76d") || !pthread_main_np()) return 12;
    stop_runloop=(void *)CFRetain(CFRunLoopGetCurrent());
    if(!stop_runloop) return 12;
    printf("HID public-stop control retained_main_runloop=%p thread_port=%u original_cf_uuid_verified=1 timed_wait_correctness_claimed=0\n",
           stop_runloop,pthread_mach_thread_np(pthread_self())); fflush(0);
#endif
    void *system=create(0);
    printf("Original IOHIDEventSystemCreate returned %p\n",system); fflush(0);
    if(!system) { clear_parent(); return 5; }
    XSIM_CLOSE_FIELD("after_create");
    unsigned char opened=open_system(system,0,0,0,0);
    printf("Original IOHIDEventSystemOpen returned %u\n",opened); fflush(0);
    if(!opened) { CFRelease(system); clear_parent(); return 6; }
    XSIM_CLOSE_FIELD("after_open");
    set_callback(system,observe_event,&observed,0);
    unsigned char spawned=spawn(system);
    printf("Original SimulatorClient spawned original SimHIDSystem: %u\n",spawned); fflush(0);
    XSIM_CLOSE_FIELD("after_spawn");
#ifdef XSIM_HID_RUNLOOP_ACTIVITY_TRACE
    if(!xsim_apple_image_uuid(CFRunLoopObserverCreate,"73bd3cb3ff29306daae06aae91a1d76d")) return 8;
    void *runloop=CFRunLoopGetCurrent();
    struct observer_context observer_context={0};
    void *activity_observer=CFRunLoopObserverCreate(0,0xe7,1,0,activity_callback,&observer_context);
    if(!activity_observer) return 9;
    CFRunLoopAddObserver(runloop,activity_observer,kCFRunLoopDefaultMode);
    unsigned char observer_added=CFRunLoopContainsObserver(runloop,activity_observer,kCFRunLoopDefaultMode);
    printf("HID runloop observer added=%u original_uuid_verified=1 thread_port=%u main=%d\n",
           observer_added,pthread_mach_thread_np(pthread_self()),pthread_main_np()); fflush(0);
    if(!observer_added) return 10;
#endif
    if(spawned) for(unsigned i=0;i<200 && __c11_atomic_load(&observed,__ATOMIC_ACQUIRE)!=7;++i) {
#ifdef XSIM_MACH_TRANSPORT_TRACE
        if (i==0 && xsim_fixture_trace_enable()) return 11;
#endif
        printf("Original HID wait iteration=%u mask=%u runloop before\n",i,__c11_atomic_load(&observed,__ATOMIC_ACQUIRE)); fflush(0);
#ifdef XSIM_HID_PUBLIC_STOP_CONTROL
        __c11_atomic_store(&runloop_call_active,1,__ATOMIC_RELEASE);
#endif
        int runloop_result=CFRunLoopRunInMode(kCFRunLoopDefaultMode,0.05,1);
#ifdef XSIM_HID_PUBLIC_STOP_CONTROL
        __c11_atomic_store(&runloop_call_active,0,__ATOMIC_RELEASE);
#endif
        printf("Original HID wait iteration=%u mask=%u runloop after result=%d\n",i,__c11_atomic_load(&observed,__ATOMIC_ACQUIRE),runloop_result); fflush(0);
        printf("Original HID wait iteration=%u mask=%u usleep before\n",i,__c11_atomic_load(&observed,__ATOMIC_ACQUIRE)); fflush(0);
        int sleep_result=usleep(50000);
        printf("Original HID wait iteration=%u mask=%u usleep after result=%d\n",i,__c11_atomic_load(&observed,__ATOMIC_ACQUIRE),sleep_result); fflush(0);
    }
#ifdef XSIM_HID_RUNLOOP_ACTIVITY_TRACE
    activity_summary();
    CFRunLoopObserverInvalidate(activity_observer); CFRelease(activity_observer);
#endif
    unsigned seen=__c11_atomic_load(&observed,__ATOMIC_ACQUIRE);
    printf("Original HID cleanup begin callbacks mask=%u\n",seen); fflush(0);
    XSIM_CLOSE_FIELD("after_callbacks");
    printf("Original HID cleanup remove_callback before\n"); fflush(0);
    set_callback(system,0,0,0);
    printf("Original HID cleanup remove_callback after\n"); fflush(0);
    XSIM_CLOSE_FIELD("after_remove_callback");
#ifdef XSIM_HID_CLOSE_SIGNAL_RECORD
    /* Diagnostic only: original IOHIDEventSystemClose always faults on this
     * IOKit because the notification-port field it passes is never assigned
     * (display-hid-close-field-capture-v1). Only this recorder calls it. */
    if(xsim_close_arm(close_system)) return 15;
    XSIM_CLOSE_FIELD("before_close");
    printf("Original HID cleanup close_system before\n"); fflush(0);
    close_system(system,0);
    printf("Original HID cleanup close_system after\n"); fflush(0);
    if(xsim_close_disarm()) return 15;
#else
    /* Default cleanup matches original consumers: no IOHIDEventSystemClose;
     * CFRelease takes the __IOHIDEventSystemRelease path, which NULL-checks
     * the notification-port field before IONotificationPortDestroy. */
    printf("Original HID cleanup close_system skipped: original IOKit never assigns the notification-port field; process-lifetime policy; resolved close=%p not called\n",
           (void *)close_system); fflush(0);
#endif
    printf("Original HID cleanup release_system before\n"); fflush(0);
    CFRelease(system);
    printf("Original HID cleanup release_system after\n"); fflush(0);
    printf("Original HID cleanup clear_parent before\n"); fflush(0);
    clear_parent();
    printf("Original HID cleanup clear_parent after\n"); fflush(0);
#ifdef XSIM_HID_PUBLIC_STOP_CONTROL
    printf("HID public-stop cleanup release_retained_runloop before requested=%u completed=%u\n",
           __c11_atomic_load(&stop_requested,__ATOMIC_ACQUIRE),__c11_atomic_load(&stop_completed,__ATOMIC_ACQUIRE)); fflush(0);
    CFRelease(stop_runloop);
    printf("HID public-stop cleanup release_retained_runloop after\n"); fflush(0);
#endif
    printf("Original HID cleanup pool_pop before\n"); fflush(0);
    objc_autoreleasePoolPop(pool);
    printf("Original HID cleanup pool_pop after\n"); fflush(0);
    printf("Original HID consumer callbacks mask=%u; local event-system %s; original manager uses process lifetime; application input=false\n",seen,
#ifdef XSIM_HID_CLOSE_SIGNAL_RECORD
           "closed"
#else
           "released without close"
#endif
           ); fflush(0);
#ifdef XSIM_HID_PUBLIC_STOP_CONTROL
    if(!__c11_atomic_load(&stop_completed,__ATOMIC_ACQUIRE)) return 13;
#endif
    return spawned && seen==7?0:7;
}
