/* Review model: pthread_create interposer for native/credentials.c's
 * xsim_workqueue_pthread_create. It plays libpthread's call into the bound
 * syscall 360 entry instead of creating a host thread, so the adapter's
 * creation marker is evaluated on the creating (model) thread. This TU does
 * not include pthread.h, matching credentials.c's own declaration. */
#include <stdint.h>
extern long xsim_sys_bsdthread_create(void *function, void *argument, void *stack, void *pthread, uint32_t flags);
static unsigned char model_pthread_objects[64][64];
static unsigned model_pthread_next;
int pthread_create(void *thread, const void *attributes, void *(*start)(void *), void *argument)
{
    (void)attributes;
    void *object = model_pthread_objects[model_pthread_next++ % 64];
    long result = xsim_sys_bsdthread_create((void *)start, argument, 0, object, 0);
    if (result < 0 && result > -4096) return (int)-result;
    *(void **)thread = object;
    return 0;
}
