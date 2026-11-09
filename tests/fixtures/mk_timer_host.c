/* Host scaffold for the unmodified production mk_timer.c. Only allocation,
 * clock scheduling, and IPC are supplied here; the arm/cancel/destroy/expiry
 * functions are compiled from the provider source by the Python test. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#define __unused __attribute__((unused))
#define __DARLING__ 1
#define TRUE 1
#define FALSE 0
#define KERN_SUCCESS 0
#define KERN_INVALID_ARGUMENT 4
#define KERN_FAILURE 5
#define MACH_PORT_NULL 0
#define IKOT_NONE 0
#define IKOT_TIMER 12
#define IKO_NULL NULL
#define IP_NULL NULL
#define IKM_NULL NULL
#define ZC_NOENCRYPT 0
#define LCK_GRP_NULL NULL
#define MAX_TRAILER_SIZE 68
#define IPC_PORT_INIT_MESSAGE_QUEUE 1
#define MK_TIMER_NORMAL 0
#define MK_TIMER_CRITICAL 1
#define THREAD_CALL_DELAY_USER_NORMAL 0
#define THREAD_CALL_DELAY_USER_CRITICAL 1
#define THREAD_CALL_DELAY_LEEWAY 4
#define MACH_MSG_TYPE_COPY_SEND 19
#define MACH_MSGH_BITS_SET(a,b,c,d) (a)
#define decl_simple_lock_data(_, name) pthread_mutex_t name
#define simple_lock_init(p, _) pthread_mutex_init(p, NULL)
#define simple_lock(p, _) pthread_mutex_lock(p)
#define simple_unlock(p) pthread_mutex_unlock(p)
typedef int kern_return_t, boolean_t, ipc_port_init_flags_t, ipc_space_t;
typedef uint32_t mach_port_name_t;
typedef uintptr_t mach_vm_address_t;
typedef size_t zone_t;
typedef void *ipc_kobject_t;
struct port {int type,live;uint32_t name;void *object;};
typedef struct port *ipc_port_t;
typedef void *ipc_kmsg_t;
typedef struct {int name,prealloc;size_t len;} mach_port_qos_t;
typedef struct {void (*fn)(void *,void *);void *arg;uint64_t deadline;} thread_call_data_t;
struct kernel_header {uint32_t msgh_bits,msgh_size;ipc_port_t msgh_remote_port,msgh_local_port;uint32_t msgh_voucher_port;int32_t msgh_id;};
typedef struct {struct kernel_header header;uint64_t unused[3];} mk_timer_expire_msg_t;
struct wire_message {uint32_t bits,size,remote,local,voucher;int32_t id;uint64_t unused[3];};
_Static_assert(sizeof(struct wire_message)==48,"Mach wire layout");
struct mk_timer_create_trap_args {int unused;};
struct mk_timer_arm_trap_args {uint32_t name;uint64_t expire_time;};
struct mk_timer_arm_leeway_trap_args {uint32_t name;uint64_t mk_timer_flags,expire_time,mk_leeway;};
struct mk_timer_cancel_trap_args {uint32_t name;uintptr_t result_time;};
struct mk_timer_destroy_trap_args {uint32_t name;};
static struct port port_state;
static uint32_t next_name=100;
static int message_fds[2];
static pthread_mutex_t sched_lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t sched_cond;
static thread_call_data_t *queued;
static int stopping;
static uint32_t seen_flags;
static uint64_t seen_leeway;
static uint64_t mach_absolute_time(void) {struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
static ipc_space_t current_space(void){return 1;}
static zone_t zone_create(const char *n,size_t s,int f){(void)n;(void)f;return s;}
static void *zalloc(zone_t s){return calloc(1,s);}
static void zfree(zone_t s,void *p){(void)s;free(p);}
static void ip_lock(ipc_port_t p){(void)p;}
static void ip_unlock(ipc_port_t p){(void)p;}
static int ip_kotype(ipc_port_t p){return p->type;}
static void *ip_get_kobject(ipc_port_t p){return p->object;}
static void ipc_kobject_set_atomically(ipc_port_t p,void *o,int t){p->object=o;p->type=t;}
static ipc_port_t ipc_port_make_send_locked(ipc_port_t p){return p;}
static void ipc_port_release_send(ipc_port_t p){(void)p;}
static int ipc_port_translate_receive(ipc_space_t s,uint32_t n,ipc_port_t *p){(void)s;if(!port_state.live||port_state.name!=n)return 15;*p=&port_state;return 0;}
static int ipc_port_alloc(ipc_space_t s,int flags,uint32_t *n,ipc_port_t *p){(void)s;(void)flags;port_state=(struct port){.live=1,.name=next_name++};*p=&port_state;*n=port_state.name;return 0;}
static void *ipc_kmsg_prealloc(size_t s){(void)s;return (void*)1;}
static void ipc_kmsg_free(void *p){(void)p;}
static void ipc_kmsg_set_prealloc(void *k,ipc_port_t p){(void)k;(void)p;}
static int copyout(void *a,uintptr_t b,size_t s){memcpy((void*)b,a,s);return 0;}
static void thread_call_setup(thread_call_data_t *c,void (*fn)(void*,void*),void *arg){*c=(thread_call_data_t){fn,arg,0};}
static int thread_call_enter_delayed_with_leeway(thread_call_data_t *c,void *arg,uint64_t due,uint64_t leeway,uint32_t flags){
 (void)arg;pthread_mutex_lock(&sched_lock);int was=queued==c;c->deadline=due;queued=c;seen_flags=flags;seen_leeway=leeway;pthread_cond_broadcast(&sched_cond);pthread_mutex_unlock(&sched_lock);return was;
}
static int thread_call_enter1(thread_call_data_t *c,void *arg){return thread_call_enter_delayed_with_leeway(c,arg,mach_absolute_time(),0,0);}
static int thread_call_cancel(thread_call_data_t *c){pthread_mutex_lock(&sched_lock);int was=queued==c;if(was)queued=NULL;pthread_cond_broadcast(&sched_cond);pthread_mutex_unlock(&sched_lock);return was;}
static uint64_t thread_call_get_armed_deadline(thread_call_data_t *c){pthread_mutex_lock(&sched_lock);uint64_t d=c->deadline;pthread_mutex_unlock(&sched_lock);return d;}
static int mach_msg_send_from_kernel_proper(struct kernel_header *h,size_t size){
 assert(size==sizeof(mk_timer_expire_msg_t));mk_timer_expire_msg_t *m=(void*)h;
 struct wire_message w={.bits=h->msgh_bits,.size=48,.local=h->msgh_remote_port->name,.id=h->msgh_id};
 memcpy(w.unused,m->unused,sizeof(w.unused));assert(send(message_fds[0],&w,sizeof(w),0)==48);return 0;
}
void mk_timer_port_destroy(ipc_port_t);
static int mach_port_destroy(ipc_space_t s,uint32_t n){ipc_port_t p;int r=ipc_port_translate_receive(s,n,&p);if(r)return r;mk_timer_port_destroy(p);p->live=0;return 0;}
/* PRODUCTION_TIMER */
/* GENERATED_ROUTE */

#include "rpc.h"
#include <darlingserver/rpc-supplement.h>
static int rpc_fds[2];
#define dserver_rpc_hooks_msghdr_t struct msghdr
#define dserver_rpc_hooks_iovec_t struct iovec
#define dserver_rpc_hooks_cmsghdr_t struct cmsghdr
#define DSERVER_RPC_HOOKS_CMSG_SPACE CMSG_SPACE
#define dserver_rpc_hooks_atomic_save_t int
#define dserver_rpc_hooks_atomic_begin(p) ((void)(p))
#define dserver_rpc_hooks_atomic_end(p) ((void)(p))
#define dserver_rpc_hooks_get_pid() getpid()
#define dserver_rpc_hooks_get_tid() getpid()
#define dserver_rpc_hooks_get_architecture() dserver_rpc_architecture_x86_64
#define dserver_rpc_hooks_get_server_address() NULL
#define dserver_rpc_hooks_get_server_address_length() 0
#define dserver_rpc_hooks_get_interrupt_status() (-EINTR)
#define dserver_rpc_hooks_get_broken_pipe_status() (-EPIPE)
#define dserver_rpc_hooks_get_communication_error_status() (-ECOMM)
#define dserver_rpc_hooks_get_bad_message_status() (-EBADMSG)
#define dserver_rpc_hooks_get_socket() rpc_fds[0]
#define dserver_rpc_hooks_printf(...) ((void)0)
static long dserver_rpc_hooks_send_message(int fd,const struct msghdr *msg){return sendmsg(fd,msg,0);}
static long dserver_rpc_hooks_receive_message(int fd,struct msghdr *msg){
 dserver_rpc_call_mk_timer_arm_leeway_t call;
 assert(recv(rpc_fds[1],&call,sizeof(call),0)==sizeof(call));
 assert(call.header.number==dserver_callnum_mk_timer_arm_leeway);
 assert(call.header.architecture==dserver_rpc_architecture_x86_64);
 dserver_rpc_reply_mk_timer_arm_leeway_t reply={.header={.number=call.header.number,.code=dtape_mk_timer_arm_leeway(call.body.name,call.body.expire_time,call.body.mk_leeway,call.body.mk_timer_flags)}};
 assert(send(rpc_fds[1],&reply,sizeof(reply),0)==sizeof(reply));
 return recvmsg(fd,msg,0);
}
/* GENERATED_CLIENT */

static void *worker(void *unused){
 (void)unused;pthread_mutex_lock(&sched_lock);
 while(!stopping){
  if(!queued){pthread_cond_wait(&sched_cond,&sched_lock);continue;}
  uint64_t deadline=queued->deadline;
  if(mach_absolute_time()<deadline){struct timespec t={(time_t)(deadline/1000000000),(long)(deadline%1000000000)};pthread_cond_timedwait(&sched_cond,&sched_lock,&t);continue;}
  thread_call_data_t *c=queued;queued=NULL;void (*fn)(void*,void*)=c->fn;void *arg=c->arg;
  pthread_mutex_unlock(&sched_lock);fn(arg,NULL);pthread_mutex_lock(&sched_lock);
 }
 pthread_mutex_unlock(&sched_lock);return NULL;
}
static void expect_expiry(uint32_t name,uint64_t deadline){
 struct pollfd p={message_fds[1],POLLIN,0};assert(poll(&p,1,2500)==1);
 struct wire_message w;assert(recv(message_fds[1],&w,sizeof(w),0)==48);
 uint64_t now=mach_absolute_time();assert(now>=deadline&&now-deadline<500000000);
 assert(w.size==48&&w.id==0&&w.local==name&&!w.unused[0]&&!w.unused[1]&&!w.unused[2]);
 printf("expiry size=48 lateness_ns=%llu\n",(unsigned long long)(now-deadline));
}
int main(void){
 pthread_condattr_t a;pthread_condattr_init(&a);pthread_condattr_setclock(&a,CLOCK_MONOTONIC);pthread_cond_init(&sched_cond,&a);pthread_condattr_destroy(&a);
 assert(!socketpair(AF_UNIX,SOCK_DGRAM,0,message_fds));assert(!socketpair(AF_UNIX,SOCK_DGRAM,0,rpc_fds));pthread_t tid;assert(!pthread_create(&tid,NULL,worker,NULL));
 dtape_mk_timer_init();uint32_t n=mk_timer_create_trap(NULL);assert(n);
 uint64_t due=mach_absolute_time()+1000000000;
 assert(xsim_mk_timer_arm_leeway(n,3,due,0)==0);assert(seen_flags==THREAD_CALL_DELAY_USER_CRITICAL&&seen_leeway==0);expect_expiry(n,due);
 struct mk_timer_arm_trap_args ordinary={.name=n,.expire_time=mach_absolute_time()+1000000000};assert(!mk_timer_arm_trap(&ordinary));
 uint64_t canceled=0;struct mk_timer_cancel_trap_args cancel={n,(uintptr_t)&canceled};assert(!mk_timer_cancel_trap(&cancel));assert(canceled==ordinary.expire_time);
 struct pollfd p={message_fds[1],POLLIN,0};assert(poll(&p,1,30)==0);
 assert(!xsim_mk_timer_arm_leeway(n,UINT64_MAX,mach_absolute_time()+1000000000,123456));assert(seen_flags==(THREAD_CALL_DELAY_USER_CRITICAL|THREAD_CALL_DELAY_LEEWAY)&&seen_leeway==123456);assert(!mk_timer_cancel_trap(&cancel));
 ordinary.expire_time=mach_absolute_time()+20000000;assert(!mk_timer_arm_trap(&ordinary));expect_expiry(n,ordinary.expire_time);
 struct mk_timer_arm_trap_args invalid={.name=n+7,.expire_time=due};assert(xsim_mk_timer_arm_leeway(n+7,3,due,0)==mk_timer_arm_trap(&invalid));assert(mk_timer_arm_trap(&invalid)==15);
 port_state.type=IKOT_NONE;ordinary.expire_time=due;assert(mk_timer_arm_trap(&ordinary)==4);assert(dtape_mk_timer_arm_leeway(n,due,0,3)==4);port_state.type=IKOT_TIMER;
 struct mk_timer_destroy_trap_args destroy={n};assert(!mk_timer_destroy_trap(&destroy));assert(dtape_mk_timer_arm_leeway(n,due,0,3)==15);
 pthread_mutex_lock(&sched_lock);stopping=1;pthread_cond_broadcast(&sched_cond);pthread_mutex_unlock(&sched_lock);pthread_join(tid,NULL);close(message_fds[0]);close(message_fds[1]);
 puts("flags unchanged; critical/leeway honoured; unknown bits ignored; invalid name=15; ordinary arm/cancel/destroy pass");return 0;
}
