#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

struct darwin_lock { int64_t start, length; int32_t pid; int16_t type, whence; };
long xsim_fcntl_ofd(int, int, long);
long xsim_test_darwin_error(long error) { return error == -EAGAIN ? -35 : error; }
long xsim_test_original(int fd, int cmd, long arg) { return fd + cmd + arg + 100000; }
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "line %d: %s errno=%d\n", __LINE__, #x, errno); exit(1); } } while (0)
static long lock_at(int fd, int command, int type, struct darwin_lock *out)
{
    struct darwin_lock lock = { 0x40000000, 1, 12345, type, SEEK_SET };
    long result = xsim_fcntl_ofd(fd, command, (long)&lock);
    if (out) *out = lock;
    return result;
}
int main(int argc, char **argv)
{
    CHECK(argc == 2);
    alarm(10);
    int owner = open(argv[1], O_CREAT | O_RDWR | O_EXCL, 0600);
    CHECK(owner >= 0);
    int other = open(argv[1], O_RDWR), duplicate = dup(owner);
    CHECK(other >= 0 && duplicate >= 0);
    struct darwin_lock found;
    CHECK(lock_at(owner, 92, 3, &found) == 0 && found.type == 2);
    CHECK(lock_at(owner, 90, 3, NULL) == 0);
    CHECK(lock_at(duplicate, 92, 3, &found) == 0 && found.type == 2);
    CHECK(lock_at(other, 92, 3, &found) == 0 && found.type == 3 && found.pid == -1);
    CHECK(found.start == 0x40000000 && found.length == 1);
    CHECK(lock_at(other, 90, 1, NULL) == -35);
    CHECK(close(owner) == 0);
    CHECK(lock_at(other, 90, 3, NULL) == -35); /* dup retains the description. */
    CHECK(close(duplicate) == 0);
    CHECK(lock_at(other, 90, 3, NULL) == 0); /* Last close released it. */
    CHECK(lock_at(other, 90, 2, NULL) == 0);
    CHECK(xsim_fcntl_ofd(-1, 92, 0) == -9);
    CHECK(xsim_fcntl_ofd(other, 92, 0) == -14);
    struct darwin_lock invalid = { 0, 1, 0, 4, 0 };
    CHECK(xsim_fcntl_ofd(other, 90, (long)&invalid) == -22);
    CHECK(xsim_fcntl_ofd(other, 63, 4) == other + 63 + 4 + 100000);

    int pipefd[2]; CHECK(pipe(pipefd) == 0);
    CHECK(lock_at(other, 90, 3, NULL) == 0);
    int child = fork(); CHECK(child >= 0);
    if (!child) {
        close(pipefd[0]); close(other);
        int independent = open(argv[1], O_RDWR);
        char ready = 'r'; CHECK(write(pipefd[1], &ready, 1) == 1);
        close(pipefd[1]);
        CHECK(lock_at(independent, 91, 3, NULL) == 0);
        close(independent); _exit(0);
    }
    close(pipefd[1]); char ready; CHECK(read(pipefd[0], &ready, 1) == 1);
    close(pipefd[0]); int status; CHECK(waitpid(child, &status, WNOHANG) == 0);
    CHECK(lock_at(other, 90, 2, NULL) == 0);
    CHECK(waitpid(child, &status, 0) == child && status == 0);
    close(other); CHECK(unlink(argv[1]) == 0);
    puts("OFD GETLK, conflicts, dup, last-close, blocking and forwarding pass");
    return 0;
}
