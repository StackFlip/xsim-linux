/* Concurrent first use must reject an unpublished queue without touching its
 * semaphore, then permit genuine registrations after setup completes. */
#include "workqueue.h"
#include <stdatomic.h>
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,unsigned long);
extern int kevent_qos(int,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *),pthread_join(pthread_t,void **);
extern int *__error(void);
extern int printf(const char *,...),fflush(void *);
extern long __linux_syscall(long,long,long,long,long,long,long);
static _Atomic int go,completed,rejected,accepted,failed,waiting;
static void ordinary(unsigned long value){(void)value;}
static void events(void **list,int *count){(void)list;*count=0;}
static void *registrar(void *arg)
{
    atomic_fetch_add(&waiting,1);
    while(!atomic_load(&go))__linux_syscall(24,0,0,0,0,0,0);
    struct xsim_kevent_qos event={.ident=(unsigned long)arg,.filter=-10,.flags=0x21};
    do {
        int result=kevent_qos(-1,&event,1,0,0,0,0,0x21);
        if(result<0) {if(*__error()!=22)atomic_store(&failed,1);else atomic_fetch_add(&rejected,1);}
        else if(result)atomic_store(&failed,1);
        else atomic_fetch_add(&accepted,1);
    }while(!atomic_load(&completed));
    if(kevent_qos(-1,&event,1,0,0,0,0,0x21))atomic_store(&failed,1);
    else atomic_fetch_add(&accepted,1);
    event.flags=2;
    if(kevent_qos(-1,&event,1,0,0,0,0,0x21))atomic_store(&failed,1);
    return 0;
}
int main(void)
{
    printf("concurrent_setup_probe_entered_main=1\n");fflush(0);
    pthread_t threads[8];
    for(unsigned long i=0;i<8;i++) {int result=pthread_create(&threads[i],0,registrar,(void *)(100+i));printf("created_index=%lu result=%d\n",i,result);fflush(0);if(result){printf("pthread_create_index=%lu error=%d\n",i,result);return 1;}}
    while(atomic_load(&waiting)!=8)__linux_syscall(24,0,0,0,0,0,0);
    atomic_store(&go,1);
    while(!atomic_load(&rejected))__linux_syscall(24,0,0,0,0,0,0);
    struct xsim_workqueue_config config={.version=2,.kevent_callback=events,.worker_callback=ordinary};
    if(pthread_workqueue_setup(&config,sizeof(config)))return 2;
    atomic_store(&completed,1);
    for(int i=0;i<8;i++)if(pthread_join(threads[i],0))return 3;
    printf("concurrent_registrars=8 rejected_before_publication=%d accepted_after_publication=%d failures=%d cleanup=1\n",atomic_load(&rejected),atomic_load(&accepted),atomic_load(&failed));
    return atomic_load(&failed)||!atomic_load(&rejected)||atomic_load(&accepted)<8?4:0;
}
