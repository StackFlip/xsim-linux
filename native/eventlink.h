/* Mach event-link user ABI from Apple's public XNU mach_eventlink.defs. */
#ifndef XSIM_EVENTLINK_H
#define XSIM_EVENTLINK_H

#include <stdint.h>

int mach_eventlink_create(uint32_t task, uint32_t options, uint32_t pair[2]);
int mach_eventlink_destroy(uint32_t eventlink);
int mach_eventlink_associate(uint32_t eventlink, uint32_t thread,
                             uint64_t wait_address, uint64_t wait_mask,
                             uint64_t signal_address, uint64_t signal_mask,
                             uint32_t options);
int mach_eventlink_disassociate(uint32_t eventlink, uint32_t options);
int mach_eventlink_signal(uint32_t eventlink, uint64_t signal_count);
int mach_eventlink_wait_until(uint32_t eventlink, uint64_t *wait_count,
                              uint32_t options, uint32_t clock_id, uint64_t deadline);
int mach_eventlink_signal_wait_until(uint32_t eventlink, uint64_t *wait_count,
                                     uint64_t signal_count, uint32_t options,
                                     uint32_t clock_id, uint64_t deadline);

#endif
