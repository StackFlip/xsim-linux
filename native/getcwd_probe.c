/* Read-only cwd diagnostic. Darwin stat ABI: xnu bsd/sys/stat.h. */
#include <stdint.h>
#include <stddef.h>
#ifdef XSIM_GETCWD_HOST_TEST
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <stdio.h>
#include <signal.h>
#define ERROR_PTR (&errno)
#define CWD_FD AT_FDCWD
#define DIRECTORY_FLAG O_DIRECTORY
typedef struct stat probe_stat;
#else
typedef struct {
    int32_t dev; uint16_t mode, nlink; uint64_t ino;
    uint32_t uid, gid; int32_t rdev, padding;
    int64_t times[8], size, blocks; int32_t blksize;
    uint32_t flags, gen; int32_t spare; int64_t qspare[2];
} probe_stat;
_Static_assert(sizeof(probe_stat) == 144, "Darwin stat64 size");
_Static_assert(offsetof(probe_stat, ino) == 8, "Darwin inode offset");
extern int printf(const char *, ...), fflush(void *), *__error(void);
extern int chdir(const char *), open(const char *, int, ...), openat(int, const char *, int, ...);
extern int close(int), fcntl(int, int, ...), fstat(int, probe_stat *);
extern int fstatat(int, const char *, probe_stat *, int);
extern char *getcwd(char *, size_t);
extern long write(int, const void *, size_t);
extern unsigned alarm(unsigned);
extern void (*signal(int, void (*)(int)))(int);
extern void _exit(int);
extern long __linux_syscall(long, long, long, long, long, long, long);
struct image_info { const char *path; const void *base; const char *symbol; const void *address; };
extern int dladdr(const void *, struct image_info *);
#define ERROR_PTR (__error())
#define CWD_FD (-2)
#define DIRECTORY_FLAG 0x1000000
#define SIGALRM 14
#endif

static void timed_out(int sig)
{
    (void)sig;
    static const char message[] = "GETCWD_TIMEOUT\n";
    write(1, message, sizeof(message) - 1);
    _exit(124);
}

static void stat_dump(const char *name, int level, int fd, const char *path)
{
    probe_stat st;
    unsigned char *raw = (void *)&st;
    for (size_t i = 0; i < sizeof(st); i++) raw[i] = 0xa5;
    *ERROR_PTR = 0;
    int result = fstatat(fd, path, &st, 0), error = *ERROR_PTR;
#ifdef XSIM_GETCWD_HOST_TEST
    uint64_t ino = st.st_ino, dev = st.st_dev;
#else
    uint64_t ino = st.ino, dev = (uint32_t)st.dev;
#endif
    printf("STAT name=%s level=%d result=%d errno=%d dev=%llu ino=%llu raw=", name, level,
           result, error, (unsigned long long)dev, (unsigned long long)ino);
    for (size_t i = 0; i < sizeof(st); i++) printf("%02x", raw[i]);
    printf("\n"); fflush(0);
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (chdir(argv[1])) { printf("CHDIR result=-1 errno=%d\n", *ERROR_PTR); return 3; }
    printf("CHDIR result=0 requested=%s\n", argv[1]);
#ifndef XSIM_GETCWD_HOST_TEST
    char linux_cwd[4096] = {0};
    long count = __linux_syscall(79, (uintptr_t)linux_cwd, sizeof(linux_cwd), 0, 0, 0, 0);
    printf("LINUX_CWD result=%ld path=%s\n", count, count > 0 ? linux_cwd : "(error)");
    struct image_info image = {0};
    if (dladdr((const void *)getcwd, &image)) printf("GETCWD_IMAGE path=%s symbol=%s\n", image.path, image.symbol ? image.symbol : "?");
#endif
    stat_dump("root", -1, CWD_FD, "/");
    int fd = open(".", DIRECTORY_FLAG);
    if (fd < 0) return 4;
#ifndef XSIM_GETCWD_HOST_TEST
    char fdpath[4096] = {0};
    *ERROR_PTR = 0;
    int path_result = fcntl(fd, 50, fdpath), path_error = *ERROR_PTR;
    printf("F_GETPATH result=%d errno=%d path=%s\n", path_result, path_error, fdpath); fflush(0);
    if (!path_result) stat_dump("fdpath", -1, CWD_FD, fdpath);
#endif
    for (int level = 0; level < 24; level++) {
        stat_dump("dot", level, fd, ".");
        stat_dump("parent", level, fd, "..");
        probe_stat here = {0}, parent = {0};
        int a = fstat(fd, &here), b = fstatat(fd, "..", &parent, 0);
#ifndef XSIM_GETCWD_HOST_TEST
        printf("FSTAT level=%d result=%d dev=%u ino=%llu\n",level,a,(unsigned)here.dev,(unsigned long long)here.ino);
#endif
#ifdef XSIM_GETCWD_HOST_TEST
        int same = here.st_dev == parent.st_dev && here.st_ino == parent.st_ino;
#else
        int same = here.dev == parent.dev && here.ino == parent.ino;
#endif
        if (a || b) break;
        if (same) { printf("ANCESTRY_SELF_PARENT level=%d\n", level); break; }
        int next = openat(fd, "..", DIRECTORY_FLAG);
        if (next < 0) break;
        close(fd); fd = next;
    }
    close(fd); fflush(0);
    signal(SIGALRM, timed_out);
    alarm(75);
    static const char begin[] = "GETCWD_BEGIN\n", end[] = "GETCWD_END\n";
    char cwd[1026] = {0};
    write(1, begin, sizeof(begin) - 1);
    *ERROR_PTR = 0;
    char *result = getcwd(cwd, sizeof(cwd));
    int error = *ERROR_PTR;
    write(1, end, sizeof(end) - 1);
    alarm(0);
    printf("GETCWD result=%s errno=%d path=%s\n", result ? "ok" : "null", error, result ? result : "(none)");
    return result ? 0 : 1;
}
