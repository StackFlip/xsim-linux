// Original-library Objective-C exception unwinding probe (libobjc
// __objc_personality_v0, Foundation NSException raised inside @try).
// Same case names as the C++ probe.
#include "aux_exception_unwind_common.h"
typedef struct objc_object *id;
typedef struct objc_selector *SEL;
extern id objc_getClass(const char *);
extern SEL sel_registerName(const char *);
extern void objc_msgSend(void);
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *);
extern void *dlopen(const char *, int);
int xsim_personality_continue(int a, int b, unsigned long long c, void *d, void *e) { (void)a;(void)b;(void)c;(void)d;(void)e; return 8; }
int xsim_personality_fatal(int a, int b, unsigned long long c, void *d, void *e) { (void)a;(void)b;(void)c;(void)d;(void)e; return 3; }
static id nsstr(const char *s) { return ((id (*)(id, SEL, const char *))objc_msgSend)(objc_getClass("NSString"), sel_registerName("stringWithUTF8String:"), s); }
__attribute__((noinline)) static void raise_exception(void *ctx) {
  (void)ctx;
  id exc = ((id (*)(id, SEL, id, id, id))objc_msgSend)(objc_getClass("NSException"), sel_registerName("exceptionWithName:reason:userInfo:"), nsstr("XSIMUnwindProbe"), nsstr("original exception control"), 0);
  ((void (*)(id, SEL))objc_msgSend)(exc, sel_registerName("raise"));
  printf("unwind_probe raise returned\n");
}
static int check(id e) {
  id name = ((id (*)(id, SEL))objc_msgSend)(e, sel_registerName("name"));
  const char *utf8 = ((const char *(*)(id, SEL))objc_msgSend)(name, sel_registerName("UTF8String"));
  printf("unwind_probe caught=%p name=%s\n", (void *)e, utf8 ? utf8 : "(null)");
  return utf8 && !strcmp(utf8, "XSIMUnwindProbe");
}
static volatile int g_inside_ok;
static int run(const char *mode, void *queue) {
  if (!strcmp(mode, "direct")) { @try { raise_exception(0); } @catch (id e) { return check(e); } return 0; }
  if (!strcmp(mode, "inside")) { dispatch_sync(queue, ^{ @try { raise_exception(0); } @catch (id e) { g_inside_ok = check(e); } }); return g_inside_ok; }
  if (!strcmp(mode, "across")) { @try { dispatch_sync(queue, ^{ raise_exception(0); }); } @catch (id e) { return check(e); } return 0; }
  if (!strcmp(mode, "continue")) { @try { xsim_callout_continue(0, raise_exception); } @catch (id e) { return check(e); } return 0; }
  if (!strcmp(mode, "fatal")) { @try { xsim_callout_fatal(0, raise_exception); } @catch (id e) { return 0; } return 0; }
  return -1;
}
int main(int argc, char **argv) {
  const char *mode = argc > 1 ? argv[1] : "direct";
  xsim_install_signal_report();
  void *foundation = dlopen("/System/Library/Frameworks/Foundation.framework/Foundation", 2);
  void *pool = objc_autoreleasePoolPush();
  void *queue = dispatch_queue_create("org.xsim.unwind.objc", 0);
  printf("unwind_probe kind=objc mode=%s foundation=%p NSException=%p queue=%p\n", mode, foundation, (void *)objc_getClass("NSException"), queue); fflush(0);
  if (!foundation || !objc_getClass("NSException")) return 7;
  int ok = run(mode, queue);
  printf("unwind_probe kind=objc mode=%s result=%d\n", mode, ok); fflush(0);
  dispatch_release(queue);
  objc_autoreleasePoolPop(pool);
  if (ok < 0) return 7;
  return ok ? 0 : 5;
}
