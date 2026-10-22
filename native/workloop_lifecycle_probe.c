/* Workloop thread lifecycle under original Apple libdispatch.
 * Usage: workloop_lifecycle_probe_sim ADAPTER_PATH
 *
 * Two phases repeat the two shapes bootstrap measured in original notifyd,
 * logd and launchd_sim (one event per callback):
 *   machport  a MACH_RECV source on a serial queue. Its workloop keeps one
 *             MACHPORT note, like notifyd's port 0x1103; one message per
 *             delivery.
 *   request   dispatch_async_f onto a dispatch workloop. Its kernel loop is
 *             retired after each drain, like logd's WORKLOOP thread requests.
 * Each phase: 32 deliveries back to back, 16 after 50 ms gaps, 8 after 1 s
 * gaps, then a 6 s gap (past the 5 s idle window) and 8 more back to back.
 * The main thread waits for each delivery before the next one. Every
 * delivery must arrive exactly once and in order, off the main thread. Each
 * callback reads the adapter's diagnostic lineage to name its manager. */
#include <stdatomic.h>
#include <stdint.h>
#include "workloop.h"
extern int printf(const char *,...),fflush(void *);
extern int usleep(unsigned int);
extern int __linux_syscall(int,long,long,long,long,long,long);
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern const unsigned char _dispatch_source_type_mach_recv;
extern void *dispatch_queue_create(const char *,void *),*dispatch_workloop_create(const char *);
extern void *dispatch_source_create(const void *,uintptr_t,unsigned long,void *),*dispatch_semaphore_create(long);
extern void dispatch_source_set_event_handler_f(void *,void (*)(void *)),dispatch_set_context(void *,void *);
extern void dispatch_activate(void *),dispatch_async_f(void *,void *,void (*)(void *));
extern void dispatch_source_cancel(void *),dispatch_release(void *);
extern long dispatch_semaphore_signal(void *),dispatch_semaphore_wait(void *,uint64_t);
extern uint64_t dispatch_time(uint64_t,int64_t);
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);

enum {PER_PHASE=64,SEGMENTS=4};
static const int segment_start[SEGMENTS+1]={0,32,48,56,64};
static const char *segment_name[SEGMENTS]={"back_to_back","gap_50ms","gap_1s","after_6s_idle"};
struct delivery {int tid,manager,lineage_error,start_nice,main_thread;uint64_t at_ns;unsigned int sequence;};
static struct delivery records[2][PER_PHASE];
static _Atomic int received[2],order_errors,duplicate_errors,receive_errors;
static int (*lineage)(uint64_t,struct xsim_workloop_lineage *);
static int main_tid;
static void *done;
static uint32_t port;
static void *machport_queue,*request_loop;

static uint64_t clock_ns(int clock)
{
    struct {int64_t sec,nsec;} t={0};
    __linux_syscall(228,clock,(long)&t,0,0,0,0);
    return (uint64_t)t.sec*1000000000ULL+(uint64_t)t.nsec;
}
static uint64_t now_ns(void){return clock_ns(1);}
static void record(int phase,unsigned int sequence,uint64_t loop)
{
    int index=atomic_load(&received[phase]);
    if(sequence!=(unsigned int)index)atomic_fetch_add(&order_errors,1);
    if(index>=PER_PHASE){atomic_fetch_add(&duplicate_errors,1);return;}
    struct delivery *d=&records[phase][index];
    struct xsim_workloop_lineage l={0};
    d->lineage_error=lineage?lineage(loop,&l):-1;
    d->tid=__linux_syscall(186,0,0,0,0,0,0);d->manager=l.manager_tid;d->start_nice=l.worker_start_nice;
    d->main_thread=d->tid==main_tid;d->at_ns=now_ns();d->sequence=sequence;
    atomic_store(&received[phase],index+1);
    dispatch_semaphore_signal(done);
}
struct message {uint32_t bits,size,remote,local,voucher,id,sequence;};
struct received_message {struct message m;unsigned char trailer[64];};
/* One message per callback, as bootstrap measured one event per job. A
 * message sent while this callback runs stays queued and fires the source
 * again, so it reaches a new callback instead of this one. */
static void machport_event(void *context)
{
    (void)context;
    struct received_message in={0};
    /* MACH_RCV_MSG|MACH_RCV_TIMEOUT with no wait. */
    int r=mach_msg(&in,2|0x100,0,sizeof(in),port,0,0);
    if(r==0x10004003)return; /* MACH_RCV_TIMED_OUT: nothing queued */
    if(r || in.m.id!=0x4c46){atomic_fetch_add(&receive_errors,1);return;}
    record(0,in.m.sequence,(uint64_t)(uintptr_t)machport_queue);
}
static void request_work(void *context)
{record(1,(unsigned int)(uintptr_t)context,(uint64_t)(uintptr_t)request_loop);}
static int deliver_one(int phase,unsigned int sequence)
{
    if(!phase) {
        struct message m={.bits=19,.size=sizeof(m),.remote=port,.id=0x4c46,.sequence=sequence};
        if(mach_msg(&m,1|0x10,sizeof(m),0,0,1000,0))return 40; /* MACH_SEND_MSG|MACH_SEND_TIMEOUT */
    } else dispatch_async_f(request_loop,(void *)(uintptr_t)sequence,request_work);
    if(dispatch_semaphore_wait(done,dispatch_time(0,5000000000LL)))return 41;
    return 0;
}
struct cpu {long user,system;};
static struct cpu process_cpu(void)
{
    struct cpu c={-1,-1};char buffer[1024]={0};
    int fd=__linux_syscall(2,(long)"/proc/self/stat",0,0,0,0,0);
    if(fd<0)return c;
    int n=__linux_syscall(0,fd,(long)buffer,sizeof(buffer)-1,0,0,0);
    __linux_syscall(3,fd,0,0,0,0,0);
    if(n<=0)return c;
    /* Fields: pid (comm) state ...; utime and stime are fields 14 and 15. */
    int field=2;const char *p=buffer;
    for(;*p && *p!=')';p++){}
    for(;*p;p++)if(*p==' ' && ++field==14)break;
    long v=0;for(p++;*p>='0'&&*p<='9';p++)v=v*10+(*p-'0');c.user=v;
    v=0;for(p++;*p>='0'&&*p<='9';p++)v=v*10+(*p-'0');c.system=v;
    return c;
}
static int tasks(void)
{
    int fd=__linux_syscall(2,(long)"/proc/self/task",0x10000,0,0,0,0),count=0;
    if(fd<0)return fd;
    unsigned char buffer[4096];
    for(;;) {
        int n=__linux_syscall(217,fd,(long)buffer,sizeof(buffer),0,0,0);
        if(n<=0)break;
        for(int at=0;at<n;) {
            unsigned short length=*(unsigned short *)(buffer+at+16);
            if(buffer[at+19]!='.')++count;
            at+=length;
        }
    }
    __linux_syscall(3,fd,0,0,0,0,0);
    return count;
}
static int distinct(const struct delivery *d,int from,int to,int manager)
{
    int seen[PER_PHASE],n=0;
    for(int i=from;i<to;i++) {
        int v=manager?d[i].manager:d[i].tid,found=0;
        for(int j=0;j<n;j++)found|=seen[j]==v;
        if(!found)seen[n++]=v;
    }
    return n;
}
static int run_phase(int phase)
{
    const char *name=phase?"request":"machport";
    printf("phase_begin phase=%s unix_ns=%llu\n",name,(unsigned long long)clock_ns(0));fflush(0);
    int before=tasks();struct cpu c0=process_cpu();uint64_t t0=now_ns();
    for(int i=0;i<PER_PHASE;i++) {
        if(i>=32 && i<48)usleep(50000);
        else if(i>=48 && i<56)usleep(1000000);
        else if(i==56)usleep(6000000);
        int error=deliver_one(phase,(unsigned int)i);
        if(error){printf("phase=%s delivery=%d error=%d\n",name,i,error);fflush(0);return error;}
    }
    uint64_t t1=now_ns();struct cpu c1=process_cpu();int after=tasks();
    printf("phase_end phase=%s unix_ns=%llu\n",name,(unsigned long long)clock_ns(0));
    const struct delivery *d=records[phase];int main_hits=0,lineage_errors=0;
    for(int i=0;i<PER_PHASE;i++){main_hits+=d[i].main_thread;lineage_errors+=d[i].lineage_error!=0;}
    for(int i=0;i<PER_PHASE;i++)
        printf("d phase=%s i=%d tid=%d manager=%d lineage_error=%d start_nice=%d t_ms=%.3f\n",name,i,d[i].tid,d[i].manager,
            d[i].lineage_error,d[i].start_nice,(double)(d[i].at_ns-t0)/1e6);
    for(int s=0;s<SEGMENTS;s++)
        printf("segment phase=%s name=%s deliveries=%d callback_threads=%d managers=%d\n",name,segment_name[s],
            segment_start[s+1]-segment_start[s],distinct(d,segment_start[s],segment_start[s+1],0),
            distinct(d,segment_start[s],segment_start[s+1],1));
    printf("phase=%s deliveries=%d received=%d callback_threads=%d managers=%d main_thread_callbacks=%d lineage_errors=%d "
        "tasks_before=%d tasks_after=%d wall_ms=%.1f cpu_user_ticks=%ld cpu_system_ticks=%ld\n",name,PER_PHASE,
        atomic_load(&received[phase]),distinct(d,0,PER_PHASE,0),distinct(d,0,PER_PHASE,1),main_hits,lineage_errors,
        before,after,(double)(t1-t0)/1e6,c1.user-c0.user,c1.system-c0.system);
    fflush(0);
    return atomic_load(&received[phase])!=PER_PHASE || main_hits;
}
static int image_uuid_matches(const void *symbol,const unsigned char *expected,const char **path)
{
    struct image_info info={0};
    if(!dladdr(symbol,&info))return 0;
    *path=info.path;
    const unsigned char *header=info.base,*cursor=header+32;
    unsigned int commands=*(const unsigned int *)(header+16);
    for(unsigned int i=0;i<commands;i++) {
        if(*(const unsigned int *)cursor==0x1b) {
            for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])return 0;
            return 1;
        }
        cursor+=*(const unsigned int *)(cursor+4);
    }
    return 0;
}
int main(int argc,char **argv)
{
    static const unsigned char libc_uuid[16]={XSIM_APPLE_LIBC_UUID},dispatch_uuid[16]={XSIM_APPLE_DISPATCH_UUID};
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;
    unsigned int commands=*(const unsigned int *)(header+16);int platform7=0;
    for(unsigned int i=0;i<commands;i++) {
        if(*(const unsigned int *)cursor==0x32 && *(const unsigned int *)(cursor+8)==7)platform7=1;
        cursor+=*(const unsigned int *)(cursor+4);
    }
    const char *libc_path="?",*dispatch_path="?";
    int libc=image_uuid_matches((const void *)printf,libc_uuid,&libc_path);
    int dispatch=image_uuid_matches((const void *)dispatch_async_f,dispatch_uuid,&dispatch_path);
    printf("main_platform7=%d genuine_apple_libc_uuid=%d genuine_apple_dispatch_uuid=%d libc_provider=%s dispatch_provider=%s\n",
        platform7,libc,dispatch,libc_path,dispatch_path);
    printf("probe_namespace_pid=%d\n",__linux_syscall(39,0,0,0,0,0,0));fflush(0);
    if(!platform7 || !libc || !dispatch)return 30;
    if(argc!=2)return 1;
    void *adapter=dlopen(argv[1],2);if(!adapter)return 2;
    lineage=(int (*)(uint64_t,struct xsim_workloop_lineage *))dlsym(adapter,"xsim_workloop_lineage");
    main_tid=__linux_syscall(186,0,0,0,0,0,0);
    done=dispatch_semaphore_create(0);
    if(!done || mach_port_allocate(mach_task_self_,1,&port) || mach_port_insert_right(mach_task_self_,port,port,20))return 3;
    machport_queue=dispatch_queue_create("org.xsim.lifecycle.machport",0);
    void *source=dispatch_source_create(&_dispatch_source_type_mach_recv,port,0,machport_queue);
    request_loop=dispatch_workloop_create("org.xsim.lifecycle.request");
    if(!machport_queue || !source || !request_loop)return 4;
    dispatch_source_set_event_handler_f(source,machport_event);
    dispatch_activate(source);
    int first=run_phase(0);
    int second=run_phase(1);
    printf("workloop_lifecycle_probe machport_failed=%d request_failed=%d order_errors=%d duplicate_errors=%d receive_errors=%d\n",
        first,second,atomic_load(&order_errors),atomic_load(&duplicate_errors),atomic_load(&receive_errors));
    fflush(0);
    dispatch_source_cancel(source);
    return first || second || atomic_load(&order_errors) || atomic_load(&duplicate_errors) || atomic_load(&receive_errors);
}
