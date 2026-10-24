#define _GNU_SOURCE
#include "main_image_descriptor.h"
#include <dirent.h>
#include <stdlib.h>
#include <sys/mman.h>

static int fd_count(void) {
    DIR *directory = opendir("/proc/self/fd");
    if (!directory) return -1;
    int count = 0;
    while (readdir(directory)) ++count;
    closedir(directory);
    return count;
}
static int fixture_file(void) {
    const char *temporary = getenv("TMPDIR");
    if (!temporary) temporary = "/tmp";
    if (!*temporary) {
        fprintf(stderr, "TMPDIR must name a directory\n");
        exit(90);
    }
    char *name = NULL;
    if (asprintf(&name, "%s/xsim-main-descriptor-XXXXXX", temporary) < 0) exit(90);
    int fd = mkstemp(name);
    if (fd < 0 || unlink(name) || ftruncate(fd, 8192)) exit(90);
    free(name);
    uint32_t header[10] = {0xfeedfacf, 0x01000007, 3, 2, 1, 8, 0, 0, 0x1b, 8};
    if (pwrite(fd, header, sizeof(header), 0) != sizeof(header) ||
            pwrite(fd, header, sizeof(header), 4096) != sizeof(header)) exit(91);
    return fd;
}
int main(int argc, char **argv) {
    if (argc != 2) return 92;
    const char *test = argv[1];
    int fd = fixture_file(), other = -1, expected = 0;
    uint64_t offset = !strcmp(test, "fat-offset") ? 4096 : 0;
    void *memory = mmap(NULL, 4096, PROT_READ | PROT_EXEC, MAP_PRIVATE, fd, offset);
    if (memory == MAP_FAILED) return 93;
    uint64_t size = 4096;
    if (!strcmp(test, "different-object")) { other = fixture_file(); expected = ESTALE; }
    else if (!strcmp(test, "wrong-offset")) { offset = 4096; expected = ESTALE; }
    else if (!strcmp(test, "bounds")) { size = 8193; expected = ENOEXEC; }
    else if (!strcmp(test, "non-executable")) {
        if (mprotect(memory, 4096, PROT_READ)) return 94;
        expected = ESTALE;
    } else if (!strcmp(test, "private-modification")) {
        if (mprotect(memory, 4096, PROT_READ | PROT_WRITE | PROT_EXEC)) return 95;
        ((uint32_t *)memory)[8] ^= 1;
        expected = ESTALE;
    } else if (!strcmp(test, "dyld")) {
        uint32_t dylinker = 7;
        if (pwrite(fd, &dylinker, 4, 12) != 4) return 96;
        expected = ENOEXEC;
    } else if (!strcmp(test, "header-span")) {
        uint32_t commands_size = 4096;
        if (pwrite(fd, &commands_size, 4, 20) != 4) return 97;
        size = 8192;
        expected = ESTALE;
    } else if (!strcmp(test, "bad-descriptor")) {
        other = dup(fd);
        if (other < 0 || close(other)) return 98;
        expected = EBADF;
    } else if (strcmp(test, "match") && strcmp(test, "fat-offset") &&
            strcmp(test, "mutable-backing")) return 99;
    int before = fd_count();
    struct xsim_main_descriptor result;
    int error = xsim_main_descriptor_observe(other >= 0 ? other : fd, offset,
        size, (uintptr_t)memory, &result);
    int after = fd_count();
    printf("case=%s error=%d expected=%d descriptors=%d:%d mount_readonly=%d "
           "slice=%llu:%llu authority=0\n", test, error, expected, before, after,
        result.mount_readonly, (unsigned long long)result.slice_offset,
        (unsigned long long)result.slice_size);
    if (!error && result.mount_readonly) return 100;
    if (!error && (result.slice_offset != offset || result.slice_size != size)) return 101;
    munmap(memory, 4096);
    close(fd);
    if (other >= 0 && strcmp(test, "bad-descriptor")) close(other);
    return error != expected || before != after;
}
