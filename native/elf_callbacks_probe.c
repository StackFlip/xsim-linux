/* Exercise the real mldr applep callback ABI after Mach-O entry. No table writes. */
#include <stdint.h>
#include <stddef.h>
#include "elfcalls.h"
extern int printf(const char *,...),fflush(void *),getpid(void),usleep(unsigned);
extern uint32_t getuid(void),getgid(void),mach_task_self_;
extern int task_info(uint32_t,int,void *,uint32_t *);
extern int pthread_create(void **,const void *,void *(*)(void *),void *);
extern int pthread_join(void *,void **);
_Static_assert(sizeof(void *)==8,"x86_64 ABI required");
_Static_assert(offsetof(struct elf_calls,dlopen)==0,"pinned dlopen offset");
_Static_assert(offsetof(struct elf_calls,dlsym)==16,"pinned dlsym offset");
_Static_assert(offsetof(struct elf_calls,get_errno)==80,"pinned get_errno offset");
static int equal(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static uintptr_t callback_pointer(char **apple){
    uintptr_t found=0;const char key[]="elf_calls=";
    for(unsigned i=0;i<256&&apple&&apple[i];i++){
        const char *p=apple[i];unsigned k=0;while(k<10&&p[k]==key[k])k++;
        if(k!=10)continue;
        if(found)return 0;
        p+=10;if(p[0]=='0'&&(p[1]=='x'||p[1]=='X'))p+=2;
        uintptr_t value=0;unsigned n=0;
        while(*p&&n<16){unsigned d;
            if(*p>='0'&&*p<='9')d=(unsigned)(*p-'0');
            else if(*p>='a'&&*p<='f')d=(unsigned)(*p-'a'+10);
            else if(*p>='A'&&*p<='F')d=(unsigned)(*p-'A'+10);
            else return 0;
            value=value*16+d;p++;n++;
        }
        if(!n||*p||!value||(value&7))return 0;
        found=value;
    }
    return found;
}
struct check {
    const struct elf_calls *table;
    int (*dynamic_close)(int);
    int *(*dynamic_errno)(void);
    void *(*dynamic_malloc)(size_t);
    void (*dynamic_free)(void *);
    uintptr_t errno_address;
    int own_shm_result,own_errno,dynamic_result,dynamic_value,callback_after;
    int allocator_ok,pass;
};
static void check_errno(struct check *c){
    int *slot=c->dynamic_errno();c->errno_address=(uintptr_t)slot;
    if(!slot)return;
    *slot=0;
    c->own_shm_result=c->table->shm_open("",0,0); /* Linux O_RDONLY; no create. */
    c->own_errno=c->table->get_errno();
    if(c->own_shm_result>=0)c->dynamic_close(c->own_shm_result);
    c->dynamic_result=c->dynamic_close(-1);
    c->dynamic_value=*slot;c->callback_after=c->table->get_errno();
    unsigned char *memory=c->dynamic_malloc(64);
    if(memory){for(unsigned i=0;i<64;i++)memory[i]=(unsigned char)(i^0xa5);
        c->allocator_ok=1;for(unsigned i=0;i<64;i++)if(memory[i]!=(unsigned char)(i^0xa5))c->allocator_ok=0;
        c->dynamic_free(memory);}
    c->pass=c->own_shm_result==-1&&c->own_errno==22&&c->dynamic_result==-1&&c->dynamic_value==9&&c->allocator_ok;
}
static void *worker(void *p){check_errno(p);return p;}
static void report(const char *name,const struct check *c){
    printf("%s own_shm=%d own_errno=%d expected=-1,22 dynamic_close=%d dynamic_errno=%d expected=-1,9 callback_after=%d errno_address=0x%llx shared_errno_matches_callback=%d allocator_ok=%d callback_contract_pass=%d\n",name,c->own_shm_result,c->own_errno,c->dynamic_result,c->dynamic_value,c->callback_after,(unsigned long long)c->errno_address,c->callback_after==c->dynamic_value,c->allocator_ok,c->pass);
}
int main(int argc,char **argv,char **env,char **apple){
    (void)env;
    if(argc!=2||argv[1][0]!='/'){printf("usage: elf_callbacks_sim ABSOLUTE_LINUX_LIBC_PATH\n");return 1;}
    uint32_t audit[8]={0},count=8;int ar=task_info(mach_task_self_,15,audit,&count);
    printf("public_pid=%d uid=%u gid=%u task_audit_status=%d count=%u audit_pid=%u audit_version=%u\n",getpid(),getuid(),getgid(),ar,count,audit[5],audit[7]);fflush(0);
    if(ar||count!=8||audit[5]!=(uint32_t)getpid())return 2;
    const struct elf_calls *t=(const struct elf_calls *)callback_pointer(apple);
    if(!t||!t->dlopen||!t->dlclose||!t->dlsym||!t->dlerror||!t->get_errno||!t->shm_open)return 3;
    printf("actual_applep_table=%p dlopen=%p dlsym=%p get_errno=%p shm_open=%p\n",(const void *)t,(void *)t->dlopen,(void *)t->dlsym,(void *)t->get_errno,(void *)t->shm_open);fflush(0);
    t->dlerror();void *module=t->dlopen(argv[1]);
    if(!module){const char *load_error=t->dlerror();printf("host_dlopen_null error=%s\n",load_error?load_error:"<null>");fflush(0);return 4;}
    printf("host_dlopen_nonnull path=%s handle=%p snapshot_window_milliseconds=1500\n",argv[1],module);fflush(0);usleep(1500000);
    const char *(*version)(void)=(const char *(*)(void))t->dlsym(module,"gnu_get_libc_version");
    int (*host_pid)(void)=(int (*)(void))t->dlsym(module,"getpid");
    uint32_t (*host_uid)(void)=(uint32_t (*)(void))t->dlsym(module,"getuid");
    uint32_t (*host_gid)(void)=(uint32_t (*)(void))t->dlsym(module,"getgid");
    struct check a={.table=t};
    a.dynamic_close=(int (*)(int))t->dlsym(module,"close");
    a.dynamic_errno=(int *(*)(void))t->dlsym(module,"__errno_location");
    a.dynamic_malloc=(void *(*)(size_t))t->dlsym(module,"malloc");
    a.dynamic_free=(void (*)(void *))t->dlsym(module,"free");
    if(!version||!host_pid||!host_uid||!host_gid||!a.dynamic_close||!a.dynamic_errno||!a.dynamic_malloc||!a.dynamic_free){printf("required_host_dlsym_missing\n");t->dlclose(module);return 5;}
    printf("host_glibc_version=%s host_pid=%d host_uid=%u host_gid=%u\n",version(),host_pid(),host_uid(),host_gid());fflush(0);
    int identity_ok=host_pid()==getpid()&&equal(version(),"2.39");
    t->dlerror();void *missing=t->dlsym(module,"xsim_no_such_export_20261020");char *error=t->dlerror();
    int symbol_negative=!missing&&error;
    printf("missing_symbol_null=%d missing_symbol_error=%d\n",missing==NULL,error!=NULL);fflush(0);
    check_errno(&a);report("main",&a);fflush(0);
    struct check b=a;b.errno_address=0;b.pass=0;void *thread=NULL,*returned=NULL;
    int created=pthread_create(&thread,NULL,worker,&b),joined=-1;
    if(!created)joined=pthread_join(thread,&returned);
    report("thread",&b);
    int thread_ok=!created&&!joined&&returned==&b&&b.pass&&b.errno_address!=a.errno_address;
    printf("public_pthread_create=%d join=%d returned_context=%d errno_slots_distinct=%d\n",created,joined,returned==&b,b.errno_address!=a.errno_address);fflush(0);
    int closed=t->dlclose(module);t->dlerror();void *absent=t->dlopen("/xsim-no-such-directory-20261020/not-present.so");error=t->dlerror();
    int library_negative=!absent&&error;
    if(absent)t->dlclose(absent);
    printf("host_dlclose=%d missing_library_null=%d missing_library_error=%d cross_libc_tls_observation_only=1\n",closed,absent==NULL,error!=NULL);
    int pass=identity_ok&&symbol_negative&&a.pass&&thread_ok&&!closed&&library_negative;
    printf("elf_callback_contract_pass=%d cross_libc_errno_matches_main=%d cross_libc_errno_matches_thread=%d\n",pass,a.callback_after==a.dynamic_value,b.callback_after==b.dynamic_value);fflush(0);
    return pass?0:6;
}
