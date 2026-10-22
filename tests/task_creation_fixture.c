#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile sig_atomic_t rt_seen, trap_seen;
static void delivered(int sig) {
    if (sig == SIGRTMIN + 1) ++rt_seen;
    if (sig == SIGTRAP) ++trap_seen;
}
static void wait_file(const char *root, const char *name) {
    char path[4096];
    snprintf(path, sizeof(path), "%s/%s", root, name);
    for (int i = 0; i < 10000 && access(path, F_OK); ++i) usleep(1000);
    if (access(path, F_OK)) _exit(81);
}
__attribute__((noinline)) static void *worker(void *context) {
    usleep(5000);
    return context;
}
__attribute__((noinline)) static void make_tasks(void) {
    /* A known local in this frame, for the observer's --frame-bytes case. */
    volatile char marker[32] = "xsim-frame-context-marker";
    pid_t child = fork();
    if (!child) _exit(7);
    if (child < 0) _exit(82);
    int status;
    if (waitpid(child, &status, 0) != child || !WIFEXITED(status) || WEXITSTATUS(status) != 7) _exit(83);
    for (long i = 0; i < 3; ++i) {
        pthread_t thread;
        void *answer;
        if (pthread_create(&thread, NULL, worker, (void *)i) ||
            pthread_join(thread, &answer) || answer != (void *)i) _exit(84);
    }
    if (marker[0] != 'x') _exit(88);
}
int main(int argc, char **argv) {
    if (argc != 2) return 80;
    struct rlimit limit = {0, 0};
    setrlimit(RLIMIT_CORE, &limit);
    if (prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY)) return 85;
    struct sigaction action = {.sa_handler = delivered};
    sigemptyset(&action.sa_mask);
    sigaction(SIGRTMIN + 1, &action, NULL);
    sigaction(SIGTRAP, &action, NULL);
    printf("ready %d\n", getpid()); fflush(stdout);
    wait_file(argv[1], "go");
    raise(SIGRTMIN + 1);
    __asm__ volatile("int3");
    make_tasks();
    printf("signals %d %d\n", rt_seen, trap_seen); fflush(stdout);
    if (rt_seen != 1 || trap_seen != 1) return 86;
    wait_file(argv[1], "fault");
    *(volatile int *)0 = 1;
    return 87;
}
