#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>

static atomic_int rt_count, raised_count, instruction_count;
static void handler(int n, siginfo_t *info, void *context) {
    (void)context;
    if (n == SIGRTMIN+1) atomic_fetch_add(&rt_count, 1);
    else if (info->si_code == SI_TKILL) atomic_fetch_add(&raised_count, 1);
    else atomic_fetch_add(&instruction_count, 1);
}
__attribute__((noinline)) void key(char *k, char *v) {
    asm volatile("" : : "r"(k), "r"(v) : "memory");
}
__attribute__((noinline)) void blob(char *p) {
    asm volatile("" : : "r"(p) : "memory");
}
static void *worker(void *unused) {
    (void)unused;
    for (int i=0; i<8; ++i) {
        raise(SIGRTMIN+1);
        raise(SIGTRAP);
        asm volatile("int3");
        key("UNRELATED_KEY_PADDING___", "1");
        key("XSIM_RUNTIME_HOST_INIT", "0");
    }
    return NULL;
}
int main(int argc, char **argv) {
    struct rlimit limit={0,0}; setrlimit(RLIMIT_CORE,&limit);
    prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);
    struct sigaction sa={.sa_sigaction=handler,.sa_flags=SA_SIGINFO};
    sigemptyset(&sa.sa_mask);
    sigaction(SIGRTMIN+1,&sa,NULL); sigaction(SIGTRAP,&sa,NULL);
    puts("READY"); fflush(stdout); sleep(2);
    pthread_t threads[4];
    for(int i=0;i<4;++i) pthread_create(&threads[i],NULL,worker,NULL);
    for(int i=0;i<4;++i) pthread_join(threads[i],NULL);
    printf("COUNTS rt=%d raised=%d instruction=%d\n",rt_count,raised_count,instruction_count);
    fflush(stdout);
    char p[256]={0}; *(unsigned *)p=sizeof(p);
    strcpy(p+156,"ls-client-logged-sim"); blob(p);
    if(argc>1 && !strcmp(argv[1],"fault")) raise(SIGSEGV);
    return 78;
}
