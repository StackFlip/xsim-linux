/* Public pthread/signal/Mach control for loader RPC socket retirement. */
#include <stdint.h>
#include <stdatomic.h>
typedef void *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *),pthread_join(pthread_t,void **);
extern pthread_t pthread_self(void);
extern _Noreturn void pthread_exit(void *);
extern _Noreturn void _exit(int);
extern void (*signal(int,void (*)(int)))(int);
extern int kill(int,int),getpid(void),usleep(unsigned int),printf(const char *,...),fflush(void *);
extern uint32_t mach_task_self_,mach_thread_self(void);
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int),mach_port_deallocate(uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t);
extern int mach_msg(void *,int,unsigned int,unsigned int,uint32_t,unsigned int,uint32_t);
struct message {uint32_t bits,size,remote,local,voucher;int32_t id;uint32_t payload;};
static pthread_t retired;
static _Atomic int signals,retired_called,ready,receive_ok;
static uint32_t port;
static void handler(int sig){(void)sig;if(pthread_self()==retired)atomic_store(&retired_called,1);uint32_t thread=mach_thread_self();if(thread)mach_port_deallocate(mach_task_self_,thread);atomic_fetch_add(&signals,1);}
static void *receiver(void *unused){(void)unused;if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))_exit(2);atomic_store(&ready,1);struct {struct message m;char trailer[128];} buffer={0};int r=mach_msg(&buffer,2,0,sizeof(buffer),port,0,0);printf("receive_result=%d id=%d payload=%x\n",r,buffer.m.id,buffer.m.payload);fflush(0);atomic_store(&receive_ok,r==0&&buffer.m.id==123&&buffer.m.payload==0xfeedbeef);return 0;}
static void *control(void *unused){(void)unused;usleep(500000);pthread_t thread;if(pthread_create(&thread,0,receiver,0))_exit(3);while(!atomic_load(&ready))usleep(1000);usleep(100000);if(kill(getpid(),30))_exit(4);for(int i=0;i<1000&&!atomic_load(&signals);i++)usleep(1000);struct message m={.bits=19,.size=sizeof(m),.remote=port,.id=123,.payload=0xfeedbeef};if(mach_msg(&m,1,sizeof(m),0,0,0,0)||pthread_join(thread,0))_exit(5);printf("signal_callbacks=%d retired_main_called=%d receiver_payload_intact=%d\n",atomic_load(&signals),atomic_load(&retired_called),atomic_load(&receive_ok));fflush(0);int failed=atomic_load(&signals)!=1||atomic_load(&retired_called)||!atomic_load(&receive_ok);if(mach_port_destroy(mach_task_self_,port))failed=1;_exit(failed?6:0);}
int main(void){retired=pthread_self();signal(30,handler);pthread_t thread;if(pthread_create(&thread,0,control,0))return 1;printf("retiring_main_pid=%d\n",getpid());fflush(0);pthread_exit(0);}
