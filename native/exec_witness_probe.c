/* Real Process/Call admission controls. No signing flags or Apple file writes. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
extern int printf(const char *, ...), fflush(void *), getpid(void), *__error(void);
extern int open(const char *, int, ...), close(int), unlink(const char *), fcntl(int,int,...);
extern long write(int,const void *,size_t), read(int,void *,size_t);
extern int pipe(int *), execve(const char *,char *const[],char *const[]);
extern int fork(void), waitpid(int,int *,int);
extern void _exit(int);
extern char **environ;
extern int pthread_create(void **,const void *,void *(*)(void *),void *), pthread_join(void *,void **);
extern uint32_t mach_task_self_;
extern int task_info(uint32_t,int,void *,uint32_t *);
/* These client RPCs are local symbols in our frozen Darling kernel. Resolve
 * only its checked relative entries; no Apple export or file is changed. */
extern long __linux_syscall(long,long,long,long,long,long,long);
struct image_info { const char *path; const void *base; const char *symbol; const void *address; };
extern int dladdr(const void *,struct image_info *);
#ifndef XSIM_RPC_CHECKIN_DELTA
#error build against the exact frozen owned kernel provider
#endif
static int dserver_rpc_checkout(int fd,bool macho) {
    int (*call)(int,bool)=(void *)((uintptr_t)(void *)__linux_syscall+XSIM_RPC_CHECKOUT_DELTA);
    return call(fd,macho);
}
static int dserver_rpc_checkin(bool forked,void *stack,int fd) {
    int (*call)(bool,void *,int)=(void *)((uintptr_t)(void *)__linux_syscall+XSIM_RPC_CHECKIN_DELTA);
    return call(forked,stack,fd);
}
static int rpc_bytes_match(void) {
    struct image_info image={0};
    const unsigned char expected_uuid[]={XSIM_RPC_KERNEL_UUID};
    if(!dladdr((const void *)__linux_syscall,&image)||!image.base||!image.path||
        (uintptr_t)(void *)__linux_syscall!=(uintptr_t)image.base+XSIM_RPC_ANCHOR_VM)return 0;
    const unsigned char *header=image.base;
    if(*(const uint32_t *)header!=0xfeedfacf)return 0;
    uint32_t count=*(const uint32_t *)(header+16),size=*(const uint32_t *)(header+20);
    if(count>1024||size>1024*1024)return 0;
    const unsigned char *cursor=header+32,*end=cursor+size;int uuid_ok=0;
    for(uint32_t i=0;i<count;i++){
        if(cursor+8>end)return 0;
        uint32_t command=*(const uint32_t *)cursor,length=*(const uint32_t *)(cursor+4);
        if(length<8||length>(uintptr_t)(end-cursor))return 0;
        if(command==0x1b){
            if(length!=24||uuid_ok)return 0;
            for(unsigned j=0;j<16;j++)if(cursor[8+j]!=expected_uuid[j])return 0;
            uuid_ok=1;
        }
        cursor+=length;
    }
    if(!uuid_ok)return 0;
    const unsigned char expected_in[]={XSIM_RPC_CHECKIN_BYTES};
    const unsigned char expected_out[]={XSIM_RPC_CHECKOUT_BYTES};
    const unsigned char *in=(void *)((uintptr_t)(void *)__linux_syscall+XSIM_RPC_CHECKIN_DELTA);
    const unsigned char *out=(void *)((uintptr_t)(void *)__linux_syscall+XSIM_RPC_CHECKOUT_DELTA);
    for(unsigned i=0;i<sizeof(expected_in);i++)if(in[i]!=expected_in[i])return 0;
    for(unsigned i=0;i<sizeof(expected_out);i++)if(out[i]!=expected_out[i])return 0;
    printf("owned_kernel_anchor=%p image_base=%p path=%s checkin=%p checkout=%p uuid_match=1\n",(void *)__linux_syscall,image.base,image.path,(const void *)in,(const void *)out);fflush(0);
    return 1;
}

static int audit(uint32_t token[8]) {
    uint32_t count=8;int code=task_info(mach_task_self_,15,token,&count);
    return code||count!=8||token[5]!=(uint32_t)getpid();
}
static int same(const uint32_t a[8],const uint32_t b[8]) {
    for(unsigned i=0;i<8;i++)if(a[i]!=b[i])return 0;return 1;
}
static int fds(void) { int n=0;for(int i=0;i<4096;i++)if(fcntl(i,1)!=-1)n++;return n; }
static void *worker(void *argument) {
    uint32_t token[8];return audit(token)?0:argument;
}
static int thread_control(void) {
    int value=42;void *thread=0,*returned=0;
    int created=pthread_create(&thread,0,worker,&value),joined=-1;
    if(!created)joined=pthread_join(thread,&returned);
    printf("pthread_create=%d join=%d worker_audit_ok=%d\n",created,joined,returned==&value);fflush(0);
    return created||joined||returned!=&value;
}
static int checkout(int pair[2]) {
    if(pipe(pair))return 1;
    int result=dserver_rpc_checkout(pair[0],true);
    close(pair[0]);
    if(result){close(pair[1]);printf("checkout_error=%d\n",result);return 1;}
    return 0;
}
static int held_failure_and_stale(void) {
    uint32_t before[8],after[8];if(audit(before))return 10;
    int baseline=fds(),first[2],second[2],dummy=0;
    if(checkout(first)||write(first[1],"F",1)!=1)return 11;
    /* Writer stays open: a HangUp callback cannot consume this failure byte. */
    if(thread_control()||audit(after)||!same(before,after))return 12;
    int denied=dserver_rpc_checkin(false,&dummy,-1);
    if(denied!=-11)return 13;
    if(checkout(second))return 14;
    /* The first monitor now becomes stale while the second transaction exists. */
    close(first[1]);
    for(unsigned i=0;i<16;i++)if(audit(after)||!same(before,after))return 15;
    denied=dserver_rpc_checkin(false,&dummy,-1);
    if(denied!=-11)return 16;
    if(write(second[1],"F",1)!=1||thread_control())return 17;
    close(second[1]);
    if(audit(after)||!same(before,after))return 18;
    int final=fds();
    printf("held_failure_before_hup_pthread=1 stale_prior_writer_closed=1 main_checkin=%d audit_version=%u unchanged=1 guest_fds=%d/%d\n",denied,after[7],baseline,final);fflush(0);
    return baseline==final?0:19;
}
static int eof_without_exec(void) {
    uint32_t before[8],after[8];int pair[2],dummy=0;
    if(audit(before)||checkout(pair))return 20;
    close(pair[1]);
    int denied=dserver_rpc_checkin(false,&dummy,-1);
    if(denied!=-11||thread_control()||audit(after)||!same(before,after))return 21;
    printf("eof_without_exec_checkin=%d audit_version=%u unchanged=1 ordinary_thread=1\n",denied,after[7]);fflush(0);return 0;
}
int main(int argc,char **argv) {
    if(argc!=2&&argc!=3)return 1;
    if(!rpc_bytes_match())return 30;
    printf("owned_rpc_bytes_guarded=1 checkin_delta=%lld checkout_delta=%lld\n",(long long)XSIM_RPC_CHECKIN_DELTA,(long long)XSIM_RPC_CHECKOUT_DELTA);fflush(0);
    uint32_t before[8],after[8];if(audit(before))return 2;
    printf("exec_witness_begin pid=%d audit_version=%u checkpoints=%d\n",getpid(),before[7],argc==3);fflush(0);
    if(argc==3){char byte;if(read(0,&byte,1)!=1||byte!='\n')return 8;}
    unsigned char invalid[64]={0x7f,'E','L','F',2,1,1};
    int file=open(argv[1],1|0x200|0x400,0700);
    if(file<0||write(file,invalid,sizeof(invalid))!=(long)sizeof(invalid)||close(file))return 3;
    int baseline=fds();char *arguments[]={argv[1],0};
    *__error()=0;int result=execve(argv[1],arguments,environ),error=*__error();
    /* No sleep: this must work even before failure's listener callback runs. */
    if(result!=-1||error!=8||thread_control()||audit(after)||!same(before,after))return 4;
    int final=fds();unlink(argv[1]);
    printf("public_failedexec_result=%d errno=%d audit_version=%u unchanged=1 guest_fds=%d/%d\n",result,error,after[7],baseline,final);fflush(0);
    if(baseline!=final)return 5;
    for(int mode=0;mode<2;mode++) {
        int child=fork();if(child<0)return 6;
        if(!child){int code=mode?eof_without_exec():held_failure_and_stale();fflush(0);_exit(code);}
        int status=-1;if(waitpid(child,&status,0)!=child||status){printf("child_mode=%d status=%d\n",mode,status);fflush(0);return 7;}
    }
    printf("exec_witness_process_controls_passed=1 pid=%d\n",getpid());fflush(0);
    if(argc==3){char byte;if(read(0,&byte,1)!=1||byte!='\n')return 9;}
    return 0;
}
