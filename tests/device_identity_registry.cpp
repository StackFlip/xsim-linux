#include "../native/darlingserver/filesystem-identity.hpp"
#include <fcntl.h>
static Xsim::FilesystemIdentity* registry=new Xsim::FilesystemIdentity;
static uint32_t override_low;
static bool overridden;
static unsigned calls;
extern "C" {
int xsim_filesystem_identity_rpc(int fd,uint64_t expected,uint64_t* epoch,uint32_t* low,uint32_t* high) {
    ++calls;
    int held=fcntl(fd,F_DUPFD_CLOEXEC,0);
    if(held<0)return -9;
    int rc=registry->lookup(held,true,expected,*epoch,*low,*high);
    if(rc)return -(rc==ESTALE?70:rc==EOVERFLOW?84:rc==ENFILE?23:
                   rc==EOPNOTSUPP?45:rc==ENOSYS?78:rc);
    if(overridden)*low=override_low;
    return 0;
}
void fixture_registry_limits(unsigned ceiling,unsigned last) {
    delete registry;registry=new Xsim::FilesystemIdentity(ceiling,last);
}
void fixture_override(int enabled,uint32_t value){overridden=enabled;override_low=value;}
unsigned fixture_rpc_count(){return calls;}
void fixture_registry_shutdown(){registry->shutdown();}
}
