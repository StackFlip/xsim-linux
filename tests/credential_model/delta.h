/* Review model: declares the stand-in that XSIM_BSDTHREAD_CREATE_POINTER_DELTA
 * resolves to when native/credentials.c is compiled for this host model. */
#include <stdint.h>
long model_original_bsdthread_create(void *function, void *argument, void *stack, void *pthread, uint32_t flags);
