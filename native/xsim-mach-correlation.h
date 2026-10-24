/* Optional server diagnostics only. No Mach wire or provider ABI changes. */
#ifndef XSIM_MACH_CORRELATION_H
#define XSIM_MACH_CORRELATION_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
struct xsim_mc_packet {
    uint64_t kmsg, thread, actor, receiver, destination, remote, local;
    uint32_t id, bits, size, voucher, audit[8], receiver_audit[8];
    uint32_t receiver_name, result;
};
int xsim_mc_enabled(void);
void xsim_mc_emit(const char *stage, const struct xsim_mc_packet *, int begin);
void xsim_mc_retire(void *kmsg);
void xsim_mc_rpc(void *thread, int end, uint32_t option, uint32_t send_size,
    uint32_t receive_size, uint32_t receive_name, uint32_t timeout,
    uint32_t priority, uint32_t result);
void xsim_mc_process(uint64_t process, int pid, int nspid, uint64_t epoch,
    uint32_t audit_pid, uint32_t audit_version);
/* Kernel-side bridges, compiled only into the server. */
void xsim_mc_kmsg(void *kmsg, const char *stage, uint32_t result, int begin);
void xsim_mc_destination(void *kmsg);
void xsim_mc_wire(void *kmsg, const char *stage, uint32_t id, uint32_t bits,
    uint32_t size, uint32_t remote, uint32_t local, uint32_t voucher,
    uint32_t result, int begin);
#ifdef __cplusplus
}
#endif
#endif
