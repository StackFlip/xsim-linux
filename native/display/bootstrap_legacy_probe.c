#include "bootstrap_legacy.h"
extern uint32_t mach_task_self_, bootstrap_port;
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_insert_right(uint32_t, uint32_t, uint32_t, int);
extern int mach_port_destroy(uint32_t, uint32_t), mach_port_deallocate(uint32_t, uint32_t);
extern int mach_port_get_refs(uint32_t, uint32_t, int, uint32_t *);
extern int bootstrap_register(uint32_t, const char *, uint32_t);
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern int snprintf(char *, unsigned long, const char *, ...), getpid(void), printf(const char *, ...);
extern unsigned getuid(void), geteuid(void);
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int strcmp(const char *, const char *);

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "--user-context")) {
        uint32_t context = 0, bootstrap_before = 0, bootstrap_after = 0;
        uint32_t context_before = 0, context_after = 0;
        int result = mach_port_get_refs(mach_task_self_, bootstrap_port, 0, &bootstrap_before);
        if (!result) result = xsim_bootstrap_legacy_user_context(bootstrap_port, &context);
        if (!result) result = mach_port_get_refs(mach_task_self_, context, 0, &context_before);
        for (unsigned i = 0; !result && i < 64; ++i) {
            uint32_t returned = 0;
            result = xsim_bootstrap_legacy_user_context(bootstrap_port, &returned);
            if (!result && returned != context) result = 1;
            if (returned && mach_port_deallocate(mach_task_self_, returned)) result = 1;
        }
        if (!result) result = mach_port_get_refs(mach_task_self_, context, 0, &context_after);
        if (!result) result = mach_port_get_refs(mach_task_self_, bootstrap_port, 0, &bootstrap_after);
        if (context_before != context_after || bootstrap_before != bootstrap_after) result = 1;
        printf("actual per-user context64: result=%d context=%u refs=%u/%u borrowed_bootstrap=%u refs=%u/%u uid=%u euid=%u\n",
               result, context, context_before, context_after, bootstrap_port, bootstrap_before, bootstrap_after,
               getuid(), geteuid());
        if (context) mach_port_deallocate(mach_task_self_, context);
        return result ? 3 : 0;
    }
    if (argc == 2) {
        uint32_t original = 0, adapted = 0, borrowed_result = 0;
        uint32_t dedicated = 0;
        int public_result = bootstrap_look_up(bootstrap_port, argv[1], &original);
        int raw_result = xsim_bootstrap_legacy_lookup(bootstrap_port, argv[1], &borrowed_result);
        int dedicated_result = task_get_special_port(mach_task_self_, 4, &dedicated);
        if (!dedicated_result) dedicated_result = xsim_bootstrap_legacy_lookup(dedicated, argv[1], &adapted);
        printf("cross-task service=%s pid=%d uid=%u euid=%u bootstrap=%u dedicated=%u public=%d/%u raw=%d/%u owned=%d/%u\n",
               argv[1], getpid(), getuid(), geteuid(), bootstrap_port, dedicated,
               public_result, original, raw_result, borrowed_result, dedicated_result, adapted);
        int result = public_result || raw_result || dedicated_result || !original ||
                     borrowed_result != original || adapted != original;
        if (original) mach_port_deallocate(mach_task_self_, original);
        if (borrowed_result) mach_port_deallocate(mach_task_self_, borrowed_result);
        if (adapted) mach_port_deallocate(mach_task_self_, adapted);
        if (dedicated) mach_port_deallocate(mach_task_self_, dedicated);
        return result ? 3 : 0;
    }
    if (argc != 1) return 2;
    char name[128], missing[128], overlong[129];
    snprintf(name, sizeof(name), "org.xsim.legacy.lookup.%d", getpid());
    snprintf(missing, sizeof(missing), "org.xsim.legacy.missing.%d", getpid());
    uint32_t listener = 0, original = 0, adapted = 0;
    if (mach_port_allocate(mach_task_self_, 1, &listener) ||
        mach_port_insert_right(mach_task_self_, listener, listener, 20) ||
        bootstrap_register(bootstrap_port, name, listener)) return 2;
    int public_result = bootstrap_look_up(bootstrap_port, name, &original);
    int legacy_result = xsim_bootstrap_legacy_lookup(bootstrap_port, name, &adapted);
    int result = public_result || legacy_result || original != listener || adapted != listener;
    printf("legacy lookup: public=%d raw=%d same real port=%d\n", public_result, legacy_result, !result);
    if (original) mach_port_deallocate(mach_task_self_, original);
    if (adapted) mach_port_deallocate(mach_task_self_, adapted);
    uint32_t bootstrap_before = 0, listener_before = 0, bootstrap_after = 0, listener_after = 0;
    if (mach_port_get_refs(mach_task_self_, bootstrap_port, 0, &bootstrap_before) ||
        mach_port_get_refs(mach_task_self_, listener, 0, &listener_before)) result = 1;
    for (unsigned i = 0; i < 64; ++i) {
        adapted = 0;
        if (xsim_bootstrap_legacy_lookup(bootstrap_port, name, &adapted) || adapted != listener) result = 1;
        if (adapted && mach_port_deallocate(mach_task_self_, adapted)) result = 1;
    }
    if (mach_port_get_refs(mach_task_self_, bootstrap_port, 0, &bootstrap_after) ||
        mach_port_get_refs(mach_task_self_, listener, 0, &listener_after) ||
        bootstrap_before != bootstrap_after || listener_before != listener_after) result = 1;
    printf("legacy repeated lookup64: borrowed bootstrap refs=%u/%u listener refs=%u/%u\n",
           bootstrap_before, bootstrap_after, listener_before, listener_after);
    uint32_t invalid = 123;
    int absent = xsim_bootstrap_legacy_lookup(bootstrap_port, missing, &invalid);
    printf("legacy missing: result=%d port=%u\n", absent, invalid);
    if (absent != 1102 || invalid) result = 1;
    for (unsigned i = 0; i < 128; ++i) overlong[i] = 'x';
    overlong[128] = 0; invalid = 123;
    int bad_name = xsim_bootstrap_legacy_lookup(bootstrap_port, overlong, &invalid);
    printf("legacy invalid name: result=%d port=%u\n", bad_name, invalid);
    if (bad_name != 4 || invalid) result = 1;
    mach_port_destroy(mach_task_self_, listener);
    return result ? 3 : 0;
}
