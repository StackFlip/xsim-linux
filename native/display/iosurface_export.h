#ifndef XSIM_IOSURFACE_EXPORT_H
#define XSIM_IOSURFACE_EXPORT_H

#include <stdint.h>

typedef const void *xsim_iosurface_ref;

struct xsim_iosurface_api {
    int (*lock)(xsim_iosurface_ref, uint32_t, uint32_t *);
    int (*unlock)(xsim_iosurface_ref, uint32_t, uint32_t *);
    unsigned long (*width)(xsim_iosurface_ref);
    unsigned long (*height)(xsim_iosurface_ref);
    unsigned long (*stride)(xsim_iosurface_ref);
    uint32_t (*format)(xsim_iosurface_ref);
    void *(*pixels)(xsim_iosurface_ref);
};

/* The path belongs to Darling's filesystem, for example
 * /Volumes/SystemRoot/workspace/.cache/display.sock. */
int xsim_display_connect(const char *path);

/* Sends completed packed pixels from a renderer-owned allocation. The caller
 * must keep those bytes stable until this synchronous transfer completes. */
int xsim_display_send_pixels(int socket_fd, const void *pixels,
                             unsigned long width, unsigned long height,
                             unsigned long stride, uint32_t pixel_format,
                             uint64_t sequence, uint32_t flags);

/* Locks and reads an actual IOSurface. Call after the renderer's completion
 * fence. Returns zero only after transmitting the complete frame.
 * The caller owns the socket and surface. This function is synchronous. */
int xsim_display_send_surface(int socket_fd, xsim_iosurface_ref surface,
                              uint64_t sequence, uint32_t flags);
/* Explicit bindings allow callers to read Apple's runtime IOSurface without
 * substituting its Objective-C classes or depending on global interposition. */
int xsim_display_send_surface_with_api(int socket_fd, xsim_iosurface_ref surface,
                                      uint64_t sequence, uint32_t flags,
                                      const struct xsim_iosurface_api *api);

#endif
