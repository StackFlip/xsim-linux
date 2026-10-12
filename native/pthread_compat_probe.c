/* Genuine thread creation via the registered workgroup callback. This fixture
 * proves callback forwarding, not joining a real OS workgroup.
 */
#include "pthread_compat.h"
#include <stddef.h>

extern int printf(const char *, ...);
extern int *__error(void);
extern int pthread_create(xsim_pthread_t *, const xsim_pthread_attr_t *, void *(*)(void *), void *);
extern int pthread_join(xsim_pthread_t, void **);
extern int _pthread_workqueue_supported(void);

static int group_fixture, calls;
static void *worker(void *context)
{
    *(int *)context = 1234;
    return context;
}

static int create(xsim_pthread_t *thread, xsim_workgroup_t group,
                  const xsim_pthread_attr_t *attributes, void *(*start)(void *), void *context)
{
    calls++;
    if (group != &group_fixture) return 22;
    return pthread_create(thread, attributes, start, context);
}

int main(void)
{
    static const struct xsim_pthread_workgroup_functions functions = {1, create};
    pthread_install_workgroup_functions_np(&functions);
    int value = 0;
    xsim_pthread_t thread;
    int result = pthread_create_with_workgroup_np(&thread, &group_fixture, NULL, worker, &value);
    if (result) { printf("thread_create=%d\n", result); return 1; }
    void *returned = NULL;
    result = pthread_join(thread, &returned);
    printf("callback_calls=%d thread_join=%d value=%d returned_context=%d\n",
           calls, result, value, returned == &value);
    if (calls != 1 || result || value != 1234 || returned != &value) return 1;
    pthread_yield_np();
    result = _pthread_workqueue_add_cooperativethreads(1, 0x800);
    printf("supported_features=%x cooperative_request=%d expected=45\n",
           _pthread_workqueue_supported(), result);
    if (result != 45) return 1;
    result = _pthread_workqueue_allow_send_signals(30);
    printf("allow_signal=%d errno=%d expected=-1,45\n", result, *__error());
    return result != -1 || *__error() != 45;
}
