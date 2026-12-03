/* Minimal com.apple.metal.simulator Mach XPC handshake & trace service.
 * Registers via Darling's host bootstrap context, answers messageType = 0
 * handshakes truthfully (without faking GPU execution), and logs/dumps any
 * subsequent serialized commands, functionIR blobs, segments, or shmem. */
#include "xpc_abi.h"
#include "bootstrap_legacy.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

extern const unsigned char _xpc_type_array, _xpc_type_bool, _xpc_type_data,
    _xpc_type_error, _xpc_type_int64, _xpc_type_mach_send, _xpc_type_shmem,
    _xpc_type_string, _xpc_type_uint64;
extern const char *xpc_dictionary_get_string(xpc_object_t, const char *);
extern int64_t xpc_dictionary_get_int64(xpc_object_t, const char *);
extern bool xpc_dictionary_apply(xpc_object_t, bool (^)(const char *, xpc_object_t));
extern size_t xpc_array_get_count(xpc_object_t);
extern xpc_object_t xpc_array_get_value(xpc_object_t, size_t);
extern const void *xpc_data_get_bytes_ptr(xpc_object_t);
extern size_t xpc_data_get_length(xpc_object_t);
extern uint64_t xpc_uint64_get_value(xpc_object_t);
extern int64_t xpc_int64_get_value(xpc_object_t);
extern bool xpc_bool_get_value(xpc_object_t);
extern const char *xpc_string_get_string_ptr(xpc_object_t);
extern int xpc_connection_get_pid(xpc_connection_t);
extern size_t xpc_shmem_get_length(xpc_object_t);
extern uint32_t _xpc_shmem_get_mach_port(xpc_object_t);

extern uint32_t bootstrap_port, mach_task_self_;
extern int bootstrap_register(uint32_t, const char *, uint32_t);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern void *calloc(size_t, size_t);
extern void free(void *);
extern int printf(const char *, ...), fflush(void *);
extern int snprintf(char *, size_t, const char *, ...);
extern int strcmp(const char *, const char *);
extern unsigned long long strtoull(const char *, char **, int);
extern int getpid(void);
extern unsigned getuid(void), geteuid(void);
extern int mkdir(const char *, uint16_t);
extern int open(const char *, int, ...);
extern long write(int, const void *, size_t);
extern int close(int);
extern int munmap(void *, size_t);
extern int *__error(void);

#define DARWIN_O_WRONLY 0x0001
#define DARWIN_O_CREAT  0x0200
#define DARWIN_O_TRUNC  0x0400
#define DARWIN_EINTR    4
#define DARWIN_EEXIST   17

struct Peer {
    uint64_t id;
    xpc_connection_t connection;
    uint64_t process_ref;
    uint64_t connection_type;
};

static const char *cfg_service = "com.apple.metal.simulator";
static const char *cfg_dump_dir = 0;
static uint64_t cfg_version = 3;
static uint64_t cfg_feature_profile = 0;
static uint64_t next_peer_id = 0;
static uint64_t next_process_ref = 0;
static uint64_t next_message_seq = 0;

static int parse_u64(const char *arg, uint64_t *out)
{
    if (!arg || !arg[0]) return -1;
    char *end = 0;
    *__error() = 0;
    unsigned long long val = strtoull(arg, &end, 0);
    if (*__error() || !end || *end) return -1;
    *out = (uint64_t)val;
    return 0;
}

static void print_hex_prefix(const char *label, const unsigned char *bytes, size_t len, size_t max_bytes)
{
    size_t n = len < max_bytes ? len : max_bytes;
    printf(" %s=", label);
    for (size_t i = 0; i < n; ++i) printf("%02x", bytes[i]);
    if (len > n) printf("...");
}

static void sanitize_name(const char *src, char *dst, size_t cap)
{
    if (!cap) return;
    size_t i = 0;
    for (; src && src[i] && i + 1 < cap; ++i) {
        char c = src[i];
        int ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                 (c >= '0' && c <= '9') || c == '-' || c == '_';
        dst[i] = ok ? c : '_';
    }
    dst[i] = 0;
}

static void dump_blob(uint64_t seq, uint64_t msg_type, const char *tag,
                      const void *bytes, size_t len)
{
    const unsigned char *p = bytes;
    printf("metal-sim-server blob seq=%llu messageType=%llu tag=%s bytes=%zu",
           (unsigned long long)seq, (unsigned long long)msg_type, tag, len);
    if (p && len) print_hex_prefix("head", p, len, 32);
    if (!cfg_dump_dir) {
        printf("\n");
        fflush(0);
        return;
    }
    char safe_tag[128];
    sanitize_name(tag, safe_tag, sizeof(safe_tag));
    char path[1024];
    int path_len = snprintf(path, sizeof(path), "%s/msg-%06llu-t%llu-%s.bin",
                            cfg_dump_dir, (unsigned long long)seq,
                            (unsigned long long)msg_type, safe_tag);
    if (path_len < 0 || (size_t)path_len >= sizeof(path)) {
        printf(" dump_error=path_too_long\n");
        fflush(0);
        return;
    }
    int fd = open(path, DARWIN_O_WRONLY | DARWIN_O_CREAT | DARWIN_O_TRUNC, 0644);
    if (fd < 0) {
        printf(" dump_error=open_errno_%d path=%s\n", *__error(), path);
        fflush(0);
        return;
    }
    size_t off = 0;
    int write_err = 0;
    while (off < len) {
        long n = write(fd, p + off, len - off);
        if (n < 0) {
            if (*__error() == DARWIN_EINTR) continue;
            write_err = *__error();
            break;
        }
        if (n == 0) {
            write_err = 5;
            break;
        }
        off += (size_t)n;
    }
    close(fd);
    printf(" dump_path=%s written=%zu write_err=%d\n", path, off, write_err);
    fflush(0);
}

static void inspect_shmem(uint64_t seq, uint64_t msg_type, const char *key, xpc_object_t obj)
{
    void *addr = 0;
    *__error() = 0;
    uint32_t port = _xpc_shmem_get_mach_port(obj);
    size_t declared_len = xpc_shmem_get_length(obj);
    size_t mapped = xpc_shmem_map(obj, &addr);
    int err = mapped ? 0 : *__error();
    printf("metal-sim-server shmem seq=%llu key=%s port=%u declared_len=%zu mapped_bytes=%zu addr=%p errno=%d",
           (unsigned long long)seq, key, port, declared_len, mapped, addr, err);
    if (addr && mapped) {
        print_hex_prefix("head", (const unsigned char *)addr, mapped, 32);
        printf("\n");
        fflush(0);
        if (cfg_dump_dir) {
            char tag[128];
            snprintf(tag, sizeof(tag), "shmem-%s", key);
            dump_blob(seq, msg_type, tag, addr, mapped < 65536u ? mapped : 65536u);
        }
        munmap(addr, mapped);
    } else {
        printf("\n");
        fflush(0);
    }
}

static void inspect_request_fields(uint64_t seq, uint64_t msg_type, xpc_object_t request)
{
    xpc_dictionary_apply(request, ^bool(const char *key, xpc_object_t val) {
        const void *type = xpc_get_type(val);
        if (type == &_xpc_type_uint64) {
            printf("metal-sim-server field seq=%llu key=%s type=uint64 val=%llu (0x%llx)\n",
                   (unsigned long long)seq, key,
                   (unsigned long long)xpc_uint64_get_value(val),
                   (unsigned long long)xpc_uint64_get_value(val));
        } else if (type == &_xpc_type_int64) {
            printf("metal-sim-server field seq=%llu key=%s type=int64 val=%lld\n",
                   (unsigned long long)seq, key,
                   (long long)xpc_int64_get_value(val));
        } else if (type == &_xpc_type_bool) {
            printf("metal-sim-server field seq=%llu key=%s type=bool val=%d\n",
                   (unsigned long long)seq, key, xpc_bool_get_value(val) ? 1 : 0);
        } else if (type == &_xpc_type_string) {
            printf("metal-sim-server field seq=%llu key=%s type=string val=\"%s\"\n",
                   (unsigned long long)seq, key, xpc_string_get_string_ptr(val));
        } else if (type == &_xpc_type_data) {
            size_t len = xpc_data_get_length(val);
            const void *ptr = xpc_data_get_bytes_ptr(val);
            printf("metal-sim-server field seq=%llu key=%s type=data len=%zu\n",
                   (unsigned long long)seq, key, len);
            dump_blob(seq, msg_type, key, ptr, len);
        } else if (type == &_xpc_type_array) {
            size_t count = xpc_array_get_count(val);
            printf("metal-sim-server field seq=%llu key=%s type=array count=%zu\n",
                   (unsigned long long)seq, key, count);
            for (size_t i = 0; i < count; ++i) {
                xpc_object_t elem = xpc_array_get_value(val, i);
                if (elem && xpc_get_type(elem) == &_xpc_type_data) {
                    char tag[64];
                    snprintf(tag, sizeof(tag), "%s-%zu", key, i);
                    dump_blob(seq, msg_type, tag,
                              xpc_data_get_bytes_ptr(elem),
                              xpc_data_get_length(elem));
                } else {
                    char *desc = elem ? xpc_copy_description(elem) : 0;
                    printf("metal-sim-server array_elem seq=%llu key=%s idx=%zu desc=%s\n",
                           (unsigned long long)seq, key, i, desc ? desc : "<null>");
                    if (desc) free(desc);
                }
            }
        } else if (type == &_xpc_type_shmem) {
            printf("metal-sim-server field seq=%llu key=%s type=shmem\n",
                   (unsigned long long)seq, key);
            inspect_shmem(seq, msg_type, key, val);
        } else if (type == &_xpc_type_dictionary) {
            char *desc = xpc_copy_description(val);
            printf("metal-sim-server field seq=%llu key=%s type=dictionary desc=%s\n",
                   (unsigned long long)seq, key, desc ? desc : "<null>");
            if (desc) free(desc);
            if (xpc_dictionary_get_value(val, "XsimPOSIXSharedMemory")) {
                inspect_shmem(seq, msg_type, key, val);
            }
        } else {
            char *desc = xpc_copy_description(val);
            printf("metal-sim-server field seq=%llu key=%s type=%p desc=%s\n",
                   (unsigned long long)seq, key, type, desc ? desc : "<null>");
            if (desc) free(desc);
        }
        fflush(0);
        return true;
    });
}

static void handle_peer_event(struct Peer *peer, xpc_object_t event)
{
    uint64_t seq = ++next_message_seq;
    const void *type = event ? xpc_get_type(event) : 0;
    if (type != &_xpc_type_dictionary) {
        char *desc = event ? xpc_copy_description(event) : 0;
        printf("metal-sim-server peer_event seq=%llu peer=%llu type=%p desc=%s\n",
               (unsigned long long)seq, (unsigned long long)peer->id, type,
               desc ? desc : "<null>");
        fflush(0);
        if (desc) free(desc);
        return;
    }

    int has_msg_type = xpc_dictionary_get_value(event, "messageType") != 0;
    uint64_t msg_type = xpc_dictionary_get_uint64(event, "messageType");
    uint64_t conn_type = xpc_dictionary_get_uint64(event, "connectionType");
    uint64_t in_pref = xpc_dictionary_get_uint64(event, "processRef");
    uint64_t in_ver = xpc_dictionary_get_uint64(event, "version");

    printf("metal-sim-server recv seq=%llu peer=%llu client_pid=%d has_messageType=%d messageType=%llu connectionType=%llu in_processRef=%llu in_version=%llu\n",
           (unsigned long long)seq, (unsigned long long)peer->id,
           xpc_connection_get_pid(peer->connection),
           has_msg_type, (unsigned long long)msg_type,
           (unsigned long long)conn_type, (unsigned long long)in_pref,
           (unsigned long long)in_ver);
    fflush(0);

    inspect_request_fields(seq, msg_type, event);

    xpc_object_t reply = xpc_dictionary_create_reply(event);
    if (!reply) {
        printf("metal-sim-server no_reply_port seq=%llu messageType=%llu\n",
               (unsigned long long)seq, (unsigned long long)msg_type);
        fflush(0);
        return;
    }

    if (has_msg_type && msg_type == 0) {
        if (conn_type == 0) {
            uint64_t pref = ++next_process_ref;
            uint64_t reg_id = 0x100000001ULL;
            peer->process_ref = pref;
            peer->connection_type = 0;
            xpc_dictionary_set_uint64(reply, "processRef", pref);
            xpc_dictionary_set_uint64(reply, "version", cfg_version);
            xpc_dictionary_set_uint64(reply, "registryID", reg_id);
            xpc_dictionary_set_uint64(reply, "hostFeatureProfile", cfg_feature_profile);
            printf("metal-sim-server reply seq=%llu handshake connType=0 processRef=%llu version=%llu registryID=0x%llx hostFeatureProfile=%llu\n",
                   (unsigned long long)seq, (unsigned long long)pref,
                   (unsigned long long)cfg_version, (unsigned long long)reg_id,
                   (unsigned long long)cfg_feature_profile);
        } else if (conn_type == 1 || conn_type == 2) {
            peer->process_ref = in_pref;
            peer->connection_type = conn_type;
            xpc_dictionary_set_uint64(reply, "error", 0);
            printf("metal-sim-server reply seq=%llu handshake connType=%llu processRef=%llu error=0\n",
                   (unsigned long long)seq, (unsigned long long)conn_type,
                   (unsigned long long)in_pref);
        } else {
            xpc_dictionary_set_uint64(reply, "error", 1);
            printf("metal-sim-server reply seq=%llu handshake unknown_connType=%llu error=1\n",
                   (unsigned long long)seq, (unsigned long long)conn_type);
        }
    } else {
        /* Truthful minimal reply: never set fatalError, never fake GPU execution results. */
        if (has_msg_type && (msg_type == 1 || msg_type == 7 || msg_type == 10 ||
                             msg_type == 12 || msg_type == 13 || msg_type == 15)) {
            xpc_dictionary_set_string(reply, "error", "Unsupported in Step 2 trace server");
            printf("metal-sim-server reply seq=%llu messageType=%llu unsupported_error_set=1\n",
                   (unsigned long long)seq, (unsigned long long)msg_type);
        } else {
            printf("metal-sim-server reply seq=%llu messageType=%llu minimal_empty_reply=1\n",
                   (unsigned long long)seq, (unsigned long long)msg_type);
        }
    }
    fflush(0);
    xpc_connection_send_message(peer->connection, reply);
    xpc_release(reply);
}

static void usage(void)
{
    printf("Usage: metal-sim-server [--service NAME] [--version N] [--feature-profile N] [--dump-dir DIR]\n");
    fflush(0);
}

int main(int argc, char **argv)
{
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--service") && i + 1 < argc) {
            cfg_service = argv[++i];
        } else if (!strcmp(argv[i], "--version") && i + 1 < argc) {
            if (parse_u64(argv[++i], &cfg_version)) { usage(); return 2; }
        } else if (!strcmp(argv[i], "--feature-profile") && i + 1 < argc) {
            if (parse_u64(argv[++i], &cfg_feature_profile)) { usage(); return 2; }
        } else if (!strcmp(argv[i], "--dump-dir") && i + 1 < argc) {
            cfg_dump_dir = argv[++i];
        } else {
            usage();
            return 2;
        }
    }

    if (cfg_dump_dir) {
        if (mkdir(cfg_dump_dir, 0755) && *__error() != DARWIN_EEXIST) {
            printf("metal-sim-server mkdir_failed dir=%s errno=%d\n",
                   cfg_dump_dir, *__error());
            fflush(0);
            return 3;
        }
    }

    dispatch_queue_t queue = dispatch_queue_create("org.xsim.metal.simulator", 0);
    xpc_connection_t listener = xpc_connection_create(0, queue);
    if (!listener) {
        printf("metal-sim-server xpc_connection_create failed\n");
        fflush(0);
        return 3;
    }
    xpc_object_t endpoint = xpc_endpoint_create(listener);
    if (!endpoint) {
        printf("metal-sim-server xpc_endpoint_create failed\n");
        fflush(0);
        return 3;
    }
    uint32_t port = xpc_endpoint_copy_listener_port_4sim(endpoint);
    uint32_t reg_ctx = 0;
    int ctx_rc = xsim_bootstrap_host_context(bootstrap_port, &reg_ctx);
    int reg_rc = ctx_rc ? ctx_rc : (port ? bootstrap_register(reg_ctx, cfg_service, port) : 4);
    uint32_t verify_port = 0;
    int verify_rc = (!reg_rc && reg_ctx) ? xsim_bootstrap_legacy_lookup(reg_ctx, cfg_service, &verify_port) : -1;
    printf("metal-sim-server registration pid=%d uid=%u euid=%u service=%s bootstrap_port=%u context=%u context_rc=%d listener_port=%u register_rc=%d self_lookup_rc=%d self_lookup_port=%u\n",
           getpid(), getuid(), geteuid(), cfg_service, bootstrap_port,
           reg_ctx, ctx_rc, port, reg_rc, verify_rc, verify_port);
    fflush(0);
    if (verify_port) mach_port_deallocate(mach_task_self_, verify_port);
    if (reg_ctx) mach_port_deallocate(mach_task_self_, reg_ctx);
    if (port) mach_port_deallocate(mach_task_self_, port);
    xpc_release(endpoint);
    if (reg_rc) return 4;

    xpc_connection_set_event_handler(listener, ^(xpc_object_t obj) {
        const void *type = obj ? xpc_get_type(obj) : 0;
        if (type != &_xpc_type_connection) {
            char *desc = obj ? xpc_copy_description(obj) : 0;
            printf("metal-sim-server listener_event type=%p desc=%s\n",
                   type, desc ? desc : "<null>");
            fflush(0);
            if (desc) free(desc);
            return;
        }
        struct Peer *peer = calloc(1, sizeof(*peer));
        if (!peer) {
            xpc_connection_cancel(obj);
            return;
        }
        peer->id = ++next_peer_id;
        peer->connection = obj;
        printf("metal-sim-server peer_connected peer=%llu client_pid=%d\n",
               (unsigned long long)peer->id, xpc_connection_get_pid(obj));
        fflush(0);
        xpc_connection_set_context(obj, peer);
        xpc_connection_set_finalizer_f(obj, free);
        xpc_connection_set_target_queue(obj, queue);
        xpc_connection_set_event_handler(obj, ^(xpc_object_t event) {
            handle_peer_event(peer, event);
        });
        xpc_connection_activate(obj);
    });
    xpc_connection_activate(listener);

    printf("metal-sim-server ready service=%s\n", cfg_service);
    fflush(0);
    dispatch_main();
}
