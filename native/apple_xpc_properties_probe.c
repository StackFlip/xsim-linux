/* One self-PID AppServerSupport-style query through original Apple libxpc.
 * No bootstrap override, serializer change, object edit or protocol fallback. */
#include "display/xpc_abi.h"
extern uint32_t mach_task_self_, bootstrap_port;
extern int getpid(void), printf(const char *, ...), fflush(void *), usleep(unsigned);
extern int *__error(void);
extern unsigned getuid(void), geteuid(void);
extern int task_info(uint32_t, int, void *, uint32_t *);
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int proc_pidinfo(int, int, uint64_t, void *, int);
extern void *dlsym(void *, const char *);
extern const char *dlerror(void);
extern void free(void *);
extern void xpc_dictionary_set_int64(xpc_object_t, const char *, int64_t);
struct image { const char *path; const void *base; const char *symbol; const void *address; };
extern int dladdr(const void *, struct image *);
struct short_info {
    uint32_t pid, ppid, pgid, status;
    char command[16];
    uint32_t flags, uid, gid, ruid, rgid, svuid, svgid, reserved;
};
_Static_assert(sizeof(struct short_info) == 64, "proc_bsdshortinfo ABI");
typedef int (*service_routine)(int, xpc_object_t, xpc_object_t *);
static void image_for(const char *label, const void *address)
{
    struct image image = {0};
    int found = dladdr(address, &image);
    printf("properties_image label=%s found=%d address=%p path=%s symbol=%s\n",
           label, found, address, found ? image.path : "<unavailable>",
           found && image.symbol ? image.symbol : "<unavailable>");
}
int main(void)
{
    int pid = getpid();
    uint32_t audit[8] = {0}, count = 8, bootstrap = 0;
    int audit_result = task_info(mach_task_self_, 15, audit, &count);
    struct short_info info = {0};
    *__error() = 0;
    int proc_result = proc_pidinfo(pid, 13, 1, &info, sizeof(info));
    int proc_errno = *__error();
    int bootstrap_result = task_get_special_port(mach_task_self_, 4, &bootstrap);
    printf("properties_identity pid=%d uid=%u euid=%u audit_result=%d count=%u audit=%u,%u,%u,%u,%u,%u,%u,%u proc_result=%d proc_errno=%d proc_pid=%u proc_parent=%u global_bootstrap=%u actual_bootstrap=%u bootstrap_result=%d serializer_override=none\n",
           pid, getuid(), geteuid(), audit_result, count, audit[0], audit[1],
           audit[2], audit[3], audit[4], audit[5], audit[6], audit[7],
           proc_result, proc_errno, info.pid, info.ppid, bootstrap_port,
           bootstrap, bootstrap_result);
    image_for("xpc", (const void *)xpc_dictionary_create);
    image_for("libc", (const void *)printf);
    image_for("proc", (const void *)proc_pidinfo);
    dlerror();
    /* Darwin RTLD_DEFAULT, verified against the existing SDK dlfcn.h. */
    service_routine routine = (service_routine)dlsym((void *)(intptr_t)-2,
                                                    "_xpc_service_routine");
    const char *symbol_error = dlerror();
    printf("properties_api symbol=_xpc_service_routine address=%p error=%s\n",
           (const void *)routine, symbol_error ? symbol_error : "<none>");
    if (routine) image_for("service_routine", (const void *)routine);
    fflush(0);
    usleep(1000000); /* Independent live NSpid/start/mapped-image snapshot. */
    int result = 77;
    if (audit_result || count != 8 || audit[5] != (uint32_t)pid || !audit[7] ||
        proc_result != (int)sizeof(info) || info.pid != (uint32_t)pid ||
        bootstrap_result || !bootstrap) {
        result = 10;
    } else if (routine && !symbol_error) {
        xpc_object_t request = xpc_dictionary_create(0, 0, 0), reply = 0;
        if (!request) {
            result = 11;
        } else {
            xpc_dictionary_set_int64(request, "pid", (int64_t)pid);
            printf("properties_call routine=712 target_pid=%d request=%p initial_reply=%p\n",
                   pid, request, reply);
            fflush(0);
            *__error() = 0;
            int status = routine(712, request, &reply), saved_errno = *__error();
            const void *type = reply ? xpc_get_type(reply) : 0;
            int dictionary = reply && type == &_xpc_type_dictionary;
            xpc_object_t attrs = dictionary ? xpc_dictionary_get_value(reply, "attrs") : 0;
            const void *attrs_type = attrs ? xpc_get_type(attrs) : 0;
            char *description = reply ? xpc_copy_description(reply) : 0;
            printf("properties_result signed_status=%d errno=%d reply=%p type=%p dictionary=%d attrs=%p attrs_type=%p description=%.512s\n",
                   status, saved_errno, reply, type, dictionary, attrs, attrs_type,
                   description ? description : "<null>");
            free(description);
            result = status ? 1 : !dictionary || !attrs ? 2 : 0;
            if (reply) xpc_release(reply);
            xpc_release(request);
        }
    }
    int released = bootstrap ? mach_port_deallocate(mach_task_self_, bootstrap) : 0;
    printf("properties_cleanup bootstrap_release=%d diagnostic_exit=%d\n", released, result);
    fflush(0);
    return released ? 12 : result;
}
