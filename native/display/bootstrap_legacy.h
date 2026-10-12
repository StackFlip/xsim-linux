#ifndef XSIM_DISPLAY_BOOTSTRAP_LEGACY_H
#define XSIM_DISPLAY_BOOTSTRAP_LEGACY_H
#include <stdint.h>
/* Darling launchd's real job MIG404 lookup. The caller owns the returned
 * Mach send right. No XPC object or launchd namespace is synthesized. */
int xsim_bootstrap_legacy_lookup(uint32_t bootstrap, const char *name, uint32_t *port);
#endif
