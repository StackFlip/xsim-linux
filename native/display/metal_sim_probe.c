/* Platform-7 ios26.5-simulator standalone probe for Apple's real
 * MTLCreateSystemDefaultDevice() and MTLSimDriver handshake/ops. */
#include "apple_image.h"
#include <stddef.h>
#include <stdint.h>

extern void *MTLCreateSystemDefaultDevice(void);
extern int printf(const char *, ...), fflush(void *), snprintf(char *, size_t, const char *, ...);
extern const char *getenv(const char *), *getprogname(void);
extern int getpid(void);
extern unsigned getuid(void), geteuid(void);
extern uint32_t mach_task_self_, bootstrap_port;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern void *objc_autoreleasePoolPush(void), *sel_registerName(const char *);
extern void objc_autoreleasePoolPop(void *), objc_release(void *);
extern void *objc_msgSend(void *, void *, ...);
extern void *object_getClass(void *);
extern const char *class_getName(void *);
extern const void *CFStringCreateWithCString(const void *, const char *, unsigned);
extern void CFRelease(const void *);

#define METAL_UUID "47c21de1a3403e72aa24125f07a40b5c"
#define MTLSIMDRIVER_UUID "1b77a223cc083c90acf2401df0d4b14a"

static void check_lookup(const char *label, uint32_t bp, const char *service)
{
    if (!bp) {
        printf("metal_probe lookup scope=%s service=%s skipped_zero_port=1\n", label, service);
        fflush(0);
        return;
    }
    uint32_t port = 0, ptype = 0;
    int rc = bootstrap_look_up(bp, service, &port);
    int trc = port ? mach_port_type(mach_task_self_, port, &ptype) : -1;
    printf("metal_probe lookup scope=%s bp=%u service=%s rc=%d port=%u type_rc=%d type=0x%x\n",
           label, bp, service, rc, port, trc, ptype);
    fflush(0);
    if (port) mach_port_deallocate(mach_task_self_, port);
}

static int responds_to(void *obj, const char *sel_name)
{
    unsigned char (*fn)(void *, void *, void *) = (void *)objc_msgSend;
    return obj ? fn(obj, sel_registerName("respondsToSelector:"), sel_registerName(sel_name)) != 0 : 0;
}

static const char *nsstring_utf8(void *nsstr)
{
    if (!nsstr) return "<null>";
    const char *(*fn)(void *, void *) = (void *)objc_msgSend;
    const char *s = fn(nsstr, sel_registerName("UTF8String"));
    return s ? s : "<null-utf8>";
}

int main(void)
{
    void *pool = objc_autoreleasePoolPush();
    const char *prog = getprogname();
    const char *sw = getenv("XSIM_CA_SOFTWARE_RENDERER");
    uint32_t task_bp = 0, task_bp_type = 0;
    int tbp_rc = task_get_special_port(mach_task_self_, 4, &task_bp);
    int tbp_type_rc = task_bp ? mach_port_type(mach_task_self_, task_bp, &task_bp_type) : -1;

    struct xsim_dl_info metal_info = {0};
    int metal_dl = dladdr((const void *)MTLCreateSystemDefaultDevice, &metal_info);
    int metal_uuid_ok = xsim_apple_image_uuid((const void *)MTLCreateSystemDefaultDevice, METAL_UUID);

    printf("metal_probe start pid=%d uid=%u euid=%u progname=%s XSIM_CA_SOFTWARE_RENDERER=%s\n",
           getpid(), getuid(), geteuid(), prog ? prog : "<null>", sw ? sw : "<unset>");
    printf("metal_probe metal_image dladdr=%d path=%s base=%p uuid_ok=%d expected_uuid=%s\n",
           metal_dl, metal_dl && metal_info.path ? metal_info.path : "<unknown>",
           metal_info.base, metal_uuid_ok, METAL_UUID);
    printf("metal_probe bootstrap global=%u task_bp_rc=%d task_bp=%u task_bp_type_rc=%d task_bp_type=0x%x\n",
           bootstrap_port, tbp_rc, task_bp, tbp_type_rc, task_bp_type);
    fflush(0);

    char specific[256];
    snprintf(specific, sizeof(specific), "com.apple.metal.simulator.%s", prog ? prog : "");
    check_lookup("task_bp", task_bp, specific);
    check_lookup("task_bp", task_bp, "com.apple.metal.simulator");
    check_lookup("task_bp", task_bp, "com.apple.CoreSimulator.host.bootstrap_port");
    if (bootstrap_port && bootstrap_port != task_bp) {
        check_lookup("global_bp", bootstrap_port, "com.apple.metal.simulator");
    }

    printf("metal_probe calling MTLCreateSystemDefaultDevice()...\n");
    fflush(0);
    void *device = MTLCreateSystemDefaultDevice();
    printf("metal_probe MTLCreateSystemDefaultDevice=%p bootstrap_global_after=%u\n",
           device, bootstrap_port);
    fflush(0);

    if (task_bp) mach_port_deallocate(mach_task_self_, task_bp);

    if (!device) {
        printf("metal_probe result status=no_device\n");
        fflush(0);
        objc_autoreleasePoolPop(pool);
        return 1;
    }

    void *cls = object_getClass(device);
    const char *cls_name = cls ? class_getName(cls) : "<null>";
    struct xsim_dl_info drv_info = {0};
    int drv_dl = cls ? dladdr(cls, &drv_info) : 0;
    int drv_uuid_ok = cls ? xsim_apple_image_uuid(cls, MTLSIMDRIVER_UUID) : 0;

    void *(*msg_ptr)(void *, void *) = (void *)objc_msgSend;
    uint64_t (*msg_u64)(void *, void *) = (void *)objc_msgSend;
    uint32_t (*msg_u32)(void *, void *) = (void *)objc_msgSend;

    void *ns_name = responds_to(device, "name") ? msg_ptr(device, sel_registerName("name")) : 0;
    uint64_t reg_id = responds_to(device, "registryID") ? msg_u64(device, sel_registerName("registryID")) : 0;
    uint64_t max_buf = responds_to(device, "maxBufferLength") ? msg_u64(device, sel_registerName("maxBufferLength")) : 0;
    int has_deser = responds_to(device, "deserializerVersion");
    uint32_t deser_ver = has_deser ? msg_u32(device, sel_registerName("deserializerVersion")) : 0xffffffffu;
    int has_prof = responds_to(device, "simulatorHostFeatureProfile");
    uint64_t host_prof = has_prof ? msg_u64(device, sel_registerName("simulatorHostFeatureProfile")) : 0xffffffffffffffffULL;

    printf("metal_probe device ptr=%p class=%s driver_dladdr=%d driver_path=%s driver_uuid_ok=%d\n",
           device, cls_name, drv_dl,
           drv_dl && drv_info.path ? drv_info.path : "<unknown>", drv_uuid_ok);
    printf("metal_probe props name=\"%s\" registryID=0x%llx maxBufferLength=%llu has_deserializerVersion=%d deserializerVersion=%u has_simulatorHostFeatureProfile=%d simulatorHostFeatureProfile=%llu (0x%llx)\n",
           nsstring_utf8(ns_name), (unsigned long long)reg_id, (unsigned long long)max_buf,
           has_deser, deser_ver, has_prof,
           (unsigned long long)host_prof, (unsigned long long)host_prof);
    fflush(0);

    void *queue = responds_to(device, "newCommandQueue")
        ? msg_ptr(device, sel_registerName("newCommandQueue")) : 0;
    printf("metal_probe op newCommandQueue=%p class=%s\n",
           queue, queue ? class_getName(object_getClass(queue)) : "<null>");
    fflush(0);
    if (queue) objc_release(queue);

    void *(*new_buf)(void *, void *, size_t, uint64_t) = (void *)objc_msgSend;
    void *buf = responds_to(device, "newBufferWithLength:options:")
        ? new_buf(device, sel_registerName("newBufferWithLength:options:"), (size_t)4096, (uint64_t)0) : 0;
    uint64_t buf_len = (buf && responds_to(buf, "length")) ? msg_u64(buf, sel_registerName("length")) : 0;
    printf("metal_probe op newBufferWithLength_4096=%p class=%s length=%llu\n",
           buf, buf ? class_getName(object_getClass(buf)) : "<null>",
           (unsigned long long)buf_len);
    fflush(0);
    if (buf) objc_release(buf);

    static unsigned char sentinel_page[4096];
    static const char sentinel[] = "XSIM-SHMEM-2026";
    for (size_t i = 0; i < sizeof(sentinel); ++i) sentinel_page[i] = (unsigned char)sentinel[i];
    void *(*new_buf_bytes)(void *, void *, const void *, size_t, uint64_t) = (void *)objc_msgSend;
    void *buf_bytes = responds_to(device, "newBufferWithBytes:length:options:")
        ? new_buf_bytes(device, sel_registerName("newBufferWithBytes:length:options:"),
                        sentinel_page, sizeof(sentinel_page), (uint64_t)0) : 0;
    uint64_t buf_bytes_len = (buf_bytes && responds_to(buf_bytes, "length"))
        ? msg_u64(buf_bytes, sel_registerName("length")) : 0;
    printf("metal_probe op newBufferWithBytes_4096=%p class=%s length=%llu\n",
           buf_bytes, buf_bytes ? class_getName(object_getClass(buf_bytes)) : "<null>",
           (unsigned long long)buf_bytes_len);
    fflush(0);
    if (buf_bytes) objc_release(buf_bytes);

    const char *src_c =
        "#include <metal_stdlib>\n"
        "using namespace metal;\n"
        "kernel void step2_noop(device uint *out [[buffer(0)]], uint id [[thread_position_in_grid]]) {\n"
        "    out[id] = id;\n"
        "}\n";
    const void *src_cf = CFStringCreateWithCString(0, src_c, 0x08000100u);
    void *err = 0;
    void *(*new_lib)(void *, void *, const void *, void *, void **) = (void *)objc_msgSend;
    void *lib = (src_cf && responds_to(device, "newLibraryWithSource:options:error:"))
        ? new_lib(device, sel_registerName("newLibraryWithSource:options:error:"), src_cf, 0, &err) : 0;
    if (err) {
        long (*msg_long)(void *, void *) = (void *)objc_msgSend;
        void *domain = responds_to(err, "domain") ? msg_ptr(err, sel_registerName("domain")) : 0;
        long code = responds_to(err, "code") ? msg_long(err, sel_registerName("code")) : 0;
        void *desc = responds_to(err, "localizedDescription") ? msg_ptr(err, sel_registerName("localizedDescription")) : 0;
        printf("metal_probe op newLibraryWithSource=%p error=%p domain=\"%s\" code=%ld desc=\"%s\"\n",
               lib, err, nsstring_utf8(domain), code, nsstring_utf8(desc));
    } else {
        printf("metal_probe op newLibraryWithSource=%p class=%s error=0x0\n",
               lib, lib ? class_getName(object_getClass(lib)) : "<null>");
    }
    fflush(0);
    if (lib) objc_release(lib);
    if (src_cf) CFRelease(src_cf);

    objc_release(device);
    printf("metal_probe result status=device_ok\n");
    fflush(0);
    objc_autoreleasePoolPop(pool);
    return 0;
}
