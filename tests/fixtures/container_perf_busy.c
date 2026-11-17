#include <pthread.h>
#include <unistd.h>
static volatile unsigned long value;
__attribute__((noinline)) void measured_busy(void) { for (unsigned long i=0;i<10000000;i++) value+=i; }
static void *sleeper(void *arg) { (void)arg; for (;;) sleep(1); return 0; }
int main(void) { pthread_t t; pthread_create(&t,0,sleeper,0); for (;;) measured_busy(); }
