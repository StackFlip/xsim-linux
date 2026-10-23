/* Owned semaphore controls and a bounded concurrent wait/signal/destroy load. */
#include <stdint.h>
#include <stdatomic.h>
extern unsigned mach_task_self_;
extern int semaphore_create(unsigned,unsigned *,int,int),semaphore_wait(unsigned);
extern int semaphore_signal(unsigned),semaphore_destroy(unsigned,unsigned);
struct interval { unsigned sec,nsec; };
extern int semaphore_timedwait(unsigned,struct interval);
extern int pthread_create(void **,const void *,void *(*)(void *),void *);
extern int pthread_join(void *,void **),usleep(unsigned);
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern unsigned alarm(unsigned);
static unsigned sem;
static _Atomic unsigned ready,go,stop,awakened,timedout,terminated,invalid,failures;
static void *once(void *arg) {
    (void)arg;
    atomic_fetch_add(&ready,1);
    int result=semaphore_wait(sem);
    if(result==0)atomic_fetch_add(&awakened,1);
    else if(result==37)atomic_fetch_add(&terminated,1);
    else atomic_fetch_add(&failures,1);
    return 0;
}
static void *waiter(void *arg) {
    (void)arg;
    atomic_fetch_add(&ready,1);
    while(!atomic_load(&go))usleep(50);
    for(unsigned i=0;i<256;i++) {
        int result=semaphore_timedwait(sem,(struct interval){0,200000});
        if(result==0)atomic_fetch_add(&awakened,1);
        else if(result==49)atomic_fetch_add(&timedout,1);
        else if(result==37) {atomic_fetch_add(&terminated,1);break;}
        else if(result==4||result==15) {atomic_fetch_add(&invalid,1);break;}
        else {atomic_fetch_add(&failures,1);break;}
    }
    return 0;
}
static void *signaler(void *arg) {
    (void)arg;
    while(!atomic_load(&go))usleep(50);
    for(unsigned i=0;i<4096&&!atomic_load(&stop);i++) {
        int result=semaphore_signal(sem);
        if(result && result!=4 && result!=15 && result!=37)atomic_fetch_add(&failures,1);
        if(!(i%16))usleep(100);
    }
    return 0;
}
static int control(void) {
    void *thread[8];
    if(semaphore_create(mach_task_self_,&sem,0,0))return 1;
    if(semaphore_timedwait(sem,(struct interval){0,1000000})!=49)return 2;
    if(semaphore_signal(sem)||semaphore_timedwait(sem,(struct interval){0,0}))return 3;
    if(pthread_create(&thread[0],0,once,0))return 4;
    while(atomic_load(&ready)!=1)usleep(1000);
    usleep(10000);
    if(semaphore_signal(sem)||pthread_join(thread[0],0)||atomic_load(&awakened)!=1)return 5;
    atomic_store(&ready,0);
    for(unsigned i=0;i<8;i++)if(pthread_create(&thread[i],0,once,0))return 6;
    while(atomic_load(&ready)!=8)usleep(1000);
    usleep(50000);
    if(semaphore_destroy(mach_task_self_,sem))return 7;
    for(unsigned i=0;i<8;i++)if(pthread_join(thread[i],0))return 8;
    printf("semaphore_controls wait_awakened=%u destroy_terminated=%u failures=%u timedwait_49=1 signal_prepost=1\n",
        atomic_load(&awakened),atomic_load(&terminated),atomic_load(&failures));
    fflush(0);
    return atomic_load(&terminated)!=8||atomic_load(&failures);
}
static int storm(void) {
    for(unsigned round=0;round<48;round++) {
        void *threads[17];
        atomic_store(&ready,0);atomic_store(&go,0);atomic_store(&stop,0);
        if(semaphore_create(mach_task_self_,&sem,0,0))return 10;
        for(unsigned i=0;i<16;i++)if(pthread_create(&threads[i],0,waiter,0))return 11;
        if(pthread_create(&threads[16],0,signaler,0))return 12;
        while(atomic_load(&ready)!=16)usleep(100);
        atomic_store(&go,1);
        usleep(20000);
        if(semaphore_destroy(mach_task_self_,sem))return 13;
        atomic_store(&stop,1);
        for(unsigned i=0;i<17;i++)if(pthread_join(threads[i],0))return 14;
        if(atomic_load(&failures))return 15;
    }
    printf("semaphore_storm rounds=48 waiters=16 awakened=%u timedout=%u terminated=%u invalid_after_destroy=%u failures=%u\n",
        atomic_load(&awakened),atomic_load(&timedout),atomic_load(&terminated),atomic_load(&invalid),atomic_load(&failures));
    fflush(0);return atomic_load(&failures)!=0;
}
int main(int argc,char **argv) {
    alarm(50);
    if(argc>1&&!strcmp(argv[1],"storm"))return storm();
    return control();
}
