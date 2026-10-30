/* Production C producers/client, linked to the real registry in the C++ peer. */
#define XSIM_FILESYSTEM_IDENTITY
#include "fullpath_extended_fixture.c"
#include "../native/filesystem_private_dispatch.c"
#include "../native/filesystem_identity.c"
int fixture_pair(int fd,uint32_t pair[2]) {return xsim_filesystem_identity(fd,pair);}
