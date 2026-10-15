#ifndef XSIM_MACH_TRANSPORT_TRACE_FIXTURE_H
#define XSIM_MACH_TRANSPORT_TRACE_FIXTURE_H
#ifdef XSIM_MACH_TRANSPORT_TRACE
extern void *dlsym(void *, const char *);
static void (*xsim_fixture_trace_summary)(void);
static int xsim_fixture_trace_enable(void)
{
    int (*enable)(void) = dlsym((void *)(intptr_t)-2, "xsim_mach_trace_enable");
    xsim_fixture_trace_summary = dlsym((void *)(intptr_t)-2, "xsim_mach_trace_summary");
    if (!enable || !xsim_fixture_trace_summary) return 1;
    return enable();
}
#endif
#endif
