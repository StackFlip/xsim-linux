#ifndef XSIM_CODESIGN_H
#define XSIM_CODESIGN_H

#include <stddef.h>
#include <stdint.h>

/* Return a byte count or a negative Darwin errno. */
typedef long (*xsim_read_at)(void *context, void *buffer, int length, int64_t offset);

struct xsim_file_signature {
    int64_t file_start;
    uintptr_t blob_start;
    size_t blob_size;
};

/* Validate a SHA-256 CodeDirectory and return its covered range.
 * This checks file integrity, not Apple's certificate trust policy.
 * The original slice offset is replaced only after successful verification.
 */
long xsim_register_file_signature(xsim_read_at read_at, void *context,
                                  struct xsim_file_signature *signature);

#endif
