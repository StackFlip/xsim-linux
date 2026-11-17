#include <pthread.h>
#include <unistd.h>
static volatile unsigned long value;
__attribute__((noinline)) void measured_busy(void) { for (unsigned long i=0;i<10000000;i++) value+=i; }
static void *sleeper(void *arg) { (void)arg; for (;;) sleep(1); return 0; }
int main(int argc, char **argv) { if (argc == 1) { sleep(3); char *args[] = {argv[0], "run", 0}; execv(argv[0], args); return 1; } pthread_t t; pthread_create(&t,0,sleeper,0); for (;;) measured_busy(); }
