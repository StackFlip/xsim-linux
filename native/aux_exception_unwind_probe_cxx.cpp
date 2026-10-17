// Original-library C++ exception unwinding probe (libc++abi __gxx_personality_v0).
// Cases: direct (no Apple frame between throw and catch), inside (throw and
// catch both inside a dispatch_sync block), across (throw inside a dispatch_sync
// block, catch outside: original _dispatch_client_callout between), continue and
// fatal (our own thunks with correctly linked indirect CIE personalities).
#include "aux_exception_unwind_common.h"
extern "C" int xsim_personality_continue(int, int, unsigned long long, void *, void *) { return 8; }
extern "C" int xsim_personality_fatal(int, int, unsigned long long, void *, void *) { return 3; }
static volatile int g_inside_ok;
__attribute__((noinline)) static void throw_int(void *) { throw 73; }
static int run(const char *mode, void *queue) {
  if (!strcmp(mode, "direct")) { try { throw_int(0); } catch (int v) { return v == 73; } return 0; }
  if (!strcmp(mode, "inside")) { dispatch_sync(queue, ^{ try { throw_int(0); } catch (int v) { g_inside_ok = (v == 73); } }); return g_inside_ok; }
  if (!strcmp(mode, "across")) { try { dispatch_sync(queue, ^{ throw_int(0); }); } catch (int v) { return v == 73; } return 0; }
  if (!strcmp(mode, "continue")) { try { xsim_callout_continue(0, throw_int); } catch (int v) { return v == 73; } return 0; }
  if (!strcmp(mode, "fatal")) { try { xsim_callout_fatal(0, throw_int); } catch (int v) { return 0; } return 0; }
  return -1;
}
extern "C" int main(int argc, char **argv) {
  const char *mode = argc > 1 ? argv[1] : "direct";
  xsim_install_signal_report();
  void *queue = dispatch_queue_create("org.xsim.unwind.cxx", 0);
  printf("unwind_probe kind=cxx mode=%s queue=%p\n", mode, queue); fflush(0);
  int ok = run(mode, queue);
  printf("unwind_probe kind=cxx mode=%s result=%d\n", mode, ok); fflush(0);
  dispatch_release(queue);
  if (ok < 0) return 7;
  return ok ? 0 : 5;
}
