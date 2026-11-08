/* Run as a child of original launchd_sim; report its real bootstrap answer. */
#include <stdint.h>
extern uint32_t bootstrap_port, mach_task_self_;
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int printf(const char *, ...), fflush(void *);
extern int open(const char *, int, ...), dprintf(int, const char *, ...), close(int);
extern unsigned alarm(unsigned);
int main(int argc, char **argv) {
    uint32_t port = 0;
    alarm(30);
    int result = bootstrap_look_up(bootstrap_port, "com.apple.systemstatus.publisher", &port);
    printf("systemstatus_publisher lookup=%d port=%u bootstrap=%u\n", result, port, bootstrap_port);
    fflush(0);
    if (argc == 2) {
        /* Darwin O_WRONLY | O_CREAT | O_TRUNC; no transferred fileports. */
        int fd = open(argv[1], 0x601, 0600);
        if (fd < 0) return 2;
        int written = dprintf(fd, "systemstatus_publisher lookup=%d port=%u bootstrap=%u\n",
                              result, port, bootstrap_port);
        int closed = close(fd);
        if (written < 0 || closed) return 2;
    }
    int released = port ? mach_port_deallocate(mach_task_self_, port) : 0;
    alarm(0);
    return result || !port || released ? 1 : 0;
}
