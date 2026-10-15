/* Public CFRunLoop fixture against the unchanged simulator framework.
 * Source/timer context declarations follow Apple's public CFRunLoop.h.
 * No private framework layout is read or written. External timeout required. */
#include "apple_image.h"
#include "mach_transport_trace_fixture.h"
extern int printf(const char *, ...), fflush(void *);
extern const void *kCFRunLoopDefaultMode;
extern void *CFRunLoopGetCurrent(void);
extern int CFRunLoopRunInMode(const void *, double, unsigned char);
extern void CFRunLoopStop(void *), CFRelease(const void *);
extern double CFAbsoluteTimeGetCurrent(void);
extern uint64_t mach_absolute_time(void);
struct source_context {
    long version;
    void *info;
    const void *(*retain)(const void *);
    void (*release)(const void *);
    const void *(*description)(const void *);
    unsigned char (*equal)(const void *, const void *);
    unsigned long (*hash)(const void *);
    void (*schedule)(void *, void *, const void *);
    void (*cancel)(void *, void *, const void *);
    void (*perform)(void *);
};
struct timer_context {
    long version;
    void *info;
    const void *(*retain)(const void *);
    void (*release)(const void *);
    const void *(*description)(const void *);
};
_Static_assert(sizeof(struct source_context) == 80, "public x86_64 source context ABI");
_Static_assert(sizeof(struct timer_context) == 40, "public x86_64 timer context ABI");
extern void *CFRunLoopSourceCreate(const void *, long, struct source_context *);
extern void CFRunLoopAddSource(void *, void *, const void *);
extern unsigned char CFRunLoopContainsSource(void *, void *, const void *);
extern unsigned char CFRunLoopSourceIsValid(void *);
extern void CFRunLoopSourceSignal(void *), CFRunLoopSourceInvalidate(void *);
extern void *CFRunLoopTimerCreate(const void *, double, double, unsigned long, long,
                                 void (*)(void *, void *), struct timer_context *);
extern void CFRunLoopAddTimer(void *, void *, const void *);
extern unsigned char CFRunLoopContainsTimer(void *, void *, const void *);
extern void CFRunLoopTimerInvalidate(void *);
static unsigned source_calls, timer_calls;
static void source_callback(void *info)
{
    if (info == &source_calls) ++source_calls;
    printf("cf_fixture source_callback count=%u\n", source_calls); fflush(0);
}
static void timer_callback(void *timer, void *info)
{
    (void)timer;
    ++timer_calls;
    printf("cf_fixture timer_callback count=%u stop_current_runloop=1\n", timer_calls); fflush(0);
    CFRunLoopStop(info);
}
static int run(const char *phase, double seconds)
{
    uint64_t start = mach_absolute_time();
    printf("cf_fixture phase=%s before seconds=%.3f source_calls=%u timer_calls=%u ticks=%llu\n",
           phase, seconds, source_calls, timer_calls, (unsigned long long)start); fflush(0);
    int result = CFRunLoopRunInMode(kCFRunLoopDefaultMode, seconds, 1);
    printf("cf_fixture phase=%s after result=%d source_calls=%u timer_calls=%u elapsed_ticks=%llu\n",
           phase, result, source_calls, timer_calls, (unsigned long long)(mach_absolute_time()-start)); fflush(0);
    return result;
}
int main(void)
{
    printf("cf_fixture entered application_input=false\n"); fflush(0);
    if (!xsim_apple_image_uuid(CFRunLoopRunInMode, "73bd3cb3ff29306daae06aae91a1d76d")) return 2;
    struct xsim_dl_info image = {0};
    if (!dladdr(CFRunLoopRunInMode, &image)) return 3;
    printf("cf_fixture original_uuid_verified path=%s\n", image.path); fflush(0);
    void *loop = CFRunLoopGetCurrent();
    struct source_context context = {.info=&source_calls, .perform=source_callback};
    void *source = CFRunLoopSourceCreate(0, 0, &context);
    if (!loop || !source) return 4;
    CFRunLoopAddSource(loop, source, kCFRunLoopDefaultMode);
    printf("cf_fixture source_added valid=%u contained=%u\n", CFRunLoopSourceIsValid(source),
           CFRunLoopContainsSource(loop, source, kCFRunLoopDefaultMode)); fflush(0);
    if (!CFRunLoopSourceIsValid(source) || !CFRunLoopContainsSource(loop, source, kCFRunLoopDefaultMode)) return 5;
#ifdef XSIM_MACH_TRANSPORT_TRACE
    if (xsim_fixture_trace_enable()) return 11;
#endif
    CFRunLoopSourceSignal(source);
    if (run("signaled_source", .05) != 4 || source_calls != 1) return 6;
    /* The retained, valid, unsignaled source keeps this mode nonempty. */
    if (run("retained_idle_source", .05) != 3 || source_calls != 1) return 7;
    struct timer_context timer_context = {.info=loop};
    void *timer = CFRunLoopTimerCreate(0, CFAbsoluteTimeGetCurrent()+.02, 0, 0, 0,
                                     timer_callback, &timer_context);
    if (!timer) return 8;
    CFRunLoopAddTimer(loop, timer, kCFRunLoopDefaultMode);
    printf("cf_fixture timer_added contained=%u\n", CFRunLoopContainsTimer(loop, timer, kCFRunLoopDefaultMode)); fflush(0);
    if (!CFRunLoopContainsTimer(loop, timer, kCFRunLoopDefaultMode)) return 9;
    if (run("timer_callback", .5) != 2 || timer_calls != 1) return 10;
    printf("cf_fixture cleanup before\n"); fflush(0);
    CFRunLoopTimerInvalidate(timer); CFRelease(timer);
    CFRunLoopSourceInvalidate(source); CFRelease(source);
    printf("cf_fixture cleanup after complete=1\n"); fflush(0);
#ifdef XSIM_MACH_TRANSPORT_TRACE
    xsim_fixture_trace_summary();
#endif
    return 0;
}
