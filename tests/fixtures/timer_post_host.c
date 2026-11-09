/* Compile the production ipc_mqueue_post against a controlled queue backend. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#define __unused __attribute__((unused))
#define FALSE 0
#define TRUE 1
#define IKOT_TIMER 12
#define THREAD_NULL NULL
#define IPC_MQUEUE_RECEIVE 1
#define THREAD_AWAKENED 2
#define WAITQ_ALL_PRIORITIES 0
#define WAITQ_KEEP_LOCKED 0
#define MACH_PEEK_IN_PROGRESS 3
#define MACH_RCV_IN_PROGRESS 4
#define MACH_RCV_TOO_LARGE 5
#define MACH_MSG_SUCCESS 0
#define MACH_RCV_LARGE 8
#define MACH_PORT_NULL 0
#define IOT_PORT 1
#define IMQ_NULL NULL
#define IKM_NULL NULL
#define MACH_FLIPC 0
#define REQUESTED_TRAILER_SIZE(a,b) 0
#define KNOTE(a,b) ((void)0)
typedef int boolean_t, mach_msg_option_t, spl_t, mach_msg_size_t;
struct waitq {uint64_t waitq_set_id;};
struct queue {struct waitq imq_wait_queue;unsigned imq_msgcount,imq_receiver_name,imq_seqno; int imq_messages,imq_klist;};
typedef struct queue *ipc_mqueue_t;
struct port {int type,ip_receiver_name,ip_receiver;};
typedef struct port *ipc_port_t;
typedef struct port *ipc_object_t;
struct msg {struct {ipc_port_t msgh_remote_port;} *ikm_header;};
typedef struct msg *ipc_kmsg_t;
struct th {uint64_t thread_id; void *ith_object; int ith_state,ith_option,ith_rsize,ith_msize,ith_seqno,ith_receiver_name,map; ipc_kmsg_t ith_kmsg;};
typedef struct th *thread_t;
static struct th receiver;
static int mode, calls, enqueues, wakes, destroyed, warnings;
static uint64_t mach_absolute_time(void){return 123456;}
static void dtape_log_warning(const char *fmt,...){warnings++;va_list ap;va_start(ap,fmt);vprintf(fmt,ap);va_end(ap);puts("");}
static int ip_kotype(ipc_port_t p){return p->type;}
#define ipc_kmsg_trace_send(a,b) ((void)0)
#define imq_reserve_and_lock(a,b) ((void)0)
#define imq_valid(a) 1
static thread_t waitq_wakeup64_identify_locked(struct waitq *q,int a,int b,spl_t *s,uint64_t *p,int c,int d){(void)q;(void)a;(void)b;(void)s;(void)p;(void)c;(void)d;calls++; if(mode && calls==1){wakes++;return &receiver;}return NULL;}
static int ipc_kmsg_enqueue_qos(int *q,ipc_kmsg_t m){(void)q;(void)m;enqueues++;return 0;}
static ipc_object_t imq_to_object(ipc_mqueue_t q){(void)q;return NULL;}
#define io_otype(a) IOT_PORT
#define ip_object_to_port(a) (a)
#define ip_active(a) 1
#define is_active(a) 1
#define ipc_mqueue_has_klist(a) 0
#define ipc_mqueue_peek_on_thread(a,b,c) ((void)0)
#define thread_unlock(a) ((void)0)
#define splx(a) ((void)0)
#define ipc_kmsg_copyout_size(a,b) 48
#define xsim_mach_aux_too_large(a,b,c) 0
#define thread_is_64bit_addr(a) 1
#define ipc_mqueue_release_msgcount(a,b) ((void)((a)->imq_msgcount--))
#define waitq_clear_promotion_locked(a,b) ((void)0)
#define current_thread() NULL
#define imq_release_and_unlock(a,b) ((void)0)
static void ipc_kmsg_destroy(ipc_kmsg_t m){(void)m;destroyed++;}
static struct {int messages_sent;} task;
#define current_task() (&task)
/* PRODUCTION_POST */
int main(void){
 struct port port={.type=IKOT_TIMER};
 struct {ipc_port_t msgh_remote_port;} header={&port};
 struct msg msg; memcpy(&msg.ikm_header,&(void*){&header},sizeof(void*));
 for(int timer=0;timer<2;timer++)for(mode=0;mode<4;mode++){
  port.type=timer?IKOT_TIMER:0;
  struct queue q={.imq_wait_queue={.waitq_set_id=mode==2?42:0},.imq_msgcount=1,.imq_receiver_name=215835};
  receiver=(struct th){.thread_id=8135,.ith_object=mode==2?(void*)&q:(void*)&port,.ith_state=mode==3?MACH_PEEK_IN_PROGRESS:MACH_RCV_IN_PROGRESS,.ith_rsize=100};
  calls=enqueues=wakes=destroyed=warnings=0;
  ipc_mqueue_post(&q,&msg,0);
  assert(wakes==(mode!=0));assert(enqueues==(mode==0||mode==3));assert(destroyed==0);
  assert((warnings>0)==timer);
  if(mode==1||mode==2)assert(receiver.ith_kmsg==&msg && q.imq_msgcount==0);
 }
 puts("timer/non-timer queued/direct/port-set/peek behavior preserved");
}
