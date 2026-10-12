/* Bind lock/unlock through the kernel's public exports, just like libobjc's
 * libSystem import, and mix them with the platform's real options entry.
 */
#include <stdint.h>
#include <stdatomic.h>
extern int printf(const char *, ...);
extern int usleep(unsigned int);
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *, const void *, void *(*)(void *), void *);
extern int pthread_join(pthread_t, void **);
extern void os_unfair_lock_lock(void *);
extern void os_unfair_lock_unlock(void *);
extern void os_unfair_lock_lock_with_options(void *, unsigned int);
static uint32_t lock;
static _Atomic int entered;
static int counter;

static void *worker(void *unused)
{
    (void)unused;
    atomic_store_explicit(&entered,1,memory_order_release);
    os_unfair_lock_lock(&lock);
    ++counter;
    os_unfair_lock_unlock(&lock);
    return NULL;
}

int main(int argc, const char **argv)
{
    (void)argv;
    os_unfair_lock_lock_with_options(&lock,0x50000);
    printf("options_owned=%u\n",lock);
    os_unfair_lock_unlock(&lock);
    printf("kernel_unlock_state=%u\n",lock);
    if (lock) return 1;
    os_unfair_lock_lock(&lock);
    if (!lock) return 2;
    os_unfair_lock_unlock(&lock);
    if (lock) return 3;
    if (argc==1) return 0;
    os_unfair_lock_lock_with_options(&lock,0x50000);
    pthread_t thread;
    if (pthread_create(&thread,NULL,worker,NULL)) return 4;
    while (!atomic_load_explicit(&entered,memory_order_acquire)) {}
    usleep(10000);
    printf("contended_state=%u\n",lock);
    os_unfair_lock_unlock(&lock);
    if (pthread_join(thread,NULL)) return 5;
    printf("counter=%d final_state=%u\n",counter,lock);
    return counter!=1 || lock!=0;
}
