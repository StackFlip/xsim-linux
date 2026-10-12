#include <stddef.h>
extern int printf(const char *, ...);
extern int snprintf(char *, size_t, const char *, ...);
extern char *mkdtemp(char *);
extern int open(const char *, int, ...);
extern int openat(int, const char *, int, ...);
extern int close(int);
extern long read(int, void *, size_t);
extern long write(int, const void *, size_t);
extern int rename(const char *, const char *);
extern int unlinkat(int, const char *, int);
extern int rmdir(const char *);
extern int mkfifoat(int, const char *, unsigned short);
extern int mknodat(int, const char *, unsigned short, int);
extern int openat_authenticated_np(int, const char *, int, int);
extern int *__error(void);

int main(void)
{
    char directory[] = "/tmp/xsim-fifo.XXXXXX";
    if (!mkdtemp(directory)) return 1;
    int descriptor = open(directory, 0);
    char moved[128];
    snprintf(moved, sizeof(moved), "%s.moved", directory);
    if (descriptor < 0 || rename(directory, moved)) return 1;
    int result = mkfifoat(descriptor, "pipe", 0600);
    printf("fifo_create_after_directory_rename=%d\n", result);
    if (result) return 1;
    result = mkfifoat(descriptor, "pipe", 0600);
    printf("duplicate_create=%d errno=%d expected=-1,17\n", result, *__error());
    if (result != -1 || *__error() != 17) return 1;
    int fifo = openat(descriptor, "pipe", 2 | 4);
    unsigned int sent = 0x12345678, received = 0;
    if (fifo < 0 || write(fifo, &sent, sizeof(sent)) != sizeof(sent) ||
        read(fifo, &received, sizeof(received)) != sizeof(received) || received != sent) return 1;
    printf("fifo_stream_readback=%x expected=12345678\n", received);
    if (close(fifo) || unlinkat(descriptor, "pipe", 0)) return 1;
    result = mknodat(descriptor, "second", 0010600, 0);
    printf("mknodat_fifo_create=%d\n", result);
    if (result || unlinkat(descriptor, "second", 0) || close(descriptor) || rmdir(moved)) return 1;
    result = mkfifoat(-1, "bad", 0600);
    printf("invalid_directory=%d errno=%d expected=-1,9\n", result, *__error());
    if (result != -1 || *__error() != 9) return 1;
    result = openat_authenticated_np(-2, "/tmp", 0, -1);
    printf("authenticated_open=%d errno=%d expected=-1,45\n", result, *__error());
    if (result != -1 || *__error() != 45) return 1;
    result = openat_authenticated_np(-2, "/tmp", 0x200, -1);
    if (result != -1 || *__error() != 22) return 1;
    result = openat_authenticated_np(-2, "/tmp", 0, -2);
    return result != -1 || *__error() != 9;
}
