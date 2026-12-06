/* Freestanding iOS Simulator (platform 7) Layer 2 networking verification probe. */
#include <stddef.h>
#include <stdint.h>

extern int printf(const char *, ...);
extern int snprintf(char *, size_t, const char *, ...);
extern int fflush(void *);
extern int open(const char *path, int oflag, ...);
extern int dup2(int oldfd, int newfd);
extern int close(int fd);
extern void *memset(void *, int, size_t);
extern void *memcpy(void *, const void *, size_t);
extern int strcmp(const char *, const char *);
extern int strncmp(const char *, const char *, size_t);
extern size_t strlen(const char *);
extern int *__error(void);

extern const char *inet_ntop(int af, const void *src, char *dst, uint32_t size);
extern int getaddrinfo(const char *hostname, const char *servname, const void *hints, void **res);
extern void freeaddrinfo(void *ai);
extern const char *gai_strerror(int ecode);
extern int poll(void *fds, unsigned int nfds, int timeout);

extern void *dlopen(const char *path, int mode);
extern void *dlsym(void *handle, const char *symbol);
extern int dlclose(void *handle);
extern char *dlerror(void);

enum {
    X_AF_INET = 2,
    X_AF_INET6 = 30,
    X_SOCK_STREAM = 1,
    X_POLLIN = 0x0001,
    X_RTLD_LAZY = 1,
    X_RTLD_LOCAL = 4,
    X_RTLD_NOW = 2,
    X_DNSSERVICE_FLAGS_SHARE_CONNECTION = 0x4000u,
    X_DNSSERVICE_FLAGS_MORE_COMING = 0x1u,
    X_DNSSERVICE_ERR_NO_SUCH_RECORD = -65554,
    X_CF_STRING_ENCODING_UTF8 = 0x08000100u,
    X_BLOCK_IS_GLOBAL = (1 << 28),
    X_BLOCK_HAS_SIGNATURE = (1 << 30),
};

#define X_DISPATCH_TIME_NOW 0ULL
#define X_NSEC_PER_SEC 1000000000LL

struct xsim_in_addr {
    uint32_t s_addr;
};

struct xsim_sockaddr {
    uint8_t sa_len;
    uint8_t sa_family;
    char sa_data[14];
};

struct xsim_sockaddr_in {
    uint8_t sin_len;
    uint8_t sin_family;
    uint16_t sin_port;
    struct xsim_in_addr sin_addr;
    char sin_zero[8];
};

struct xsim_sockaddr_in6 {
    uint8_t sin6_len;
    uint8_t sin6_family;
    uint16_t sin6_port;
    uint32_t sin6_flowinfo;
    uint8_t sin6_addr[16];
    uint32_t sin6_scope_id;
};

/* Verified against iOS 26.5 libsystem_info.dylib `_freeaddrinfo`. */
struct xsim_addrinfo {
    int ai_flags;
    int ai_family;
    int ai_socktype;
    int ai_protocol;
    uint32_t ai_addrlen;
    char *ai_canonname;
    struct xsim_sockaddr *ai_addr;
    struct xsim_addrinfo *ai_next;
};

struct xsim_pollfd {
    int fd;
    short events;
    short revents;
};

/* Verified against iOS 26.5 libsystem_configuration.dylib `_dns_configuration_copy`. */
#pragma pack(push, 4)
struct xsim_dns_resolver {
    char *domain;
    int32_t n_nameserver;
    struct xsim_sockaddr **nameserver;
};

struct xsim_dns_config {
    int32_t n_resolver;
    struct xsim_dns_resolver **resolver;
    int32_t n_scoped_resolver;
    struct xsim_dns_resolver **scoped_resolver;
};
#pragma pack(pop)

struct xsim_block_desc {
    unsigned long reserved;
    unsigned long size;
    const char *signature;
};

struct xsim_global_block {
    void *isa;
    int flags;
    int reserved;
    void (*invoke)(void *blk, void *data, void *resp, void *err);
    struct xsim_block_desc *desc;
};

_Static_assert(sizeof(struct xsim_sockaddr_in) == 16, "sockaddr_in size");
_Static_assert(sizeof(struct xsim_sockaddr_in6) == 28, "sockaddr_in6 size");
_Static_assert(sizeof(struct xsim_addrinfo) == 48, "Darwin addrinfo size");
_Static_assert(offsetof(struct xsim_addrinfo, ai_canonname) == 0x18, "addrinfo canonname");
_Static_assert(offsetof(struct xsim_addrinfo, ai_addr) == 0x20, "addrinfo addr");
_Static_assert(offsetof(struct xsim_addrinfo, ai_next) == 0x28, "addrinfo next");
_Static_assert(offsetof(struct xsim_dns_resolver, n_nameserver) == 8, "dns_resolver n_nameserver");
_Static_assert(offsetof(struct xsim_dns_resolver, nameserver) == 12, "dns_resolver nameserver");
_Static_assert(offsetof(struct xsim_dns_config, resolver) == 4, "dns_config resolver");

static int check_getaddrinfo(void) {
    struct xsim_addrinfo hints;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = X_AF_INET;
    hints.ai_socktype = X_SOCK_STREAM;

    struct xsim_addrinfo *res = NULL;
    int rc = getaddrinfo("apple.com", "443", &hints, (void **)&res);
    if (rc != 0 || !res) {
        printf("CHECK getaddrinfo FAIL rc=%d (%s)\n", rc, gai_strerror(rc));
        fflush(NULL);
        return 1;
    }

    char ip_buf[64] = {0};
    int count = 0;
    for (struct xsim_addrinfo *p = res; p; p = p->ai_next) {
        if (p->ai_family == X_AF_INET && p->ai_addr) {
            const struct xsim_sockaddr_in *sin = (const struct xsim_sockaddr_in *)p->ai_addr;
            if (ip_buf[0] == '\0') {
                inet_ntop(X_AF_INET, &sin->sin_addr, ip_buf, sizeof(ip_buf));
            }
            ++count;
        }
    }
    freeaddrinfo(res);

    if (count == 0 || ip_buf[0] == '\0') {
        printf("CHECK getaddrinfo FAIL no_ipv4 count=%d\n", count);
        fflush(NULL);
        return 1;
    }

    printf("CHECK getaddrinfo PASS host=apple.com ip=%s count=%d\n", ip_buf, count);
    fflush(NULL);
    return 0;
}

typedef void (*fn_dnssd_gai_cb)(
    void *sdRef,
    uint32_t flags,
    uint32_t interfaceIndex,
    int32_t errorCode,
    const char *hostname,
    const struct xsim_sockaddr *address,
    uint32_t ttl,
    void *context
);

struct dnssd_gai_ctx {
    int seen_callback;
    int done_no_more_coming;
    int v4_count;
    int v6_count;
    int32_t fatal_err;
    char first_ip[64];
};

static void on_dnssd_gai(
    void *sdRef,
    uint32_t flags,
    uint32_t interfaceIndex,
    int32_t errorCode,
    const char *hostname,
    const struct xsim_sockaddr *address,
    uint32_t ttl,
    void *context
) {
    (void)sdRef;
    (void)interfaceIndex;
    (void)hostname;
    (void)ttl;
    struct dnssd_gai_ctx *ctx = (struct dnssd_gai_ctx *)context;
    ctx->seen_callback = 1;

    if (errorCode == 0 && address) {
        char buf[64] = {0};
        if (address->sa_family == X_AF_INET) {
            const struct xsim_sockaddr_in *sin = (const struct xsim_sockaddr_in *)address;
            inet_ntop(X_AF_INET, &sin->sin_addr, buf, sizeof(buf));
            ++ctx->v4_count;
        } else if (address->sa_family == X_AF_INET6) {
            const struct xsim_sockaddr_in6 *sin6 = (const struct xsim_sockaddr_in6 *)address;
            inet_ntop(X_AF_INET6, sin6->sin6_addr, buf, sizeof(buf));
            ++ctx->v6_count;
        }
        if (ctx->first_ip[0] == '\0' && buf[0] != '\0') {
            memcpy(ctx->first_ip, buf, sizeof(ctx->first_ip));
        }
    } else if (errorCode != 0 && errorCode != X_DNSSERVICE_ERR_NO_SUCH_RECORD) {
        if (ctx->fatal_err == 0)
            ctx->fatal_err = errorCode;
    }

    if ((flags & X_DNSSERVICE_FLAGS_MORE_COMING) == 0) {
        ctx->done_no_more_coming = 1;
    }
}

static int check_dnssd_shared(void) {
    void *h = dlopen("/usr/lib/system/libsystem_dnssd.dylib", X_RTLD_LAZY);
    if (!h) {
        printf("CHECK dnssd_shared FAIL dlopen=%s\n", dlerror());
        fflush(NULL);
        return 1;
    }

    int32_t (*fn_create_conn)(void **sdRef) = dlsym(h, "DNSServiceCreateConnection");
    int32_t (*fn_getaddrinfo)(
        void **sdRef, uint32_t flags, uint32_t interfaceIndex,
        uint32_t protocol, const char *hostname, fn_dnssd_gai_cb cb, void *ctx
    ) = dlsym(h, "DNSServiceGetAddrInfo");
    int (*fn_sockfd)(void *sdRef) = dlsym(h, "DNSServiceRefSockFD");
    int32_t (*fn_process)(void *sdRef) = dlsym(h, "DNSServiceProcessResult");
    void (*fn_dealloc)(void *sdRef) = dlsym(h, "DNSServiceRefDeallocate");

    if (!fn_create_conn || !fn_getaddrinfo || !fn_sockfd || !fn_process || !fn_dealloc) {
        printf("CHECK dnssd_shared FAIL missing_syms\n");
        fflush(NULL);
        return 1;
    }

    void *conn = NULL;
    int32_t err = fn_create_conn(&conn);
    if (err != 0 || !conn) {
        printf("CHECK dnssd_shared FAIL create_conn_err=%d\n", err);
        fflush(NULL);
        return 1;
    }

    void *sub = conn;
    struct dnssd_gai_ctx ctx;
    memset(&ctx, 0, sizeof(ctx));
    err = fn_getaddrinfo(
        &sub,
        X_DNSSERVICE_FLAGS_SHARE_CONNECTION,
        0,
        0, /* dual-stack */
        "configuration.ls.apple.com",
        on_dnssd_gai,
        &ctx
    );
    if (err != 0) {
        printf("CHECK dnssd_shared FAIL getaddrinfo_err=%d\n", err);
        fn_dealloc(conn);
        fflush(NULL);
        return 1;
    }

    int fd = fn_sockfd(conn);
    if (fd < 0) {
        printf("CHECK dnssd_shared FAIL sockfd=%d\n", fd);
        fn_dealloc(sub);
        fn_dealloc(conn);
        fflush(NULL);
        return 1;
    }

    for (int iter = 0; iter < 16 && !ctx.done_no_more_coming; ++iter) {
        struct xsim_pollfd pfd;
        pfd.fd = fd;
        pfd.events = X_POLLIN;
        pfd.revents = 0;
        int prc = poll(&pfd, 1, 10000);
        if (prc <= 0) {
            break;
        }
        int32_t perr = fn_process(conn);
        if (perr != 0) {
            ctx.fatal_err = perr;
            break;
        }
    }

    fn_dealloc(sub);
    fn_dealloc(conn);

    if (ctx.fatal_err != 0 || !ctx.done_no_more_coming || (ctx.v4_count + ctx.v6_count) <= 0) {
        printf("CHECK dnssd_shared FAIL err=%d done=%d v4=%d v6=%d ip=%s\n",
               ctx.fatal_err, ctx.done_no_more_coming, ctx.v4_count, ctx.v6_count, ctx.first_ip);
        fflush(NULL);
        return 1;
    }

    printf("CHECK dnssd_shared PASS v4=%d v6=%d ip=%s done=%d\n",
           ctx.v4_count, ctx.v6_count, ctx.first_ip, ctx.done_no_more_coming);
    fflush(NULL);
    return 0;
}

static int check_sc_dynamic_store(void) {
    void *cf = dlopen("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation", X_RTLD_LAZY);
    void *sc = dlopen("/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration", X_RTLD_LAZY);
    if (!cf || !sc) {
        printf("CHECK sc_dynamic_store FAIL dlopen=%s\n", dlerror());
        fflush(NULL);
        return 1;
    }

    void *(*fn_cfstr_create)(void *alloc, const char *cstr, uint32_t enc) = dlsym(cf, "CFStringCreateWithCString");
    uint8_t (*fn_cfstr_getc)(void *str, char *buf, long bufsize, uint32_t enc) = dlsym(cf, "CFStringGetCString");
    void *(*fn_dict_get)(void *dict, const void *key) = dlsym(cf, "CFDictionaryGetValue");
    unsigned long (*fn_cf_type)(void *obj) = dlsym(cf, "CFGetTypeID");
    unsigned long (*fn_cfstr_type)(void) = dlsym(cf, "CFStringGetTypeID");
    unsigned long (*fn_cfdict_type)(void) = dlsym(cf, "CFDictionaryGetTypeID");
    void (*fn_cf_release)(void *obj) = dlsym(cf, "CFRelease");

    void *(*fn_store_create)(void *alloc, void *name, void *callout, void *ctx) = dlsym(sc, "SCDynamicStoreCreate");
    void *(*fn_copy_val)(void *store, void *key) = dlsym(sc, "SCDynamicStoreCopyValue");
    void *(*fn_copy_proxies)(void *store) = dlsym(sc, "SCDynamicStoreCopyProxies");

    if (!fn_cfstr_create || !fn_cfstr_getc || !fn_dict_get || !fn_cf_type ||
        !fn_cfstr_type || !fn_cfdict_type || !fn_cf_release ||
        !fn_store_create || !fn_copy_val || !fn_copy_proxies) {
        printf("CHECK sc_dynamic_store FAIL missing_syms\n");
        fflush(NULL);
        return 1;
    }

    void *s_name = fn_cfstr_create(NULL, "xsim-l2-probe", X_CF_STRING_ENCODING_UTF8);
    void *s_key = fn_cfstr_create(NULL, "State:/Network/Global/IPv4", X_CF_STRING_ENCODING_UTF8);
    void *s_pif = fn_cfstr_create(NULL, "PrimaryInterface", X_CF_STRING_ENCODING_UTF8);

    void *store = fn_store_create(NULL, s_name, NULL, NULL);
    if (!store) {
        printf("CHECK sc_dynamic_store FAIL store_create_null\n");
        if (s_name) fn_cf_release(s_name);
        if (s_key) fn_cf_release(s_key);
        if (s_pif) fn_cf_release(s_pif);
        fflush(NULL);
        return 1;
    }

    void *ipv4_dict = fn_copy_val(store, s_key);
    void *proxies = fn_copy_proxies(store);
    char ifname[64] = {0};
    int ok = 0;

    if (ipv4_dict && fn_cf_type(ipv4_dict) == fn_cfdict_type() && proxies) {
        void *pif_val = fn_dict_get(ipv4_dict, s_pif);
        if (pif_val && fn_cf_type(pif_val) == fn_cfstr_type()) {
            if (fn_cfstr_getc(pif_val, ifname, (long)sizeof(ifname), X_CF_STRING_ENCODING_UTF8) && ifname[0] != '\0') {
                ok = 1;
            }
        }
    }

    if (proxies) fn_cf_release(proxies);
    if (ipv4_dict) fn_cf_release(ipv4_dict);
    fn_cf_release(store);
    fn_cf_release(s_name);
    fn_cf_release(s_key);
    fn_cf_release(s_pif);

    if (!ok) {
        printf("CHECK sc_dynamic_store FAIL dict=%p proxies=%p primary=%s\n",
               ipv4_dict, proxies, ifname);
        fflush(NULL);
        return 1;
    }

    printf("CHECK sc_dynamic_store PASS primary_if=%s proxies=1\n", ifname);
    fflush(NULL);
    return 0;
}

static int check_nwi_dns_config(void) {
    void *h = dlopen("/usr/lib/system/libsystem_configuration.dylib", X_RTLD_LAZY);
    if (!h) {
        printf("CHECK nwi_dns_config FAIL dlopen=%s\n", dlerror());
        fflush(NULL);
        return 1;
    }

    struct xsim_dns_config *(*fn_dns_copy)(void) = dlsym(h, "dns_configuration_copy");
    void (*fn_dns_free)(struct xsim_dns_config *) = dlsym(h, "dns_configuration_free");
    void *(*fn_nwi_copy)(void) = dlsym(h, "nwi_state_copy");
    void (*fn_nwi_rel)(void *) = dlsym(h, "nwi_state_release");
    void *(*fn_nwi_first)(void *, int) = dlsym(h, "nwi_state_get_first_ifstate");
    const char *(*fn_nwi_ifname)(void *) = dlsym(h, "nwi_ifstate_get_ifname");

    if (!fn_dns_copy || !fn_dns_free || !fn_nwi_copy || !fn_nwi_rel || !fn_nwi_first || !fn_nwi_ifname) {
        printf("CHECK nwi_dns_config FAIL missing_syms\n");
        fflush(NULL);
        return 1;
    }

    struct xsim_dns_config *cfg = fn_dns_copy();
    void *nwi = fn_nwi_copy();
    int n_resolver = cfg ? cfg->n_resolver : -1;
    int n_ns = 0;
    if (cfg && cfg->n_resolver > 0 && cfg->resolver && cfg->resolver[0]) {
        n_ns = cfg->resolver[0]->n_nameserver;
    }

    const char *nwi_if = NULL;
    if (nwi) {
        void *ifs = fn_nwi_first(nwi, X_AF_INET);
        if (ifs) {
            nwi_if = fn_nwi_ifname(ifs);
        }
    }

    char if_copy[32] = {0};
    if (nwi_if) {
        snprintf(if_copy, sizeof(if_copy), "%s", nwi_if);
    }

    if (cfg) fn_dns_free(cfg);
    if (nwi) fn_nwi_rel(nwi);

    if (!cfg || n_resolver <= 0 || n_ns <= 0 || !nwi || if_copy[0] == '\0') {
        printf("CHECK nwi_dns_config FAIL cfg=%p n_res=%d n_ns=%d nwi=%p if=%s\n",
               (void *)cfg, n_resolver, n_ns, nwi, if_copy);
        fflush(NULL);
        return 1;
    }

    printf("CHECK nwi_dns_config PASS resolvers=%d ns0=%d nwi_if=%s\n",
           n_resolver, n_ns, if_copy);
    fflush(NULL);
    return 0;
}

struct xsim_nw_state_block {
    void *isa;
    int flags;
    int reserved;
    void (*invoke)(void *blk, int state, void *err);
    struct xsim_block_desc *desc;
};

struct nsurl_req_state {
    void *sem;
    int (*fn_sig)(void *);
    void *msg_fn;
    void *sel_statusCode;
    void *sel_respondsToSelector;
    void *sel_length;
    void *sel_code;
    void *sel_localizedDesc;
    void *sel_UTF8String;
    volatile int done;
    long status_code;
    size_t body_len;
    long err_code;
    char err_desc[192];
};

static struct nsurl_req_state g_req_states[3];

static void handle_nsurl_completion(int idx, void *data, void *resp, void *err) {
    typedef long (*fn_msg0_l)(void *, void *);
    typedef size_t (*fn_msg0_z)(void *, void *);
    typedef uint8_t (*fn_msg1_b)(void *, void *, void *);
    typedef void *(*fn_msg0_p)(void *, void *);
    typedef const char *(*fn_msg0_c)(void *, void *);

    struct nsurl_req_state *st = &g_req_states[idx];
    if (data) {
        st->body_len = ((fn_msg0_z)st->msg_fn)(data, st->sel_length);
    }
    if (resp && ((fn_msg1_b)st->msg_fn)(resp, st->sel_respondsToSelector, st->sel_statusCode)) {
        st->status_code = ((fn_msg0_l)st->msg_fn)(resp, st->sel_statusCode);
    }
    if (err) {
        st->err_code = ((fn_msg0_l)st->msg_fn)(err, st->sel_code);
        void *desc = ((fn_msg0_p)st->msg_fn)(err, st->sel_localizedDesc);
        if (desc) {
            const char *cstr = ((fn_msg0_c)st->msg_fn)(desc, st->sel_UTF8String);
            if (cstr) {
                snprintf(st->err_desc, sizeof(st->err_desc), "%s", cstr);
            }
        }
    }
    st->done = 1;
    if (st->fn_sig && st->sem) {
        st->fn_sig(st->sem);
    }
}

static void block_invoke_0(void *blk, void *data, void *resp, void *err) {
    (void)blk;
    handle_nsurl_completion(0, data, resp, err);
}

static void block_invoke_1(void *blk, void *data, void *resp, void *err) {
    (void)blk;
    handle_nsurl_completion(1, data, resp, err);
}

static void block_invoke_2(void *blk, void *data, void *resp, void *err) {
    (void)blk;
    handle_nsurl_completion(2, data, resp, err);
}

static struct xsim_block_desc g_block_desc = {
    0UL,
    sizeof(struct xsim_global_block),
    "v32@?0@\"NSData\"8@\"NSURLResponse\"16@\"NSError\"24",
};

static struct xsim_global_block g_blocks[3] = {
    {NULL, X_BLOCK_IS_GLOBAL | X_BLOCK_HAS_SIGNATURE, 0, block_invoke_0, &g_block_desc},
    {NULL, X_BLOCK_IS_GLOBAL | X_BLOCK_HAS_SIGNATURE, 0, block_invoke_1, &g_block_desc},
    {NULL, X_BLOCK_IS_GLOBAL | X_BLOCK_HAS_SIGNATURE, 0, block_invoke_2, &g_block_desc},
};

struct nw_diag_state {
    const char *tag;
    void *conn;
    void *sem;
    int (*fn_sig)(void *);
    void *(*fn_copy_path)(void *);
    int (*fn_path_status)(void *);
    int (*fn_path_unsatisfied)(void *);
    int (*fn_err_domain)(void *);
    int (*fn_err_code)(void *);
    void (*fn_nw_release)(void *);
    volatile int final_state;
};

static struct nw_diag_state g_nw_diag[3];

static void handle_nw_state(int idx, int state, void *err) {
    struct nw_diag_state *st = &g_nw_diag[idx];
    st->final_state = state;
    int path_status = -1;
    int unsatisfied = -1;
    if (st->conn && st->fn_copy_path) {
        void *path = st->fn_copy_path(st->conn);
        if (path) {
            if (st->fn_path_status) path_status = st->fn_path_status(path);
            if (st->fn_path_unsatisfied) unsatisfied = st->fn_path_unsatisfied(path);
            if (st->fn_nw_release) st->fn_nw_release(path);
        }
    }
    int err_domain = (err && st->fn_err_domain) ? st->fn_err_domain(err) : 0;
    int err_code = (err && st->fn_err_code) ? st->fn_err_code(err) : 0;
    printf("DIAG %s state=%d path_status=%d unsatisfied=%d err_domain=%d err_code=%d\n",
           st->tag ? st->tag : "-", state, path_status, unsatisfied, err_domain, err_code);
    fflush(NULL);
    if ((state == 3 || state == 4 || state == 5) && st->fn_sig && st->sem) {
        st->fn_sig(st->sem);
    }
}

static void nw_state_cb_0(void *blk, int state, void *err) {
    (void)blk;
    handle_nw_state(0, state, err);
}

static void nw_state_cb_1(void *blk, int state, void *err) {
    (void)blk;
    handle_nw_state(1, state, err);
}

static void nw_state_cb_2(void *blk, int state, void *err) {
    (void)blk;
    handle_nw_state(2, state, err);
}

static struct xsim_block_desc g_nw_block_desc = {
    0UL,
    sizeof(struct xsim_nw_state_block),
    "v20@?0i8@12",
};

static struct xsim_nw_state_block g_nw_blocks[3] = {
    {NULL, X_BLOCK_IS_GLOBAL | X_BLOCK_HAS_SIGNATURE, 0, nw_state_cb_0, &g_nw_block_desc},
    {NULL, X_BLOCK_IS_GLOBAL | X_BLOCK_HAS_SIGNATURE, 0, nw_state_cb_1, &g_nw_block_desc},
    {NULL, X_BLOCK_IS_GLOBAL | X_BLOCK_HAS_SIGNATURE, 0, nw_state_cb_2, &g_nw_block_desc},
};

static int run_nsurl_request(
    int slot,
    void *session,
    void *msg_fn,
    void *cls_nsstring,
    void *cls_nsurl,
    void *sel_stringWithUTF8,
    void *sel_URLWithString,
    void *sel_dataTaskWithURL,
    void *sel_resume,
    void *sel_statusCode,
    void *sel_responds,
    void *sel_length,
    void *sel_code,
    void *sel_localizedDesc,
    void *sel_UTF8String,
    void *global_block_isa,
    void *(*fn_sem_create)(long),
    long (*fn_sem_wait)(void *, uint64_t),
    int (*fn_sem_sig)(void *),
    uint64_t (*fn_dtime)(uint64_t, int64_t),
    const char *url,
    int timeout_sec,
    const char *diag_tag
) {
    typedef void *(*fn_msg0)(void *, void *);
    typedef void *(*fn_msg1)(void *, void *, void *);
    typedef void *(*fn_msg2)(void *, void *, void *, void *);

    g_blocks[slot].isa = global_block_isa;
    memset(&g_req_states[slot], 0, sizeof(g_req_states[slot]));
    g_req_states[slot].sem = fn_sem_create(0);
    g_req_states[slot].fn_sig = fn_sem_sig;
    g_req_states[slot].msg_fn = msg_fn;
    g_req_states[slot].sel_statusCode = sel_statusCode;
    g_req_states[slot].sel_respondsToSelector = sel_responds;
    g_req_states[slot].sel_length = sel_length;
    g_req_states[slot].sel_code = sel_code;
    g_req_states[slot].sel_localizedDesc = sel_localizedDesc;
    g_req_states[slot].sel_UTF8String = sel_UTF8String;

    void *nsstr = ((fn_msg1)msg_fn)(cls_nsstring, sel_stringWithUTF8, (void *)url);
    void *nsurl = nsstr ? ((fn_msg1)msg_fn)(cls_nsurl, sel_URLWithString, nsstr) : NULL;
    void *task = nsurl ? ((fn_msg2)msg_fn)(session, sel_dataTaskWithURL, nsurl, &g_blocks[slot]) : NULL;
    if (!task || !g_req_states[slot].sem) {
        if (diag_tag) {
            printf("DIAG %s task_create_failed nsstr=%p nsurl=%p task=%p\n",
                   diag_tag, nsstr, nsurl, task);
        } else {
            printf("HTTPS[%d] task_create_failed nsstr=%p nsurl=%p task=%p\n",
                   slot, nsstr, nsurl, task);
        }
        fflush(NULL);
        return 0;
    }
    ((fn_msg0)msg_fn)(task, sel_resume);
    long wrc = fn_sem_wait(
        g_req_states[slot].sem,
        fn_dtime(X_DISPATCH_TIME_NOW, (int64_t)timeout_sec * X_NSEC_PER_SEC)
    );
    int ok = (wrc == 0 && g_req_states[slot].done && g_req_states[slot].status_code == 200 &&
              g_req_states[slot].err_code == 0 && g_req_states[slot].body_len > 0);
    if (diag_tag) {
        printf("DIAG %s wrc=%ld done=%d status=%ld bytes=%zu err=%ld desc=%s\n",
               diag_tag, wrc, g_req_states[slot].done, g_req_states[slot].status_code,
               g_req_states[slot].body_len, g_req_states[slot].err_code,
               g_req_states[slot].err_desc[0] ? g_req_states[slot].err_desc : "-");
    } else {
        printf("HTTPS[%d] wrc=%ld done=%d status=%ld bytes=%zu err=%ld desc=%s\n",
               slot, wrc, g_req_states[slot].done, g_req_states[slot].status_code,
               g_req_states[slot].body_len, g_req_states[slot].err_code,
               g_req_states[slot].err_desc[0] ? g_req_states[slot].err_desc : "-");
    }
    fflush(NULL);
    return ok;
}

static void diag_network_layers(void) {
    void *nh = dlopen("/System/Library/Frameworks/Network.framework/Network", X_RTLD_LAZY);
    void *blks = dlopen("/usr/lib/system/libsystem_blocks.dylib", X_RTLD_LAZY);
    void *gcd = dlopen("/usr/lib/system/libdispatch.dylib", X_RTLD_LAZY);
    if (!nh || !blks || !gcd) {
        printf("DIAG nw_setup FAIL dlopen=%s\n", dlerror());
        fflush(NULL);
        return;
    }

    void *(*fn_endpoint_host)(const char *, const char *) = dlsym(nh, "nw_endpoint_create_host");
    void *(*fn_params_tcp)(void *, void *) = dlsym(nh, "nw_parameters_create_secure_tcp");
    void *(*fn_conn_create)(void *, void *) = dlsym(nh, "nw_connection_create");
    void (*fn_conn_set_q)(void *, void *) = dlsym(nh, "nw_connection_set_queue");
    void (*fn_conn_set_handler)(void *, void *) = dlsym(nh, "nw_connection_set_state_changed_handler");
    void (*fn_conn_start)(void *) = dlsym(nh, "nw_connection_start");
    void (*fn_conn_cancel)(void *) = dlsym(nh, "nw_connection_cancel");
    void *(*fn_copy_path)(void *) = dlsym(nh, "nw_connection_copy_current_path");
    int (*fn_path_status)(void *) = dlsym(nh, "nw_path_get_status");
    int (*fn_path_unsat)(void *) = dlsym(nh, "nw_path_get_unsatisfied_reason");
    int (*fn_err_domain)(void *) = dlsym(nh, "nw_error_get_error_domain");
    int (*fn_err_code)(void *) = dlsym(nh, "nw_error_get_error_code");
    void (*fn_nw_release)(void *) = dlsym(nh, "nw_release");

    void **p_default = (void **)dlsym(nh, "_nw_parameters_configure_protocol_default_configuration");
    void **p_disable = (void **)dlsym(nh, "_nw_parameters_configure_protocol_disable");
    void *global_block_isa = dlsym(blks, "_NSConcreteGlobalBlock");

    void *(*fn_q_create)(const char *, void *) = dlsym(gcd, "dispatch_queue_create");
    void *(*fn_sem_create)(long) = dlsym(gcd, "dispatch_semaphore_create");
    long (*fn_sem_wait)(void *, uint64_t) = dlsym(gcd, "dispatch_semaphore_wait");
    int (*fn_sem_sig)(void *) = dlsym(gcd, "dispatch_semaphore_signal");
    uint64_t (*fn_dtime)(uint64_t, int64_t) = dlsym(gcd, "dispatch_time");

    void *blk_default = p_default ? *p_default : NULL;
    void *blk_disable = p_disable ? *p_disable : NULL;

    if (!fn_endpoint_host || !fn_params_tcp || !fn_conn_create || !fn_conn_set_q ||
        !fn_conn_set_handler || !fn_conn_start || !fn_conn_cancel || !fn_nw_release ||
        !blk_default || !blk_disable || !global_block_isa ||
        !fn_q_create || !fn_sem_create || !fn_sem_wait || !fn_sem_sig || !fn_dtime) {
        printf("DIAG nw_setup FAIL missing_syms endp=%p params=%p conn=%p def=%p dis=%p\n",
               (void *)fn_endpoint_host, (void *)fn_params_tcp, (void *)fn_conn_create,
               blk_default, blk_disable);
        fflush(NULL);
    } else {
        void *q = fn_q_create("org.xsim.l2diag", NULL);
        struct {
            const char *tag;
            const char *host;
            const char *port;
            int use_tls;
            int timeout_sec;
        } probes[3] = {
            {"nw_tcp_ip4", "17.253.144.10", "80", 0, 6},
            {"nw_tcp_host", "captive.apple.com", "80", 0, 6},
            {"nw_tls_host", "captive.apple.com", "443", 1, 8},
        };

        for (int i = 0; i < 3; ++i) {
            void *ep = fn_endpoint_host(probes[i].host, probes[i].port);
            void *params = fn_params_tcp(probes[i].use_tls ? blk_default : blk_disable, blk_default);
            void *conn = (ep && params) ? fn_conn_create(ep, params) : NULL;
            void *sem = fn_sem_create(0);
            if (!conn || !sem || !q) {
                printf("DIAG %s create_failed ep=%p params=%p conn=%p q=%p\n",
                       probes[i].tag, ep, params, conn, q);
                fflush(NULL);
                if (conn) fn_nw_release(conn);
                if (params) fn_nw_release(params);
                if (ep) fn_nw_release(ep);
                continue;
            }
            g_nw_blocks[i].isa = global_block_isa;
            memset(&g_nw_diag[i], 0, sizeof(g_nw_diag[i]));
            g_nw_diag[i].tag = probes[i].tag;
            g_nw_diag[i].conn = conn;
            g_nw_diag[i].sem = sem;
            g_nw_diag[i].fn_sig = fn_sem_sig;
            g_nw_diag[i].fn_copy_path = fn_copy_path;
            g_nw_diag[i].fn_path_status = fn_path_status;
            g_nw_diag[i].fn_path_unsatisfied = fn_path_unsat;
            g_nw_diag[i].fn_err_domain = fn_err_domain;
            g_nw_diag[i].fn_err_code = fn_err_code;
            g_nw_diag[i].fn_nw_release = fn_nw_release;

            fn_conn_set_q(conn, q);
            fn_conn_set_handler(conn, &g_nw_blocks[i]);
            fn_conn_start(conn);

            long wrc = fn_sem_wait(
                sem,
                fn_dtime(X_DISPATCH_TIME_NOW, (int64_t)probes[i].timeout_sec * X_NSEC_PER_SEC)
            );
            printf("DIAG %s wait_rc=%ld final_state=%d\n",
                   probes[i].tag, wrc, g_nw_diag[i].final_state);
            fflush(NULL);
            fn_conn_cancel(conn);
            if (g_nw_diag[i].final_state != 5) {
                (void)fn_sem_wait(sem, fn_dtime(X_DISPATCH_TIME_NOW, 500LL * 1000000LL));
            }
            if (g_nw_diag[i].final_state == 5) {
                fn_nw_release(conn);
            }
            fn_nw_release(params);
            fn_nw_release(ep);
        }
    }

    void *objc = dlopen("/usr/lib/libobjc.A.dylib", X_RTLD_LAZY);
    void *found = dlopen("/System/Library/Frameworks/Foundation.framework/Foundation", X_RTLD_LAZY);
    if (!objc || !found || !global_block_isa || !fn_sem_create || !fn_sem_wait || !fn_sem_sig || !fn_dtime) {
        printf("DIAG http_nsurlsession FAIL dlopen\n");
        fflush(NULL);
        return;
    }
    void *(*fn_getClass)(const char *) = dlsym(objc, "objc_getClass");
    void *(*fn_sel)(const char *) = dlsym(objc, "sel_registerName");
    void *(*fn_pool_push)(void) = dlsym(objc, "objc_autoreleasePoolPush");
    void (*fn_pool_pop)(void *) = dlsym(objc, "objc_autoreleasePoolPop");
    void *msg_fn = dlsym(objc, "objc_msgSend");
    void *cls_nsurlsession = fn_getClass ? fn_getClass("NSURLSession") : NULL;
    void *cls_nsurl = fn_getClass ? fn_getClass("NSURL") : NULL;
    void *cls_nsstring = fn_getClass ? fn_getClass("NSString") : NULL;
    if (!cls_nsurlsession || !cls_nsurl || !cls_nsstring || !fn_sel || !msg_fn || !fn_pool_push || !fn_pool_pop) {
        printf("DIAG http_nsurlsession FAIL missing_classes\n");
        fflush(NULL);
        return;
    }
    typedef void *(*fn_msg0)(void *, void *);
    void *pool = fn_pool_push();
    void *session = ((fn_msg0)msg_fn)(cls_nsurlsession, fn_sel("sharedSession"));
    if (!session) {
        printf("DIAG http_nsurlsession FAIL sharedSession_null\n");
        fn_pool_pop(pool);
        fflush(NULL);
        return;
    }
    (void)run_nsurl_request(
        2,
        session,
        msg_fn,
        cls_nsstring,
        cls_nsurl,
        fn_sel("stringWithUTF8String:"),
        fn_sel("URLWithString:"),
        fn_sel("dataTaskWithURL:completionHandler:"),
        fn_sel("resume"),
        fn_sel("statusCode"),
        fn_sel("respondsToSelector:"),
        fn_sel("length"),
        fn_sel("code"),
        fn_sel("localizedDescription"),
        fn_sel("UTF8String"),
        global_block_isa,
        fn_sem_create,
        fn_sem_wait,
        fn_sem_sig,
        fn_dtime,
        "http://captive.apple.com/hotspot-detect.html",
        8,
        "http_nsurlsession"
    );
    fn_pool_pop(pool);
}

static int check_https_nsurlsession(int wait_seconds) {
    void *objc = dlopen("/usr/lib/libobjc.A.dylib", X_RTLD_LAZY);
    void *found = dlopen("/System/Library/Frameworks/Foundation.framework/Foundation", X_RTLD_LAZY);
    void *blks = dlopen("/usr/lib/system/libsystem_blocks.dylib", X_RTLD_LAZY);
    void *gcd = dlopen("/usr/lib/system/libdispatch.dylib", X_RTLD_LAZY);
    if (!objc || !found || !blks || !gcd) {
        printf("CHECK https_nsurlsession FAIL dlopen=%s\n", dlerror());
        fflush(NULL);
        return 1;
    }

    void *(*fn_getClass)(const char *) = dlsym(objc, "objc_getClass");
    void *(*fn_sel)(const char *) = dlsym(objc, "sel_registerName");
    void *(*fn_pool_push)(void) = dlsym(objc, "objc_autoreleasePoolPush");
    void (*fn_pool_pop)(void *) = dlsym(objc, "objc_autoreleasePoolPop");
    void *msg_fn = dlsym(objc, "objc_msgSend");
    void *global_block_isa = dlsym(blks, "_NSConcreteGlobalBlock");

    void *(*fn_sem_create)(long) = dlsym(gcd, "dispatch_semaphore_create");
    long (*fn_sem_wait)(void *, uint64_t) = dlsym(gcd, "dispatch_semaphore_wait");
    int (*fn_sem_sig)(void *) = dlsym(gcd, "dispatch_semaphore_signal");
    uint64_t (*fn_dtime)(uint64_t, int64_t) = dlsym(gcd, "dispatch_time");

    if (!fn_getClass || !fn_sel || !fn_pool_push || !fn_pool_pop || !msg_fn ||
        !global_block_isa || !fn_sem_create || !fn_sem_wait || !fn_sem_sig || !fn_dtime) {
        printf("CHECK https_nsurlsession FAIL missing_syms\n");
        fflush(NULL);
        return 1;
    }

    typedef void *(*fn_msg0)(void *, void *);

    void *cls_nsurlsession = fn_getClass("NSURLSession");
    void *cls_nsurl = fn_getClass("NSURL");
    void *cls_nsstring = fn_getClass("NSString");
    if (!cls_nsurlsession || !cls_nsurl || !cls_nsstring) {
        printf("CHECK https_nsurlsession FAIL missing_classes\n");
        fflush(NULL);
        return 1;
    }

    void *sel_sharedSession = fn_sel("sharedSession");
    void *sel_stringWithUTF8 = fn_sel("stringWithUTF8String:");
    void *sel_URLWithString = fn_sel("URLWithString:");
    void *sel_dataTaskWithURL = fn_sel("dataTaskWithURL:completionHandler:");
    void *sel_resume = fn_sel("resume");

    void *sel_statusCode = fn_sel("statusCode");
    void *sel_responds = fn_sel("respondsToSelector:");
    void *sel_length = fn_sel("length");
    void *sel_code = fn_sel("code");
    void *sel_localizedDesc = fn_sel("localizedDescription");
    void *sel_UTF8String = fn_sel("UTF8String");

    static const char *const urls[2] = {
        "https://captive.apple.com/hotspot-detect.html",
        "https://configuration.ls.apple.com/config/defaults?os=ios&os_version=26.5&hardware=iPhone18,5",
    };

    void *pool = fn_pool_push();
    void *session = ((fn_msg0)msg_fn)(cls_nsurlsession, sel_sharedSession);
    if (!session) {
        printf("CHECK https_nsurlsession FAIL sharedSession_null\n");
        fn_pool_pop(pool);
        fflush(NULL);
        return 1;
    }

    int all_ok = 1;
    for (int i = 0; i < 2; ++i) {
        if (!run_nsurl_request(
                i,
                session,
                msg_fn,
                cls_nsstring,
                cls_nsurl,
                sel_stringWithUTF8,
                sel_URLWithString,
                sel_dataTaskWithURL,
                sel_resume,
                sel_statusCode,
                sel_responds,
                sel_length,
                sel_code,
                sel_localizedDesc,
                sel_UTF8String,
                global_block_isa,
                fn_sem_create,
                fn_sem_wait,
                fn_sem_sig,
                fn_dtime,
                urls[i],
                wait_seconds,
                NULL
            )) {
            all_ok = 0;
        }
    }

    fn_pool_pop(pool);

    if (!all_ok) {
        printf("CHECK https_nsurlsession FAIL captive_status=%ld config_status=%ld\n",
               g_req_states[0].status_code, g_req_states[1].status_code);
        fflush(NULL);
        return 1;
    }

    printf("CHECK https_nsurlsession PASS captive_status=%ld captive_bytes=%zu config_status=%ld config_bytes=%zu\n",
           g_req_states[0].status_code, g_req_states[0].body_len,
           g_req_states[1].status_code, g_req_states[1].body_len);
    fflush(NULL);
    return 0;
}

static void redirect_fd_arg(const char *path, int target_fd) {
    if (!path || path[0] == '\0')
        return;
    /* Darwin O_WRONLY (1) | O_CREAT (0x200) | O_TRUNC (0x400) = 0x601 */
    int fd = open(path, 0x601, 0644);
    if (fd >= 0) {
        if (fd != target_fd) {
            dup2(fd, target_fd);
            close(fd);
        }
    }
}

int main(int argc, char **argv) {
    int diag_layers = 0;
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--") == 0) {
            break;
        } else if (strcmp(argv[i], "--diag-layers") == 0) {
            diag_layers = 1;
        } else if (strcmp(argv[i], "--out") == 0 && i + 1 < argc) {
            redirect_fd_arg(argv[++i], 1);
        } else if (strcmp(argv[i], "--err") == 0 && i + 1 < argc) {
            redirect_fd_arg(argv[++i], 2);
        }
    }
    int failures = 0;
    failures += check_getaddrinfo();
    failures += check_dnssd_shared();
    failures += check_sc_dynamic_store();
    failures += check_nwi_dns_config();
    if (diag_layers) {
        diag_network_layers();
    }
    failures += check_https_nsurlsession(diag_layers ? 12 : 25);
    printf("SUMMARY failures=%d\n", failures);
    fflush(NULL);
    return failures == 0 ? 0 : 1;
}
