#ifndef XSIM_IDENTITY_RECT_H
#define XSIM_IDENTITY_RECT_H
#include "protocol.h"

/* Restricted zero-origin identity contract. No source/destination mapping,
 * nonzero-origin extent convention, scaling or blending is inferred. Both
 * observed tuples must be identical; a complete seed must precede a patch. */
static inline int xsim_identity_rect_copy(unsigned char *canvas, const unsigned char *source,
                                  unsigned long width, unsigned long height,
                                  unsigned long stride, const uint32_t a[4],
                                  const uint32_t b[4], uint64_t presentation_flags,
                                  int seeded)
{
    if (!canvas || !source || !a || !b || presentation_flags != 24 ||
        !width || !height || width > XSIM_FRAME_MAX_DIMENSION ||
        height > XSIM_FRAME_MAX_DIMENSION || stride < width * 4 ||
        stride > UINT32_MAX || (uint64_t)stride * height > XSIM_FRAME_MAX_BYTES ||
        a[0] || a[1] || b[0] || b[1] || a[2] != b[2] || a[3] != b[3] ||
        !a[2] || !a[3] || a[2] > width || a[3] > height) return -1;
    int full = a[2] == width && a[3] == height;
    if (!seeded && !full) return -1;
    /* Full presentations preserve their real row padding too. Patches leave
     * every byte outside their actual pixel rectangle unchanged. */
    unsigned long row_bytes = full ? stride : (unsigned long)a[2] * 4;
    for (unsigned long y = 0; y < a[3]; ++y)
        for (unsigned long x = 0; x < row_bytes; ++x)
            canvas[y * stride + x] = source[y * stride + x];
    return 0;
}
#endif
