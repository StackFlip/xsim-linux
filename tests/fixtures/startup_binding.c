#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if (argc != 4) return 2;
    int socket = atoi(argv[1]);
    int fd = open(argv[2], O_RDONLY);
    if (fd < 0) return 3;
    void *mapping = mmap(NULL, 4096, PROT_READ | (atoi(argv[3]) ? PROT_EXEC : 0), MAP_PRIVATE, fd, 0);
    close(fd);
    if (mapping == MAP_FAILED) return 4;
    uintptr_t address = (uintptr_t)mapping;
    if (send(socket, &address, sizeof(address), 0) != sizeof(address)) return 5;
    char action;
    while (recv(socket, &action, 1, 0) == 1) {
        if (action == 'x') { execl(argv[0], argv[0], argv[1], argv[2], argv[3], NULL); return 6; }
        if (action == 'q') return 0;
    }
    return 0;
}
