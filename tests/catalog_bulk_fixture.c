/* Exercise the native probe with the actual production producer and bridge. */
#include "device_identity_fixture.c"
#include <fcntl.h>
static int catalog_fixture_open(const char *path,int flags,...)
{
    (void)flags;
    return open(path,O_RDONLY|O_DIRECTORY);
}
#define open catalog_fixture_open
#define fstatat fixture_public_fstatat
#include "../native/catalog_bulk_probe.c"
