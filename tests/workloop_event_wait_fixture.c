#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <time.h>
#include "workloop_event_wait.h"
int __linux_syscall(int n,long a,long b,long c,long d,long e,long f)
{long r=syscall(n,a,b,c,d,e,f);return r<0?-errno:r;}
static struct xsim_event_wait waitset;
static pthread_t main_thread;
static void handler(int s){(void)s;}
static void *producer(void *arg)
{usleep(10000);if(arg)pthread_kill(main_thread,SIGUSR1);usleep(10000);assert(!xsim_event_post(&waitset));return 0;}
int main(void)
{
    int q=epoll_create1(EPOLL_CLOEXEC),fd=eventfd(0,EFD_NONBLOCK),fd2=eventfd(0,EFD_NONBLOCK);
    struct epoll_event ev={.events=EPOLLIN};assert(!epoll_ctl(q,EPOLL_CTL_ADD,fd,&ev));assert(!epoll_ctl(q,EPOLL_CTL_ADD,fd2,&ev));
    assert(!xsim_event_wait_init(&waitset,q));main_thread=pthread_self();signal(SIGUSR1,handler);
    assert(!xsim_event_post(&waitset));assert(!xsim_event_wait(&waitset,100));puts("wake_before_wait=1");
    pthread_t t;assert(!pthread_create(&t,0,producer,0));assert(!xsim_event_wait(&waitset,1000));pthread_join(t,0);puts("wake_during_wait=1");
    assert(!pthread_create(&t,0,producer,(void*)1));assert(!xsim_event_wait(&waitset,1000));pthread_join(t,0);puts("interruption_restarted=1");
    uint64_t one=1;assert(write(fd,&one,8)==8);assert(!xsim_event_wait(&waitset,100));puts("readiness_without_wake=1");
    /* Owner leaves the queue uncollected: only one edge, then no spin. */
    for(int i=0;i<10;i++)assert(xsim_event_wait(&waitset,1)==49);
    assert(!xsim_event_post(&waitset));assert(!xsim_event_wait(&waitset,100));
    assert(epoll_wait(q,&ev,1,0)==1);assert(xsim_event_wait(&waitset,10)==49);puts("owner_and_level_no_spin=1 timeout=1");
    assert(write(fd2,&one,8)==8);assert(!xsim_event_wait(&waitset,100));puts("new_note_alongside_unread_level=1");
    struct timespec before,after;
    clock_gettime(CLOCK_MONOTONIC,&before);
    assert(xsim_event_backoff(&waitset,20)==49);
    clock_gettime(CLOCK_MONOTONIC,&after);
    long elapsed=(after.tv_sec-before.tv_sec)*1000000000L+after.tv_nsec-before.tv_nsec;
    assert(elapsed>=19000000L);puts("backoff_ignores_readiness=1");
    assert(!xsim_event_post(&waitset));assert(!xsim_event_backoff(&waitset,100));
    assert(!pthread_create(&t,0,producer,(void*)1));
    assert(!xsim_event_backoff(&waitset,1000));pthread_join(t,0);
    puts("backoff_wake_and_interruption=1");
    pthread_t producers[16];
    for(int i=0;i<16;i++)assert(!pthread_create(&producers[i],0,producer,0));
    for(int i=0;i<16;i++)pthread_join(producers[i],0);
    assert(!xsim_event_wait(&waitset,100));assert(xsim_event_wait(&waitset,1)==49);puts("many_producers=16");
    xsim_event_wait_close(&waitset);close(fd2);close(fd);close(q);
}
