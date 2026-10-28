#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/mount.h>
#include <sys/wait.h>
#include <sched.h>
#include <errno.h>
#include <unistd.h>
#include <time.h>
#include "../native/bootstrap_runtime_launch_gate.h"

static volatile sig_atomic_t handled;
static char **request_argv;
static void change_request(int signal) { (void)signal; request_argv[1][0] = '!'; }
static void replace_target(int signal) { (void)signal; execl("/bin/sleep", "sleep", "20", (char *)0); _exit(75); }
static void handler(int signal) { handled++; }
static void map_executable(const char *path);

static void lifecycle(const char *phase, long result, int error, int status) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    fprintf(stderr, "LIFECYCLE %s monotonic_ns=%lld result=%ld errno=%d raw_status=%d\n",
            phase, (long long)now.tv_sec * 1000000000LL + now.tv_nsec, result, error, status);
    fflush(stderr);
}

static void map_role(const char *directory, const char *role) {
    char path[4096];
    snprintf(path, sizeof(path), "%s/view/%s", directory, role);
    map_executable(path);
}

/* Synthetic processes only. The parent retains the observer's PID coordinates. */
static int owner_tree(int argc, char **argv) {
    char path[4096], options[12288];
    if (argc != 9) return 64;
    alarm(120);
    if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL)) {
        perror("synthetic private mount namespace"); return 70;
    }
    snprintf(path, sizeof(path), "%s/view", argv[2]);
    /* Expendable authored layers test live namespace/image identity and owned
     * cleanup, never crash durability. Avoid syncing unrelated backing writes
     * on final namespace release. Unsupported volatile mounts fail truthfully;
     * there is no fallback and this mount is never a Darling/runtime prefix. */
    snprintf(options, sizeof(options), "lowerdir=%s/lower,upperdir=%s/prefix,workdir=%s/work,volatile", argv[2], argv[2], argv[2]);
    if (mount("overlay", path, "overlay", 0, options)) {
        perror("synthetic prefix overlay"); return 70;
    }
    if (unshare(CLONE_NEWPID)) { perror("synthetic child PID namespace"); return 70; }
    pid_t init = fork();
    if (init < 0) { perror("synthetic namespace init fork"); return 70; }
    if (!init) {
        snprintf(path, sizeof(path), "%s/proc", argv[2]);
        if (mount("proc", path, "proc", 0, NULL)) { perror("synthetic nested procfs"); _exit(70); }
        prctl(PR_SET_NAME, "fixture-init", 0, 0, 0);
        map_role(argv[2], "init-image");
        pid_t service = fork();
        if (service < 0) _exit(71);
        if (!service) {
            prctl(PR_SET_NAME, "fixture-service", 0, 0, 0);
            map_role(argv[2], "service-image");
            pid_t session = fork();
            if (session < 0) _exit(71);
            if (!session) {
                prctl(PR_SET_NAME, "fixture-session", 0, 0, 0);
                map_role(argv[2], "session-image");
                pid_t target = fork();
                if (target < 0) _exit(71);
                if (!target) {
                    char *args[] = {argv[0], argv[3], argv[4], argv[5], argv[6], argv[7], argv[8], NULL};
                    execv(argv[0], args); perror("synthetic target exec"); _exit(72);
                }
                int status;
                if (waitpid(target, &status, 0) != target) _exit(73);
                snprintf(path, sizeof(path), "%s/wait-status", argv[2]);
                FILE *f = fopen(path, "wx");
                if (!f) _exit(73);
                fprintf(f, "%d\n", status); fclose(f);
                for (;;) pause();
            }
            for (;;) pause();
        }
        for (;;) pause();
    }
    snprintf(path, sizeof(path), "%s/init-outer-pid", argv[2]);
    FILE *f = fopen(path, "wx");
    if (!f) { kill(init, SIGKILL); waitpid(init, NULL, 0); return 74; }
    fprintf(f, "%d\n", init); fclose(f);
    snprintf(path, sizeof(path), "%s/stop", argv[2]);
    int stop_result = -1, stop_errno = 0;
    for (int n = 0; n < 10000; ++n) {
        errno = 0; stop_result = access(path, F_OK); stop_errno = errno;
        if (!stop_result) break;
        usleep(10000);
    }
    lifecycle("stop-access", stop_result, stop_errno, 0);
    errno = 0;
    int killed = kill(init, SIGKILL), kill_errno = errno;
    lifecycle("kill-init", killed, kill_errno, 0);
    int status = 0;
    errno = 0;
    pid_t waited = waitpid(init, &status, 0);
    int wait_errno = errno;
    lifecycle("wait-init", waited, wait_errno, status);
    lifecycle("before-return", 0, 0, 0);
    return 0;
}

static void map_executable(const char *path) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) { perror("open helper"); exit(64); }
    void *mapping = mmap(NULL, 4096, PROT_READ | PROT_EXEC, MAP_PRIVATE, fd, 0);
    if (mapping == MAP_FAILED) { perror("mmap helper"); exit(64); }
    close(fd);
}

int main(int argc, char **argv) {
    /* Ordinary authored host-identity fixture; no Apple image or observer. */
    if (argc == 4 && !strcmp(argv[1], "--identity-hold")) {
        unsigned uid = (unsigned)strtoul(argv[2], NULL, 10);
        if (setgid(uid) || setuid(uid)) return 77;
        prctl(PR_SET_DUMPABLE, 1, 0, 0, 0);
        FILE *ready = fopen(argv[3], "wx");
        if (!ready) return 78;
        fprintf(ready, "%d\n", getpid()); fclose(ready);
        alarm(10);
        for (;;) pause();
    }
    if (argc > 1 && !strcmp(argv[1], "--owner-tree")) return owner_tree(argc, argv);
    if (argc != 7) return 64;
    alarm(getenv("XSIM_BOOTSTRAP_PRELOOKUP_DIR") ? 90 : 30);
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    request_argv = argv;
    signal(SIGUSR1, change_request);
    signal(SIGUSR2, replace_target);
    signal(SIGRTMIN + 1, handler);
    signal(SIGTRAP, handler);
    map_executable(argv[3]);
    if (!strcmp(argv[5], "ambiguous")) map_executable(argv[3]);
    if (!strcmp(argv[5], "copied")) map_executable(argv[6]);
    if (!strcmp(argv[5], "macho")) {
        int fd = open(argv[4], O_RDONLY);
        if (fd < 0 || mmap(NULL, 8192, PROT_READ | PROT_EXEC, MAP_PRIVATE, fd, 0x8000) == MAP_FAILED) return 67;
        close(fd);
        FILE *ready = fopen(argv[1], "w");
        if (!ready) return 67;
        fprintf(ready, "%d", getpid()); fclose(ready);
        if (getenv("XSIM_BOOTSTRAP_PRELOOKUP_DIR")) {
            if (xsim_prelookup_gate(argc, argv)) return 78;
        } else while (access(argv[2], F_OK)) usleep(1000);
        return 0;
    }
    void *library = dlopen(argv[4], RTLD_NOW | RTLD_LOCAL);
    if (!library) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 65; }
    int (*exercise)(int, int, int, int, int, int, int, int, int, int, int *) = dlsym(library, "exercise");
    void (*boundary)(int *) = dlsym(library, "boundary");
    if (!exercise || !boundary) return 65;
    FILE *ready = fopen(argv[1], "w");
    if (!ready) return 65;
    fprintf(ready, "%d", getpid());
    fclose(ready);
    if (getenv("XSIM_BOOTSTRAP_PRELOOKUP_DIR")) {
        if (xsim_prelookup_gate(argc, argv)) return 78;
    } else while (access(argv[2], F_OK)) usleep(1000);
    raise(SIGRTMIN + 1);
    __asm__ volatile("int3");
    /* The bounded observer must detach before this authored target proceeds. */
    if (!strcmp(argv[5], "bounded")) while (access(argv[2], F_OK)) usleep(1000);
    if (!strcmp(argv[5], "boundary")) {
        long page = sysconf(_SC_PAGESIZE);
        char *pages = mmap(NULL, page * 2, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (pages == MAP_FAILED || munmap(pages + page, page)) return 66;
        int *last = (int *)(pages + page - 4);
        *last = -1;
        boundary(last);
    } else {
        int mode = !strcmp(argv[5], "lookup") ? 1 : !strcmp(argv[5], "fileport") ? 2 :
                   !strcmp(argv[5], "full") ? 3 : !strcmp(argv[5], "raw1") ? 4 :
                   !strcmp(argv[5], "mmapfail") ? 5 : !strcmp(argv[5], "stderrfail") ? 6 : 0;
        int stdout_fd = mode == 3 || mode == 2 || mode == 6 ? 3 : -1;
        int stderr_fd = mode == 3 || mode == 6 ? 4 : -1;
        int output_pid = -1;
        int result = exercise(mode, 0, 0, 0, 0, 0, stdout_fd, stderr_fd, 0, 0, &output_pid);
        printf("outer=%d pid=%d\n", result, output_pid);
    }
    printf("handled=%d\n", handled);
    fflush(stdout);
    *(volatile int *)0 = 1;
}
