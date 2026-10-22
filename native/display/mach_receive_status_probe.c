/* Lists one task's port names and each receive right's MACH_PORT_RECEIVE_STATUS
 * (queued messages and queue limit). It obtains the task with task_for_pid and
 * only queries: it receives nothing, sends nothing and changes no right. */
#include <stdint.h>

extern uint32_t mach_task_self_;
extern int task_for_pid(uint32_t, int, uint32_t *);
extern int mach_port_names(uint32_t, uint32_t **, uint32_t *, uint32_t **, uint32_t *);
extern int mach_port_get_attributes(uint32_t, uint32_t, int, void *, uint32_t *);
extern int mach_port_get_refs(uint32_t, uint32_t, int, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int mach_vm_deallocate(uint32_t, uint64_t, uint64_t);
extern int printf(const char *, ...), fflush(void *);
extern long strtol(const char *, char **, int);

/* osfmk/mach/port.h mach_port_status_t: ten natural_t fields. */
struct receive_status {
    uint32_t pset, seqno, mscount, qlimit, msgcount, sorights, srights, pdrequest, nsrequest, flags;
};

int main(int argc, char **argv)
{
    if (argc != 2) { printf("Usage: mach-receive-status <darwin-pid>\n"); return 2; }
    long pid = strtol(argv[1], 0, 10);
    if (pid <= 0 || pid > 0x7fffffff) return 2;
    uint32_t task = 0, *names = 0, *types = 0, count = 0, typeCount = 0;
    int result = task_for_pid(mach_task_self_, (int)pid, &task);
    printf("receive_status_task pid=%ld task_for_pid_result=%d\n", pid, result); fflush(0);
    if (result) return 3;
    result = mach_port_names(task, &names, &count, &types, &typeCount);
    printf("receive_status_names pid=%ld result=%d names=%u types=%u\n", pid, result, count, typeCount); fflush(0);
    if (result || count != typeCount) { mach_port_deallocate(mach_task_self_, task); return 4; }
    unsigned send = 0, receive = 0, sendOnce = 0, sets = 0, dead = 0;
    for (uint32_t i = 0; i < count; ++i) {
        uint32_t type = types[i], sendRefs = 0, deadRefs = 0;
        send += !!(type & 0x10000); receive += !!(type & 0x20000); sendOnce += !!(type & 0x40000);
        sets += !!(type & 0x80000); dead += !!(type & 0x100000);
        int sendResult = type & 0x10000 ? mach_port_get_refs(task, names[i], 0, &sendRefs) : -1;
        int deadResult = type & 0x100000 ? mach_port_get_refs(task, names[i], 4, &deadRefs) : -1;
        printf("receive_status_name pid=%ld name=%u type=0x%x send_refs_result=%d send_refs=%u dead_refs_result=%d dead_refs=%u",
               pid, names[i], type, sendResult, sendRefs, deadResult, deadRefs);
        if (type & 0x20000) {
            struct receive_status status = {0};
            uint32_t words = sizeof(status) / sizeof(uint32_t);
            result = mach_port_get_attributes(task, names[i], 2, &status, &words);
            printf(" status_result=%d status_words=%u pset=%u seqno=%u mscount=%u qlimit=%u msgcount=%u sorights=%u srights=%u pdrequest=%u nsrequest=%u flags=0x%x",
                   result, words, status.pset, status.seqno, status.mscount, status.qlimit, status.msgcount,
                   status.sorights, status.srights, status.pdrequest, status.nsrequest, status.flags);
        }
        printf("\n");
    }
    printf("receive_status_summary pid=%ld names=%u send=%u receive=%u send_once=%u port_sets=%u dead_names=%u\n",
           pid, count, send, receive, sendOnce, sets, dead); fflush(0);
    mach_vm_deallocate(mach_task_self_, (uint64_t)(uintptr_t)names, (uint64_t)count * sizeof(uint32_t));
    mach_vm_deallocate(mach_task_self_, (uint64_t)(uintptr_t)types, (uint64_t)typeCount * sizeof(uint32_t));
    mach_port_deallocate(mach_task_self_, task);
    return 0;
}
