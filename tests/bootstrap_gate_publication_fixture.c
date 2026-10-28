/* Authored host ABI fixture. Interpose only fault/pause boundaries; all record
 * creation, bytes, ownership and links use the real filesystem. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static const char *mode;
static int sync_calls;
static int is(const char *s) { return !strcmp(mode, s); }
static void barrier(const char *stage) {
    puts(stage); fflush(stdout);
    char c;
    if (read(0, &c, 1) != 1) _exit(90);
}
static ssize_t fixture_write(int fd, const void *data, size_t n) {
    if (is("write-error")) { errno = EIO; return -1; }
    if (is("short-write")) return write(fd, data, n/2);
    if (is("pause-write")) {
        ssize_t first = write(fd, data, n/2);
        if (first != (ssize_t)(n/2)) return first;
        barrier("half-written");
        ssize_t rest = write(fd, (const char *)data+n/2, n-n/2);
        return rest < 0 ? rest : first+rest;
    }
    return write(fd, data, n);
}
static int fixture_close(int fd) {
    int result = close(fd);
    if (is("close-error")) { errno = EIO; return -1; }
    if (is("pause-close")) barrier("closed");
    return result;
}
static int fixture_fsync(int fd) {
    ++sync_calls;
    if (is("sync-error")) { errno = EIO; return -1; }
    if (is("sync-block")) { barrier("sync-blocked"); return 0; }
    return fsync(fd);
}
static int fixture_linkat(int a, const char *b, int c, const char *d, int flags) {
    if (is("link-error")) { errno = EIO; return -1; }
    int result = linkat(a,b,c,d,flags);
    if (!result && is("pause-link")) barrier("linked");
    return result;
}
static int fixture_fchown(int fd, uid_t uid, gid_t gid) {
    if (is("owner-error")) { errno = EPERM; return -1; }
    return fchown(fd,uid,gid);
}
#define write fixture_write
#define close fixture_close
#define fsync fixture_fsync
#define linkat fixture_linkat
#define fchown fixture_fchown
#include "bootstrap_runtime_launch_gate.h"
#undef close
int main(int argc, char **argv) {
    if (argc != 5) return 64;
    mode = argv[1];
    int dir = open(argv[2], O_DIRECTORY|O_RDONLY|O_NOFOLLOW);
    if (dir < 0) return 65;
    int result = xsim_gate_publish(dir, argv[3], argv[4]);
    int saved = errno;
    close(dir);
    printf("result=%d errno=%d sync_calls=%d\n", result, saved, sync_calls);
    return result ? 78 : 0;
}
