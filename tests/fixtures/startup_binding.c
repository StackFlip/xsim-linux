#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>
static int retain_mm(void *argument) {
    int *fds = argument;
    char ready = 1;
    close(fds[0]);
    if (write(fds[1], &ready, 1) != 1) _exit(9);
    close(fds[1]);
    for (;;) pause();
    return 0;
}
static uintptr_t map_main(const char *path, int executable) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) return 0;
    void *mapping = mmap(NULL, 4096, PROT_READ | (executable ? PROT_EXEC : 0), MAP_PRIVATE, fd, 0);
    close(fd);
    return mapping == MAP_FAILED ? 0 : (uintptr_t)mapping;
}
int main(int argc, char **argv) {
    if (argc != 4 && argc != 6) return 2;
    int socket = atoi(argv[1]);
    pid_t retainer = argc == 6 ? atoi(argv[4]) : -1;
    int awaiting_checkin = argc == 6;
    uintptr_t address = awaiting_checkin ? 0 : map_main(argv[2], atoi(argv[3]));
    if (!awaiting_checkin && !address) return 3;
    if (send(socket, &address, sizeof(address), 0) != sizeof(address)) return 5;
    char action;
    while (recv(socket, &action, 1, 0) == 1) {
        if (action == 'x') { execl(argv[0], argv[0], argv[1], argv[2], argv[3], NULL); return 6; }
        if (action == 'r') {
            int ready[2];
            if (pipe(ready)) return 7;
            void *stack = mmap(NULL, 65536, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0);
            if (stack == MAP_FAILED) return 7;
            retainer = clone(retain_mm, (char*)stack + 65536, CLONE_VM|SIGCHLD, ready);
            if (retainer < 0) return 7;
            close(ready[1]);
            if (read(ready[0], &action, 1) != 1) return 8;
            close(ready[0]);
            char pid[32];
            snprintf(pid, sizeof(pid), "%d", retainer);
            execl(argv[0], argv[0], argv[1], argv[2], argv[3], pid, "pending", NULL);
            return 6;
        }
        if (action == 'c' && awaiting_checkin) {
            address = map_main(argv[2], atoi(argv[3]));
            if (!address || send(socket, &address, sizeof(address), 0) != sizeof(address)) return 8;
            awaiting_checkin = 0;
        }
        if (action == 'q') break;
    }
    if (retainer > 0) { kill(retainer, SIGKILL); waitpid(retainer, NULL, 0); }
    return 0;
}
