/* Real spawn calls must survive inherited stderr with no pipe reader. */
#include <stdint.h>
#include <stddef.h>
#include "spawnattr.h"
struct action { void (*handler)(int); uint32_t mask; int flags; };
extern int sigaction(int, const struct action *, struct action *);
extern int sigprocmask(int, const uint32_t *, uint32_t *);
extern int pipe(int *), close(int), dup2(int, int), waitpid(int, int *, int), getpid(void);
extern long write(int, const void *, size_t);
extern int printf(const char *, ...), fflush(void *), strcmp(const char *, const char *);
extern int posix_spawnattr_init(void *), posix_spawnattr_destroy(void *);
extern int posix_spawn(int *, const char *, const void *, const void *, char *const *, char *const *);
extern char **environ;
extern int *__error(void);

static int prepare_closed_stderr(void) {
    struct action action = {0};
    uint32_t pipe_signal = UINT32_C(1) << 12;
    if (sigaction(13, &action, 0) || sigprocmask(2, &pipe_signal, 0)) return 1;
    int fds[2];
    if (pipe(fds) || close(fds[0]) || dup2(fds[1], 2) != 2 || close(fds[1])) return 2;
    return 0;
}

static int setter(void) {
    void *attr = 0;
    if (posix_spawnattr_init(&attr)) return 10;
    struct action before = {0}, after = {0};
    uint32_t mask_before = 0, mask_after = 0;
    if (sigaction(13, 0, &before) || sigprocmask(3, 0, &mask_before)) return 11;
    *__error() = 247;
    int result = posix_spawnattr_setdataless_iopolicy_np(&attr, 7);
    int actual_errno = *__error();
    if (sigaction(13, 0, &after) || sigprocmask(3, 0, &mask_after)) return 12;
    struct xsim_spawnattr_legacy *stored = attr;
    int exact = result == 0 && actual_errno == 247 &&
                stored->dataless_iopolicy == 7 &&
                (stored->options & XSIM_SPAWN_OPTION_DATALESS_IOPOLICY) &&
                before.handler == after.handler && before.mask == after.mask &&
                before.flags == after.flags && mask_before == mask_after;
    printf("setter result=%d errno=%d policy=%d options=%u signal_unchanged=%d exact=%d\n",
           result, actual_errno, stored->dataless_iopolicy, stored->options,
           before.handler == after.handler && mask_before == mask_after, exact);
    fflush(0);
    if (posix_spawnattr_destroy(&attr)) return 13;
    return exact ? 0 : 14;
}

static int spawn(void) {
    void *attr = 0;
    if (posix_spawnattr_init(&attr)) return 20;
    char *arguments[] = {"/usr/bin/true", 0};
    int pid = -1, status = -1;
    int result = posix_spawn(&pid, arguments[0], 0, &attr, arguments, environ);
    int waited = result ? -1 : waitpid(pid, &status, 0);
    printf("real_spawn result=%d pid=%d waited=%d status=%d\n", result, pid, waited, status);
    fflush(0);
    if (posix_spawnattr_destroy(&attr)) return 21;
    return !result && waited == pid && status == 0 ? 0 : 22;
}

int main(int argc, char **argv) {
    if (argc != 2 || (strcmp(argv[1], "setter") && strcmp(argv[1], "spawn") &&
                      strcmp(argv[1], "write"))) return 2;
    printf("closed_stderr_probe mode=%s darwin_pid=%d\n", argv[1], getpid());
    fflush(0);
    int result = prepare_closed_stderr();
    if (result) return 30 + result;
    if (!strcmp(argv[1], "setter")) return setter();
    if (!strcmp(argv[1], "spawn")) return spawn();
    (void)write(2, "ordinary SIGPIPE control\n", 25);
    return 39;
}
