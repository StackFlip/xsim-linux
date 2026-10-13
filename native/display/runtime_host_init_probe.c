/* Observe the opt-in constructor before a platform-7 diagnostic main. */
#include <stdint.h>
extern void *dlsym(void *, const char *);
extern int strcmp(const char *, const char *), printf(const char *, ...), fflush(void *);
int main(int argc, char **argv)
{
    int (*status)(void) = dlsym((void *)(intptr_t)-2, "xsim_runtime_host_status");
    int (*result)(void) = dlsym((void *)(intptr_t)-2, "xsim_runtime_host_result");
    void (*clear)(void) = dlsym((void *)(intptr_t)-2, "xsim_runtime_host_clear");
    if (argc != 2 || !status || !result || !clear) return 2;
    int expected = !strcmp(argv[1], "--expect-ready") ? 7 :
                   !strcmp(argv[1], "--expect-disabled") ? 0 : -1;
    printf("Runtime host initializer diagnostic entered main: ready_mask=%d result=%d rendering_and_input_verified=0\n",
           status(), result()); fflush(0);
    if (expected < 0 || status() != expected || result()) return 3;
    if (expected) { clear(); if (status()) return 4; }
    return 0;
}
