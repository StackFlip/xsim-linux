#ifndef XSIM_KQCHAN_RPC_H
#define XSIM_KQCHAN_RPC_H
#include <stdint.h>
struct xsim_kqchan_event {
 uint64_t ident;
 int16_t filter;
 uint16_t flags;
 int32_t qos;
 uint64_t udata;
 uint32_t fflags,xflags;
 int64_t data;
 uint64_t ext[4];
};
int xsim_kqchan_open(uint32_t,void *,uint64_t,uint64_t,int *,uint64_t *);
int xsim_kqchan_read(uint64_t,uint64_t,uint64_t,struct xsim_kqchan_event *);
#endif
