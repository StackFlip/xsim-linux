/* Exercise the unchanged QuartzCore registration contract in an explicitly
 * staged managed job. This is an original-library component, not backboardd. */
#include "apple_image.h"
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern int printf(const char *, ...), fflush(void *);
extern uint32_t mach_task_self_, bootstrap_port;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);

int main(void)
{
    printf("ca_server_probe original_library_component=1 simulator_acceptance=0\n"); fflush(0);
    void *ca = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", 2);
    void *xpc = dlopen("/usr/lib/system/libxpc.dylib", 2);
    void *object = ca ? dlsym(ca, "OBJC_CLASS_$_CADisplay") : 0;
    if (!object || !xpc || !xsim_apple_image_uuid(object, "cfc8fddc7c8a337e85119c201e360279")) return 3;
    unsigned char (*start)(void) = dlsym(ca, "CARenderServerStart");
    unsigned char (*running)(void) = dlsym(ca, "CARenderServerIsRunning");
    unsigned char (*register_name)(const char *) = dlsym(ca, "CARenderServerRegister");
    void (*stop)(void) = dlsym(ca, "CARenderServerShutdown");
    int (*lookup)(uint32_t, const char *, uint32_t *) = dlsym(xpc, "bootstrap_look_up");
    void *(*selector)(const char *) = dlsym((void *)(intptr_t)-2, "sel_registerName");
    void *(*send)(void *, void *, ...) = dlsym((void *)(intptr_t)-2, "objc_msgSend");
    if (!start || !running || !register_name || !stop || !lookup || !selector || !send) return 4;
    uint32_t context = 0, port = 0, type = 0;
    int result = task_get_special_port(mach_task_self_, 4, &context);
    printf("ca_server_probe task_bootstrap result=%d actual=%u lazy_global=%u running=%u\n",
           result, context, bootstrap_port, running()); fflush(0);
    if (result || !context) return 5;
    printf("ca_server_probe original_start_begin=1\n"); fflush(0);
    unsigned char started = start();
    printf("ca_server_probe original_start_return=%u running=%u bootstrap_global=%u\n",
           started, running(), bootstrap_port); fflush(0);
    if (!started) return 6;
    printf("ca_server_probe original_register_begin=1 name=com.apple.CARenderServer\n"); fflush(0);
    unsigned char registered = register_name(0);
    printf("ca_server_probe original_register_return=%u\n", registered); fflush(0);
    result = lookup(context, "com.apple.CARenderServer", &port);
    int type_result = port ? mach_port_type(mach_task_self_, port, &type) : -1;
    printf("ca_server_probe original_lookup result=%d port=%u type_result=%d type=0x%x\n",
           result, port, type_result, type); fflush(0);
    if (registered && !result && port) {
        printf("ca_server_probe original_CADisplay_query_begin=1\n"); fflush(0);
        void *displays = send(object, selector("displays"));
        unsigned long (*count)(void *, void *) = (void *)send;
        printf("ca_server_probe original_CADisplay_query_return object=%p count=%lu\n",
               displays, count(displays, selector("count"))); fflush(0);
    }
    if (port) mach_port_deallocate(mach_task_self_, port);
    mach_port_deallocate(mach_task_self_, context);
    printf("ca_server_probe original_shutdown_begin=1\n"); fflush(0);
    stop();
    printf("ca_server_probe original_shutdown_return running=%u registered=%u\n", running(), registered); fflush(0);
    return registered && !result && (type & 0x10000) ? 0 : 7;
}
