/* Descriptor and adapter queues retain distinct registries. The QoS entry
 * point must select the registry that actually owns each queue. */
#include <stdint.h>
#include <stddef.h>
struct event {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;void *udata;};
struct event64 {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;uint64_t udata,ext[2];};
struct event_qos {uint64_t ident;int16_t filter;uint16_t flags;int32_t qos;uint64_t udata;uint32_t fflags,xflags;int64_t data;uint64_t ext[4];};
struct timespec {long sec,nsec;};
extern int kqueue(void),guarded_kqueue_np(uint64_t *,unsigned int);
extern int kevent(int,const struct event *,int,struct event *,int,const struct timespec *);
extern int kevent64(int,const struct event64 *,int,struct event64 *,int,unsigned int,const struct timespec *);
extern int kevent_qos(int,const struct event_qos *,int,struct event_qos *,int,void *,unsigned long *,unsigned int);
extern int pipe(int *),close(int),fcntl(int,int,...),*__error(void);
extern long write(int,const void *,unsigned long),read(int,void *,unsigned long);
extern int printf(const char *,...);
extern void *dlsym(void *,const char *);
static int (*selected)(int,const struct event64 *,int,struct event64 *,int,unsigned int,const struct timespec *);
static int (*owns)(int),(*selected_close)(int);
static int check_queue(int queue,int classic,int private_queue)
{
    int owned=owns(queue);
    printf("actual_queue_fd=%d owned_registry=%d private_queue=%d\n",queue,owned,private_queue);
    if(private_queue&&!owned)return 12;
    int channel[2];if(pipe(channel))return 1;
    struct event64 change={.ident=(uint64_t)channel[0],.filter=-1,.flags=0x21,.udata=0xabc01234};
    struct event old={.ident=change.ident,.filter=-1,.flags=0x21,.udata=(void *)(uintptr_t)change.udata};
    if(private_queue?selected(queue,&change,1,0,0,0,0):
       classic?kevent(queue,&old,1,0,0,0):kevent64(queue,&change,1,0,0,0,0))return 2;
    const unsigned char expected=0x93;unsigned char value=0;
    if(write(channel[1],&expected,1)!=1)return 3;
    struct event_qos actual={0};
    if(kevent_qos(queue,0,0,&actual,1,0,0,1)!=1||actual.ident!=change.ident||actual.filter!=-1||actual.udata!=change.udata)return 5;
    if(read(channel[0],&value,1)!=1||value!=expected)return 6;
    if(private_queue) {change.flags=2;if(selected(queue,&change,1,0,0,0,0))return 13;}
    if(close(channel[0])||close(channel[1]))return 7;
    if(kevent_qos(queue,0,0,&actual,1,0,0,1))return 8;
    if(private_queue?selected_close(queue)!=1:close(queue))return 9;
    if(fcntl(queue,1)!=-1||*__error()!=9)return 10;
    if(owns(queue))return 11;
    return 0;
}
int main(void)
{
    selected=dlsym((void *)(intptr_t)-2,"xsim_kevent64_impl");
    owns=dlsym((void *)(intptr_t)-2,"xsim_kqueue_owns_fd");
    selected_close=dlsym((void *)(intptr_t)-2,"xsim_kqueue_close");
    int (*selected_create)(void)=dlsym((void *)(intptr_t)-2,"xsim_kqueue_impl");
    if(!selected||!owns||!selected_close||!selected_create)return 1;
    int first=kqueue();if(first<0)return 2;
    int result=check_queue(first,1,0);printf("actual_public_classic_queue_result=%d\n",result);if(result)return 3;
    uint64_t guard=0;int second=guarded_kqueue_np(&guard,3);if(second<0)return 4;
    result=check_queue(second,0,0);printf("actual_public_guarded_queue_result=%d\n",result);if(result)return 5;
    int third=selected_create();if(third<0)return 6;
    result=check_queue(third,0,1);printf("actual_owned_queue_result=%d\n",result);if(result)return 7;
    printf("qos_delivery_selects_actual_queue_owner=1 actual_pipe_payloads=3 descriptor_cleanup=1 actual_queue_close_EBADF9=1\n");
    return 0;
}
