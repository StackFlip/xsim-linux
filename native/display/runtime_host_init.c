/* Configure real host endpoints before an original Simulator child main.
 * The child keeps its original bootstrap namespace. No standalone fallback
 * is permitted. Existing adapters retain actual parent send references. */
#include "apple_image.h"
#include "bootstrap_legacy.h"

extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_get_refs(uint32_t, uint32_t, int, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern const char *getenv(const char *), *getprogname(void);
extern int getpid(void), printf(const char *, ...), fflush(void *), *__error(void);
extern unsigned getuid(void), geteuid(void);
extern void _exit(int);

static int ready, attempted, last_result;
static void (*clear_surface)(void), (*clear_hid)(void), (*set_sfb)(uint32_t);

int xsim_runtime_host_status(void) { return ready ? 7 : 0; }
int xsim_runtime_host_result(void) { return last_result; }

static int equal(const char *a, const char *b)
{
    if (!a || !b) return 0;
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

int xsim_runtime_host_initialize(void)
{
    if (ready) return 0;
    if (attempted) return last_result ? last_result : 16;
    attempted = 1;
    uint32_t child = 0, parent = 0, server = 0, after = 0, type = 0;
    uint32_t refs_before = 0, refs_configured = 0;
    int surface_configured = 0, hid_configured = 0, sfb_configured = 0;
    int result = 0;
    const char *phase = "adapter_api";
    int (*use_surface)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    int (*use_hid)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_hid_host_use_parent_port");
    int (*use_xpc)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    clear_surface = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_clear_parent_port");
    clear_hid = dlsym((void *)(intptr_t)-2, "xsim_hid_host_clear_parent_port");
    if (!use_surface || !use_hid || !use_xpc || !clear_surface || !clear_hid) { result = 45; goto done; }

    phase = "original_xpc_image";
    void *xpc = dlopen("/usr/lib/system/libxpc.dylib", 2);
    void *dictionary_type = xpc ? dlsym(xpc, "_xpc_type_dictionary") : 0;
    struct xsim_dl_info info = {0};
    if (!dictionary_type || !dladdr(dictionary_type, &info) ||
        !xsim_apple_image_uuid(dictionary_type, "5c74d94fa65c39d3823c1f19b994db3d")) { result = 45; goto done; }
    /* An inserted HID adapter interposes bootstrap_look_up. Read the original
     * export from this UUID-checked image so the canonical child lookup always
     * executes Apple's actual modern bootstrap implementation. */
    static const unsigned char lookup_gate[] = {0x55,0x48,0x89,0xe5,0x48,0x83,0xec,0x20,
                                               0x48,0x8b,0x05,0x9f,0xe2,0x02,0,0x48};
    const unsigned char *lookup = (const unsigned char *)info.base + 0x161ca;
    for (unsigned i = 0; i < sizeof(lookup_gate); ++i)
        if (lookup[i] != lookup_gate[i]) { result = 45; goto done; }
    int (*original_lookup)(uint32_t, const char *, uint32_t *) = (void *)lookup;
    phase = "original_xpc_shmem_provider";
    if (use_xpc("/usr/lib/system/libxpc.dylib")) { result = *__error(); goto done; }

    phase = "child_bootstrap";
    result = task_get_special_port(mach_task_self_, 4, &child);
    if (result || !child) { if (!result) result = 15; goto done; }
    phase = "original_parent_endpoint_lookup";
    result = original_lookup(child, "com.apple.CoreSimulator.host.bootstrap_port", &parent);
    printf("Runtime host initializer original endpoint lookup: pid=%d uid=%u euid=%u child=%u result=%d parent=%u UUID=5c74d94fa65c39d3823c1f19b994db3d\n",
           getpid(), getuid(), geteuid(), child, result, parent); fflush(0);
    if (result || !parent) { if (!result) result = 15; goto done; }
    phase = "actual_parent_send_right";
    result = mach_port_type(mach_task_self_, parent, &type);
    if (result || !(type & 0x10000)) { if (!result) result = 17; goto done; }
    result = mach_port_get_refs(mach_task_self_, parent, 0, &refs_before);
    if (result) goto done;

    phase = "iosurface_parent_configuration";
    result = use_surface(parent);
    if (result) goto done;
    surface_configured = 1;
    phase = "hid_parent_configuration";
    result = use_hid(parent);
    if (result) goto done;
    hid_configured = 1;
    result = mach_port_get_refs(mach_task_self_, parent, 0, &refs_configured);
    if (result) goto done;

    phase = "original_sfb_image";
    const char *sfb_path = getenv("SIMULATOR_FRAMEBUFFER_FRAMEWORK");
    if (!sfb_path || sfb_path[0] != '/') { result = 22; goto done; }
    void *sfb = dlopen(sfb_path, 2);
    set_sfb = sfb ? dlsym(sfb, "_SFBSetServerPort") : 0;
    uint32_t (*get_sfb)(void) = sfb ? dlsym(sfb, "_SFBGetServerPort") : 0;
    struct xsim_dl_info sfb_info = {0};
    if (!set_sfb || !get_sfb || !dladdr(set_sfb, &sfb_info) ||
        !xsim_apple_image_uuid(set_sfb, "2558e10ed0373bedabcdf81a7285e6c9") ||
        (uintptr_t)set_sfb - (uintptr_t)sfb_info.base != 0x9533 ||
        (uintptr_t)get_sfb - (uintptr_t)sfb_info.base != 0x95a0) { result = 45; goto done; }
    phase = "actual_sfb_host_lookup";
    result = xsim_bootstrap_legacy_lookup(parent, "com.apple.CoreSimulator.SimFramebufferServer", &server);
    if (result || !server) { if (!result) result = 15; goto done; }
    result = mach_port_type(mach_task_self_, server, &type);
    if (result || !(type & 0x10000)) { if (!result) result = 17; goto done; }
    /* The original setter returns before unlock when given its current port.
     * Initialization calls it exactly once, before original consumer startup. */
    phase = "original_sfb_setter";
    set_sfb(server);
    sfb_configured = 1;
    if (get_sfb() != server) { result = 15; goto done; }
    phase = "child_namespace_unchanged";
    result = task_get_special_port(mach_task_self_, 4, &after);
    if (result || after != child) { if (!result) result = 15; goto done; }
    printf("Runtime host initializer configured actual authorities: pid=%d parent=%u refs_before=%u refs_after_adapters=%u sfb=%u child_before=%u child_after=%u unchanged=1; rendering_and_input_verified=0\n",
           getpid(), parent, refs_before, refs_configured, server, child, after); fflush(0);
    ready = 1;

done:
    if (result) {
        if (sfb_configured) set_sfb(0);
        if (hid_configured) clear_hid();
        if (surface_configured) clear_surface();
    }
    if (server) mach_port_deallocate(mach_task_self_, server);
    if (parent) mach_port_deallocate(mach_task_self_, parent);
    if (after) mach_port_deallocate(mach_task_self_, after);
    if (child) mach_port_deallocate(mach_task_self_, child);
    last_result = result;
    printf("Runtime host initializer completed: pid=%d phase=%s result=%d ready_mask=%d\n",
           getpid(), phase, result, xsim_runtime_host_status()); fflush(0);
    return result;
}

/* This explicit cleanup API is for bounded authority probes after consumers
 * finish. Injected original daemons retain their configuration for task life. */
void xsim_runtime_host_clear(void)
{
    if (!ready) return;
    set_sfb(0); clear_hid(); clear_surface(); ready = 0;
}

__attribute__((constructor)) static void configure_runtime_child(void)
{
    if (equal(getprogname(), "xpcproxy_sim")) return;
    const char *enabled = getenv("XSIM_RUNTIME_HOST_INIT");
    if (!enabled || equal(enabled, "0")) return;
    int result = equal(enabled, "1") ? xsim_runtime_host_initialize() : 22;
    if (result) {
        printf("Runtime host initializer required initialization failed: result=%d exit=78\n", result); fflush(0);
        _exit(78);
    }
}
