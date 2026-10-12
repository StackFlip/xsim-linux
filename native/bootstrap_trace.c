/* Observe the original host trampoline handshake/spawn without changing it. */
#include <stdint.h>
#include <stddef.h>
extern int bootstrap_check_in(uint32_t, const char *, uint32_t *);
extern int posix_spawn(int *, const char *, const void *, const void *, char *const *, char *const *);
extern int posix_spawnattr_getflags(const void *, short *);
extern int fprintf(void *, const char *, ...);
extern void *__stderrp;
extern int strncmp(const char *, const char *, size_t);

typedef int (*check_in_function)(uint32_t, const char *, uint32_t *);
typedef int (*spawn_function)(int *, const char *, const void *, const void *, char *const *, char *const *);
struct check_in_record { check_in_function replacement, original; };
struct spawn_record { spawn_function replacement, original; };
static int observed_check_in(uint32_t, const char *, uint32_t *);
static int observed_spawn(int *, const char *, const void *, const void *, char *const *, char *const *);
__attribute__((used, section("__DATA,__interpose")))
static const struct check_in_record check_in = {observed_check_in, bootstrap_check_in};
__attribute__((used, section("__DATA,__interpose")))
static const struct spawn_record spawn = {observed_spawn, posix_spawn};

static int observed_check_in(uint32_t bootstrap, const char *name, uint32_t *port)
{
    int result = ((const volatile struct check_in_record *)&check_in)->original(bootstrap, name, port);
    fprintf(__stderrp, "XSIM_CHECK_IN name=%s result=%d port=%u\n", name, result, result ? 0 : *port);
    return result;
}

static int observed_spawn(int *pid, const char *path, const void *actions, const void *attributes,
                          char *const *arguments, char *const *environment)
{
    short flags = 0;
    if (attributes) posix_spawnattr_getflags(attributes, &flags);
    fprintf(__stderrp, "XSIM_SPAWN path=%s flags=%u argv0=%s\n", path, (unsigned short)flags,
            arguments && arguments[0] ? arguments[0] : "<none>");
    if (environment) for (size_t i = 0; environment[i]; ++i) {
        if (!strncmp(environment[i], "DYLD_ROOT_PATH=", 15) ||
            !strncmp(environment[i], "IPHONE_SIMULATOR_ROOT=", 22) ||
            !strncmp(environment[i], "SIMULATOR_ROOT=", 15) ||
            !strncmp(environment[i], "SIMULATOR_SHARED_RESOURCES_DIRECTORY=", 37))
            fprintf(__stderrp, "XSIM_CHILD_ENV %s\n", environment[i]);
    }
    int result = ((const volatile struct spawn_record *)&spawn)->original(pid, path, actions, attributes,
                                                                            arguments, environment);
    fprintf(__stderrp, "XSIM_SPAWN_RETURN result=%d pid=%d\n", result, result || !pid ? -1 : *pid);
    return result;
}
