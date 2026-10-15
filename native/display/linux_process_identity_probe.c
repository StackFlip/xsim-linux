#include "linux_process_identity.h"
#ifdef XSIM_IDENTITY_SIGTERM_CONTROL
typedef void (*xsim_signal_handler_t)(int);
extern xsim_signal_handler_t signal(int, xsim_signal_handler_t);
extern int getpid(void), kill(int, int), *__error(void);
/* XNU bsd/sys/_types.h:96 and bsd/sys/signal.h:490. */
extern int sigemptyset(uint32_t *), sigaddset(uint32_t *, int);
extern int sigprocmask(int, const uint32_t *, uint32_t *);
#endif
int main(void)
{
    int result=xsim_linux_process_identity("control");
    printf("linux_identity control_complete result=%d\n",result); fflush(0);
#ifdef XSIM_IDENTITY_SIGTERM_CONTROL
    if(result) return result;
    xsim_signal_handler_t previous=signal(15, (xsim_signal_handler_t)0);
    int setup_errno=*__error();
    printf("signal_control default_setup signal=15 failed=%d captured_errno=%d errno_valid=%d\n",
           previous==(xsim_signal_handler_t)-1, setup_errno, previous==(xsim_signal_handler_t)-1); fflush(0);
    if(previous==(xsim_signal_handler_t)-1) return 4;
    uint32_t set=0, actual=0;
    int empty=sigemptyset(&set);
    int empty_errno=*__error();
    printf("signal_control emptyset result=%d captured_errno=%d errno_valid=%d\n",empty,empty_errno,empty<0); fflush(0);
    if(empty) return 4;
    int added=sigaddset(&set,15);
    int add_errno=*__error();
    printf("signal_control addset result=%d captured_errno=%d errno_valid=%d\n",added,add_errno,added<0); fflush(0);
    if(added) return 4;
    int unblocked=sigprocmask(2,&set,0);
    int unblock_errno=*__error();
    printf("signal_control unblock result=%d captured_errno=%d errno_valid=%d\n",unblocked,unblock_errno,unblocked<0); fflush(0);
    if(unblocked) return 4;
    int queried=sigprocmask(2,0,&actual);
    int query_errno=*__error();
    printf("signal_control mask result=%d mask=0x%x sigterm_blocked=%d captured_errno=%d errno_valid=%d\n",
           queried,actual,!!(actual & (1u<<14)),query_errno,queried<0); fflush(0);
    if(queried || (actual & (1u<<14))) return 4;
    int self=getpid();
    if(self<=0) return 5;
    printf("signal_control request_before self_pid=%d signal=15 target_self_only=1\n",self); fflush(0);
    int sent=kill(self,15);
    int send_errno=*__error();
    printf("signal_control unexpected_return result=%d captured_errno=%d errno_valid=%d\n",
           sent,send_errno,sent<0); fflush(0);
    return 6;
#endif
    return result;
}
