/* Compare independently acquired context with an actual same-server task's
 * exported bootstrap right. All ports come from public Mach/bootstrap APIs. */
#include "bootstrap_legacy.h"
extern uint32_t mach_task_self_;
extern int task_for_pid(uint32_t, int, uint32_t *);
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int task_info(uint32_t, int, void *, uint32_t *);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_get_refs(uint32_t, uint32_t, int, uint32_t *);
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int getpid(void), printf(const char *, ...);
extern unsigned getuid(void), geteuid(void);
extern long strtol(const char *, char **, int);
struct DlInfo { const char *path; void *base; const char *symbol; void *address; };
extern int dladdr(const void *, struct DlInfo *);

static void audit(const char *label, uint32_t task)
{
    uint32_t token[8] = {0}, count = 8;
    int result = task_info(task, 15, token, &count);
    printf("Public task audit: source=%s result=%d count=%u values=%u,%u,%u,%u,%u,%u,%u,%u\n",
           label, result, count, token[0], token[1], token[2], token[3],
           token[4], token[5], token[6], token[7]);
}

static int lookup(const char *label, uint32_t context, const char *service)
{
    uint32_t public_port = 0, raw_port = 0;
    int raw_result = xsim_bootstrap_legacy_lookup(context, service, &raw_port);
    int public_result = bootstrap_look_up(context, service, &public_port);
    printf("Public context lookup: source=%s context=%u public=%d/%u raw=%d/%u same_service=%d\n",
           label, context, public_result, public_port, raw_result, raw_port,
           !public_result && !raw_result && public_port == raw_port);
    int valid = !public_result && !raw_result && public_port && public_port == raw_port;
    if (public_port) mach_port_deallocate(mach_task_self_, public_port);
    if (raw_port) mach_port_deallocate(mach_task_self_, raw_port);
    return valid;
}

int main(int argc, char **argv)
{
    if (argc != 3 && argc != 4) return 2;
    char *end = 0;
    long target_pid = strtol(argv[1], &end, 10);
    if (!end || *end || target_pid <= 0 || target_pid > 0x7fffffff) return 2;
    struct DlInfo image = {0};
    if (dladdr(bootstrap_look_up, &image))
        printf("Public bootstrap lookup image: %s\n", image.path);
    uint32_t own_parent = 0, own_context = 0, target_task = 0, target_context = 0;
    int own_result = task_get_special_port(mach_task_self_, 4, &own_parent);
    if (!own_result) own_result = xsim_bootstrap_legacy_user_context(own_parent, &own_context);
    int target_result = task_for_pid(mach_task_self_, (int)target_pid, &target_task);
    if (!target_result) target_result = task_get_special_port(target_task, 4, &target_context);
    printf("Public task context transfer: pid=%d uid=%u euid=%u own=%d/%u target_pid=%ld task=%u target=%d/%u same_context=%d\n",
           getpid(), getuid(), geteuid(), own_result, own_context, target_pid,
           target_task, target_result, target_context,
           !own_result && !target_result && own_context == target_context);
    audit("self", mach_task_self_);
    if (target_task) audit("target", target_task);
    if (argc == 4 && target_task) {
        long port = strtol(argv[3], &end, 10);
        if (!end || *end || port <= 0 || (unsigned long)port > UINT32_MAX) return 2;
        uint32_t type = 0, send_refs = 0, receive_refs = 0;
        int type_result = mach_port_type(target_task, (uint32_t)port, &type);
        int send_result = mach_port_get_refs(target_task, (uint32_t)port, 0, &send_refs);
        int receive_result = mach_port_get_refs(target_task, (uint32_t)port, 1, &receive_refs);
        printf("Public target listener: task=%u name=%ld type=%d/0x%x send=%d/%u receive=%d/%u\n",
               target_task, port, type_result, type, send_result, send_refs,
               receive_result, receive_refs);
    }
    if (!own_result) lookup("independent", own_context, argv[2]);
    int valid = !target_result && lookup("transferred", target_context, argv[2]);
    if (own_parent) mach_port_deallocate(mach_task_self_, own_parent);
    if (own_context) mach_port_deallocate(mach_task_self_, own_context);
    if (target_task) mach_port_deallocate(mach_task_self_, target_task);
    if (target_context) mach_port_deallocate(mach_task_self_, target_context);
    return valid ? 0 : 3;
}
