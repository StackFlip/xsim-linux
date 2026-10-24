/* Original CA transaction/synchronization component. The local context owns
 * Apple's render context; no adapter generates a synchronization reply. */
#include "apple_image.h"
#include "bootstrap_legacy.h"
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern char *getenv(const char *);
extern int printf(const char *, ...), fflush(void *), usleep(unsigned);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *), mach_port_deallocate(uint32_t, uint32_t);
extern void *objc_autoreleasePoolPush(void), *sel_registerName(const char *), *objc_msgSend(void *, void *, ...);
extern void objc_autoreleasePoolPop(void *);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long, const void *, const void *);
extern const void *CFStringCreateWithCString(const void *, const char *, unsigned);
extern const void *CFNumberCreate(const void *, int, const void *);
extern long CFArrayGetCount(const void *);
extern const void *CFArrayGetValueAtIndex(const void *, long);
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *kCFBooleanTrue;
extern void CFRelease(const void *);
extern uint64_t mach_absolute_time(void);
extern int mach_timebase_info(void *);
struct Rect { double x, y, width, height; };
static unsigned draws;
static _Atomic unsigned diagnostic_blue;
static void (*fill_color)(void *, double, double, double, double);
static void (*fill_rect)(void *, struct Rect);
static void *(*render_context_by_id)(uint32_t);
static uint32_t (*render_context_id)(void *);
static void (*render_context_lock)(void *), (*render_context_unlock)(void *), (*render_release)(void *);

static int original_symbol_matches(const void *symbol, const void *image_symbol, uintptr_t vm)
{
    struct xsim_dl_info symbol_info = {0}, image_info = {0};
    return symbol && dladdr(symbol, &symbol_info) && dladdr(image_symbol, &image_info) &&
           symbol_info.base == image_info.base && (uintptr_t)symbol - (uintptr_t)image_info.base == vm;
}

static int remote_render_snapshot(void *context, unsigned round)
{
    unsigned (*get_unsigned)(void *, void *) = (void *)objc_msgSend;
    unsigned context_id = get_unsigned(context, sel_registerName("contextId"));
    void *render = context_id ? render_context_by_id(context_id) : 0;
    printf("ca_sync_probe round=%u original_remote_lookup_id=%u render_context=%p\n",
           round, context_id, render); fflush(0);
    if (!render) return 0;
    unsigned actual_id = render_context_id(render);
    if (actual_id != context_id) { render_release(render); return 0; }
    render_context_lock(render);
    const unsigned char *bytes = render;
    unsigned flags = *(const volatile uint32_t *)(bytes + 0x0c);
    unsigned display_id = *(const volatile uint32_t *)(bytes + 0x27c);
    render_context_unlock(render);
    printf("ca_sync_probe round=%u original_remote_render_id=%u flags=0x%x creation_mask=0x%x backend_display_id=%u\n",
           round, actual_id, flags, flags & 0x4200, display_id); fflush(0);
    /* ContextById retains its lookup result. Release the observation reference,
     * never schedule destruction of the original server's context. */
    render_release(render);
    return 1;
}

static int borrowed_endpoint_snapshot(uint32_t port, const char *phase)
{
    /* No right is inserted or consumed by either libSystem query. */
    int (*get_type)(uint32_t, uint32_t, uint32_t *) = dlsym((void *)(intptr_t)-2, "mach_port_type");
    int (*get_refs)(uint32_t, uint32_t, uint32_t, uint32_t *) = dlsym((void *)(intptr_t)-2, "mach_port_get_refs");
    if (!get_type || !get_refs || !port) {
        printf("ca_sync_probe borrowed_endpoint_%s query_symbols_present=%u port=%u\n",
               phase, get_type && get_refs, port); fflush(0);
        return 0;
    }
    uint32_t type = 0, send_refs = 0, receive_refs = 0;
    int type_result = get_type(mach_task_self_, port, &type);
    int send_result = get_refs(mach_task_self_, port, 0, &send_refs);
    int receive_result = get_refs(mach_task_self_, port, 1, &receive_refs);
    printf("ca_sync_probe borrowed_endpoint_%s port=%u type_result=%d type=0x%x send_result=%d send_refs=%u receive_result=%d receive_refs=%u\n",
           phase, port, type_result, type, send_result, send_refs, receive_result, receive_refs); fflush(0);
    return !type_result && !send_result && !receive_result &&
           (type & 0x30000) == 0x30000 && send_refs && receive_refs == 1;
}

static void draw_layer(void *self, void *selector, void *layer, void *context)
{
    (void)self; (void)selector; (void)layer;
    unsigned blue = __c11_atomic_load(&diagnostic_blue, __ATOMIC_ACQUIRE);
    fill_color(context, blue ? 0 : 1, 0, blue ? 1 : 0, 1);
    fill_rect(context, (struct Rect){0, 0, 16, 16});
    ++draws;
    printf("ca_sync_probe original_draw_callback=%u context=%p\n", draws, context); fflush(0);
    printf("ca_sync_probe diagnostic_draw_color=%s application_screen=0\n", blue ? "blue" : "red"); fflush(0);
}

static double seconds_since(uint64_t start)
{
    struct { uint32_t numerator, denominator; } scale;
    if (mach_timebase_info(&scale) || !scale.denominator) return -1;
    return (double)(mach_absolute_time() - start) * scale.numerator / scale.denominator / 1e9;
}

static void print_string(const char *label, const void *string)
{
    unsigned char (*get)(const void *, char *, long, unsigned) =
        dlsym((void *)(intptr_t)-2, "CFStringGetCString");
    char text[128] = "(nil)";
    if (string && (!get || !get(string, text, sizeof(text), 0x08000100))) text[0] = '?', text[1] = 0;
    printf(" %s=%s", label, text);
}

/* Opt-in XSIM_CA_CLIENT_DISPLAY_QUERY=1: the original client display query
 * SpringBoard's -[SpringBoard startupInterfaceOrientation] makes. With
 * CA_FORCE_LOCAL_SERVER set, QuartzCore's CARenderServerGetServerPort(0)
 * returns this process's render server port, so +[CADisplay displays] sends
 * the original _CASGetDisplays message to the original server thread. */
static int client_display_query(void *ca, const void *server_displays)
{
    void *display_class = dlsym(ca, "OBJC_CLASS_$_CADisplay");
    if (!display_class) return 9;
    const char *force = getenv("CA_FORCE_LOCAL_SERVER");
    printf("ca_sync_probe client_query_begin=1 force_local_server=%s\n", force ? force : "(unset)");
    uint32_t (*get_port)(void) = dlsym(ca, "CARenderServerGetPort");
    uint32_t local_port = get_port ? get_port() : 0;
    printf("ca_sync_probe local_render_server_port=%u endpoint_query_ok=%u\n",
           local_port, borrowed_endpoint_snapshot(local_port, "display_query"));
    for (long i = 0; i < CFArrayGetCount(server_displays); ++i) {
        void *display = (void *)CFArrayGetValueAtIndex(server_displays, i);
        printf("ca_sync_probe server_display index=%ld", i);
        print_string("name", objc_msgSend(display, sel_registerName("name")));
        print_string("device_name", objc_msgSend(display, sel_registerName("deviceName")));
        printf("\n");
    }
    fflush(0);
    const char *hold = getenv("XSIM_CA_CLIENT_QUERY_HOLD");
    if (hold && hold[0] == '1' && !hold[1]) {
        printf("ca_sync_probe client_query_hold_begin=1 requested_seconds=20\n"); fflush(0);
        for (unsigned i = 0; i < 200; ++i) usleep(100000);
        printf("ca_sync_probe client_query_hold_end=1\n"); fflush(0);
    }
    const void *displays = objc_msgSend(display_class, sel_registerName("displays"));
    long count = displays ? CFArrayGetCount(displays) : -1;
    printf("ca_sync_probe client_displays object=%p count=%ld\n", displays, count);
    unsigned (*send_unsigned)(void *, void *) = (void *)objc_msgSend;
    for (long i = 0; i < count; ++i) {
        void *display = (void *)CFArrayGetValueAtIndex(displays, i);
        printf("ca_sync_probe client_display index=%ld object=%p display_id=%u", i, display,
               send_unsigned(display, sel_registerName("displayId")));
        print_string("name", objc_msgSend(display, sel_registerName("name")));
        print_string("device_name", objc_msgSend(display, sel_registerName("deviceName")));
        printf("\n");
    }
    void *main_display = objc_msgSend(display_class, sel_registerName("mainDisplay"));
    printf("ca_sync_probe client_main_display object=%p", main_display);
    if (main_display) print_string("name", objc_msgSend(main_display, sel_registerName("name")));
    printf("\n"); fflush(0);
    return main_display ? 0 : 10;
}

static int context_layout_matches(const void *server_class)
{
    struct xsim_dl_info info = {0};
    if (!xsim_apple_image_uuid(server_class, "cfc8fddc7c8a337e85119c201e360279") ||
        !dladdr(server_class, &info)) return 0;
    /* Original contextImpl getter, local Render::Context pointer store,
     * initial flags, creation-admission predicate and display-ID access.
     * Fail before object-layout reads if any instruction has changed. */
    static const struct { uint32_t offset, count; unsigned char bytes[13]; } checks[] = {
        {0x2f1be9, 4, {0x48,0x8b,0x47,0x08}},
        {0x2ef87e, 4, {0x4d,0x89,0x77,0x68}},
        {0x0c50a9, 7, {0xc7,0x47,0x0c,0x0a,0,0,0}},
        {0x285387, 13, {0xb8,0,0x42,0,0,0x23,0x47,0x0c,0x3d,0,0x40,0,0}},
        {0x0c6240, 6, {0x39,0xb7,0x7c,0x02,0,0}}
    };
    const unsigned char *base = info.base;
    for (unsigned i = 0; i < sizeof(checks) / sizeof(checks[0]); ++i)
        for (unsigned j = 0; j < checks[i].count; ++j)
            if (base[checks[i].offset + j] != checks[i].bytes[j]) return 0;
    return 1;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    printf("ca_sync_probe original_library_component=1 simulator_acceptance=0\n"); fflush(0);
    void *pool = objc_autoreleasePoolPush();
    int (*use_xpc)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    int (*use_parent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    void *sfb = dlopen(argv[1], 2);
    void *ca = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", 2);
    void *cg = dlopen("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", 2);
    void *server_class = ca ? dlsym(ca, "OBJC_CLASS_$_CAWindowServer") : 0;
    if (!use_xpc || !use_parent || use_xpc("/usr/lib/system/libxpc.dylib") || !sfb || !cg ||
        !xsim_apple_image_uuid(server_class, "cfc8fddc7c8a337e85119c201e360279") ||
        !xsim_apple_image_uuid(dlsym(cg, "CGContextFillRect"), "da0e11a09ab03e0c9f9ae6170ff121fc") ||
        !xsim_apple_image_uuid(dlsym(sfb, "SFBConnectionCreate"), "2558e10ed0373bedabcdf81a7285e6c9")) return 3;
    uint32_t bootstrap = 0, port = 0;
    if (task_get_special_port(mach_task_self_, 4, &bootstrap) || !bootstrap || use_parent(bootstrap)) return 4;
    int lookup = xsim_bootstrap_legacy_lookup(bootstrap, "com.apple.CoreSimulator.SimFramebufferServer", &port);
    mach_port_deallocate(mach_task_self_, bootstrap);
    printf("ca_sync_probe host_sfb_lookup=%d port=%u\n", lookup, port); fflush(0);
    if (lookup || !port) return 4;
    void (*set_server)(uint32_t) = dlsym(sfb, "_SFBSetServerPort");
    void (*stop)(void) = dlsym(ca, "CARenderServerShutdown");
    void *(*allocate_class)(void *, const char *, size_t) = dlsym((void *)(intptr_t)-2, "objc_allocateClassPair");
    void (*register_class)(void *) = dlsym((void *)(intptr_t)-2, "objc_registerClassPair");
    unsigned char (*add_method)(void *, void *, void *, const char *) = dlsym((void *)(intptr_t)-2, "class_addMethod");
    void *(*get_class)(const char *) = dlsym((void *)(intptr_t)-2, "objc_getClass");
    fill_color = dlsym(cg, "CGContextSetRGBFillColor");
    fill_rect = dlsym(cg, "CGContextFillRect");
    if (!set_server || !stop || !allocate_class || !register_class || !add_method || !get_class || !fill_color || !fill_rect) return 5;
    set_server(port); mach_port_deallocate(mach_task_self_, port);
    const void *key = CFStringCreateWithCString(0, "local", 0x08000100);
    const void *options = CFDictionaryCreate(0, &key, &kCFBooleanTrue, 1,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    printf("ca_sync_probe original_window_server_begin=1\n"); fflush(0);
    void *server = objc_msgSend(server_class, sel_registerName("serverWithOptions:"), options);
    CFRelease(options); CFRelease(key);
    unsigned char (*send_bool)(void *, void *) = (void *)objc_msgSend;
    unsigned char detected = send_bool(server, sel_registerName("_detectSimDisplays"));
    printf("ca_sync_probe original_window_server=%p detected=%u\n", server, detected); fflush(0);
    if (!server || !detected) { stop(); return 6; }
    const char *client_query = getenv("XSIM_CA_CLIENT_DISPLAY_QUERY");
    if (client_query && client_query[0] == '1' && !client_query[1]) {
        const void *server_displays = objc_msgSend(server, sel_registerName("displays"));
        int result = server_displays ? client_display_query(ca, server_displays) : 9;
        stop();
        printf("ca_sync_probe client_query_end=1 result=%d\n", result); fflush(0);
        return result;
    }
    void *context_class = dlsym(ca, "OBJC_CLASS_$_CAContext");
    void *transaction = dlsym(ca, "OBJC_CLASS_$_CATransaction");
    void *layer_class = dlsym(ca, "OBJC_CLASS_$_CALayer");
    if (!context_class || !transaction || !layer_class) { stop(); return 7; }
    unsigned (*send_unsigned)(void *, void *) = (void *)objc_msgSend;
    const void *displays = objc_msgSend(server, sel_registerName("displays"));
    if (!displays || CFArrayGetCount(displays) != 1) { stop(); return 8; }
    void *display = (void *)CFArrayGetValueAtIndex(displays, 0);
    void *(*object_class)(void *) = dlsym((void *)(intptr_t)-2, "object_getClass");
    void *(*instance_method)(void *, void *) = dlsym((void *)(intptr_t)-2, "class_getInstanceMethod");
    const char *(*method_type)(void *) = dlsym((void *)(intptr_t)-2, "method_getTypeEncoding");
    if (!object_class || !instance_method || !method_type) { stop(); return 8; }
    const char *render_type = method_type(instance_method(object_class(display), sel_registerName("renderForTime:")));
    const char *explicit_render = getenv("XSIM_CA_EXPLICIT_RENDER");
    const char *order_above = getenv("XSIM_CA_ORDER_ABOVE");
    const char *remote_option = getenv("XSIM_CA_REMOTE_CONTEXT");
    unsigned remote_context = remote_option && remote_option[0] == '1';
    printf("ca_sync_probe display_enabled=%u disabled=%u disables_updates=%u render_method_type=%s explicit_render=%u\n",
           send_bool(display, sel_registerName("enabled")), send_bool(display, sel_registerName("disabled")),
           send_bool(display, sel_registerName("disablesUpdates")), render_type ? render_type : "missing",
           explicit_render && explicit_render[0] == '1'); fflush(0);
    uint32_t display_id = send_unsigned(display, sel_registerName("displayId"));
    /* Bounded opt-in window before any client context exists. The original
     * server and display stay alive; nothing is drawn, committed or sent. */
    const char *pre_context_hold = getenv("XSIM_CA_PRE_CONTEXT_HOLD");
    if (pre_context_hold && pre_context_hold[0] == '1' && !pre_context_hold[1]) {
        uint64_t hold_start = mach_absolute_time();
        printf("ca_sync_probe original_pre_context_hold_begin=1 requested_seconds=20 client_contexts=0\n"); fflush(0);
        int hold_result = 0;
        for (unsigned i = 0; i < 200 && !hold_result; ++i) hold_result = usleep(100000);
        printf("ca_sync_probe original_pre_context_hold_end=1 seconds=%.9g sleep_result=%d display_enabled=%u\n",
               seconds_since(hold_start), hold_result, send_bool(display, sel_registerName("enabled"))); fflush(0);
    }
    const void **displayable_key = dlsym(ca, "kCAContextDisplayable");
    const void **display_id_key = dlsym(ca, "kCAContextDisplayId");
    if (!displayable_key || !display_id_key) { stop(); return 8; }
    const void *number = CFNumberCreate(0, 3, &display_id);
    const void *keys[3] = {*displayable_key, *display_id_key, 0};
    const void *values[3] = {kCFBooleanTrue, number, 0};
    const void *port_number = 0;
    uint32_t borrowed_server_port = 0;
    if (remote_context) {
        uint32_t (*get_port)(void) = dlsym(ca, "CARenderServerGetPort");
        const void **port_key = dlsym(ca, "kCAContextPortNumber");
        void *(*class_method)(void *, void *) = dlsym((void *)(intptr_t)-2, "class_getClassMethod");
        void *method = class_method ? class_method(context_class, sel_registerName("remoteContextWithOptions:")) : 0;
        const char *type = method ? method_type(method) : 0;
        const char expected[] = "@24@0:8@16";
        unsigned i = 0;
        while (type && type[i] == expected[i] && expected[i]) ++i;
        render_context_by_id = dlsym(ca, "CARenderContextById");
        render_context_id = dlsym(ca, "CARenderContextGetId");
        render_context_lock = dlsym(ca, "CARenderContextLock");
        render_context_unlock = dlsym(ca, "CARenderContextUnlock");
        render_release = dlsym(ca, "CARenderRelease");
        if (!type || type[i] != expected[i] ||
            !original_symbol_matches(port_key, server_class, 0x39fb48) ||
            !original_symbol_matches(get_port, server_class, 0x17183c) ||
            !original_symbol_matches(render_context_by_id, server_class, 0x0bd871) ||
            !original_symbol_matches(render_context_id, server_class, 0x0bd885) ||
            !original_symbol_matches(render_context_lock, server_class, 0x0bd90f) ||
            !original_symbol_matches(render_context_unlock, server_class, 0x0bd91d) ||
            !original_symbol_matches(render_release, server_class, 0x0bd7c4)) { stop(); return 15; }
        borrowed_server_port = get_port();
        if (!borrowed_endpoint_snapshot(borrowed_server_port, "before")) { stop(); return 15; }
        printf("ca_sync_probe original_remote_factory_type=%s borrowed_endpoint_owned_by_original_server=1\n", type); fflush(0);
        port_number = CFNumberCreate(0, 3, &borrowed_server_port);
        keys[2] = *port_key; values[2] = port_number;
    }
    const void *context_options = CFDictionaryCreate(0, keys, values, remote_context ? 3 : 2,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    void *context = remote_context ? objc_msgSend(context_class, sel_registerName("remoteContextWithOptions:"), context_options) :
        objc_msgSend(server_class, sel_registerName("contextWithOptions:"), context_options);
    CFRelease(context_options); CFRelease(number);
    if (port_number) CFRelease(port_number);
    printf("ca_sync_probe %s_context=%p id=%u valid=%u\n", remote_context ? "remote" : "local", context,
           send_unsigned(context, sel_registerName("contextId")), send_bool(context, sel_registerName("valid"))); fflush(0);
    if (!context) { stop(); return 8; }
    if (!context_layout_matches(server_class)) { stop(); return 14; }
    const unsigned char *impl = objc_msgSend(context, sel_registerName("contextImpl"));
    if (!impl) { stop(); return 14; }
    const unsigned char *render_impl = *(const unsigned char *const *)(impl + 0x68);
    if ((!remote_context && !render_impl) || (remote_context && render_impl)) { stop(); return 14; }
    if (remote_context) {
        printf("ca_sync_probe context_layout_checks=5 remote_client_local_backend=%p\n", render_impl); fflush(0);
    } else {
        printf("ca_sync_probe context_layout_checks=5 local_render_context=%p flags=0x%x creation_mask=0x%x backend_display_id=%u\n",
               render_impl, *(const volatile uint32_t *)(render_impl + 0x0c),
               *(const volatile uint32_t *)(render_impl + 0x0c) & 0x4200,
               *(const volatile uint32_t *)(render_impl + 0x27c)); fflush(0);
    }
    void *delegate_class = allocate_class(get_class("NSObject"), "XsimTransactionDrawDelegate", 0);
    if (!delegate_class || !add_method(delegate_class, sel_registerName("drawLayer:inContext:"), (void *)draw_layer, "v@:@@")) return 9;
    register_class(delegate_class);
    void *delegate = objc_msgSend(objc_msgSend(delegate_class, sel_registerName("alloc")), sel_registerName("init"));
    void *layer = objc_msgSend(layer_class, sel_registerName("layer"));
    void (*set_rect)(void *, void *, struct Rect) = (void *)objc_msgSend;
    void (*set_double)(void *, void *, double) = (void *)objc_msgSend;
    objc_msgSend(transaction, sel_registerName("begin"));
    objc_msgSend(transaction, sel_registerName("setDisableActions:"), 1);
    if (order_above && order_above[0] == '1') {
        void *method = instance_method(object_class(context), sel_registerName("orderAbove:"));
        const char *type = method ? method_type(method) : 0;
        const char expected[] = "v20@0:8I16";
        unsigned i = 0;
        while (type && type[i] == expected[i] && expected[i]) ++i;
        printf("ca_sync_probe order_above_method_type=%s context_display_id=%u\n",
               type ? type : "missing", send_unsigned(context, sel_registerName("displayId"))); fflush(0);
        if (!type || type[i] != expected[i]) { stop(); return 13; }
        void (*send_order)(void *, void *, unsigned) = (void *)objc_msgSend;
        send_order(context, sel_registerName("orderAbove:"), 0);
        printf("ca_sync_probe original_context_order_above=0\n"); fflush(0);
    }
    set_rect(layer, sel_registerName("setFrame:"), (struct Rect){0, 0, 16, 16});
    set_double(layer, sel_registerName("setContentsScale:"), 1);
    objc_msgSend(layer, sel_registerName("setDelegate:"), delegate);
    objc_msgSend(context, sel_registerName("setLayer:"), layer);
    unsigned all_ready = 1, all_observed = 1;
    const char *distinct_colors = getenv("XSIM_CA_DISTINCT_COLORS");
    unsigned change_color = distinct_colors && distinct_colors[0] == '1' && !distinct_colors[1];
    for (unsigned round = 1; round <= 2; ++round) {
        /* Diagnostic drawing commands execute through the original CALayer
         * delegate and CoreGraphics. They never replace an application screen. */
        __c11_atomic_store(&diagnostic_blue, change_color && round == 2, __ATOMIC_RELEASE);
        if (round > 1) objc_msgSend(transaction, sel_registerName("begin"));
        objc_msgSend(layer, sel_registerName("setNeedsDisplay"));
        uint64_t start = mach_absolute_time();
        printf("ca_sync_probe round=%u commit_begin=1 draws=%u\n", round, draws); fflush(0);
        objc_msgSend(transaction, sel_registerName("commit"));
        objc_msgSend(transaction, sel_registerName("flush"));
        printf("ca_sync_probe round=%u flush_return=1 seconds=%.9g draws=%u commit_id=%u\n",
               round, seconds_since(start), draws, send_unsigned(context, sel_registerName("commitId"))); fflush(0);
        if (explicit_render && explicit_render[0] == '1') {
            /* Call the original display entry point, never synthesize a frame or
             * change an original object field. Check the method ABI first. */
            const char expected[] = "v24@0:8d16";
            unsigned i = 0;
            while (render_type && render_type[i] == expected[i] && expected[i]) ++i;
            if (!render_type || render_type[i] != expected[i]) { stop(); return 12; }
            double (*current_time)(void) = dlsym(ca, "CACurrentMediaTime");
            if (!current_time) { stop(); return 12; }
            printf("ca_sync_probe round=%u original_render_begin=1\n", round); fflush(0);
            set_double(display, sel_registerName("renderForTime:"), current_time());
            printf("ca_sync_probe round=%u original_render_return=1\n", round); fflush(0);
        }
        unsigned char (*wait_rendering)(void *, void *, double) = (void *)objc_msgSend;
        start = mach_absolute_time();
        /* UUID-checked read-only diagnostic counters from original
         * CA::Context::synchronize VM0x118068 and VM0x11849d. */
        printf("ca_sync_probe round=%u synchronize_begin=1 timeout=2 display_id=%u committed=%u updated=%u rendered=%u\n",
               round, display_id, *(const volatile uint32_t *)(impl + 0x80),
               *(const volatile uint32_t *)(impl + 0x84), *(const volatile uint32_t *)(impl + 0x88)); fflush(0);
        unsigned char ready = wait_rendering(context, sel_registerName("waitForRenderingWithTimeout:"), 2.0);
        printf("ca_sync_probe round=%u synchronize_return=%u seconds=%.9g draws=%u committed=%u updated=%u rendered=%u\n",
               round, ready, seconds_since(start), draws, *(const volatile uint32_t *)(impl + 0x80),
               *(const volatile uint32_t *)(impl + 0x84), *(const volatile uint32_t *)(impl + 0x88)); fflush(0);
        if (remote_context) all_observed &= remote_render_snapshot(context, round);
        else {
            printf("ca_sync_probe round=%u local_render_flags=0x%x creation_mask=0x%x backend_display_id=%u\n",
                   round, *(const volatile uint32_t *)(render_impl + 0x0c),
                   *(const volatile uint32_t *)(render_impl + 0x0c) & 0x4200,
                   *(const volatile uint32_t *)(render_impl + 0x27c)); fflush(0);
        }
        all_ready &= ready;
    }
    /* Bounded opt-in overlap for real Qt input integration. The original
     * context/server stay alive; no event, render result or callback is made. */
    const char *input_hold = getenv("XSIM_CA_INPUT_HOLD");
    if (input_hold && input_hold[0] == '1' && !input_hold[1]) {
        uint64_t hold_start = mach_absolute_time();
        printf("ca_sync_probe original_input_hold_begin=1 requested_seconds=20\n"); fflush(0);
        int hold_result = 0;
        for (unsigned i = 0; i < 200 && !hold_result; ++i) hold_result = usleep(100000);
        printf("ca_sync_probe original_input_hold_end=1 seconds=%.9g sleep_result=%d\n",
               seconds_since(hold_start), hold_result); fflush(0);
    }
    objc_msgSend(context, sel_registerName("setLayer:"), 0);
    objc_msgSend(context, sel_registerName("invalidate"));
    objc_msgSend(layer, sel_registerName("setDelegate:"), 0);
    objc_msgSend(delegate, sel_registerName("release"));
    if (remote_context) all_observed &= borrowed_endpoint_snapshot(borrowed_server_port, "after_context_invalidate");
    /* CARenderServerGetPort returns a borrowed cached right. Original server
     * shutdown owns its lifetime; this probe never deallocates that endpoint. */
    stop(); set_server(0);
    printf("ca_sync_probe original_cleanup_return=1 draws=%u\n", draws); fflush(0);
    objc_autoreleasePoolPop(pool);
    return draws < 2 ? 11 : !all_observed ? 15 : all_ready ? 0 : 10;
}
