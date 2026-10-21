/* Launch a component and report waitpid's actual status. No debugger attaches.
 * Polling keeps each wait nonblocking; both success and timeout reap the child. */
extern int fork(void), execv(const char *, char *const *), waitpid(int, int *, int);
extern int kill(int, int), usleep(unsigned), printf(const char *, ...), fflush(void *);
extern void _exit(int) __attribute__((noreturn));

int main(int argc, char **argv)
{
    if (argc < 2) return 2;
    int child = fork();
    if (child < 0) return 3;
    if (!child) { execv(argv[1], argv + 1); _exit(127); }
    printf("display_wait child=%d started=1\n", child); fflush(0);
    int status = 0;
    for (unsigned i = 0; i < 5000; ++i) {
        int result = waitpid(child, &status, 1); /* WNOHANG */
        if (result == child) {
            unsigned signal = (unsigned)status & 127;
            printf("display_wait child=%d raw_status=%d signal=%u exit_status=%d\n",
                   child, status, signal, signal ? -1 : (status >> 8) & 255);
            fflush(0);
            return signal ? 128 + (int)signal : (status >> 8) & 255;
        }
        if (result < 0) return 4;
        usleep(10000);
    }
    kill(child, 9);
    for (unsigned i = 0; i < 500; ++i) {
        if (waitpid(child, &status, 1) == child) {
            printf("display_wait child=%d timeout=1 raw_status=%d\n", child, status);
            fflush(0);
            return 124;
        }
        usleep(10000);
    }
    return 5;
}
