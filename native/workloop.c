/* Named workloop compatibility over the genuine Darling kqueue engine.
 * EVFILT_WORKLOOP state follows XNU filt_wlupdate/attach/touch; scheduling uses
 * real Darwin pthreads and Mach semaphores. Unsupported turnstile/sync IPC
 * operations fail explicitly. See docs/workloop-progress.md for its scope. */
#include "workloop.h"
#include <stdatomic.h>
extern int *__error(void);
extern void *calloc(size_t,size_t);
extern void free(void *);
extern int __linux_syscall(int,long,long,long,long,long,long);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int);
extern int semaphore_signal(uint32_t);
extern int semaphore_wait(uint32_t);
extern int semaphore_timedwait(uint32_t,uint64_t);
extern int semaphore_destroy(uint32_t,uint32_t);
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *);
extern int pthread_detach(pthread_t);
extern int pthread_join(pthread_t,void **);
extern pthread_t pthread_self(void);
extern uint32_t pthread_mach_thread_np(pthread_t);
extern void _pthread_setspecific_static(unsigned long,const void *);
extern unsigned int _pthread_qos_class_decode(unsigned long,int *,unsigned long *);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
extern int thread_info(uint32_t,int,int *,unsigned int *);
struct timespec {long sec,nsec;};
struct event64 {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;uint64_t udata,ext[2];};
/* The host kernel's public wrappers use coalesced weak libkqueue copies.
 * Call this module's linked engine explicitly so its receive and lifecycle
 * contracts apply to every named queue. */
extern int xsim_kqueue_impl(void);
extern int xsim_kevent64_impl(int,const struct event64 *,int,struct event64 *,int,unsigned int,const struct timespec *);
extern int xsim_kqueue_close(int);
extern void xsim_kqueue_closed_fd(int);
#define kqueue xsim_kqueue_impl
#define kevent64 xsim_kevent64_impl
#define close xsim_kqueue_close
extern void _simple_dprintf(int,const char *,...);
enum {CAPACITY=64,EVENTS=32,ADD=1,DELETE=2,ENABLE=4,DISABLE=8,RECEIPT=0x40,ERROR=0x4000,
      WORKLOOP=0x400,IMMEDIATE=1,ERROR_EVENTS=2,MUST_EXIST=0x20000,MUST_NOT_EXIST=0x40000,
      REQUEST=1,SYNC_WAIT=4,SYNC_WAKE=8,UPDATE_QOS=0x10,END_OWNER=0x20,
      DISCOVER_OWNER=0x80,IGNORE_STALE=0x100,WORKLOOP_FILTER=-17};
struct note {int used,signalled,waiting,vanish_requested,detached,disabled,deferred;uint32_t wake;struct xsim_kevent_qos event;};
struct loop {
    uint64_t id;int descriptor,error,stopping,active,request_pending;
    uint32_t wake,owner,servicer;unsigned int references,callbacks;
    struct note notes[CAPACITY];
    struct xsim_kevent_qos pending[EVENTS];int count;
};
struct callback_job {struct loop *loop;struct xsim_kevent_qos events[EVENTS];int count,error;unsigned long priority;int nice;uint32_t started;unsigned char data[32768];};
static struct loop *loops[CAPACITY];
static atomic_flag state_lock=ATOMIC_FLAG_INIT;
static xsim_workloop_callback callback;
static int base_nice;
/* All named-queue engine calls hold state_lock. The hook must not acquire it:
 * it runs synchronously inside that same real engine call. Other engine users
 * retain their normal buffer; atomic ownership excludes their thread. */
static _Atomic(pthread_t) data_thread;
static uint64_t data_address,data_length;
static uint64_t data_message_qos,data_auxiliary_length;
/* kevent64 has only two ext words. Preserve the genuine four-word server
 * result across this synchronous engine boundary for kevent_id consumers. */
void xsim_workloop_set_mach_result(uint64_t qos,uint64_t auxiliary_length)
{
    pthread_t owner=atomic_load_explicit(&data_thread,memory_order_acquire);
    if(!owner || owner!=pthread_self())return;
    data_message_qos=qos;data_auxiliary_length=auxiliary_length;
}
int xsim_workloop_get_mach_data(uint64_t *address,uint64_t *length)
{
    pthread_t owner=atomic_load_explicit(&data_thread,memory_order_acquire);
    if(!owner || owner!=pthread_self())return 0;
    *address=data_address;*length=data_length;return 1;
}
static void lock(void){while(atomic_flag_test_and_set_explicit(&state_lock,memory_order_acquire)) {}}
static void unlock(void){atomic_flag_clear_explicit(&state_lock,memory_order_release);}
static int copy_memory(void *destination,const void *source,size_t length,int write_remote)
{
    if(!length)return 0;
    struct {void *base;size_t length;} local={write_remote?(void *)source:destination,length},
                                     remote={write_remote?destination:(void *)source,length};
    int pid=__linux_syscall(39,0,0,0,0,0,0);
    int result=__linux_syscall(write_remote?311:310,pid,(long)&local,1,(long)&remote,1,0);
    return result==(int)length?0:14;
}
static int priority_nice(unsigned long priority)
{
    unsigned long flags=0;int relative=0;
    unsigned int qos=_pthread_qos_class_decode(priority,&relative,&flags);
    if(flags&~0x84000000UL || relative>0 || relative<-15)return -1;
    switch(qos){case 0x15:case 0x19:case 0x21:return base_nice;
        case 0x11:return base_nice>=18?base_nice:base_nice<17?base_nice+2:18;
        case 9:return base_nice>=18?base_nice:base_nice<15?base_nice+4:18;
        case 5:return 19;default:return -1;}
}
static struct loop *find(uint64_t id){for(int i=0;i<CAPACITY;i++)if(loops[i]&&loops[i]->id==id)return loops[i];return 0;}
static struct note *find_note(struct loop *loop,uint64_t ident,int filter)
{for(int i=0;i<CAPACITY;i++)if(loop->notes[i].used&&loop->notes[i].event.ident==ident&&loop->notes[i].event.filter==filter)return &loop->notes[i];return 0;}
/* Udata-specific registrations retain their identity after fd detachment.
 * A recycled descriptor may have a new live registration alongside the old
 * terminal note; never let deleting the old one touch that new backend. */
static struct note *find_ordinary(struct loop *loop,const struct xsim_kevent_qos *event)
{
    for(int i=0;i<CAPACITY;i++) {
        struct note *note=&loop->notes[i];
        if(!note->used || note->event.ident!=event->ident || note->event.filter!=event->filter)continue;
        if((event->flags&0x80)!=(note->event.flags&0x80))continue;
        if(!(event->flags&0x80) || event->udata==note->event.udata)return note;
    }
    return 0;
}
/* The caller owns the default queue's event lock. The named state lock also
 * spans the actual backend close so no registration or collection can race
 * between detachment and the corresponding terminal state. */
void xsim_workloop_closed_fd(int fd)
{
    lock();
    xsim_kqueue_closed_fd(fd);
    for(int i=0;i<CAPACITY;i++)if(loops[i]) {
        struct loop *loop=loops[i];int changed=0;
        for(int j=0;j<CAPACITY;j++) {
            struct note *note=&loop->notes[j];
            if(!note->used || note->detached || note->event.ident!=(uint64_t)fd ||
               (note->event.filter!=-1 && note->event.filter!=-2))continue;
            if(note->vanish_requested)note->detached=1;
            else *note=(struct note){0};
            changed=1;
        }
        if(changed && semaphore_signal(loop->wake))loop->error=5;
    }
    unlock();
}
static unsigned int note_count(struct loop *loop){unsigned int n=0;for(int i=0;i<CAPACITY;i++)n+=!!loop->notes[i].used;return n;}
static struct note *empty_note(struct loop *loop){for(int i=0;i<CAPACITY;i++)if(!loop->notes[i].used)return &loop->notes[i];return 0;}
static void fill_error(struct xsim_kevent_qos *event,int error){event->flags|=ERROR;event->data=error;}
static int owner_from_value(uint64_t value,uint32_t *owner)
{
    uint32_t name=(uint32_t)value&~3U;
    if(!name){*owner=0;return 0;}
    /* Darling's IPC namespace uses XNU's default generation low bits. */
    name|=3U;
    int info[16];unsigned int count=10;
    if(thread_info(name,3,info,&count))return 105; /* EOWNERDEAD */
    *owner=name;return 0;
}
static int workloop_change(struct loop *loop,struct xsim_kevent_qos *event,struct note **blocked)
{
    unsigned int command=event->fflags&0x8000000fU;
    if(event->xflags || event->fflags&~0x800001ffU)return 45;
    if(command==0x80000000U)return 45; /* no real turnstile sync IPC backend */
    if(command!=REQUEST && command!=SYNC_WAIT && command!=SYNC_WAKE)return 22;
    if(command==REQUEST && event->ident!=loop->id)return 22;
    if(command!=REQUEST && event->ident==loop->id)return 22;
    if((event->fflags&DISCOVER_OWNER) && ((event->flags&DELETE)||!event->ext[1]))return 22;
    if((event->fflags&UPDATE_QOS) && (command!=REQUEST || (event->flags&DELETE)))return 22;
    if(command==SYNC_WAIT && (event->fflags&END_OWNER))return 22;
    if(command!=REQUEST && !(event->flags&(DISABLE|DELETE)))return 22;
    struct note *note=find_note(loop,event->ident,WORKLOOP_FILTER);
    if(!note && !(event->flags&ADD))return 2;
    if(note && (note->event.fflags&1U)!=(event->fflags&1U))return 22;
    int nice=-1;
    if(command==REQUEST && ((event->flags&ADD) && !(event->flags&DELETE))) {
        unsigned long priority=(uint32_t)((event->fflags&UPDATE_QOS)||!note?event->qos:note->event.qos);
        nice=priority_nice(priority);if(nice<0)return 34;
    }
    uint64_t actual=0;
    int error=0;uint32_t new_owner=loop->owner;
    if(event->ext[1]) {
        if(event->ext[1]&7U)return 14;
        error=copy_memory(&actual,(const void *)(uintptr_t)event->ext[1],8,0);
        if(error)return error;
        uint64_t expected=event->ext[3];event->ext[3]=actual;
        if((actual&event->ext[2])!=(expected&event->ext[2]))error=70;
        else if(event->fflags&DISCOVER_OWNER)error=owner_from_value(actual,&new_owner);
    }
    uint32_t current=pthread_mach_thread_np(pthread_self());
    if((event->fflags&END_OWNER) && new_owner==current)loop->owner=0;
    if(error)return error==70 && (event->fflags&IGNORE_STALE)?0:error;
    if(!note && (event->flags&DELETE))return 0; /* EV_ADD|EV_DELETE */
    if(!note) {
        note=empty_note(loop);if(!note)return 12;
        if(command!=REQUEST && semaphore_create(mach_task_self_,&note->wake,0,0))return 12;
        note->used=1;note->event=*event;
    }else if(command==SYNC_WAKE && note->signalled && !(event->flags&DELETE))return 37;
    if(new_owner==loop->servicer)new_owner=0;
    if((event->fflags&DISCOVER_OWNER) && !(event->fflags&END_OWNER))loop->owner=new_owner;
    if(event->flags&DELETE) {
        if(note->waiting){note->signalled=1;semaphore_signal(note->wake);note->event.flags|=DELETE;}
        else {if(note->wake)semaphore_destroy(mach_task_self_,note->wake);*note=(struct note){0};}
        if(command==REQUEST)loop->request_pending=0;
        return 0;
    }
    uint32_t old_commands=note->event.fflags&0xfU;
    int old_qos=note->event.qos;
    note->event=*event;
    if(command==REQUEST) {
        if(!(event->fflags&UPDATE_QOS))note->event.qos=old_qos;
        if(event->flags&DISABLE)loop->request_pending=0;
        else loop->request_pending=1;
    }else {
        note->event.fflags|=old_commands;
        if(command==SYNC_WAKE) {
            note->signalled=1;
            if(note->waiting)semaphore_signal(note->wake);
        }else if(!note->signalled) {
            if(note->waiting)return 16;
            note->waiting=1;*blocked=note;
        }
    }
    if(semaphore_signal(loop->wake)){loop->error=5;return 5;}
    return 0;
}
static int ordinary_change(struct loop *loop,struct xsim_kevent_qos *event)
{
    if(event->xflags || event->ext[2] || event->ext[3])return 45;
    if(event->filter==-5) {
        _simple_dprintf(2,"xsim_proc ident=%llu flags=0x%x fflags=0x%x xflags=0x%x ext0=%llu ext1=%llu\n",
            (unsigned long long)event->ident,event->flags,event->fflags,event->xflags,
            (unsigned long long)event->ext[0],(unsigned long long)event->ext[1]);
        /* The server delivers actual fork, exec and process-death events.
         * Exit status/details and legacy child tracking have no backend. */
        if(event->fflags&~0xe0000000U || event->ext[0] || event->ext[1])return 45;
    }
    if(event->filter!=-1 && event->filter!=-2 && event->filter!=-5 && event->filter!=-6 && event->filter!=-7 && event->filter!=-8 && event->filter!=-10)return 45;
    if((event->flags&0x200) && (event->flags&0x181)!=0x181)return 22;
    if(event->flags&DISABLE)event->flags&=~ENABLE;
    struct note *note=find_ordinary(loop,event);
    if(!note && (!(event->flags&ADD) || (event->flags&DELETE)))return 2;
    if(note && note->detached) {
        if(event->flags&DELETE) {
            if(!(event->flags&ENABLE) && note->disabled) {note->deferred=1;return 36;}
            *note=(struct note){0};return 0;
        }
        if(event->flags&DISABLE)note->disabled=1;
        else if(event->flags&ENABLE)note->disabled=0;
        semaphore_signal(loop->wake);return 0;
    }
    if(!note) {
        /* The linked engine keys live notes by ident/filter. Distinct live
         * udata registrations are unsupported, rather than silently merged. */
        for(int i=0;i<CAPACITY;i++)if(loop->notes[i].used && !loop->notes[i].detached &&
            loop->notes[i].event.ident==event->ident && loop->notes[i].event.filter==event->filter)return 45;
        note=empty_note(loop);if(!note)return 12;
    }
    struct event64 change={.ident=event->ident,.filter=event->filter,.flags=event->flags,
        .fflags=event->fflags,.data=event->data,.udata=event->udata,.ext={event->ext[0],event->ext[1]}};
    struct event64 receipt={0};
    int result=kevent64(loop->descriptor,&change,1,&receipt,1,IMMEDIATE|ERROR_EVENTS,0);
    if(result<0)return *__error();
    if(result && (receipt.flags&ERROR) && receipt.data)return (int)receipt.data;
    if(event->flags&DELETE)*note=(struct note){0};
    else {
        int was_used=note->used;uint16_t registered_flags=note->event.flags;
        note->used=1;note->event=*event;
        if(!(event->flags&ADD) && was_used)note->event.flags=registered_flags;
        if(event->flags&0x200)note->vanish_requested=1;
        if(event->flags&DISABLE)note->disabled=1;
        else if(event->flags&ENABLE)note->disabled=0;
    }
    semaphore_signal(loop->wake);return 0;
}
static int collect(struct loop *loop,struct xsim_kevent_qos *output,int capacity,
                   uint64_t address,uint64_t *residual)
{
    int count=0;
    for(int i=0;i<CAPACITY && count<capacity;i++) {
        struct note *note=&loop->notes[i];
        if(!note->used || !note->detached || note->disabled)continue;
        struct xsim_kevent_qos terminal={.ident=note->event.ident,.filter=note->event.filter,
            .flags=0x190|(note->deferred?DELETE:0x200),.udata=note->event.udata,.qos=note->event.qos};
        output[count++]=terminal;
        if(note->deferred)*note=(struct note){0};
        else {note->deferred=1;note->disabled=1;}
    }
    while(count<capacity) {
        struct event64 event={0};
        data_address=address;data_length=*residual;
        data_message_qos=data_auxiliary_length=0;
        atomic_store_explicit(&data_thread,pthread_self(),memory_order_release);
        int result=kevent64(loop->descriptor,0,0,&event,1,IMMEDIATE,0);
        atomic_store_explicit(&data_thread,0,memory_order_release);
        if(result<0)return -*__error();
        if(!result)break;
        struct xsim_kevent_qos identity={.ident=event.ident,.filter=event.filter,.flags=event.flags,.udata=event.udata};
        struct note *note=find_ordinary(loop,&identity);
        if(!note)return -2;
        struct xsim_kevent_qos delivered=note->event;
        delivered.flags=event.flags;delivered.fflags=event.fflags;delivered.data=event.data;
        delivered.udata=event.udata;delivered.ext[0]=event.ext[0];delivered.ext[1]=event.ext[1];
        delivered.ext[2]=data_message_qos;delivered.ext[3]=data_auxiliary_length;
        /* Genuine XNU receives into the supplied arena only for automatic
         * MACH_RCV_MSG notes. TOO_LARGE leaves the real message queued and
         * reports its required size instead of consuming arena bytes. */
        if(event.filter==-8 && (note->event.fflags&2U) && !note->event.ext[1] &&
           event.fflags!=0x10004004U) {
            if(data_auxiliary_length>UINT64_MAX-event.ext[1])return -5;
            uint64_t length=event.ext[1]+data_auxiliary_length;
            if(length>*residual || (length && event.ext[0]!=address))return -5;
            *residual-=length;address+=length;
        }
        output[count++]=delivered;
        if(event.flags&0x100)note->disabled=1;
        if((event.flags&0x10) && (event.flags&0x180)!=0x180)*note=(struct note){0};
        /* Level-triggered descriptors remain ready until the recipient
         * consumes them. Deliver one such event per callback/poll rather
         * than repeatedly report the same unread readiness in this drain. */
        if(event.filter!=-8)break;
        /* An overlarge message remains ready. Return its genuine notification
         * once rather than duplicating it repeatedly in a single drain. */
        if(event.filter==-8 && event.fflags==0x10004004U)break;
    }
    return count;
}
static void *deliver(void *context)
{
    struct callback_job *job=context;
    int result=__linux_syscall(141,0,0,job->nice,0,0,0);
    job->error=result<0?-result:0;
    if(semaphore_signal(job->started))__builtin_trap();
    if(job->error)return 0;
    _pthread_setspecific_static(4,(const void *)(uintptr_t)job->priority);
    lock();job->loop->servicer=pthread_mach_thread_np(pthread_self());unlock();
    void *events=job->events;int count=job->count;uint64_t id=job->loop->id;
    callback(&id,&events,&count);
    if(id!=job->loop->id || count<0 || count>EVENTS || (count && !events)){job->error=22;return 0;}
    if(count) {
        struct xsim_kevent_qos receipts[EVENTS];
        long result=xsim_sys_kevent_id(id,events,count,receipts,EVENTS,0,0,WORKLOOP|IMMEDIATE|ERROR_EVENTS);
        if(result<0)job->error=(int)-result;
        else if(result) {
            /* ESTALE and other change receipts belong to the registered
             * callback, which owns its actual retry/state transition. Do
             * not terminate the manager merely because a comparison raced. */
            lock();
            if(result>EVENTS-job->loop->count)job->error=12;
            else {
                for(int i=0;i<result;i++)job->loop->pending[job->loop->count++]=receipts[i];
                if(semaphore_signal(job->loop->wake))job->error=5;
            }
            unlock();
        }
    }
    return 0;
}
static void release_locked(struct loop *loop){if(!loop->references)__builtin_trap();--loop->references;}
static void free_loop(struct loop *loop)
{
    for(int i=0;i<CAPACITY;i++)if(loop->notes[i].wake)semaphore_destroy(mach_task_self_,loop->notes[i].wake);
    close(loop->descriptor);semaphore_destroy(mach_task_self_,loop->wake);free(loop);
}
static void *manager(void *context)
{
    struct loop *loop=context;
    for(;;) {
        /* Poll interval bounds syscall-to-worker wake latency even if a
         * registration's readiness arises after the semaphore wake. */
        int wait=semaphore_timedwait(loop->wake,((uint64_t)20000000)<<32);
        if(wait && wait!=49){lock();loop->error=5;unlock();break;}
        lock();
        if(loop->stopping){unlock();break;}
        if(!note_count(loop) && !loop->count && !loop->owner && loop->references==1) {
            for(int i=0;i<CAPACITY;i++)if(loops[i]==loop)loops[i]=0;
            release_locked(loop);free_loop(loop);unlock();return 0;
        }
        struct callback_job job={.loop=loop};
        /* An actual external owner consumes its own queue. Leave readiness
         * in the engine until ownership ends; never retain pointers into a
         * manager's temporary Mach receive arena across owner lifetimes. */
        if(loop->owner){unlock();continue;}
        for(int i=0;i<loop->count;i++)job.events[job.count++]=loop->pending[i];
        loop->count=0;
        if(job.count)job.priority=(uint32_t)job.events[0].qos;
        if(!loop->owner && loop->request_pending && job.count<EVENTS) {
            struct note *request=find_note(loop,loop->id,WORKLOOP_FILTER);
            if(request) {
                job.events[job.count++]=request->event;
                loop->request_pending=0;
                job.priority=(uint32_t)request->event.qos;
            }
        }
        uint64_t residual=sizeof(job.data);
        int count=collect(loop,job.events+job.count,EVENTS-job.count,(uintptr_t)job.data,&residual);
        if(count<0){loop->error=-count;unlock();break;}
        if(!job.priority && count)job.priority=(uint32_t)job.events[job.count].qos;
        job.count+=count;
        if(!job.count){unlock();continue;}
        if(!job.priority)job.priority=_pthread_qos_class_encode(0x15,0,0);
        job.nice=priority_nice(job.priority);
        if(job.nice<0){loop->error=34;unlock();break;}
        loop->active=1;unlock();
        if(semaphore_create(mach_task_self_,&job.started,0,0)){lock();loop->error=12;loop->active=0;unlock();break;}
        pthread_t worker;int result=pthread_create(&worker,0,deliver,&job);
        if(!result){if(semaphore_wait(job.started))job.error=5;result=pthread_join(worker,0);}
        semaphore_destroy(mach_task_self_,job.started);
        lock();loop->active=0;loop->servicer=0;++loop->callbacks;
        if(result||job.error)loop->error=result?result:job.error;
        int error=loop->error;unlock();if(error)break;
    }
    lock();release_locked(loop);unlock();return 0;
}
int xsim_workloop_setup(xsim_workloop_callback function,int inherited_nice)
{
    if(!function || inherited_nice<-20 || inherited_nice>19)return 22;
    lock();if(callback){unlock();return 16;}callback=function;base_nice=inherited_nice;unlock();return 0;
}
long xsim_sys_kevent_id(uint64_t id,const struct xsim_kevent_qos *changes,int nchanges,
                       struct xsim_kevent_qos *events,int nevents,void *data,
                       unsigned long *available,unsigned int flags)
{
    if(!id || id>UINT64_MAX-4 || nchanges<0 || nevents<0 || nchanges>EVENTS || nevents>EVENTS)return -22;
    if(!(flags&WORKLOOP) || (flags&~(WORKLOOP|IMMEDIATE|ERROR_EVENTS|MUST_EXIST|MUST_NOT_EXIST)))return -45;
    if((flags&MUST_EXIST)&&(flags&MUST_NOT_EXIST))return -22;
    if((nchanges&&!changes)||(nevents&&!events))return -14;
    uint64_t residual=0,original_size=0;
    if(data && available) {
        if(copy_memory(&residual,available,sizeof(residual),0)||copy_memory(available,&residual,sizeof(residual),1))return -14;
        if(residual>UINT32_MAX || (uintptr_t)data>UINT64_MAX-residual)return -22;
        original_size=residual;
    }
    /* Reject unavailable output modes before creating a named queue or
     * applying any registration. An unsupported call has no side effects. */
    int polling=!(flags&ERROR_EVENTS) && nevents;
    if(polling && !(flags&IMMEDIATE))return -45;
    struct xsim_kevent_qos input[EVENTS],output[EVENTS];int count=0;
    if(copy_memory(input,changes,(size_t)nchanges*sizeof(*input),0))return -14;
    lock();
    if(!callback){unlock();return -45;}
    struct loop *loop=find(id);
    if(polling) {
        uint32_t current=pthread_mach_thread_np(pthread_self());
        if(!loop || (loop->servicer!=current && loop->owner!=current)){unlock();return -45;}
    }
    if(loop && (flags&MUST_NOT_EXIST)){unlock();return -17;}
    if(!loop && (flags&MUST_EXIST)){unlock();return -2;}
    if(!loop) {
        int slot=-1;for(int i=0;i<CAPACITY;i++)if(!loops[i]){slot=i;break;}
        if(slot<0){unlock();return -12;}
        loop=calloc(1,sizeof(*loop));if(!loop){unlock();return -12;}
        loop->id=id;loop->descriptor=kqueue();
        if(loop->descriptor<0){int error=*__error();free(loop);unlock();return -error;}
        if(semaphore_create(mach_task_self_,&loop->wake,0,0)){close(loop->descriptor);free(loop);unlock();return -12;}
        loops[slot]=loop;loop->references=1;
        pthread_t thread;int result=pthread_create(&thread,0,manager,loop);
        if(result){loops[slot]=0;close(loop->descriptor);semaphore_destroy(mach_task_self_,loop->wake);free(loop);unlock();return -result;}
        pthread_detach(thread);
    }
    if(loop->stopping||loop->error){int error=loop->error?loop->error:2;unlock();return -error;}
    ++loop->references;
    for(int i=0;i<nchanges;i++) {
        struct xsim_kevent_qos event=input[i];struct note *blocked=0;
        int error=event.filter==WORKLOOP_FILTER?workloop_change(loop,&event,&blocked):ordinary_change(loop,&event);
        if(blocked) {
            uint32_t port=blocked->wake;
            unlock();int result=semaphore_wait(port);lock();
            blocked->waiting=0;
            if(result)error=4;
            if(blocked->event.flags&DELETE){semaphore_destroy(mach_task_self_,blocked->wake);*blocked=(struct note){0};}
        }
        if(error || (event.flags&RECEIPT)) {
            if(count>=nevents){release_locked(loop);unlock();return -(error?error:22);}
            fill_error(&event,error);output[count++]=event;
        }
    }
    if(polling && count<nevents) {
        int received=collect(loop,output+count,nevents-count,(uintptr_t)data,&residual);
        if(received<0){release_locked(loop);unlock();return received;}
        count+=received;
    }
    release_locked(loop);unlock();
    if(copy_memory(events,output,(size_t)count*sizeof(*output),1))return -14;
    if(residual!=original_size && copy_memory(available,&residual,sizeof(residual),1))return -14;
    return count;
}
int xsim_workloop_inspect(uint64_t id,struct xsim_workloop_snapshot *out)
{
    if(!out)return 22;
    lock();struct loop *loop=find(id);if(!loop){unlock();return 2;}
    *out=(struct xsim_workloop_snapshot){.id=id,.owner=loop->owner,.notes=note_count(loop),
        .callbacks=loop->callbacks,.pending=loop->request_pending+(unsigned int)loop->count,
        .descriptor=loop->descriptor,.error=loop->error};unlock();return 0;
}
int xsim_workloop_destroy(uint64_t id)
{
    lock();struct loop *loop=find(id);if(!loop){unlock();return 2;}
    if(loop->stopping){unlock();return 16;}
    if(loop->servicer==pthread_mach_thread_np(pthread_self())){unlock();return 11;}
    for(int i=0;i<CAPACITY;i++)if(loop->notes[i].waiting){unlock();return 16;}
    loop->stopping=1;semaphore_signal(loop->wake);unlock();
    /* Manager holds one reference; callers and synchronous waiters hold their
     * own. Explicit teardown waits without holding the shared state lock. */
    for(;;){lock();if(!loop->references)break;unlock();
        struct timespec delay={0,1000000};extern int nanosleep(const struct timespec *,void *);nanosleep(&delay,0);}
    for(int i=0;i<CAPACITY;i++)if(loops[i]==loop)loops[i]=0;
    unlock();free_loop(loop);return 0;
}
