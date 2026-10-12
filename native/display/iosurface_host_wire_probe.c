/* This proves the original provider's version5 host wire before requesting
 * any framebuffer. It does not allocate pixels or claim a Simulator boot. */
#include "xpc_abi.h"
extern xpc_connection_t xsim_iosurface_host_connection(dispatch_queue_t);
extern int printf(const char *, ...), fflush(void *);

int main(void)
{
    printf("Original Apple XPC host-wire probe entered main\n"); fflush(0);
    xpc_connection_t connection = xsim_iosurface_host_connection(0);
    if (!connection) return 2;
    xpc_connection_set_event_handler(connection, ^(xpc_object_t event) {
        if (xpc_get_type(event) != &_xpc_type_dictionary)
            printf("Original Apple XPC host-wire connection delivered a non-dictionary event\n");
    });
    xpc_connection_activate(connection);
    xpc_object_t request = xpc_dictionary_create(0, 0, 0);
    xpc_dictionary_set_uint64(request, "Method", 0);
    xpc_object_t reply = xpc_connection_send_message_with_reply_sync(connection, request);
    size_t length = 0;
    const uint32_t *limits = reply ? xpc_dictionary_get_data(reply, "Limits", &length) : 0;
    int result = !reply || xpc_get_type(reply) != &_xpc_type_dictionary || !limits || length != 40 ||
        !limits[0] || xpc_dictionary_get_uint64(reply, "ErrorCode");
    printf("Original Apple XPC host-wire Method0: dictionary=%d Limits=%lu ErrorCode=%llu\n",
           reply && xpc_get_type(reply) == &_xpc_type_dictionary, (unsigned long)length,
           (unsigned long long)(reply ? xpc_dictionary_get_uint64(reply, "ErrorCode") : UINT64_MAX));
    xpc_release(request);
    if (reply) xpc_release(reply);
    if (result) { xpc_connection_cancel(connection); xpc_release(connection); return 3; }
    request = xpc_dictionary_create(0, 0, 0);
    xpc_dictionary_set_uint64(request, "Method", 999);
    reply = xpc_connection_send_message_with_reply_sync(connection, request);
    uint64_t error = reply ? xpc_dictionary_get_uint64(reply, "ErrorCode") : 0;
    printf("Original Apple XPC host-wire unsupported Method999: ErrorCode=0x%llx\n", (unsigned long long)error);
    result = !reply || xpc_get_type(reply) != &_xpc_type_dictionary || error != 0xe00002c7u;
    xpc_release(request); if (reply) xpc_release(reply);
    xpc_connection_cancel(connection); xpc_release(connection);
    return result ? 4 : 0;
}
