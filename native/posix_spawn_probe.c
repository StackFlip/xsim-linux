/* Public original Libc spawn, file-action and fork-handler lifecycle.
 * Callback addresses come from the original initializer's supplied table. */
#include "kernel_init.h"
#include <stdatomic.h>
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern void *dlsym(void *,const char *);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int posix_spawnp(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int posix_spawn_file_actions_init(void *),posix_spawn_file_actions_destroy(void *);
extern int posix_spawn_file_actions_adddup2(void *,int,int),posix_spawn_file_actions_addclose(void *,int);
extern int pipe(int *),close(int),fcntl(int,int,...),read(int,void *,unsigned long),write(int,const void *,unsigned long);
extern int getpid(void),getppid(void),fork(void),waitpid(int,int *,int),pthread_atfork(void (*)(void),void (*)(void),void (*)(void));
extern int *__error(void);
extern void _exit(int) __attribute__((noreturn));
extern int setenv(const char *,const char *,int);
extern char *getenv(const char *);
extern char **environ;
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *),pthread_join(pthread_t,void **);
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
static int observer[2],signal_error;
static atomic_int prepare_calls,parent_calls,child_calls;
static void client_prepare(void){atomic_fetch_add(&prepare_calls,1);if(write(observer[1],"P",1)!=1)signal_error=1;}
static void client_parent(void){atomic_fetch_add(&parent_calls,1);if(write(observer[1],"A",1)!=1)signal_error=1;}
static void client_child(void){atomic_fetch_add(&child_calls,1);if(write(observer[1],"C",1)!=1)signal_error=1;}
static int uuid_matches(const void *base,const unsigned char expected[16])
{
    const unsigned char *header=base,*cursor=header+32;
    if(*(const uint32_t *)header!=0xfeedfacfU)return 0;
    uint32_t commands=*(const uint32_t *)(header+16);
    for(uint32_t i=0;i<commands;i++) {
        uint32_t kind=*(const uint32_t *)cursor,size=*(const uint32_t *)(cursor+4);
        if(size<8)return 0;
        if(kind==0x1b){for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])return 0;return 1;}
        cursor+=size;
    }
    return 0;
}
static int original_libc(void)
{
    struct image_info image={0};static const unsigned char uuid[16]={XSIM_APPLE_LIBC_UUID};
    return dladdr((void *)printf,&image)&&uuid_matches(image.base,uuid);
}
struct child_payload {uint32_t magic,pid,parent,original_libc;};
static int child(void)
{
    const char *marker=getenv("XSIM_SPAWN_PROBE_MARKER");
    struct child_payload data={0x5ba01234,(uint32_t)getpid(),(uint32_t)getppid(),(uint32_t)original_libc()};
    if(!marker||strcmp(marker,"supplied-callbacks")||!data.original_libc||write(91,&data,sizeof(data))!=sizeof(data))return 41;
    return 0;
}
static int quiet_client_handlers(void)
{
    unsigned char bytes[8];int result=read(observer[0],bytes,sizeof(bytes));
    return result==-1&&*__error()==35&&!atomic_load(&prepare_calls)&&!atomic_load(&parent_calls)&&!atomic_load(&child_calls)&&!signal_error;
}
struct worker_case {const char *program;int result;};
static int spawn_case(const char *program,int search)
{
    int output[2],pid=-1,status=-1;void *actions=0;
    if(pipe(output)||posix_spawn_file_actions_init(&actions))return 1;
    if(posix_spawn_file_actions_adddup2(&actions,output[1],91)||posix_spawn_file_actions_addclose(&actions,output[0])||
       posix_spawn_file_actions_addclose(&actions,output[1]))return 2;
    char *arguments[]={(char *)program,"child",0};
    int result=search?posix_spawnp(&pid,"posix_spawn_probe_sim",&actions,0,arguments,environ):posix_spawn(&pid,program,&actions,0,arguments,environ);
    printf("actual_public_spawn search=%d result=%d child_pid=%d\n",search,result,pid);fflush(0);
    if(posix_spawn_file_actions_destroy(&actions)||close(output[1])||result)return 3;
    struct child_payload data={0};int count=read(output[0],&data,sizeof(data));
    if(close(output[0])||waitpid(pid,&status,0)!=pid||status||count!=sizeof(data)||data.magic!=0x5ba01234U||
       data.pid!=(uint32_t)pid||data.parent!=(uint32_t)getpid()||!data.original_libc||!quiet_client_handlers())return 4;
    printf("real_spawn_exec=1 actual_fd91_payload=1 child_parent_identity=1 user_atfork_suppressed=1 waitpid_cleanup=1\n");
    return 0;
}
static void *worker(void *context)
{struct worker_case *test=context;test->result=spawn_case(test->program,0);return 0;}
int main(int argc,char **argv)
{
    if(argc==2&&!strcmp(argv[1],"child"))return child();
    const struct xsim_libc_functions *(*registered)(void)=dlsym((void *)(intptr_t)-2,"xsim_libc_functions_registered");
    const struct xsim_libc_functions *functions=registered?registered():0;
    printf("supplied_libc_callbacks_ready=%d version=%lu genuine_apple_libc_uuid=%d\n",!!functions,functions?functions->version:0,original_libc());fflush(0);
    if(!functions) {
        int pid=-1;char *arguments[]={"missing",0};int result=posix_spawn(&pid,"/missing-xsim-executable",0,0,arguments,environ);
        printf("missing_registration_public_spawn=%d\n",result);return result==45?45:46;
    }
    if(functions->version<2||!original_libc())return 30;
    struct image_info prepare={0},parent={0},child_image={0};static const unsigned char uuid[16]={XSIM_APPLE_LIBSYSTEM_UUID};
    if(!dladdr((void *)functions->atfork_prepare_v2,&prepare)||!dladdr((void *)functions->atfork_parent_v2,&parent)||
       !dladdr((void *)functions->atfork_child_v2,&child_image)||prepare.base!=parent.base||prepare.base!=child_image.base||!uuid_matches(prepare.base,uuid))return 31;
    printf("original_libsystem_supplied_callbacks=3 actual_image=%s prepare=%p parent=%p child=%p\n",prepare.path,
           (void *)functions->atfork_prepare_v2,(void *)functions->atfork_parent_v2,(void *)functions->atfork_child_v2);
    if(pipe(observer)||fcntl(observer[0],4,4)||fcntl(observer[1],2,1)||pthread_atfork(client_prepare,client_parent,client_child)||
       setenv("XSIM_SPAWN_PROBE_MARKER","supplied-callbacks",1))return 32;
    if(spawn_case(argv[0],0))return 1;
    char directory[1024];unsigned int length=0,last=0;
    while(argv[0][length]){if(length+1>=sizeof(directory))return 33;directory[length]=argv[0][length];if(directory[length]=='/')last=length;length++;}
    directory[last]=0;if(!last||setenv("PATH",directory,1)||spawn_case(argv[0],1))return 2;
    struct worker_case test={.program=argv[0]};pthread_t thread;
    if(pthread_create(&thread,0,worker,&test)||pthread_join(thread,0)||test.result)return 3;
    int pid=-1;char *arguments[]={"missing",0};
    int missing=posix_spawn(&pid,"/missing-xsim-executable",0,0,arguments,environ);
    printf("actual_missing_path_spawn=%d\n",missing);if(missing!=2||!quiet_client_handlers())return 4;
    void *bad=0;if(posix_spawn_file_actions_init(&bad)||posix_spawn_file_actions_adddup2(&bad,9999,91))return 5;
    char *child_arguments[]={argv[0],"child",0};
    int bad_action=posix_spawn(&pid,argv[0],&bad,0,child_arguments,environ);
    printf("actual_bad_fd_action_spawn=%d\n",bad_action);if(posix_spawn_file_actions_destroy(&bad)||bad_action!=9||!quiet_client_handlers())return 6;
    pid=fork();if(pid<0)return 7;
    if(!pid)_exit(atomic_load(&prepare_calls)==1&&atomic_load(&child_calls)==1&&!atomic_load(&parent_calls)&&!signal_error?0:42);
    int status=-1;if(waitpid(pid,&status,0)!=pid||status||atomic_load(&prepare_calls)!=1||atomic_load(&parent_calls)!=1||atomic_load(&child_calls)||signal_error)return 8;
    unsigned char calls[8]={0};int count=read(observer[0],calls,sizeof(calls)),p=0,a=0,c=0;
    for(int i=0;i<count;i++){p+=calls[i]=='P';a+=calls[i]=='A';c+=calls[i]=='C';}
    if(count!=3||p!=1||a!=1||c!=1||close(observer[0])||close(observer[1]))return 9;
    printf("public_posix_spawn_and_spawnp=1 actual_file_actions=1 multithread_spawn=1 missing_path_ENOENT2=1 bad_fd_EBADF9=1 spawn_user_atfork_suppression=1 ordinary_fork_user_handlers=3 parent_continuation=1\n");
    return 0;
}
