/* Original IOKit system-power registration, one step at a time.
 *
 * Original SystemWake traps in -[SWSystemSleepMonitorProvider
 * registerForSystemPowerOnQueue:withDelegate:] when original IOKit's
 * IORegisterForSystemPower returns IO_OBJECT_NULL. That function (IOKit x86_64
 * VM 0xb025) runs IONotificationPortCreate(0), then
 * IORegistryEntryFromPath(0, "IOPower:/IOPowerConnection/IOPMrootDomain"),
 * which takes the IOKit main port from IOMasterPort and host_get_io_master,
 * then IOServiceOpen on that entry, then IOServiceAddInterestNotification
 * for "IOAppPowerStateInterest". Any failure returns 0.
 *
 * This probe calls the same original functions in that order and prints each
 * result. IORegistryEntryFromPath drops the kern_return_t of its MIG request,
 * so the probe also calls the original hidden MIG stub
 * io_registry_entry_from_path (VM 0x6dad6). It first checks the loaded image's
 * UUID, the offset of IORegisterForSystemPower and the stub's first bytes.
 *
 * With --iokitd it repeats the lookup, open and interest steps against
 * Darling's own IOKit server (org.darlinghq.iokitd) to show what that server
 * answers. In the measured configuration the original path instead uses a
 * null main port, so its registry request never reaches that server.
 *
 * Exit codes: 0 every step ran and IORegisterForSystemPower returned
 * IO_OBJECT_NULL; 3 it returned a connection (the probe then deregisters it);
 * 2 the loaded IOKit is not the expected image (no IOKit call is made);
 * With --require-registration, exit 1 means the connection is null and exit 0
 * means registration returned a connection. Other values are setup failures.
 */
#include <stddef.h>
#include <stdint.h>
#include "display/bootstrap_legacy.h"

typedef struct { const char *dli_fname; void *dli_fbase; const char *dli_sname; void *dli_saddr; } Dl_info;
typedef struct IONotificationPort *IONotificationPortRef;
typedef void (*IOServiceInterestCallback)(void *, uint32_t, uint32_t, void *);

extern uint32_t mach_task_self_;
extern uint32_t mach_host_self(void);
extern int host_get_io_master(uint32_t, uint32_t *);
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int mach_port_names(uint32_t, uint32_t **, uint32_t *, uint32_t **, uint32_t *);
extern int vm_deallocate(uint32_t, uintptr_t, uintptr_t);
extern int dladdr(const void *, Dl_info *);
extern char *getenv(const char *);
extern int memcmp(const void *, const void *, size_t);
extern int strcmp(const char *, const char *);
extern int printf(const char *, ...), fflush(void *);

extern int IOMasterPort(uint32_t, uint32_t *);
extern uint32_t IORegistryEntryFromPath(uint32_t, const char *);
extern uint32_t IORegisterForSystemPower(void *, IONotificationPortRef *, IOServiceInterestCallback, uint32_t *);
extern int IODeregisterForSystemPower(uint32_t *);
extern IONotificationPortRef IONotificationPortCreate(uint32_t);
extern void IONotificationPortDestroy(IONotificationPortRef);
extern uint32_t IONotificationPortGetMachPort(IONotificationPortRef);
extern int IOServiceOpen(uint32_t, uint32_t, uint32_t, uint32_t *);
extern int IOServiceClose(uint32_t);
extern int IOServiceAddInterestNotification(IONotificationPortRef, uint32_t, const char *, IOServiceInterestCallback, void *, uint32_t *);
extern int IOObjectRelease(uint32_t);
extern int IOObjectGetClass(uint32_t, char *);

typedef int (*EntryFromPath)(uint32_t, const char *, uint32_t *);

enum { TASK_BOOTSTRAP_PORT = 4, LC_UUID = 0x1b, PORT_TYPE_RECEIVE = 0x20000 };
static const char ROOT_DOMAIN_PATH[] = "IOPower:/IOPowerConnection/IOPMrootDomain";
static const char APP_POWER_INTEREST[] = "IOAppPowerStateInterest";
static const unsigned char IOKIT_UUID[16] = {0x1b,0xf4,0x81,0xcd,0xb4,0xff,0x35,0x9b,0xbe,0xee,0xe9,0xec,0x17,0xc6,0xef,0x3c};
static const uintptr_t REGISTER_VM = 0xb025, ENTRY_FROM_PATH_VM = 0x6dad6;
static const unsigned char ENTRY_FROM_PATH_BYTES[24] = {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x54,0x53,0x48,
                                                         0x81,0xec,0x30,0x02,0x00,0x00,0x48,0x89,0xd3,0x49,0x89,0xf7};
static int callbacks;

static void power_callback(void *refcon, uint32_t service, uint32_t type, void *argument)
{
    ++callbacks;
    printf("callback refcon=%p service=%u type=%#x argument=%p\n", refcon, service, type, argument); fflush(0);
}

static const unsigned char *image_uuid(const void *base)
{
    const uint32_t *header = base;
    if (header[0] != 0xfeedfacfu || header[1] != 0x01000007u) return 0;
    const unsigned char *command = (const unsigned char *)base + 32;
    for (uint32_t i = 0; i < header[4]; ++i) {
        const uint32_t *fields = (const uint32_t *)command;
        if (fields[0] == LC_UUID && fields[1] == 24) return command + 8;
        command += fields[1];
    }
    return 0;
}

static void port_rights(const char *when)
{
    uint32_t *names = 0, *types = 0, count = 0, type_count = 0, receive = 0;
    int result = mach_port_names(mach_task_self_, &names, &count, &types, &type_count);
    for (uint32_t i = 0; !result && i < type_count; ++i) receive += (types[i] & PORT_TYPE_RECEIVE) != 0;
    printf("port_names when=%s kr=%#x names=%u receive_rights=%u\n", when, result, count, receive); fflush(0);
    if (names) vm_deallocate(mach_task_self_, (uintptr_t)names, count * sizeof(*names));
    if (types) vm_deallocate(mach_task_self_, (uintptr_t)types, type_count * sizeof(*types));
}

static void describe_port(const char *label, uint32_t port)
{
    uint32_t type = 0;
    int result = port ? mach_port_type(mach_task_self_, port, &type) : -1;
    printf("%s port=%u type_kr=%d type=%#x\n", label, port, result, type); fflush(0);
}

/* Darling's IOKit server: what it answers for the same three requests. */
static void iokitd_controls(EntryFromPath entry_from_path)
{
    uint32_t bootstrap = 0, server = 0;
    int result = task_get_special_port(mach_task_self_, TASK_BOOTSTRAP_PORT, &bootstrap);
    int lookup = result ? -1 : xsim_bootstrap_legacy_lookup(bootstrap, "org.darlinghq.iokitd", &server);
    printf("iokitd lookup bootstrap_kr=%d bootstrap=%u lookup=%d\n", result, bootstrap, lookup); fflush(0);
    describe_port("iokitd service", server);
    if (bootstrap) mach_port_deallocate(mach_task_self_, bootstrap);
    if (lookup || !server) {
        if (server) mach_port_deallocate(mach_task_self_, server);
        return;
    }

    uint32_t entry = 0;
    result = entry_from_path(server, ROOT_DOMAIN_PATH, &entry);
    printf("iokitd io_registry_entry_from_path path=%s kr=%#x entry=%u\n", ROOT_DOMAIN_PATH, result, entry); fflush(0);
    if (entry) IOObjectRelease(entry);
    entry = IORegistryEntryFromPath(server, ROOT_DOMAIN_PATH);
    printf("iokitd IORegistryEntryFromPath path=%s entry=%u\n", ROOT_DOMAIN_PATH, entry); fflush(0);
    if (entry) IOObjectRelease(entry);

    /* The registry root is the one object every IOKit server has; it stands in
     * for the missing root domain to show the open and interest answers. */
    uint32_t root = IORegistryEntryFromPath(server, "IOService:/");
    char name[128] = {0};
    int class_result = root ? IOObjectGetClass(root, name) : -1;
    printf("iokitd root entry=%u class_kr=%#x class=%s\n", root, class_result, name); fflush(0);
    if (root) {
        uint32_t connection = 0;
        result = IOServiceOpen(root, mach_task_self_, 0, &connection);
        printf("iokitd IOServiceOpen(root) kr=%#x connection=%u\n", result, connection); fflush(0);
        if (connection) IOServiceClose(connection);
        IONotificationPortRef notify = IONotificationPortCreate(server);
        uint32_t notification = 0;
        result = notify ? IOServiceAddInterestNotification(notify, root, APP_POWER_INTEREST, power_callback, 0, &notification) : -1;
        printf("iokitd IOServiceAddInterestNotification(root, %s) port=%u kr=%#x notification=%u\n", APP_POWER_INTEREST,
               notify ? IONotificationPortGetMachPort(notify) : 0, result, notification); fflush(0);
        if (notification) IOObjectRelease(notification);
        if (notify) IONotificationPortDestroy(notify);
        IOObjectRelease(root);
    }
    mach_port_deallocate(mach_task_self_, server);
}

int main(int argc, char **argv)
{
    int controls = 0, require_registration = 0;
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--iokitd")) controls = 1;
        else if (!strcmp(argv[i], "--require-registration")) require_registration = 1;
        else {
            printf("usage: %s [--iokitd] [--require-registration]\n", argv[0]);
            return 64;
        }
    }
    const char *simd = getenv("IOS_SIMULATOR_IOKITSIMD");
    printf("env IOS_SIMULATOR_IOKITSIMD=%s\n", simd ? simd : "(unset)"); fflush(0);

    Dl_info iokit = {0}, kernel = {0};
    if (!dladdr((const void *)IORegisterForSystemPower, &iokit) || !iokit.dli_fbase) return 10;
    dladdr((const void *)host_get_io_master, &kernel);
    uintptr_t base = (uintptr_t)iokit.dli_fbase;
    const unsigned char *uuid = image_uuid(iokit.dli_fbase);
    uintptr_t register_offset = (uintptr_t)IORegisterForSystemPower - base;
    EntryFromPath entry_from_path = (EntryFromPath)(base + ENTRY_FROM_PATH_VM);
    int uuid_ok = uuid && !memcmp(uuid, IOKIT_UUID, 16);
    int stub_ok = uuid_ok && !memcmp((const void *)entry_from_path, ENTRY_FROM_PATH_BYTES, sizeof(ENTRY_FROM_PATH_BYTES));
    printf("identity iokit=%s base=%#lx uuid_ok=%d register_offset=%#lx stub_ok=%d host_get_io_master_image=%s\n",
           iokit.dli_fname, (unsigned long)base, uuid_ok, (unsigned long)register_offset, stub_ok,
           kernel.dli_fname ? kernel.dli_fname : "(none)"); fflush(0);
    if (!uuid_ok || register_offset != REGISTER_VM || !stub_ok) return 2;

    uint32_t host = mach_host_self(), host_main = 0;
    describe_port("step mach_host_self", host);
    int result = host_get_io_master(host, &host_main);
    printf("step host_get_io_master kr=%#x\n", result); fflush(0);
    describe_port("step host_get_io_master main", host_main);

    uint32_t main_port = 0;
    result = IOMasterPort(0, &main_port);
    printf("step IOMasterPort kr=%#x\n", result); fflush(0);
    describe_port("step IOMasterPort main", main_port);

    IONotificationPortRef notify = IONotificationPortCreate(0);
    printf("step IONotificationPortCreate ref=%p port=%u\n", (void *)notify, notify ? IONotificationPortGetMachPort(notify) : 0); fflush(0);
    if (notify) IONotificationPortDestroy(notify);

    uint32_t entry = 0;
    result = entry_from_path(main_port, ROOT_DOMAIN_PATH, &entry);
    printf("step io_registry_entry_from_path main=%u path=%s kr=%#x entry=%u\n", main_port, ROOT_DOMAIN_PATH, result, entry); fflush(0);
    if (entry) IOObjectRelease(entry);
    entry = IORegistryEntryFromPath(0, ROOT_DOMAIN_PATH);
    printf("step IORegistryEntryFromPath main=0 path=%s entry=%u\n", ROOT_DOMAIN_PATH, entry); fflush(0);
    if (entry) IOObjectRelease(entry);

    port_rights("before-register");
    IONotificationPortRef registered = (IONotificationPortRef)(uintptr_t)0x5157;
    uint32_t notifier = 0x5157;
    uint32_t connection = IORegisterForSystemPower((void *)(uintptr_t)0x7e57, &registered, power_callback, &notifier);
    printf("step IORegisterForSystemPower connection=%u notifier=%u port_ref=%p port_ref_untouched=%d\n", connection, notifier,
           (void *)registered, registered == (IONotificationPortRef)(uintptr_t)0x5157); fflush(0);
    port_rights("after-register");
    if (connection) {
        result = IODeregisterForSystemPower(&notifier);
        int closed = IOServiceClose(connection);
        IONotificationPortDestroy(registered);
        printf("teardown deregister=%#x close=%#x notifier=%u\n", result, closed, notifier); fflush(0);
        port_rights("after-teardown");
    }
    if (main_port) mach_port_deallocate(mach_task_self_, main_port);
    if (host_main) mach_port_deallocate(mach_task_self_, host_main);
    if (host) mach_port_deallocate(mach_task_self_, host);

    if (controls) iokitd_controls(entry_from_path);
    printf("done callbacks=%d\n", callbacks); fflush(0);
    return require_registration ? (connection ? 0 : 1) : (connection ? 3 : 0);
}
