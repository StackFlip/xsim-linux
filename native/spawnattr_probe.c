/* Public ABI probe. Run only in an owner's installed candidate environment. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...),strcmp(const char *,const char *),memcmp(const void *,const void *,size_t);
extern void *memcpy(void *,const void *,size_t);
extern int posix_spawnattr_init(void **),posix_spawnattr_destroy(void **),posix_spawnattr_setflags(void **,short);
extern int posix_spawnattr_setdataless_iopolicy_np(void **,int);
extern int posix_spawnattr_set_use_sec_transition_shims_np(void **,uint32_t);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int waitpid(int,int *,int),getpid(void),getppid(void),*__error(void);
extern char **environ;
extern int pthread_create(void **, const void *, void *(*)(void *), void *);
extern int pthread_join(void *, void **);
extern int getiopolicy_np(int, int), setiopolicy_np(int, int, int);
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);


#ifndef XSIM_SPAWNATTR_HOST
static int original_sim_kernel(const void *function)
{
    struct image_info info={0};
    static const unsigned char uuid[16]={0xde,0x5b,0xc7,0x17,0xca,0x5d,0x39,0xe1,0x93,0x90,0x0d,0x5d,0x1d,0x9b,0x61,0xfd};
    if(!dladdr(function,&info)||!info.base)return 0;
    const unsigned char *header=info.base,*command=header+32;
    if(*(const uint32_t *)header!=0xfeedfacfU)return 0;
    for(uint32_t i=0;i<*(const uint32_t *)(header+16);++i){
        uint32_t kind=*(const uint32_t *)command,size=*(const uint32_t *)(command+4);
        if(size<8)return 0;
        if(kind==0x1b){
            printf("sec_transition_original_image=%s address=%p\n",info.path,function);
            return !memcmp(command+8,uuid,16);
        }
        command+=size;
    }
    return 0;
}
#endif

static int spawn_child(char *program,void **attribute)
{
    int pid=-1,status=-1;char *arguments[]={program,"child",NULL};
    int result=posix_spawn(&pid,program,NULL,attribute,arguments,environ);
    printf("default_public_spawn=%d pid=%d\n",result,pid);
    return result||pid<=0||waitpid(pid,&status,0)!=pid||status!=17*256;
}
static void *thread_policy_probe(void *unused)
{
    (void)unused;
    *__error() = 123;
    int get_result = getiopolicy_np(3, 1), get_error = *__error();
    *__error() = 123;
    int set_result = setiopolicy_np(3, 1, 2), set_error = *__error();
    printf("secondary_thread_get=%d errno=%d set=%d errno=%d\n",
           get_result, get_error, set_result, set_error);
    return (void *)(uintptr_t)(get_result != -1 || get_error != 45 ||
                              set_result != -1 || set_error != 45);
}
int main(int argc,char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "thread")) {
        void *thread = NULL, *result = (void *)1;
        if (pthread_create(&thread, NULL, thread_policy_probe, NULL) ||
            pthread_join(thread, &result)) return 14;
        return result ? 15 : 0;
    }
    if(argc==2&&!strcmp(argv[1],"child")){
        printf("spawnattr_child_main=1 pid=%d ppid=%d\n",getpid(),getppid());return 17;
    }
#ifndef XSIM_SPAWNATTR_HOST
    if(!original_sim_kernel((void *)posix_spawnattr_set_use_sec_transition_shims_np))return 1;
#endif
    for (int scope = 0; scope <= 1; ++scope) {
        *__error() = 123;
        int result = getiopolicy_np(3, scope);
        printf("direct_get_dataless_scope=%d result=%d errno=%d\n", scope, result, *__error());
        if (result != -1 || *__error() != 45) return 12;
        for (int policy = 0; policy <= 2; ++policy) {
            *__error() = 123;
            result = setiopolicy_np(3, scope, policy);
            printf("direct_set_dataless_scope=%d policy=%d result=%d errno=%d\n", scope, policy, result, *__error());
            if (result != -1 || *__error() != 45) return 13;
        }
    }
    void *attr=NULL,*invalid=NULL;
    if(posix_spawnattr_setdataless_iopolicy_np(NULL,2)!=22||posix_spawnattr_setdataless_iopolicy_np(&invalid,2)!=22)return 2;
    if(posix_spawnattr_init(&attr))return 3;
    if(spawn_child(argv[0],&attr))return 4;
#ifndef XSIM_SPAWNATTR_HOST
    /* This checks the existing unmodified Apple fallback, not host policy. */
    unsigned char before[0xb8];memcpy(before,attr,sizeof(before));
    if(posix_spawnattr_set_use_sec_transition_shims_np(NULL,1)!=22||
       posix_spawnattr_set_use_sec_transition_shims_np(&invalid,1)!=22||
       posix_spawnattr_set_use_sec_transition_shims_np(&attr,1)||memcmp(before,attr,sizeof(before)))return 5;
    printf("original_sec_resolver_fallback=1 null_errors22=1 original_no_write=1\n");
#endif
    const int policies[]={0,1,2,-1,3,0x7fffffff};
    for(size_t i=0;i<sizeof(policies)/sizeof(policies[0]);++i){
        int pid=717,expected=i<3?45:22;char *arguments[]={argv[0],"must-not-run",NULL};
        if(posix_spawnattr_setdataless_iopolicy_np(&attr,policies[i]))return 6;
        *__error()=123;
        int result=posix_spawn(&pid,argv[0],NULL,&attr,arguments,environ);
        int saved_errno=*__error();
        printf("dataless=%d public_spawn=%d pid=%d errno=%d\n",policies[i],result,pid,saved_errno);
        if(result!=expected||pid!=717||saved_errno!=123)return 7;
    }
    if(posix_spawnattr_setflags(&attr,0x40)||posix_spawnattr_setdataless_iopolicy_np(&attr,1))return 8;
    int pid=717;char *arguments[]={argv[0],"must-not-exec",NULL};
    if(posix_spawn(&pid,argv[0],NULL,&attr,arguments,environ)!=45||pid!=717)return 9;
    if(posix_spawnattr_destroy(&attr)||attr||posix_spawnattr_setdataless_iopolicy_np(&attr,1)!=22)return 10;
    if(posix_spawnattr_init(&attr)||spawn_child(argv[0],&attr)||posix_spawnattr_destroy(&attr))return 11;
    printf("public_policy_errors_deferred=1 errno_preserved=1 rejected_before_fork_or_setexec=1 destroy_reinit_default_spawn=1\n");
    return 0;
}
