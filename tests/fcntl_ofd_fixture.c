#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <poll.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

struct darwin_lock { int64_t start, length; int32_t pid; int16_t type, whence; };
long xsim_fcntl_ofd(int, int, long);
long xsim_test_darwin_error(long error) { return error == -EAGAIN ? -35 : error == -ETIMEDOUT ? -60 : error; }
long xsim_test_original(int fd, int cmd, long arg) { return fd + cmd + arg + 100000; }
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "line %d: %s errno=%d\n", __LINE__, #x, errno); exit(1); } } while (0)
static long lock_at(int fd, int command, int type, struct darwin_lock *out)
{
    struct darwin_lock lock = { 0x40000000, 1, 12345, type, SEEK_SET };
    long result = xsim_fcntl_ofd(fd, command, (long)&lock);
    if (out) *out = lock;
    return result;
}
struct timed_lock { struct darwin_lock lock; int64_t sec, nsec; };
static long timed_at(int fd, int64_t sec, int64_t nsec)
{
    struct timed_lock lock = { { 120, 1, 0, 3, SEEK_SET }, sec, nsec };
    return xsim_fcntl_ofd(fd, 93, (long)&lock);
}
static int64_t monotonic_ns(void)
{
    struct timespec now; CHECK(clock_gettime(CLOCK_MONOTONIC, &now) == 0);
    return (int64_t)now.tv_sec * 1000000000 + now.tv_nsec;
}
static void interrupted(int signum) { (void)signum; }
static void timed_cases(int owner, int other)
{
    CHECK(timed_at(owner, 1000, 0) == 0); /* Captured original request, no holder. */
    int64_t began = monotonic_ns();
    CHECK(timed_at(other, 0, 5000000) == -60);
    CHECK(monotonic_ns() - began >= 5000000);
    CHECK(timed_at(other, -1, 0) == -22);
    CHECK(timed_at(other, 0, 1000000000) == -22);
    CHECK(xsim_fcntl_ofd(-1, 93, 0) == -9);
    CHECK(xsim_fcntl_ofd(other, 93, 0) == -14);
    long page = sysconf(_SC_PAGESIZE);
    char *memory = mmap(NULL, 2 * page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    CHECK(memory != MAP_FAILED && mprotect(memory + page, page, PROT_NONE) == 0);
    struct darwin_lock *partial = (void *)(memory + page - sizeof(*partial));
    *partial = (struct darwin_lock){ 120, 1, 0, 3, SEEK_SET };
    CHECK(xsim_fcntl_ofd(other, 93, (long)partial) == -14); /* Full 40-byte copyin. */
    CHECK(munmap(memory, 2 * page) == 0);
    struct sigaction action = { .sa_handler = interrupted };
    CHECK(sigaction(SIGUSR1, &action, NULL) == 0);
    /* A one-shot signal may arrive between polling syscalls. Keep sending
     * real signals until the interrupted call acknowledges completion. */
    int finished[2]; CHECK(pipe(finished) == 0);
    int child = fork(); CHECK(child >= 0);
    if (!child) {
        close(finished[1]);
        struct pollfd done = { .fd = finished[0], .events = POLLIN };
        for (;;) {
            int ready = poll(&done, 1, 20); CHECK(ready >= 0);
            if (ready) break;
            CHECK(kill(getppid(), SIGUSR1) == 0);
        }
        close(finished[0]); _exit(0);
    }
    close(finished[0]);
    CHECK(timed_at(other, 1000, 0) == -EINTR);
    CHECK(write(finished[1], "x", 1) == 1); close(finished[1]);
    int status, waited;
    do { waited = waitpid(child, &status, 0); } while (waited < 0 && errno == EINTR);
    CHECK(waited == child && status == 0);
    struct darwin_lock unlock = { 120, 1, 0, 2, SEEK_SET };
    CHECK(xsim_fcntl_ofd(owner, 90, (long)&unlock) == 0);
    CHECK(timed_at(other, 0, 0) == 0);
    CHECK(xsim_fcntl_ofd(other, 90, (long)&unlock) == 0);
    for (int finite = 0; finite < 2; ++finite) {
        CHECK(timed_at(owner, 0, 0) == 0);
        child = fork(); CHECK(child >= 0);
        if (!child) { usleep(20000); CHECK(xsim_fcntl_ofd(owner, 90, (long)&unlock) == 0); _exit(0); }
        began = monotonic_ns();
        CHECK(timed_at(other, finite ? 1 : 0, 0) == 0);
        CHECK(monotonic_ns() - began >= 10000000);
        CHECK(waitpid(child, &status, 0) == child && status == 0);
        CHECK(xsim_fcntl_ofd(other, 90, (long)&unlock) == 0);
    }
    puts("OFD timed acquisition, timeout, zero-timeout wait, interruption and full copyin pass");
}
int main(int argc, char **argv)
{
    CHECK(argc == 2);
    alarm(10);
    int owner = open(argv[1], O_CREAT | O_RDWR | O_EXCL, 0600);
    CHECK(owner >= 0);
    int other = open(argv[1], O_RDWR), duplicate = dup(owner);
    CHECK(other >= 0 && duplicate >= 0);
    timed_cases(owner, other);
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
