/* Public Darwin SIGTERM pair. The receiver owns a separate session so the
 * legacy client's default-redelivery group target cannot hit other processes. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *),atoi(const char *);
extern int snprintf(char *,size_t,const char *,...);
extern int getpid(void),setsid(void),kill(int,int),waitpid(int,int *,int),usleep(unsigned);
extern void *pthread_self(void);
extern int pthread_kill(void *,int);
extern int open(const char *,int,...),close(int),unlink(const char *);
extern long read(int,void *,unsigned long),write(int,const void *,unsigned long);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern char **environ;
extern int *__error(void);
extern void _exit(int) __attribute__((noreturn));
struct action { void (*handler)(int); unsigned mask; int flags; };
extern int sigaction(int,const struct action *,struct action *),sigprocmask(int,const unsigned *,unsigned *);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_msg(void *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned);
struct event {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;uint64_t udata,ext[2];};
extern int kqueue(void),kevent64(int,const struct event *,int,struct event *,int,unsigned,const void *);
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
extern void *dispatch_queue_create(const char *,void *),*dispatch_source_create(const void *,unsigned long,unsigned long,void *);
extern const char _dispatch_source_type_signal[];
extern void dispatch_source_set_event_handler_f(void *,void (*)(void *)),dispatch_source_set_registration_handler_f(void *,void (*)(void *));
extern void dispatch_resume(void *);
extern unsigned long dispatch_source_get_data(void *);
struct source_context {long version;void *info,*retain,*release,*description,*equal,*hash,*schedule,*cancel;void (*perform)(void *);};
static const char *ready_path;
static void *signal_source;
static void ready(void *unused) {
    (void)unused; char b[40];int n=snprintf(b,sizeof(b),"%d\n",getpid());
    int fd=open(ready_path,1|0x200|0x400,0600);
    if(fd<0||write(fd,b,n)!=n)_exit(20);close(fd);
    struct action a={0};sigaction(15,0,&a);
    printf("receiver_ready pid=%d disposition=%p\n",getpid(),(void *)a.handler);fflush(0);
}
static void delivered(void *unused) {
    (void)unused;unsigned long n=dispatch_source_get_data(signal_source);
    printf("dispatch_SIGTERM_callback count=%lu\n",n);fflush(0);_exit(n?0:21);
}
static void idle(void *unused) {(void)unused;}
static int receiver(const char *mode) {
    int session=setsid();printf("receiver_enter pid=%d session=%d errno=%d\n",getpid(),session,*__error());fflush(0);if(session<0)return 22;
    unsigned term=1U<<14;
    struct action a={0};if(sigaction(15,&a,0)||sigprocmask(2,&term,0))return 23;
    if(!strcmp(mode,"mach")) {
        uint32_t port=0;char message[256]={0};
        if(mach_port_allocate(mach_task_self_,1,&port))return 24;
        ready(0);printf("enter_mach_receive port=%u\n",port);fflush(0);
        int r=mach_msg(message,2,0,sizeof(message),port,0,0);
        printf("unexpected_mach_return=%#x\n",r);fflush(0);return 25;
    }
    if(!strcmp(mode,"kevent")) {
        int q=kqueue();struct event event={0};if(q<0)return 26;
        ready(0);printf("enter_kevent_wait fd=%d\n",q);fflush(0);
        int r=kevent64(q,0,0,&event,1,0,0);
        printf("unexpected_kevent_return=%d errno=%d\n",r,*__error());fflush(0);return 27;
    }
    if(strcmp(mode,"dispatch"))return 28;
    void *cf=dlopen("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",2);
    void *(*current)(void)=dlsym(cf,"CFRunLoopGetCurrent");
    void *(*create)(void *,long,struct source_context *)=dlsym(cf,"CFRunLoopSourceCreate");
    void (*add)(void *,void *,const void *)=dlsym(cf,"CFRunLoopAddSource");
    int (*run)(const void *,double,unsigned char)=dlsym(cf,"CFRunLoopRunInMode");
    const void **modep=dlsym(cf,"kCFRunLoopDefaultMode");
    if(!cf||!current||!create||!add||!run||!modep)return 29;
    struct source_context ctx={.perform=idle};void *src=create(0,0,&ctx);
    add(current(),src,*modep);
    /* Apple's documented dispatch signal setup: ignored disposition; the
     * registered EVFILT_SIGNAL still observes it. */
    a.handler=(void (*)(int))1;if(sigaction(15,&a,0))return 30;
    void *q=dispatch_queue_create("org.xsim.sigterm",0);
    signal_source=dispatch_source_create(_dispatch_source_type_signal,15,0,q);
    if(!signal_source)return 31;
    dispatch_source_set_event_handler_f(signal_source,delivered);
    dispatch_source_set_registration_handler_f(signal_source,ready);
    dispatch_resume(signal_source);
    printf("enter_CFRunLoop\n");fflush(0);
    int r=run(*modep,20,0);printf("unexpected_runloop_return=%d\n",r);fflush(0);return 32;
}
/* Real channel regression: independent queues, counting, disabled retention,
 * deletion, and unchanged ignored disposition. Each signal uses public kill. */
static int knote_controls(void) {
    unsigned term=1U<<14;struct action ignored={.handler=(void (*)(int))1},actual={0};
    if(sigaction(15,&ignored,0)||sigprocmask(2,&term,0))return 40;
    int queues[2]={kqueue(),kqueue()};struct event change={.ident=15,.filter=-6,.flags=1|4},out={0};
    struct {long sec,nsec;} timeout={1,0};
    for(int i=0;i<2;i++)if(queues[i]<0||kevent64(queues[i],&change,1,0,0,0,0))return 41;
    if(pthread_kill(pthread_self(),15))return 51;usleep(30000);
    struct {long sec,nsec;} poll={0,0};
    for(int i=0;i<2;i++)if(kevent64(queues[i],0,0,&out,1,0,&poll)!=0)return 52;
    printf("knote_thread_directed_excluded=1\n");fflush(0);
    change.flags=8;if(kevent64(queues[1],&change,1,0,0,0,0))return 42;
    for(int i=0;i<2;i++){if(kill(getpid(),15))return 43;usleep(30000);}
    int n=kevent64(queues[0],0,0,&out,1,0,&timeout);
    printf("knote_broadcast_first events=%d count=%lld\n",n,(long long)out.data);fflush(0);
    if(n!=1||out.filter!=-6||out.ident!=15||out.data!=2)return 44;
    change.flags=4;if(kevent64(queues[1],&change,1,0,0,0,0))return 45;
    n=kevent64(queues[1],0,0,&out,1,0,&timeout);
    printf("knote_disabled_retained events=%d count=%lld\n",n,(long long)out.data);fflush(0);
    if(n!=1||out.data!=2)return 46;
    change.flags=2;if(kevent64(queues[0],&change,1,0,0,0,0)||close(queues[0]))return 47;
    if(kill(getpid(),15))return 48;usleep(30000);
    n=kevent64(queues[1],0,0,&out,1,0,&timeout);
    printf("knote_after_other_delete events=%d count=%lld\n",n,(long long)out.data);fflush(0);
    if(n!=1||out.data!=1||kevent64(queues[1],&change,1,0,0,0,0)||close(queues[1]))return 49;
    if(sigaction(15,0,&actual)||actual.handler!=ignored.handler)return 50;
    printf("knote_controls_pass disposition_unchanged=1\n");fflush(0);return 0;
}
int main(int argc,char **argv) {
    if(argc!=4)return 2;ready_path=argv[3];
    if(!strcmp(argv[1],"knote"))return knote_controls();
    if(!strcmp(argv[1],"receive"))return receiver(argv[2]);
    unlink(ready_path);char *args[]={argv[0],"receive",argv[2],argv[3],0};int child=-1;
    int r=posix_spawn(&child,argv[0],0,0,args,environ);
    printf("sender_spawn result=%d child=%d\n",r,child);fflush(0);if(r)return 3;
    int ready_pid=-1;
    for(int i=0;i<6000;i++) {char b[40]={0};int fd=open(ready_path,0);if(fd>=0){long n=read(fd,b,39);close(fd);if(n>0){ready_pid=atoi(b);break;}}usleep(10000);}
    int status=-1;
    if(ready_pid==child) {usleep(1000000);r=kill(child,15);printf("sender_kill target=%d SIGTERM result=%d errno=%d\n",child,r,*__error());fflush(0);
        for(int i=0;i<800;i++){int w=waitpid(child,&status,1);if(w==child){printf("sender_reaped status=%d expected=%d\n",status,!strcmp(argv[2],"dispatch")?0:15);fflush(0);unlink(ready_path);return !r&&status==(!strcmp(argv[2],"dispatch")?0:15)?0:5;}if(w<0&&*__error()!=4)break;usleep(10000);}}
    printf("FAIL receiver_survives_or_not_ready ready_pid=%d child=%d\n",ready_pid,child);fflush(0);
    kill(child,9);waitpid(child,&status,0);unlink(ready_path);return 6;
}
