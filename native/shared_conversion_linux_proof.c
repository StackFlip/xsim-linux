/* Linux-only building-block proof for exporting private anonymous pages.
 *
 * 1. Conversion: a private anonymous range that other threads keep writing is
 *    replaced in place by a shared memory file holding the same bytes. The
 *    range is write-protected with userfaultfd while it is copied, so a
 *    concurrent write either lands before the copy or waits and lands in the
 *    shared file. Each writer stores the same sequence number to slot A and
 *    then slot B on different pages; a torn copy could show A < B.
 * 2. Fork copy: a fork child replaces the shared range with a private copy
 *    taken while the parent's range is write-protected, so the child gets a
 *    snapshot and later writes on either side stay separate.
 * No Darling or Apple code is involved. Exit 0 only if every check passes.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/userfaultfd.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { PAGE = 4096, PAGES = 5, WRITERS = 3, ROUNDS = 200 };
static unsigned char *range;
static atomic_int stop;
static atomic_uint_least64_t last[WRITERS];
static atomic_uint_least64_t passes[WRITERS];
static atomic_int late_go;
static int unprotected_control; /* --no-protect: same copy and replace, no write protection */
/* Fork timing: 0 none, 1 after conversion with the write-protected private
 * snapshot, 2 after conversion with no snapshot (negative control: the child
 * shares), 3 before conversion (Linux copy-on-write of the private range). */
static int fork_mode;
static atomic_uint_least64_t late_last, late_passes;

/* Page 4 stays unpopulated until conversion starts; then it is written. */
static void *late_writer(void *unused)
{
    (void)unused;
    volatile uint64_t *slot = (volatile uint64_t *)(range + 4 * PAGE + 256);
    uint64_t count = 0;
    while (!atomic_load(&late_go) && !atomic_load(&stop)) ;
    while (!atomic_load(&stop)) {
        *slot = *slot + 1;
        count++;
        atomic_store(&late_last, count);
        atomic_fetch_add(&late_passes, 1);
    }
    return 0;
}

static void *writer(void *argument)
{
    int w = (int)(intptr_t)argument;
    /* Read-modify-write counters: an increment written to the replaced
     * private page is lost for good, so the shared value falls behind. */
    volatile uint64_t *a = (volatile uint64_t *)(range + w * PAGE + 64);
    volatile uint64_t *b = (volatile uint64_t *)(range + (w + 1) * PAGE + 128 + 8 * w);
    uint64_t count = 0;
    while (!atomic_load(&stop)) {
        uint64_t value = *a + 1;
        *a = value;
        *b = value;
        count++;
        atomic_store(&last[w], count);
        atomic_fetch_add(&passes[w], 1);
    }
    return 0;
}

static int uffd_open(uint64_t features)
{
    int fd = (int)syscall(SYS_userfaultfd, O_CLOEXEC);
    if (fd < 0) return -errno;
    struct uffdio_api api = { .api = UFFD_API, .features = features };
    if (ioctl(fd, UFFDIO_API, &api)) { int e = errno; close(fd); return -e; }
    if ((api.features & features) != features) { close(fd); return -ENOTSUP; }
    return fd;
}

static int protect(int fd, void *start, size_t length)
{
    struct uffdio_register reg = { .range = { (uintptr_t)start, length }, .mode = UFFDIO_REGISTER_MODE_WP };
    if (ioctl(fd, UFFDIO_REGISTER, &reg)) return -errno;
    struct uffdio_writeprotect wp = { .range = { (uintptr_t)start, length }, .mode = UFFDIO_WRITEPROTECT_MODE_WP };
    if (ioctl(fd, UFFDIO_WRITEPROTECT, &wp)) return -errno;
    return 0;
}

/* Replace [start, start+length) with a shared memory file holding the same bytes. */
static int convert(void *start, size_t length, int *file_out)
{
    int uffd = unprotected_control ? -1 : uffd_open(UFFD_FEATURE_WP_UNPOPULATED);
    if (uffd < 0 && !unprotected_control) return uffd;
    int result = unprotected_control ? 0 : protect(uffd, start, length);
    if (result) { close(uffd); return result; }
    int file = memfd_create("xsim-shared-export", MFD_CLOEXEC);
    if (file < 0 || ftruncate(file, (off_t)length)) { result = -errno; goto out; }
    void *staging = mmap(0, length, PROT_READ | PROT_WRITE, MAP_SHARED, file, 0);
    if (staging == MAP_FAILED) { result = -errno; goto out; }
    memcpy(staging, start, length);
    if (mremap(staging, length, length, MREMAP_MAYMOVE | MREMAP_FIXED, start) != start) {
        result = -errno; munmap(staging, length); goto out;
    }
out:
    if (uffd >= 0) close(uffd); /* wakes every waiting writer; their fault retries on the new mapping */
    if (result && file >= 0) close(file);
    else *file_out = file;
    return result;
}

static int maps_shared(void *address)
{
    FILE *f = fopen("/proc/self/maps", "r");
    char line[512];
    int shared = -1;
    while (f && fgets(line, sizeof line, f)) {
        unsigned long lo, hi; char perms[5];
        if (sscanf(line, "%lx-%lx %4s", &lo, &hi, perms) == 3 && lo <= (uintptr_t)address && (uintptr_t)address < hi) {
            shared = perms[3] == 's';
            break;
        }
    }
    if (f) fclose(f);
    return shared;
}

/* In a fork child: values must stay as copied while the parent keeps
 * writing, slots must be consistent, the range must be private, and a write
 * here must not reach the parent. */
static int child_checks(void)
{
    uint64_t a[WRITERS], b[WRITERS]; int consistent = 1;
    for (int w = 0; w < WRITERS; w++) {
        a[w] = *(volatile uint64_t *)(range + w * PAGE + 64);
        b[w] = *(volatile uint64_t *)(range + (w + 1) * PAGE + 128 + 8 * w);
        consistent &= a[w] == b[w] || a[w] == b[w] + 1;
    }
    usleep(20000);
    int unchanged = 1;
    for (int w = 0; w < WRITERS; w++) unchanged &= *(volatile uint64_t *)(range + w * PAGE + 64) == a[w];
    *(volatile uint64_t *)(range + 2000) = 0xc0ffee;
    int private_range = maps_shared(range) == 0;
    return consistent && unchanged && private_range ? 0 : 20 + consistent * 4 + unchanged * 2 + private_range;
}

static int round_trip(int round, int fork_check)
{
    size_t length = PAGES * PAGE;
    range = mmap(0, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (range == MAP_FAILED) return 10;
    memset(range, 0, 3 * PAGE); /* pages 3 and 4 start unpopulated */
    atomic_store(&stop, 0); atomic_store(&late_go, 0);
    atomic_store(&late_last, 0); atomic_store(&late_passes, 0);
    for (int w = 0; w < WRITERS; w++) { atomic_store(&last[w], 0); atomic_store(&passes[w], 0); }
    pthread_t threads[WRITERS], late;
    for (int w = 0; w < WRITERS; w++) pthread_create(&threads[w], 0, writer, (void *)(intptr_t)w);
    pthread_create(&late, 0, late_writer, 0);
    while (atomic_load(&passes[WRITERS - 1]) < 1000) ;
    int before_shared = maps_shared(range), file = -1;
    pid_t early_child = -1;
    if (fork_check && fork_mode == 3) {
        early_child = fork(); /* the range is still private here */
        if (!early_child) _exit(child_checks());
    }
    struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);
    atomic_store(&late_go, 1);
    int converted = convert(range, length, &file);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    uint64_t at_convert[WRITERS];
    for (int w = 0; w < WRITERS; w++) at_convert[w] = atomic_load(&passes[w]);
    while (atomic_load(&passes[0]) < at_convert[0] + 1000) ;
    int child_status = -1, child_ok = -1;
    if (fork_check && !converted && (fork_mode == 1 || fork_mode == 2)) {
        int done[2]; if (pipe2(done, O_CLOEXEC)) return 11;
        int uffd = -1;
        if (fork_mode == 1) {
            uffd = uffd_open(UFFD_FEATURE_WP_UNPOPULATED | UFFD_FEATURE_WP_HUGETLBFS_SHMEM);
            if (uffd < 0 || protect(uffd, range, length)) return 12;
        }
        pid_t child = fork();
        if (!child) {
            if (fork_mode == 1) {
                void *copy = mmap(0, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
                memcpy(copy, range, length);
                mremap(copy, length, length, MREMAP_MAYMOVE | MREMAP_FIXED, range);
            }
            char token = 1; if (write(done[1], &token, 1) != 1) _exit(30);
            _exit(child_checks());
        }
        char token; ssize_t got = read(done[0], &token, 1);
        if (uffd >= 0) close(uffd); /* parent writers resume */
        close(done[0]); close(done[1]);
        waitpid(child, &child_status, 0);
        child_ok = got == 1 && WIFEXITED(child_status) && WEXITSTATUS(child_status) == 0 &&
                   *(volatile uint64_t *)(range + 2000) != 0xc0ffee;
    }
    if (fork_check && fork_mode == 3 && early_child > 0) {
        waitpid(early_child, &child_status, 0);
        child_ok = WIFEXITED(child_status) && WEXITSTATUS(child_status) == 0 &&
                   *(volatile uint64_t *)(range + 2000) != 0xc0ffee;
    }
    atomic_store(&stop, 1);
    for (int w = 0; w < WRITERS; w++) pthread_join(threads[w], 0);
    pthread_join(late, 0);
    int lost = *(volatile uint64_t *)(range + 4 * PAGE + 256) != atomic_load(&late_last), torn = 0;
    for (int w = 0; w < WRITERS; w++) {
        uint64_t a = *(volatile uint64_t *)(range + w * PAGE + 64);
        uint64_t b = *(volatile uint64_t *)(range + (w + 1) * PAGE + 128 + 8 * w);
        lost += a != atomic_load(&last[w]) || b != atomic_load(&last[w]);
        torn += a != b;
    }
    /* A second mapping of the file proves the writes reached shared backing. */
    int via_file = 0;
    if (!converted) {
        uint64_t *other = mmap(0, length, PROT_READ, MAP_SHARED, file, 0);
        via_file = other != MAP_FAILED && other[64 / 8] == *(volatile uint64_t *)(range + 64);
        if (other != MAP_FAILED) munmap(other, length);
        close(file);
    }
    int after_shared = maps_shared(range);
    long micros = (t1.tv_sec - t0.tv_sec) * 1000000L + (t1.tv_nsec - t0.tv_nsec) / 1000;
    if (round < 3 || converted || lost || torn || !via_file || before_shared != 0 || after_shared != 1 || (fork_check && child_ok != 1))
        printf("round=%d convert=%d micros=%ld before_shared=%d after_shared=%d lost=%d torn=%d via_file=%d fork_check=%d child_ok=%d child_status=%#x writes=%llu late_writes=%llu\n",
               round, converted, micros, before_shared, after_shared, lost, torn, via_file, fork_check, child_ok, child_status,
               (unsigned long long)atomic_load(&passes[0]), (unsigned long long)atomic_load(&late_passes));
    munmap(range, length);
    return converted || lost || torn || !via_file || before_shared != 0 || after_shared != 1 || (fork_check && child_ok != 1);
}

int main(int argc, char **argv)
{
    const char *mode = argc > 1 ? argv[1] : "--fork-after";
    unprotected_control = !strcmp(mode, "--no-protect");
    fork_mode = !strcmp(mode, "--fork-after") ? 1 : !strcmp(mode, "--fork-after-unfixed") ? 2 :
                !strcmp(mode, "--fork-before") ? 3 : 0;
    if (!unprotected_control && !fork_mode) { fprintf(stderr, "unknown mode %s\n", mode); return 2; }
    int failures = 0;
    for (int round = 0; round < ROUNDS; round++) failures += round_trip(round, fork_mode ? 1 : 0) != 0;
    printf("shared_conversion_linux_proof mode=%s rounds=%d failures=%d uid=%d\n", mode + 2, ROUNDS, failures, (int)getuid());
    return failures ? 1 : 0;
}
