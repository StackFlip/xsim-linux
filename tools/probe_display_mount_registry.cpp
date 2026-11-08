/* Same registry as darlingserver, in-process instead of over its RPC. */
#include "../native/darlingserver/filesystem-identity.hpp"
#include <cstdio>
#include <fcntl.h>
extern "C" int xsim_filesystem_identity(int fd,uint32_t pair[2]) {
 static Xsim::FilesystemIdentity registry;
 uint64_t epoch=0;
 int duplicate=fcntl(fd,F_DUPFD_CLOEXEC,0);
 if(duplicate<0)return -errno;
 int rc=registry.lookup(duplicate,true,0,epoch,pair[0],pair[1]);
 if(rc){char path[4096]={};char link[64];snprintf(link,sizeof(link),"/proc/self/fd/%d",fd);readlink(link,path,sizeof(path)-1);fprintf(stderr,"identity path=%s linux_errno=%d\n",path,rc);}
 switch(rc){case EOPNOTSUPP:return -45;case ENOSYS:return -78;case ESTALE:return -70;case EOVERFLOW:return -84;default:return -rc;}
}
