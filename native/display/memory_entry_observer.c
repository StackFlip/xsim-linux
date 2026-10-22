/* Diagnostic-only forwarding observer. Never install as a runtime provider.
 * It records the public memory-entry ABI without changing any request. */
#include <stdint.h>
#include <stdatomic.h>
extern int printf(const char *, ...), fflush(void *);
static _Atomic unsigned enabled;
extern int mach_make_memory_entry_64(uint32_t, uint64_t *, uint64_t, int,
                                     uint32_t *, uint32_t);
#ifdef XSIM_MEMORY_ENTRY_OBSERVER_TEST
extern int *xsim_fixture_errno(void);
#define ERROR_LOCATION xsim_fixture_errno
#define FORWARD mach_make_memory_entry_64
#else
extern int *__error(void);
#define ERROR_LOCATION __error
static int observe_entry(uint32_t, uint64_t *, uint64_t, int, uint32_t *, uint32_t);
__attribute__((used, section("__DATA,__interpose")))
static struct {
    const void *replacement;
    __typeof__(&mach_make_memory_entry_64) original;
} entry = {observe_entry, mach_make_memory_entry_64};
#define FORWARD (((volatile __typeof__(entry) *)&entry)->original)
#endif

void xsim_memory_entry_observer_enable(void)
{
    atomic_store_explicit(&enabled, 1, memory_order_release);
}

#ifdef XSIM_MEMORY_ENTRY_OBSERVER_TEST
int xsim_fixture_observe_entry(uint32_t task, uint64_t *size, uint64_t offset,
                             int permission, uint32_t *object, uint32_t parent)
#else
static int observe_entry(uint32_t task, uint64_t *size, uint64_t offset,
                         int permission, uint32_t *object, uint32_t parent)
#endif
{
    if (!atomic_load_explicit(&enabled, memory_order_acquire))
        return FORWARD(task, size, offset, permission, object, parent);
    int saved = *ERROR_LOCATION();
    printf("memory_entry_observer phase=entry task=%u size_pointer=%p size=%llu offset=0x%llx permission=0x%x object_pointer=%p object=%u parent=%u\n",
           task, (void *)size, size ? (unsigned long long)*size : 0,
           (unsigned long long)offset, permission, (void *)object, object ? *object : 0, parent);
    fflush(0);
    *ERROR_LOCATION() = saved;
    int result = FORWARD(task, size, offset, permission, object, parent);
    saved = *ERROR_LOCATION();
    printf("memory_entry_observer phase=return result=%d size=%llu object=%u errno=%d\n",
           result, size ? (unsigned long long)*size : 0, object ? *object : 0, saved);
    fflush(0);
    *ERROR_LOCATION() = saved;
    return result;
}
