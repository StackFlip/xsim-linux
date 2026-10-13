#include <stdint.h>
#include <stdatomic.h>
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *),kqueue(void),pipe(int *),close(int),read(int,void *,unsigned long),write(int,const void *,unsigned long),waitpid(int,int *,int),usleep(unsigned int);
extern void *dlsym(void *,const char *);
extern int pthread_mutex_lock(void *),pthread_mutex_unlock(void *),pthread_create(void **,void *,void *(*)(void *),void *),pthread_join(void *,void **);
extern int posix_spawn(int *,const char *,void *,void *,char *const *,char *const *),posix_spawn_file_actions_init(void *),posix_spawn_file_actions_adddup2(void *,int,int),posix_spawn_file_actions_destroy(void *);
extern char **environ;
extern int dup2(int,int),fcntl(int,int,...),snprintf(char *,unsigned long,const char *,...),atoi(const char *);
struct event {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;uint64_t udata,ext[2];};
struct timespec {long sec,nsec;};
extern int kevent64(int,const struct event *,int,struct event *,int,unsigned int,const struct timespec *);
static atomic_int ready,waiter_ready;
static int waiting_queue,waiter_result;
static void *waiter(void *unused){(void)unused;struct event event={0};struct timespec timeout={70,0};atomic_store(&waiter_ready,1);printf("parent_kevent_wait_entered=1\n");fflush(0);int count=kevent64(waiting_queue,0,0,&event,1,0,&timeout);waiter_result=count==1&&event.ident==43&&event.udata==0x5678?0:1;printf("parent_kevent_wait_result=%d ident=%llu\n",count,(unsigned long long)event.ident);fflush(0);return 0;}
static void *mutex;
static void *holder(void *unused){(void)unused;int r=pthread_mutex_lock(mutex);printf("actual_kqueue_mutex_lock=%d\n",r);fflush(0);atomic_store(&ready,1);usleep(1000000);r=pthread_mutex_unlock(mutex);printf("actual_parent_mutex_unlock=%d\n",r);fflush(0);return 0;}
int main(int argc,char **argv){
 if(argc==3&&!strcmp(argv[1],"child")){int original=fcntl(atoi(argv[2]),1),alias=fcntl(90,1);printf("child_inherited_kqueue_original=%d alias=%d\n",original,alias);fflush(0);if(original!=-1||alias!=-1)return 11;uint32_t value=0xfeedbeef;return write(91,&value,sizeof(value))==sizeof(value)?0:10;}
 printf("probe_entered=1\n");fflush(0);int kq=kqueue(),fds[2];printf("actual_kqueue=%d\n",kq);fflush(0);if(kq<0||pipe(fds)||dup2(kq,90)!=90)return 2;
 struct event input={.ident=42,.filter=-10,.flags=0x21,.fflags=0x1000000,.udata=0x1234};struct timespec zero={0};
 if(kevent64(kq,&input,1,0,0,0,&zero))return 12;
 input.flags=0;if(kevent64(kq,&input,1,0,0,0,&zero))return 18;
 struct event control={0};if(kevent64(kq,0,0,&control,1,0,&zero)!=1||control.ident!=42||control.udata!=0x1234)return 19;
 if(kevent64(kq,&input,1,0,0,0,&zero))return 20;
 printf("parent_user_event_control_passed_and_retriggered=1\n");fflush(0);
 waiting_queue=kqueue();if(waiting_queue<0)return 14;struct event wake={.ident=43,.filter=-10,.flags=0x21,.udata=0x5678};if(kevent64(waiting_queue,&wake,1,0,0,0,&zero))return 15;
 void *waiting_thread=0;if(pthread_create(&waiting_thread,0,waiter,0))return 16;while(!atomic_load(&waiter_ready))usleep(1000);usleep(100000);
 void *anchor=dlsym((void *)(intptr_t)-2,"xsim_kqueue_impl");if(!anchor)return 3;mutex=(char *)anchor+XSIM_KQ_MUTEX_DELTA;
 void *thread=0;if(pthread_create(&thread,0,holder,0))return 4;while(!atomic_load(&ready))usleep(1000);
 void *actions=0;if(posix_spawn_file_actions_init(&actions)||posix_spawn_file_actions_adddup2(&actions,fds[1],91))return 5;
 char descriptor[24];snprintf(descriptor,sizeof(descriptor),"%d",kq);char *args[]={argv[0],"child",descriptor,0};int pid=-1;printf("actual_spawn_while_parent_kqueue_mutex_locked=1\n");fflush(0);int r=posix_spawn(&pid,argv[0],&actions,0,args,environ);printf("actual_spawn_result=%d child=%d\n",r,pid);fflush(0);if(r)return 6;
 uint32_t value=0;int status=-1;int waited=waitpid(pid,&status,0);printf("actual_child_status=%d\n",status);fflush(0);if(waited!=pid||status||read(fds[0],&value,sizeof(value))!=sizeof(value)||value!=0xfeedbeef)return 7;
 struct event output={0};if(kevent64(kq,0,0,&output,1,0,&zero)!=1||output.ident!=42||output.udata!=0x1234)return 13;
 printf("parent_preexisting_event_preserved=1\n");fflush(0);
 wake.flags=0;wake.fflags=0x1000000;if(kevent64(waiting_queue,&wake,1,0,0,0,&zero)||pthread_join(waiting_thread,0)||waiter_result||close(waiting_queue))return 17;
 printf("parent_inflight_kevent_survives_spawn=1\n");fflush(0);
 if(pthread_join(thread,0)||posix_spawn_file_actions_destroy(&actions)||close(90)||close(kq)||close(fds[0])||close(fds[1]))return 8;
 printf("spawn_child_fd_payload_intact=1 parent_queue_cleanup=1\n");return 0;
}
