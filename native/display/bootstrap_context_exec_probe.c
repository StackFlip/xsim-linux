/* Execute an owned platform-7 component with an actual host per-user
 * bootstrap right. This changes only this launcher's task special port.
 * It does not change uid, another task, or the original runtime files. */
#include "bootstrap_legacy.h"
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int task_set_special_port(uint32_t, int, uint32_t);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern unsigned getuid(void), geteuid(void);
extern int getpid(void), printf(const char *, ...), fflush(void *);
extern int snprintf(char *, unsigned long, const char *, ...);
extern int setenv(const char *, const char *, int), execv(const char *, char *const *);
extern int *__error(void);

int main(int argc, char **argv)
{
    if (argc < 5) {
        printf("Usage: bootstrap-context-exec <runtime-overlay> <device-home> <insert-library> <component> [arguments...]\n");
        return 2;
    }
    uint32_t parent = 0, context = 0, selected = 0;
    int result = task_get_special_port(mach_task_self_, 4, &parent);
    if (!result) result = xsim_bootstrap_legacy_user_context(parent, &context);
    if (!result) result = task_set_special_port(mach_task_self_, 4, context);
    if (!result) result = task_get_special_port(mach_task_self_, 4, &selected);
    printf("Public host context selection: pid=%d uid=%u euid=%u result=%d parent=%u context=%u selected=%u same_right=%d\n",
           getpid(), getuid(), geteuid(), result, parent, context, selected,
           context && selected == context);
    fflush(0);
    int valid = !result && context && selected == context;
    if (parent) mach_port_deallocate(mach_task_self_, parent);
    if (context) mach_port_deallocate(mach_task_self_, context);
    if (selected) mach_port_deallocate(mach_task_self_, selected);
    if (!valid) return 3;
    const char *root_keys[] = {"DYLD_ROOT_PATH", "IPHONE_SIMULATOR_ROOT", "SIMULATOR_ROOT"};
    const char *home_keys[] = {"HOME", "CFFIXED_USER_HOME", "SIMULATOR_SHARED_RESOURCES_DIRECTORY", "IPHONE_SHARED_RESOURCES_DIRECTORY"};
    for (unsigned i = 0; i < sizeof(root_keys) / sizeof(root_keys[0]); ++i)
        if (setenv(root_keys[i], argv[1], 1)) return 4;
    for (unsigned i = 0; i < sizeof(home_keys) / sizeof(home_keys[0]); ++i)
        if (setenv(home_keys[i], argv[2], 1)) return 4;
    char temporary[4096];
    int length = snprintf(temporary, sizeof(temporary), "%s/tmp/", argv[2]);
    if (length < 0 || (unsigned)length >= sizeof(temporary) || setenv("TMPDIR", temporary, 1)) return 4;
    if (setenv("XSIM_IOSURFACE_HOST_BRIDGE", "1", 1) ||
        setenv("DYLD_INSERT_LIBRARIES", argv[3], 1)) return 4;
    execv(argv[4], argv + 4);
    printf("Owned component exec failed: errno=%d\n", *__error());
    return 5;
}
