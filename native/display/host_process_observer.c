/* Diagnostic supervision only. The child inherits the managed task's real
 * environment and bootstrap context. No worker, port or event is synthesized. */
#include "bootstrap_legacy.h"
#ifdef XSIM_LINUX_PROCESS_IDENTITY
#include "linux_process_identity.h"
#endif
extern uint32_t mach_task_self_;
extern char **environ;
extern int getpid(void), printf(const char *, ...), fflush(void *);
extern unsigned getuid(void), geteuid(void);
extern int strcmp(const char *, const char *);
extern int posix_spawn(int *, const char *, const void *, const void *, char *const *, char *const *);
extern int waitpid(int, int *, int), *__error(void);
extern int kill(int, int);
typedef void (*signal_handler_t)(int);
extern signal_handler_t signal(int, signal_handler_t);
static volatile int observed_child, termination_signal;
static void forward_termination(int number)
{
    int saved_errno = *__error();
    termination_signal = number;
    if (observed_child > 0) kill(observed_child, number);
    *__error() = saved_errno;
}
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int vproc_mig_swap_integer(uint32_t, uint32_t, uint32_t, int64_t, int64_t *);

int main(int argc, char **argv)
{
#ifdef XSIM_LINUX_PROCESS_IDENTITY
    if(xsim_linux_process_identity("observer")) return 8;
#endif
    if (argc < 3) return 2;
    uint32_t bootstrap = 0;
    int result = task_get_special_port(mach_task_self_, 4, &bootstrap);
    printf("host_observer pid=%d uid=%u euid=%u task4=%u task4_result=%d\n",
           getpid(), getuid(), geteuid(), bootstrap, result);
    fflush(0);
    if (result || !bootstrap) return 3;
    int user_lookup = !strcmp(argv[1], "--lookup-user");
    if (user_lookup) {
        uint32_t context = 0;
        int64_t manager = -1;
        result = xsim_bootstrap_legacy_user_context(bootstrap, &context);
        printf("host_lookup_context result=%d parent=%u context=%u\n", result, bootstrap, context);
        fflush(0);
        mach_port_deallocate(mach_task_self_, bootstrap);
        if (result || !context) return 3;
        bootstrap = context;
        result = vproc_mig_swap_integer(context, 0, 4, 0, &manager);
        printf("host_lookup_manager result=%d manager_pid=%lld\n", result, (long long)manager);
        fflush(0);
        if (result) { mach_port_deallocate(mach_task_self_, bootstrap); return 3; }
    }
    if (user_lookup || !strcmp(argv[1], "--lookup")) {
        for (int i = 2; i < argc; ++i) {
            uint32_t service = 0;
            result = xsim_bootstrap_legacy_lookup(bootstrap, argv[i], &service);
            printf("host_lookup service=%s result=%d port=%u\n", argv[i], result, service);
            if (service) mach_port_deallocate(mach_task_self_, service);
            if (result || !service) break;
        }
        mach_port_deallocate(mach_task_self_, bootstrap);
        return result ? 4 : 0;
    }
    mach_port_deallocate(mach_task_self_, bootstrap);
    int paused = !strcmp(argv[1], "--observe-paused");
    if (!paused && strcmp(argv[1], "--observe")) return 2;
    if (paused) {
        printf("host_observer paused_ready pid=%d before_actual_spawn=1\n", getpid());
        fflush(0);
        /* Darwin SIGSTOP=17. Stop only this source-owned diagnostic so an
         * external debugger can follow its actual child before worker setup. */
        if (kill(getpid(), 17)) return 6;
    }
    int child = 0;
    /* Managed removal targets this supervisor. Keep it alive to forward the
     * real termination and reap its own child instead of orphaning it. */
    if (signal(15, forward_termination) == (signal_handler_t)-1 ||
        signal(2, forward_termination) == (signal_handler_t)-1 ||
        signal(1, forward_termination) == (signal_handler_t)-1) return 7;
    result = posix_spawn(&child, argv[2], 0, 0, argv + 2, environ);
    if (!result) {
        observed_child = child;
        if (termination_signal) kill(child, termination_signal);
    }
    printf("host_spawn parent_pid=%d child_pid=%d result=%d image=%s\n",
           getpid(), child, result, argv[2]);
    fflush(0);
    if (result) return 4;
    int status = 0, waited;
    do {
#ifdef XSIM_OBSERVER_WAIT_PHASES
        int saved_errno = *__error();
        printf("host_wait_phase before child_pid=%d options=0\n", child);
        fflush(0);
        *__error() = saved_errno;
#endif
        waited = waitpid(child, &status, 0);
#ifdef XSIM_OBSERVER_WAIT_PHASES
        saved_errno = *__error();
        printf("host_wait_phase after child_pid=%d waited_pid=%d status_valid=%d raw_status=%d captured_errno=%d errno_valid=%d\n",
               child, waited, waited == child, status, saved_errno, waited < 0);
        fflush(0);
        *__error() = saved_errno;
#endif
    } while (waited < 0 && *__error() == 4);
    observed_child = 0;
    printf("host_wait child_pid=%d waited_pid=%d raw_status=%d errno=%d exited=%d exit_code=%d signaled=%d signal=%d core=%d\n",
           child, waited, status, waited < 0 ? *__error() : 0,
           waited == child && !(status & 0x7f), (status >> 8) & 0xff,
           waited == child && (status & 0x7f) && (status & 0x7f) != 0x7f,
           status & 0x7f, !!(status & 0x80));
    fflush(0);
    return waited == child && !status ? 0 : 5;
}
