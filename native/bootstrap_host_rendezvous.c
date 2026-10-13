/* Persist genuine managed-host rights in original launchd_sim's namespace.
 * The original liblaunch_sim owns the wire protocol. No Apple file changes. */
#include <stddef.h>
#include <stdint.h>

extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern char *dlerror(void);
extern int dlclose(void *), printf(const char *, ...), fflush(void *);
extern int getpid(void), getuid(void), geteuid(void), strcmp(const char *, const char *);
extern unsigned alarm(unsigned);
extern int usleep(unsigned);

struct dl_info { const char *name; void *base; const char *symbol; void *address; };
extern int dladdr(const void *, struct dl_info *);

static const char *names[] = {
    "com.apple.CoreSimulator.host.bootstrap_port",
    "com.apple.IOSurface.Remote",
    "com.apple.CoreSimulator.SimFramebufferServer",
    "IndigoHIDRegistrationPort"
};

static void result(const char *operation, const char *name, int error, uint32_t port)
{
    printf("operation=%s name=%s result=%d port=%u\n", operation, name, error, port);
    fflush(0);
}

int main(int argc, char **argv)
{
    if (argc != 4) return 64;
    int unregister = !strcmp(argv[1], "unregister") || !strcmp(argv[1], "unregister-parent");
    int parent_only = !strcmp(argv[1], "register-parent") || !strcmp(argv[1], "unregister-parent");
    if (!unregister && strcmp(argv[1], "register") && strcmp(argv[1], "register-parent")) return 64;
    if (getuid() || geteuid()) return 77;
    alarm(120);
    int failed = 0, registered[4] = {0};
    uint32_t parent = 0, ports[4] = {0};
    void *host = 0, *original = 0;
    int (*reg)(const char *, const char *, uint32_t) = 0;
    int (*find)(const char *, const char *, uint32_t *) = 0;
    int (*unreg)(const char *, const char *) = 0;
    printf("host_rendezvous pid=%d uid=%d euid=%d mode=%s\n", getpid(), getuid(), geteuid(), argv[1]);
    int error = task_get_special_port(mach_task_self_, 4, &parent);
    result("owned_host_bootstrap", "parent", error, parent);
    if (error || !parent) { failed = 1; goto cleanup; }
    host = dlopen("/usr/lib/system/liblaunch.dylib", 2);
    original = dlopen(argv[2], 2);
    if (!host || !original) { printf("dlopen_error=%s\n", dlerror()); failed = 1; goto cleanup; }
    int (*context)(uint32_t, uint32_t, uint32_t *) = dlsym(host, "vproc_mig_lookup_per_user_context");
    reg = dlsym(original, "launch_sim_register_endpoint");
    find = dlsym(original, "launch_sim_find_endpoint");
    unreg = dlsym(original, "launch_sim_unregister_endpoint");
    if (!context || !reg || !find || !unreg) {
        printf("dlsym_error=%s\n", dlerror()); failed = 1; goto cleanup;
    }
    struct dl_info info = {0};
    if (!dladdr((const void *)reg, &info)) { failed = 1; goto cleanup; }
    printf("original_client_image=%s\n", info.name);
    /* Pinned launchd/src/job.defs and independently verified v8 root context. */
    error = context(parent, 0, &ports[0]);
    result("real_managed_host_context", names[0], error, ports[0]);
    if (error || !ports[0]) { failed = 1; goto cleanup; }
    for (unsigned i = 1; i < 4; ++i) {
        for (unsigned attempt = 0; ; ++attempt) {
            error = bootstrap_look_up(ports[0], names[i], &ports[i]);
            result("direct_managed_host_lookup", names[i], error, ports[i]);
            if (error != 1102 || attempt >= 599) break;
            if (usleep(100000)) { failed = 1; goto cleanup; }
        }
        if (error || !ports[i]) { failed = 1; goto cleanup; }
    }
    for (unsigned i = 0; i < 4; ++i) {
        uint32_t type = 0;
        error = mach_port_type(mach_task_self_, ports[i], &type);
        result("actual_right_type", names[i], error, type);
        if (error || !(type & 0x10000)) { failed = 1; goto cleanup; }
    }
    for (unsigned i = 0; i < (parent_only ? 1u : 4u); ++i) {
        uint32_t found = 0;
        error = find(argv[3], names[i], &found);
        result("original_find_before", names[i], error, found);
        int existing = !error && found;
        int same = existing && found == ports[i];
        if (found && mach_port_deallocate(mach_task_self_, found)) { failed = 1; goto cleanup; }
        if (existing && !same) {
            printf("Refusing to replace a different existing endpoint: %s\n", names[i]);
            failed = 1; goto cleanup;
        }
        if (unregister) {
            if (!same) { failed = 1; goto cleanup; }
            error = unreg(argv[3], names[i]);
            result("original_unregister", names[i], error, 0);
            if (error) { failed = 1; goto cleanup; }
            found = 0;
            error = find(argv[3], names[i], &found);
            result("original_find_after_unregister", names[i], error, found);
            if (found) mach_port_deallocate(mach_task_self_, found);
            if (!error || found) { failed = 1; goto cleanup; }
        } else {
            if (!same) {
                error = reg(argv[3], names[i], ports[i]);
                result("original_register", names[i], error, ports[i]);
                if (error) { failed = 1; goto cleanup; }
                registered[i] = 1;
            }
            found = 0;
            error = find(argv[3], names[i], &found);
            result("original_find_after", names[i], error, found);
            same = !error && found && found == ports[i];
            if (found && mach_port_deallocate(mach_task_self_, found)) same = 0;
            if (!same) { failed = 1; goto cleanup; }
        }
    }
cleanup:
    if (failed && unreg) {
        for (unsigned i = 0; i < 4; ++i) if (registered[i]) {
            error = unreg(argv[3], names[i]);
            result("rollback_original_registration", names[i], error, 0);
        }
    }
    for (unsigned i = 0; i < 4; ++i) if (ports[i]) {
        error = mach_port_deallocate(mach_task_self_, ports[i]);
        result("local_right_cleanup", names[i], error, ports[i]);
        if (error) failed = 1;
    }
    if (parent && mach_port_deallocate(mach_task_self_, parent)) failed = 1;
    if (original && dlclose(original)) failed = 1;
    if (host && dlclose(host)) failed = 1;
    alarm(0);
    printf("actual_managed_services_verified=%d original_endpoints_verified=%u mode=%s simulator_boot_verified=0\n",
           !failed, failed ? 0u : parent_only ? 1u : 4u, argv[1]);
    fflush(0);
    return failed ? 1 : 0;
}
