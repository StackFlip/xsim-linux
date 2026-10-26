#define _GNU_SOURCE
#include <sys/prctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdlib.h>
/* Owned Linux lifetime with an actual file-backed executable service mapping. */
int main(int argc, char **argv) {
    if (argc != 6 || prctl(PR_SET_NAME, argv[1], 0, 0, 0)) return 2;
    int fd = open(argv[2], O_RDONLY); struct stat s;
    if (fd < 0 || fstat(fd, &s)) return 3;
    void *p = mmap(NULL, s.st_size, PROT_READ | PROT_EXEC, MAP_PRIVATE, fd, 0);
    if (p == MAP_FAILED) return 4;
    close(fd);
    int ready = open(argv[3], O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (ready < 0 || write(ready, "1", 1) != 1) return 5;
    close(ready);
    while (access(argv[4], F_OK)) usleep(1000);
    return munmap(p, s.st_size) ? 6 : atoi(argv[5]);
}
