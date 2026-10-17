// Shared declarations for the original-library exception unwinding probes.
// No Apple headers are used; layouts follow the x86_64 Darwin ABI.
#ifndef XSIM_AUX_EXCEPTION_UNWIND_COMMON_H
#define XSIM_AUX_EXCEPTION_UNWIND_COMMON_H
#ifdef __cplusplus
extern "C" {
#endif
int printf(const char *, ...);
int fflush(void *);
void _exit(int);
int strcmp(const char *, const char *);
int sigaction(int, const void *, void *);
void *dispatch_queue_create(const char *, void *);
void dispatch_sync(void *, void (^)(void));
void dispatch_release(void *);
void xsim_callout_continue(void *, void (*)(void *));
void xsim_callout_fatal(void *, void (*)(void *));
int xsim_personality_continue(int, int, unsigned long long, void *, void *);
int xsim_personality_fatal(int, int, unsigned long long, void *, void *);

struct xsim_siginfo { int si_signo; int si_errno; int si_code; int si_pid; unsigned si_uid; int si_status; void *si_addr; };
struct xsim_ucontext { int uc_onstack; unsigned uc_sigmask; void *ss_sp; unsigned long ss_size; int ss_flags; void *uc_link; unsigned long uc_mcsize; unsigned long long *uc_mcontext; };
struct xsim_sigaction { void (*sa_sigaction)(int, struct xsim_siginfo *, void *); unsigned sa_mask; int sa_flags; };

static void xsim_signal_report(int signo, struct xsim_siginfo *info, void *uap) {
  struct xsim_ucontext *uc = (struct xsim_ucontext *)uap;
  unsigned long long rax = 0, rip = 0;
  if (uc && uc->uc_mcontext) { rax = uc->uc_mcontext[2]; rip = uc->uc_mcontext[18]; }
  printf("unwind_probe signal=%d si_code=%d si_addr=%p rip=0x%llx rax=0x%llx\n", signo,
         info ? info->si_code : -1, info ? info->si_addr : (void *)0, rip, rax);
  fflush(0);
  _exit(100 + signo);
}
static void xsim_install_signal_report(void) {
  int sigs[] = {4, 5, 6, 10, 11};
  for (unsigned i = 0; i < sizeof(sigs) / sizeof(sigs[0]); i++) {
    struct xsim_sigaction sa; sa.sa_sigaction = xsim_signal_report; sa.sa_mask = 0; sa.sa_flags = 0x0040;
    sigaction(sigs[i], &sa, 0);
  }
}
#ifdef __cplusplus
}
#endif
#endif
