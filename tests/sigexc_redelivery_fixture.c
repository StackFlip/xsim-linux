#include <assert.h>
#include <setjmp.h>
#include <stddef.h>
#include <stdint.h>
#include <stdarg.h>
#include <string.h>

enum { __NR_getpid=39, __NR_gettid=186, __NR_rt_sigaction=13,
       __NR_tgkill=234, __NR_write=1, __NR_exit_group=231 };
enum { LINUX_SIGSTOP=19, LINUX_SA_RESTORER=0x4000000,
       LINUX_SA_SIGINFO=4, LINUX_SA_RESTART=0x10000000,
       LINUX_SA_ONSTACK=0x8000000 };
typedef void linux_sig_handler(int);
struct linux_sigaction { linux_sig_handler *sa_sigaction; unsigned long sa_flags;
    void (*sa_restorer)(void); uint64_t sa_mask; };
static void sig_restorer(void) {}
static long returns[4], calls[16], count;
static jmp_buf failed;
static long syscall_mock(long number, ...)
{
    calls[count++]=number;
    va_list a; va_start(a,number);
    long result=0;
    if(number==__NR_getpid) result=returns[0];
    else if(number==__NR_gettid) result=returns[1];
    else if(number==__NR_rt_sigaction) {
        assert(va_arg(a,int)==15);
        const struct linux_sigaction *sa=va_arg(a,const struct linux_sigaction*);
        assert(!sa->sa_sigaction && sa->sa_mask==0x7fffffff);
        assert(sa->sa_restorer==sig_restorer);
        assert(sa->sa_flags==(LINUX_SA_RESTORER|LINUX_SA_SIGINFO|LINUX_SA_RESTART|LINUX_SA_ONSTACK));
        assert(va_arg(a,void*)==NULL); assert(va_arg(a,size_t)==8);
        result=returns[2];
    } else if(number==__NR_tgkill) {
        assert(va_arg(a,long)==returns[0]); assert(va_arg(a,long)==returns[1]);
        int sig=va_arg(a,int); assert(sig==15 || sig==LINUX_SIGSTOP);
        result=returns[3];
    } else if(number==__NR_exit_group) {
        assert(va_arg(a,int)==127);
        if(count==2) { va_end(a); longjmp(failed,1); }
        result=-1; /* A refused exit must not broaden the target or return. */
    } else assert(0);
    va_end(a); return result;
}
#define LINUX_SYSCALL(...) syscall_mock(__VA_ARGS__)
#include "redelivery.inc"
static void reset(void) { memset(calls,0,sizeof(calls)); count=0;
    returns[0]=431; returns[1]=439; returns[2]=returns[3]=0; }
int main(void)
{
    reset(); assert(xsim_sigexc_default_redeliver(15,0)==0 && count==4);
    assert(calls[0]==__NR_getpid && calls[1]==__NR_gettid && calls[2]==__NR_rt_sigaction && calls[3]==__NR_tgkill);
    reset(); assert(xsim_sigexc_default_redeliver(20,1)==0 && count==3);
    assert(calls[2]==__NR_tgkill); /* stop preserves the intercepted disposition */
    const long invalid[]={0,-3,2147483648L};
    for(unsigned i=0;i<sizeof(invalid)/sizeof(invalid[0]);++i) {
        reset(); returns[0]=invalid[i]; assert(xsim_sigexc_default_redeliver(15,0)<0 && count==1);
        reset(); returns[1]=invalid[i]; assert(xsim_sigexc_default_redeliver(15,0)<0 && count==2);
    }
    reset(); assert(xsim_sigexc_default_redeliver(0,0)==-22 && !count);
    assert(xsim_sigexc_default_redeliver(65,0)==-22 && !count);
    reset(); returns[2]=-14; assert(xsim_sigexc_default_redeliver(15,0)==-14 && count==3);
    reset(); returns[2]=1; assert(xsim_sigexc_default_redeliver(15,0)==-5 && count==3);
    reset(); returns[3]=-3; assert(xsim_sigexc_default_redeliver(15,0)==-3 && count==4);
    reset(); returns[3]=-1; assert(xsim_sigexc_default_redeliver(20,1)==-1 && count==3);
    reset(); returns[3]=1; assert(xsim_sigexc_default_redeliver(15,0)==-5);
    reset(); if(!setjmp(failed)) xsim_sigexc_redelivery_failed();
    assert(count==2 && calls[0]==__NR_exit_group && calls[1]==__NR_exit_group);
    return 0;
}
