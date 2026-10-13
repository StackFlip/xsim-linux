/* Compare independently acquired context with an actual same-server task's
 * exported bootstrap right. All ports come from public Mach/bootstrap APIs. */
#include "bootstrap_legacy.h"
extern uint32_t mach_task_self_;
extern int task_for_pid(uint32_t, int, uint32_t *);
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int task_info(uint32_t, int, void *, uint32_t *);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_get_refs(uint32_t, uint32_t, int, uint32_t *);
#ifdef XSIM_DISPLAY_CONTEXT_RECEIVE_DIAGNOSTIC
extern int mach_port_get_attributes(uint32_t, uint32_t, int, void *, uint32_t *);
struct ReceiveStatus {
    uint32_t port_sets, sequence, make_send_count, queue_limit, queued_messages;
    uint32_t send_once_rights, has_send_rights, port_deleted_request, no_senders_request, flags;
};
_Static_assert(sizeof(struct ReceiveStatus) == 40, "public Mach receive status ABI");
#endif
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int getpid(void), printf(const char *, ...);
extern unsigned getuid(void), geteuid(void);
extern long strtol(const char *, char **, int);
struct DlInfo { const char *path; void *base; const char *symbol; void *address; };
extern int dladdr(const void *, struct DlInfo *);

#ifdef XSIM_DISPLAY_CONTEXT_MANAGER_DIAGNOSTIC
/* Read-only getters from Darling's generated job MIG interface. The keys
 * match vproc_priv.h; core.c returns the serving manager's real uid/pid. */
extern int vproc_mig_swap_integer(uint32_t, uint32_t, uint32_t, int64_t, int64_t *);
static void manager(uint32_t context)
{
    int64_t pid = -1, uid = -1, managed = -1;
    int pid_result = vproc_mig_swap_integer(context, 0, 4, 0, &pid);
    int uid_result = vproc_mig_swap_integer(context, 0, 3, 0, &uid);
    int managed_result = vproc_mig_swap_integer(context, 0, 5, 0, &managed);
    printf("Actual context manager: context=%u pid=%d/%lld uid=%d/%lld managed=%d/%lld\n",
           context, pid_result, (long long)pid, uid_result, (long long)uid,
           managed_result, (long long)managed);
}
#endif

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
#ifdef XSIM_DISPLAY_CONTEXT_MANAGER_DIAGNOSTIC
    manager(context);
#endif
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
#ifdef XSIM_DISPLAY_CONTEXT_RECEIVE_DIAGNOSTIC
        struct ReceiveStatus status = {0};
        uint32_t count = sizeof(status) / sizeof(uint32_t);
        int result = mach_port_get_attributes(target_task, (uint32_t)port, 2, &status, &count);
        printf("Public target receive status: result=%d count=%u port_sets=%u sequence=%u make_send=%u queue_limit=%u queued=%u send_once=%u has_send=%u deleted_request=%u no_senders_request=%u flags=0x%x\n",
               result, count, status.port_sets, status.sequence, status.make_send_count,
               status.queue_limit, status.queued_messages, status.send_once_rights,
               status.has_send_rights, status.port_deleted_request,
               status.no_senders_request, status.flags);
#endif
    }
    if (!own_result) lookup("independent", own_context, argv[2]);
    int valid = !target_result && lookup("transferred", target_context, argv[2]);
    if (own_parent) mach_port_deallocate(mach_task_self_, own_parent);
    if (own_context) mach_port_deallocate(mach_task_self_, own_context);
    if (target_task) mach_port_deallocate(mach_task_self_, target_task);
    if (target_context) mach_port_deallocate(mach_task_self_, target_context);
    return valid ? 0 : 3;
}
