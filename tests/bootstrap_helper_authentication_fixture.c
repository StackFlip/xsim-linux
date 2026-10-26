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
#include <unistd.h>

static volatile sig_atomic_t handled;
static void handler(int signal) { handled++; }

static void map_executable(const char *path) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) { perror("open helper"); exit(64); }
    void *mapping = mmap(NULL, 4096, PROT_READ | PROT_EXEC, MAP_PRIVATE, fd, 0);
    if (mapping == MAP_FAILED) { perror("mmap helper"); exit(64); }
    close(fd);
}

int main(int argc, char **argv) {
    if (argc != 7) return 64;
    alarm(30);
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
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
        while (access(argv[2], F_OK)) usleep(1000);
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
    while (access(argv[2], F_OK)) usleep(1000);
    raise(SIGRTMIN + 1);
    __asm__ volatile("int3");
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
