#include "bootstrap_legacy.h"
extern uint32_t mach_task_self_, bootstrap_port;
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_insert_right(uint32_t, uint32_t, uint32_t, int);
extern int mach_port_destroy(uint32_t, uint32_t), mach_port_deallocate(uint32_t, uint32_t);
extern int bootstrap_register(uint32_t, const char *, uint32_t);
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern int snprintf(char *, unsigned long, const char *, ...), getpid(void), printf(const char *, ...);

int main(void)
{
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
