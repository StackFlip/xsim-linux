/* Original libdispatch ownership contention. Parent reports child wait status. */
#include <stdint.h>
#include <stdatomic.h>
extern int printf(const char *,...),fflush(void *),usleep(unsigned int);
extern int fork(void),execl(const char *,const char *,...);
extern void _exit(int);
extern void *dispatch_get_global_queue(long,unsigned long);
extern void *dispatch_workloop_create_inactive(const char *);
extern void dispatch_activate(void *),dispatch_sync_f(void *,void *,void (*)(void *));
extern void dispatch_async_f(void *,void *,void (*)(void *));
extern void *dispatch_queue_create_with_target(const char *,void *,void *);
extern void *dispatch_queue_attr_make_with_qos_class(void *,unsigned int,int);
typedef void *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *),pthread_join(pthread_t,void **);
extern int pthread_set_qos_class_self_np(unsigned int,int);
static long linux_nice(int nice){long result;__asm__ volatile("syscall":"=a"(result):"a"(141L),"D"(0L),"S"(0L),"d"((long)nice):"rcx","r11","memory");return result;}
static long linux_wait(int *status){long result;register long fourth __asm__("r10")=0;__asm__ volatile("syscall":"=a"(result):"a"(61L),"D"(-1L),"S"(status),"d"(0L),"r"(fourth):"rcx","r11","memory");return result;}
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
static void *queue;
static atomic_int entered,release_owner,completed;
static void work(void *p){(void)p;atomic_fetch_add(&completed,1);}
static void hold(void *p){(void)p;atomic_store(&entered,1);while(!atomic_load(&release_owner))usleep(1000);}

static void *owner(void *p){(void)p;dispatch_sync_f(queue,0,hold);return 0;}
static void *waiter(void *p){(void)p;pthread_set_qos_class_self_np(0x15,0);dispatch_sync_f(queue,0,work);return 0;}
int main(int argc,char **argv)
{
    if(argc==1){int child=fork(),status=0;if(child<0)return 1;if(!child){execl(argv[0],argv[0],"child",(void *)0);_exit(127);}long waited;do{waited=linux_wait(&status);}while(waited==-4);if(waited<0){printf("linux_wait_error=%ld\n",waited);return 2;}printf("child_wait_status=%d signal=%d exit=%d\n",status,status&127,(status&127)?-1:(status>>8)&255);fflush(0);return status?3:0;}
    long group;__asm__ volatile("syscall":"=a"(group):"a"(109L),"D"(0L),"S"(0L):"rcx","r11","memory");if(group)return 11;
    struct image_info info={0};if(!dladdr((void *)dispatch_sync_f,&info))return 4;
    printf("original_dispatch=%s\n",info.path);fflush(0);
    dispatch_async_f(dispatch_get_global_queue(0,0),0,work);
    while(!atomic_load(&completed))usleep(1000);atomic_store(&completed,0);
    int qos=pthread_set_qos_class_self_np(5,0), nice=(int)linux_nice(19);printf("setup_qos=%d setup_nice=%d\n",qos,nice);fflush(0);if(qos || nice)return 9;usleep(2000000);
    void *loop=dispatch_workloop_create_inactive("xsim.ownership");if(!loop)return 5;dispatch_activate(loop);
    queue=dispatch_queue_create_with_target("xsim.serial",dispatch_queue_attr_make_with_qos_class(0,0x15,0),loop);
    if(!queue)return 6;
    pthread_t a;if(pthread_create(&a,0,owner,0))return 7;
    while(!atomic_load(&entered))usleep(1000);
    pthread_t b;if(pthread_create(&b,0,waiter,0))return 8;
    usleep(200000);
    dispatch_async_f(queue,0,work);
    atomic_store(&release_owner,1);
    pthread_join(a,0);pthread_join(b,0);
    for(int i=0;i<5000 && atomic_load(&completed)!=2;i++)usleep(1000);
    printf("ownership_completed=%d\n",atomic_load(&completed));fflush(0);
    return atomic_load(&completed)==2?0:10;
}
