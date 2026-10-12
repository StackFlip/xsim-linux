#include <stdint.h>
extern void *dispatch_group_create(void);
extern void dispatch_group_enter(void *);
extern void dispatch_group_leave(void *);
extern long dispatch_group_wait(void *, uint64_t);
extern uint64_t dispatch_time(uint64_t, int64_t);
extern void dispatch_release(void *);
extern int printf(const char *, ...);
extern int fflush(void *);
extern int __ulock_wait(uint32_t, void *, uint64_t, uint32_t);
extern int __ulock_wake(uint32_t, void *, uint64_t);
extern int *__error(void);
int main(void)
{
    uint32_t value = 0;
    *__error() = 73;
    int raw = __ulock_wait(0x01000001, &value, 0, 5000);
    printf("__ulock_wait with ULF_NO_ERRNO returned %d errno=%d (Darwin ETIMEDOUT is -60)\n", raw, *__error()); fflush(0);
    if (raw != -60 || *__error() != 73) return 3;
    raw = __ulock_wake(0x010000ff, &value, 0);
    if (raw != -22 || *__error() != 73) return 4;
    void *group = dispatch_group_create(); dispatch_group_enter(group);
    uint64_t deadline = dispatch_time(0, 5000000);
    printf("Waiting on incomplete group until deadline %llu\n", (unsigned long long)deadline); fflush(0);
    long status = dispatch_group_wait(group, deadline);
    printf("Incomplete group wait returned %ld\n", status); fflush(0);
    dispatch_group_leave(group); dispatch_release(group);
    return status ? 0 : 2;
}
