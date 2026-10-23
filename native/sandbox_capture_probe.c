/* Owned platform-7 probe. All requests use the real Sandbox server handler.
 * No original executable is launched and no authorization is implemented. */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
extern int printf(const char*,...), fflush(void*), *__error(void);
extern uint32_t getuid(void),getgid(void),getegid(void);
extern int getpid(void),setgroups(int,const uint32_t*),pthread_setugid_np(uint32_t,uint32_t);
extern int pthread_create(void**,const void*,void*(*)(void*),void*),pthread_join(void*,void**);
extern void* dlsym(void*,const char*);
extern long __linux_syscall(long,long,long,long,long,long,long);
extern int waitpid(int,int*,int);
static int (*rpc)(uint32_t,uint64_t,int32_t,uint64_t,uint64_t,int32_t,uint64_t*);
static int (*public_call)(const char*,int,void*);
static _Atomic int failures,ready,go;
static long linux_call(long n,long a,long b,long c,long d,long e,long f)
{return __linux_syscall(n,a,b,c,d,e,f);}
static void pause_ms(int ms)
{struct{long s,ns;}t={ms/1000,(ms%1000)*1000000};linux_call(35,(uintptr_t)&t,0,0,0,0,0);}
static int equal(const char*a,const char*b){while(*a&&*a==*b){++a;++b;}return *a==*b;}
static void check(int ok){if(!ok)atomic_fetch_add(&failures,1);}
static int request(const char*label,const char*policy,int call,void*payload,int wanted,int bytes_known)
{
    char hex[33];const char*digits="0123456789abcdef";
    for(int i=0;i<16;i++){unsigned b=bytes_known?((unsigned char*)payload)[i]:0;hex[2*i]=digits[b>>4];hex[2*i+1]=digits[b&15];}hex[32]=0;
    uint64_t value=UINT64_MAX;
    int r=rpc(0,(uintptr_t)policy,call,(uintptr_t)payload,0,0,&value);
    int ok=r==wanted&&value==0;check(ok);
    printf("capture_probe label=%s pid=%ld tid=%ld request=%d address=0x%llx payload=%s raw=%d value=%llu expected=%d pass=%d\n",
        label,linux_call(39,0,0,0,0,0,0),linux_call(186,0,0,0,0,0,0),call,
        (unsigned long long)(uintptr_t)payload,bytes_known?hex:"unknown",r,(unsigned long long)value,wanted,ok);
    fflush(0);return ok;
}
static void one(const char*label,uint64_t fd)
{uint64_t p[2]={fd,0x102};request(label,"Sandbox",12,p,-78,1);}
static void*worker(void*arg)
{
    unsigned n=(unsigned)(uintptr_t)arg;
    check(pthread_setugid_np(1000*n+1,1000*n+2)==0);
    atomic_fetch_add(&ready,1);
    for(int i=0;i<10000&&!atomic_load(&go);i++)pause_ms(1);
    for(unsigned i=0;i<8;i++)one(n==1?"worker1":"worker2",10000*n+i);
    check(getuid()==1000*n+1&&getgid()==1000*n+2);
    check(pthread_setugid_np(0xffffff9bu,0xffffff9bu)==0);
    one(n==1?"revert1":"revert2",10000*n+99);
    check(getuid()==0&&getgid()==0&&getegid()==600);return 0;
}
static void*exiting_worker(void*arg)
{
    unsigned n=(unsigned)(uintptr_t)arg;
    check(pthread_setugid_np(3000+n,4000+n)==0);
    one("thread_exit_override",30000+n);return 0;
}
static void invalid(void)
{
    request("null_payload","Sandbox",12,0,-78,0);
    request("bad_payload","Sandbox",12,(void*)1,-78,0);
    request("overflow_payload","Sandbox",12,(void*)(uintptr_t)(UINT64_MAX-7),-78,0);
    long memory=linux_call(9,0,8192,3,0x22,-1,0);check(memory>0);
    if(memory>0){
        uint64_t*p=(void*)(uintptr_t)(memory+4096-8);*p=0x12345678;
        check(linux_call(10,memory+4096,4096,0,0,0,0)==0);
        request("short_payload","Sandbox",12,p,-78,0);
        request("unreadable_payload","Sandbox",12,(void*)(uintptr_t)(memory+4096),-78,0);
        check(*p==0x12345678);
        check(linux_call(11,memory,8192,0,0,0,0)==0);
    }
    uint64_t p[2]={50000,0x102};
    request("wrong_policy","Other",12,p,-78,1);
    request("null_policy",0,12,p,-14,1);
    char long_policy[64];for(unsigned i=0;i<64;i++)long_policy[i]='a';
    request("long_policy",long_policy,12,p,-63,1);
    request("different_request","Sandbox",13,p,-78,1);
    *__error()=0;int r=public_call("Sandbox",12,p),e=*__error();check(r==-1&&e==78);
    printf("public_call result=%d errno=%d\n",r,e);fflush(0);
    struct{uint64_t result,pid,operation,filter,argument;unsigned char flags,reserved[7];}q={0};
    uint64_t answer=42,value=0;q.result=(uintptr_t)&answer;q.pid=getpid();
    r=rpc(0,(uintptr_t)"Sandbox",2,(uintptr_t)&q,0,0,&value);
    // This process descends from the actual server-created no-profile root.
    check(r==0&&value==1&&answer==0);
    printf("call2_control raw=%d value=%llu answer=%llu\n",r,(unsigned long long)value,(unsigned long long)answer);fflush(0);
}
int main(int argc,char**argv)
{
    rpc=dlsym((void*)(intptr_t)-2,"xsim_sandbox_rpc");
    public_call=dlsym((void*)(intptr_t)-2,"__sandbox_ms");
    if(!rpc||!public_call||argc!=2)return 2;
    printf("capture_probe_start mode=%s pid=%ld tid=%ld\n",argv[1],linux_call(39,0,0,0,0,0,0),linux_call(186,0,0,0,0,0,0));fflush(0);
    if(equal(argv[1],"matrix")){
        one("unknown_groups",25);
        uint32_t groups[2]={600,4242};check(setgroups(2,groups)==0);
        one("known_groups",26);
        void*a=0,*b=0;check(pthread_create(&a,0,worker,(void*)1)==0);
        check(pthread_create(&b,0,worker,(void*)2)==0);
        for(int i=0;i<10000&&atomic_load(&ready)!=2;i++)pause_ms(1);
        check(atomic_load(&ready)==2);atomic_store(&go,1);
        for(unsigned i=0;i<4;i++)one("leader",40000+i);
        check(pthread_join(a,0)==0&&pthread_join(b,0)==0);
        for(unsigned i=0;i<3;i++){void*t=0;check(pthread_create(&t,0,exiting_worker,(void*)(uintptr_t)i)==0);check(pthread_join(t,0)==0);}
        one("leader_after_thread_exit",40099);invalid();
    }else if(equal(argv[1],"overflow")){
        for(unsigned i=0;i<400;i++)one("overflow",60000+i);
    }else if(equal(argv[1],"unresolved")){
        check(pthread_setugid_np(1001,1002)==0);
        long(*raw_fork)(void)=dlsym((void*)(intptr_t)-2,"xsim_sys_fork");
        long child=raw_fork?raw_fork():-1;check(child>=0);
        if(!child){one("unresolved_subject",70000);linux_call(231,atomic_load(&failures)?1:0,0,0,0,0,0);__builtin_trap();}
        if(child>0){int status=-1;check(waitpid((int)child,&status,0)==child&&status==0);}
        check(pthread_setugid_np(0xffffff9bu,0xffffff9bu)==0);one("parent_after_unresolved",70001);
    }else if(equal(argv[1],"hold")){
        one("held_for_maps",80000);pause_ms(8000);
    }else return 3;
    int failed=atomic_load(&failures);printf("capture_probe_done mode=%s failures=%d\n",argv[1],failed);fflush(0);return failed?1:0;
}
