/* Production C producers/client, linked to the real registry in the C++ peer. */
#define XSIM_FILESYSTEM_IDENTITY
#include "fullpath_extended_fixture.c"
#include "../native/filesystem_private_dispatch.c"
#include "../native/filesystem_identity.c"
int fixture_pair(int fd,uint32_t pair[2]) {return xsim_filesystem_identity(fd,pair);}
/* Keep the synthetic host libc's own fstat distinct from the guest export. */
#define stat fixture_public_stat
#define lstat fixture_public_lstat
#define fstatat fixture_public_fstatat
#define fstat fixture_public_fstat
#include "../native/filesystem_enumeration_bridge.c"
#undef fstat
#undef stat
#undef lstat
#undef fstatat
int fixture_error_value(void) {return *__error();}
void fixture_set_error(int value) {*__error()=value;}
