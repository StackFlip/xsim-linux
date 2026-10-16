/* Mach event copyout runs inside a real RPC, whose receive loop services
 * server-to-client memory allocation for out-of-line descriptors. Legacy
 * Darling OPEN and per-socket read messages retain their original ABI. */
#include "kqchan_rpc.h"
extern int xsim_kqchan_io_rpc(uint32_t,uint64_t,uint32_t,uint64_t,uint64_t,uint64_t,uint64_t,uint64_t,int *,uint64_t *,uint64_t *,uint64_t *,uint64_t *,uint64_t *,uint64_t *,uint64_t *,uint64_t *,uint64_t *,uint64_t *);
_Static_assert(sizeof(struct xsim_kqchan_event)==72,"server event wire size");
int xsim_kqchan_open(uint32_t port,void *buffer,uint64_t size,uint64_t flags,int *socket,uint64_t *handle)
{
 uint64_t words[9]={0};
 return xsim_kqchan_io_rpc(0,0,port,(uintptr_t)buffer,size,flags,0,0,socket,handle,
  &words[0],&words[1],&words[2],&words[3],&words[4],&words[5],&words[6],&words[7],&words[8]);
}
int xsim_kqchan_read(uint64_t handle,uint64_t buffer,uint64_t size,struct xsim_kqchan_event *event)
{
 uint64_t words[9]={0},unused_handle=0;int unused_socket=-1;
 int result=xsim_kqchan_io_rpc(1,handle,0,0,0,0,buffer,size,&unused_socket,&unused_handle,
  &words[0],&words[1],&words[2],&words[3],&words[4],&words[5],&words[6],&words[7],&words[8]);
 if(result==0 || result==0xdead)__builtin_memcpy(event,words,sizeof(words));
 return result;
}
