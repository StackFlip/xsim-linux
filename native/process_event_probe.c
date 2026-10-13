/* Actual child exec/death over public kqueue, named workloops and dispatch. */
#include "workqueue.h"
#include <stdatomic.h>
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern int pipe(int *),read(int,void *,unsigned long),write(int,const void *,unsigned long),close(int);
extern int posix_spawn(int *,const char *,void *,void *,char *const *,char *const *);
extern int posix_spawn_file_actions_init(void *),posix_spawn_file_actions_adddup2(void *,int,int),posix_spawn_file_actions_addclose(void *,int),posix_spawn_file_actions_destroy(void *);
extern int execv(const char *,char *const *),waitpid(int,int *,int),getpid(void),usleep(unsigned int);
extern char **environ;
extern int *__error(void),kqueue(void);
struct event64 {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;uint64_t udata,ext[2];};
struct timespec {long sec,nsec;};
extern int kevent64(int,const struct event64 *,int,struct event64 *,int,unsigned int,const struct timespec *);
extern void *dlsym(void *,const char *);
static int (*engine_kqueue)(void);
static int (*engine_kevent64)(int,const struct event64 *,int,struct event64 *,int,unsigned int,const struct timespec *);
static int (*engine_close)(int);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int),semaphore_signal(uint32_t),semaphore_timedwait(uint32_t,uint64_t),semaphore_destroy(uint32_t,uint32_t);
extern const unsigned char _dispatch_source_type_proc;
extern void *dispatch_source_create(const void *,uintptr_t,unsigned long,void *),*dispatch_queue_create(const char *,void *);
extern void dispatch_source_set_event_handler(void *,void (^)(void)),dispatch_source_set_registration_handler(void *,void (^)(void)),dispatch_source_set_cancel_handler(void *,void (^)(void));
extern void dispatch_resume(void *),dispatch_source_cancel(void *),dispatch_release(void *);
extern unsigned long dispatch_source_get_data(void *);
static uint32_t done;
static atomic_uint seen;
static atomic_int failure,registrations,cancellations;
static const uint64_t key=0xabc17005;
static int child;
static void unused(unsigned long priority){(void)priority;atomic_store(&failure,1);}
static void callback(uint64_t *identifier,void **list,int *count)
{
    if(*identifier!=key)atomic_store(&failure,1);
    for(int i=0;i<*count;i++) {
        struct xsim_kevent_qos *event=&((struct xsim_kevent_qos *)*list)[i];
        printf("named_actual_proc ident=%llu flags=%#x fflags=%#x data=%lld udata=%llu\n",
            (unsigned long long)event->ident,event->flags,event->fflags,(long long)event->data,(unsigned long long)event->udata);
        if(event->filter!=-5 || event->ident!=(unsigned int)child || event->data || event->udata!=0x1234)atomic_store(&failure,1);
        atomic_fetch_or(&seen,event->fflags);semaphore_signal(done);
    }
    fflush(0);*count=0;
}
static int release_child(int fd){char command='x';return write(fd,&command,1)==1?0:1;}
static int dispatch_wait(unsigned int mask,int cancelled)
{
    while(cancelled?atomic_load(&cancellations)!=1:!(atomic_load(&seen)&mask))
        if(semaphore_timedwait(done,60))return 1;
    return 0;
}
static int next(int queue,int named,unsigned int expected)
{
    if(named)return semaphore_timedwait(done,60)||atomic_load(&failure)||!(atomic_load(&seen)&expected);
    struct event64 event={0};struct timespec timeout={60,0};
    int count=engine_kevent64(queue,0,0,&event,1,0,&timeout);
    printf("engine_actual_proc count=%d ident=%llu flags=%#x fflags=%#x data=%lld udata=%llu\n",
        count,(unsigned long long)event.ident,event.flags,event.fflags,(long long)event.data,(unsigned long long)event.udata);fflush(0);
    return count!=1 || event.filter!=-5 || event.ident!=(unsigned int)child || event.fflags!=expected || event.data || event.udata!=0x1234;
}
int main(int argc,char **argv)
{
    if(argc==2&&!strcmp(argv[1],"child")) {
        char command='r';if(write(89,&command,1)!=1||read(90,&command,1)!=1)return 70;
        char *args[]={argv[0],"exited",0};execv(argv[0],args);return 71;
    }
    if(argc==2&&!strcmp(argv[1],"exited")){char command;return read(90,&command,1)==1?37:72;}
    int named=argc==2&&!strcmp(argv[1],"named"),dispatch=argc==2&&!strcmp(argv[1],"dispatch");
    engine_kqueue=(int (*)(void))dlsym((void *)(intptr_t)-2,"xsim_kqueue_impl");
    engine_kevent64=(int (*)(int,const struct event64 *,int,struct event64 *,int,unsigned int,const struct timespec *))dlsym((void *)(intptr_t)-2,"xsim_kevent64_impl");
    engine_close=(int (*)(int))dlsym((void *)(intptr_t)-2,"xsim_kqueue_close");
    if(!engine_kqueue||!engine_kevent64||!engine_close)return 16;
    int fds[2],ready[2],queue=-1,status=-1;void *actions=0;
    if(pipe(fds)||pipe(ready)||semaphore_create(mach_task_self_,&done,0,0)||posix_spawn_file_actions_init(&actions)||
       posix_spawn_file_actions_adddup2(&actions,ready[1],89)||posix_spawn_file_actions_addclose(&actions,ready[0])||posix_spawn_file_actions_addclose(&actions,ready[1])||
       posix_spawn_file_actions_adddup2(&actions,fds[0],90)||posix_spawn_file_actions_addclose(&actions,fds[0])||
       posix_spawn_file_actions_addclose(&actions,fds[1]))return 2;
    char *args[]={argv[0],"child",0};
    if(posix_spawn(&child,argv[0],&actions,0,args,environ)||posix_spawn_file_actions_destroy(&actions))return 3;
    char ready_byte;if(close(ready[1])||read(ready[0],&ready_byte,1)!=1||ready_byte!='r'||close(ready[0]))return 17;
    printf("actual_parent=%d actual_child=%d mode=%s\n",getpid(),child,dispatch?"dispatch":named?"named":"engine");fflush(0);
    if(dispatch) {
        void *q=dispatch_queue_create("org.xsim.proc",0),*source=dispatch_source_create(&_dispatch_source_type_proc,child,0xa0000000U,q);
        if(!source)return 4;
        dispatch_source_set_registration_handler(source,^{atomic_fetch_add(&registrations,1);semaphore_signal(done);});
        dispatch_source_set_cancel_handler(source,^{atomic_fetch_add(&cancellations,1);semaphore_signal(done);});
        dispatch_source_set_event_handler(source,^{unsigned long value=dispatch_source_get_data(source);atomic_fetch_or(&seen,(unsigned int)value);printf("original_dispatch_proc_callback_mask=%#lx\n",value);fflush(0);semaphore_signal(done);});
        dispatch_resume(source);
        if(release_child(fds[1])||dispatch_wait(0x20000000U,0)||release_child(fds[1])||dispatch_wait(0x80000000U,0)||atomic_load(&registrations)!=1)return 5;
        printf("original_dispatch_registration=%d exec_and_exit_delivered=1 cancellation_requested=1\n",atomic_load(&registrations));fflush(0);
        dispatch_source_cancel(source);if(dispatch_wait(0,1))return 6;
        dispatch_release(source);dispatch_release(q);
    } else {
        if(named) {
            struct xsim_workqueue_config config={.version=2,.worker_callback=unused,.workloop_callback=callback};
            if(pthread_workqueue_setup(&config,sizeof(config)))return 7;
            struct xsim_kevent_qos note={.ident=(unsigned int)child,.filter=-5,.flags=0x21,.fflags=0xa0000000U,.udata=0x1234},receipt={0};
            int r=kevent_id(key,&note,1,&receipt,1,0,0,0x403);printf("named_registration=%d receipt_data=%lld\n",r,(long long)receipt.data);fflush(0);if(r)return 8;
        } else {
            queue=engine_kqueue();struct event64 note={.ident=(unsigned int)child,.filter=-5,.flags=0x21,.fflags=0xa0000000U,.udata=0x1234};struct timespec zero={0};
            if(queue<0||engine_kevent64(queue,&note,1,0,0,0,&zero))return 9;
            /* A modification must send the requested filter bits, rather
             * than the epoll readiness bits stored by the client engine. */
            note.flags=0;note.fflags=0xa0000000U;if(engine_kevent64(queue,&note,1,0,0,0,&zero))return 10;
        }
        if(release_child(fds[1])||next(queue,named,0x20000000U)||release_child(fds[1])||next(queue,named,0x80000000U))return 11;
        if(!named) {
            struct event64 bad={.ident=(unsigned int)getpid(),.filter=-5,.flags=0x41,.fflags=0x84000000U},receipt={0};struct timespec zero={0};
            if(engine_kevent64(queue,&bad,1,&receipt,1,0,&zero)!=1||receipt.data!=45)return 12;
            bad.ident=0x7fffffff;bad.fflags=0x80000000U;if(engine_kevent64(queue,&bad,1,&receipt,1,0,&zero)!=1||receipt.data!=3)return 13;
            printf("unsupported_exit_status45=1 nonexistent_pid3=1\n");
            if(engine_close(queue)!=1)return 14;
        }
    }
    if(waitpid(child,&status,0)!=child||status!=(37<<8)||close(fds[0])||close(fds[1])||semaphore_destroy(mach_task_self_,done))return 15;
    printf("actual_exec_event=1 actual_exit_event=1 actual_wait_status37=1 child_cleanup=1\n");return 0;
}
