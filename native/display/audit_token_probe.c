/* Exact original XPC self-token prerequisites, using the real task_info API. */
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int task_info(uint32_t, int, void *, uint32_t *), getpid(void);
extern unsigned getuid(void), geteuid(void), getgid(void), getegid(void);
extern int printf(const char *, ...), fflush(void *);
struct DlInfo { const char *path; void *base; const char *symbol; void *address; };
extern int dladdr(const void *, struct DlInfo *);

int main(void)
{
    uint32_t token[8] = {0}, count = 8;
    struct DlInfo info = {0};
    if (dladdr(task_info, &info)) printf("Actual task_info provider=%s offset=%lx\n",
        info.path, (unsigned long)((uintptr_t)task_info - (uintptr_t)info.base));
    if (dladdr(getpid, &info)) printf("Actual getpid provider=%s offset=%lx\n",
        info.path, (unsigned long)((uintptr_t)getpid - (uintptr_t)info.base));
    int result = task_info(mach_task_self_, 15, token, &count), pid = getpid();
    printf("Actual Darwin credentials: uid=%u euid=%u gid=%u egid=%u\n",
        getuid(), geteuid(), getgid(), getegid());
    printf("Actual TASK_AUDIT_TOKEN task=%u result=%d count=%u getpid=%d\n",
        mach_task_self_, result, count, pid);
    for (unsigned i = 0; i < 8; ++i) printf("token.val[%u]=%u\n", i, token[i]);
    printf("Original XPC identity checks: pid_matches=%d pidversion_nonzero=%d\n",
        token[5] == (uint32_t)pid, token[7] != 0); fflush(0);
    return result || count != 8 || token[5] != (uint32_t)pid || !token[7] ? 1 : 0;
}
