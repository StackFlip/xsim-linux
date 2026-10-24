/* Observation of existing STATUS queries only. No identity or lifecycle mutation.
 * argv: target PID, expected Darwin error for its current plain/audited STATUS.
 * A parent must join the actual startup/receipt logs; this fixture cannot read epoch.
 */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char *, ...), fflush(void *), getpid(void);
extern int strcmp(const char *, const char *), open(const char *, int, ...), close(int), usleep(unsigned);
extern long read(int, void *, unsigned long);
extern long strtol(const char *, char **, int);
extern int csops(int, unsigned, void *, size_t);
extern int csops_audittoken(int, unsigned, void *, size_t, const void *);
extern int *__error(void);
extern uint32_t mach_task_self_;
extern int task_for_pid(uint32_t, int, uint32_t *);
extern int task_info(uint32_t, int, void *, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
static int query(const char *label, int pid, const uint32_t *audit, int expected) {
    uint32_t output = 0xa5a5a5a5;
    *__error() = 0;
    int result = audit ? csops_audittoken(pid, 0, &output, sizeof(output), audit)
                       : csops(pid, 0, &output, sizeof(output));
    int error = *__error();
    int pass = expected ? result == -1 && error == expected && output == 0xa5a5a5a5
                        : result == 0 && output == 0x24000000;
    printf("binding_query=%s caller=%d target=%d result=%d errno=%d output=%#x pass=%d runtime_status_authority=0\n",
           label, getpid(), pid, result, error, output, pass);
    fflush(0);
    return !pass;
}
int main(int argc, char **argv) {
    if (argc != 3 && argc != 4) return 2;
    char *end = 0;
    long parsed = 0;
    int expected_index = 2;
    if (argc == 4 && !strcmp(argv[1], "--wait-target")) {
        expected_index = 3;
        printf("binding_probe_waiting caller=%d bound_seconds=60\n", getpid()); fflush(0);
        for (int attempt = 0; attempt < 600 && !parsed; ++attempt) {
            int fd = open(argv[2], 0);
            if (fd >= 0) {
                char bytes[32] = {0};
                long count = read(fd, bytes, sizeof(bytes) - 1); close(fd);
                if (count > 0) {
                    parsed = strtol(bytes, &end, 10);
                    if (!end || (*end && *end != '\n') || parsed <= 0 || parsed > 0x7fffffff) return 2;
                }
            }
            if (!parsed) usleep(100000);
        }
    } else if (argc == 3) {
        parsed = strtol(argv[1], &end, 10);
        if (!end || *end) return 2;
    }
    if (parsed <= 0 || parsed > 0x7fffffff) return 2;
    int target = (int)parsed;
    long expected = strtol(argv[expected_index], &end, 10);
    if (!end || *end || (expected != 0 && expected != 45)) return 2;
    uint32_t task = 0, token[8] = {0}, count = 8;
    printf("binding_probe_enter caller=%d target=%d task_self=%u\n", getpid(), target, mach_task_self_); fflush(0);
    int kr = task_for_pid(mach_task_self_, target, &task);
    printf("binding_task_for_pid_result=%d task=%u\n", kr, task); fflush(0);
    if (kr) { printf("binding_task_for_pid=%d target=%d\n", kr, target); fflush(0); return 3; }
    kr = task_info(task, 15, token, &count);
    if (kr || count != 8 || token[5] != (uint32_t)target || !token[7]) {
        mach_port_deallocate(mach_task_self_, task); return 3;
    }
    printf("binding_target=%d task_name=%u audit_pid=%u audit_version=%u epoch=unavailable preguest_receipt_requires_server_log=1\n",
           target, task, token[5], token[7]); fflush(0);
    int failures = query("plain_current", target, 0, (int)expected);
    failures += query("audit_current", target, token, (int)expected);
    uint32_t saved = token[7]; token[7] ^= 1;
    failures += query("stale_audit_generation", target, token, 3); token[7] = saved;
    token[5] ^= 1;
    failures += query("wrong_audit_pid", target, token, 3); token[5] ^= 1;
    failures += query("unclassified_caller_image", 0, 0, 45);
    failures += mach_port_deallocate(mach_task_self_, task) != 0;
    printf("binding_probe_failures=%d\n", failures); fflush(0);
    return failures ? 1 : 0;
}
