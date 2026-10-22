/* Read the original CADisplay and CADisplayStateControl separately. This
 * unentitled framework client never supplies a state object or a reply. */
#include "display/apple_image.h"
#include "display/bootstrap_legacy.h"
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern char *getenv(const char *);
extern int printf(const char *, ...), fflush(void *), getpid(void), usleep(unsigned);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern void *objc_autoreleasePoolPush(void), *sel_registerName(const char *);
extern void *objc_msgSend(void *, void *, ...);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long,
                                    const void *, const void *);
extern const void *CFStringCreateWithCString(const void *, const char *, unsigned);
extern long CFArrayGetCount(const void *);
extern const void *CFArrayGetValueAtIndex(const void *, long);
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *kCFBooleanTrue;
extern void CFRelease(const void *);

static void print_string(const char *label, void *string)
{
    unsigned char (*get)(const void *, char *, long, unsigned) =
        dlsym((void *)(intptr_t)-2, "CFStringGetCString");
    char value[256] = "(nil)";
    if (string && (!get || !get(string, value, sizeof(value), 0x08000100)))
        value[0] = '?', value[1] = 0;
    printf(" %s=%s", label, value);
}

static int enabled(const char *name)
{
    const char *value = getenv(name);
    return value && value[0] == '1' && !value[1];
}

static int gate_shared;
static void state_shmem_request(void *ca, unsigned display_id)
{
    uint32_t (*get_server)(const char *) = dlsym(ca, "CARenderServerGetServerPort");
    uint32_t (*reply_port)(void) = dlsym((void *)(intptr_t)-2, "mach_reply_port");
    int (*message)(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t) =
        dlsym((void *)(intptr_t)-2, "mach_msg");
    void (*destroy_message)(void *) = dlsym((void *)(intptr_t)-2, "mach_msg_destroy");
    int (*destroy_port)(uint32_t, uint32_t) = dlsym((void *)(intptr_t)-2, "mach_port_destroy");
    const unsigned char *ndr = dlsym((void *)(intptr_t)-2, "NDR_record");
    if (!get_server || !reply_port || !message || !destroy_message || !destroy_port || !ndr) return;
    uint32_t server = get_server(0), reply = reply_port();
    printf("ca_state_probe shmem_request server=%u display_id=%u reply=%u id=40274 original_wire_replay=1\n",
           server, display_id, reply); fflush(0);
    if (server && reply) {
        /* Original _initWithDisplayId: at VM 0x202e57 sends this read-only
         * GetDisplayStateShmem request. Preserve its caller identity. */
        uint32_t words[64] = {19u | (21u << 8), 36, server, reply, 0, 0x9d52};
        for (unsigned i = 0; i < 8; ++i) ((unsigned char *)words)[24 + i] = ndr[i];
        words[8] = display_id;
        int result = message(words, 1u | 2u | 0x10u | 0x100u, 36, sizeof(words), reply, 5000, 0);
        printf("ca_state_probe shmem_reply mach_result=%d", result);
        if (!result) {
            unsigned count = words[1] / 4;
            if (count > 16) count = 16;
            for (unsigned i = 0; i < count; ++i) printf(" word%u=0x%x", i, words[i]);
            if(words[1]==56&&words[6]==1&&words[7]&&words[12]==6){
                int (*map)(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int)=dlsym((void *)(intptr_t)-2,"mach_vm_map");
                int (*unmap)(uint32_t,uint64_t,uint64_t)=dlsym((void *)(intptr_t)-2,"mach_vm_deallocate");
                long (*raw)(long,long,long,long,long,long,long)=dlsym((void *)(intptr_t)-2,"__linux_syscall");
                int (*scan)(const char *,const char *,...)=dlsym((void *)(intptr_t)-2,"sscanf");
                uint64_t address=0;
                int mapped=map?map(mach_task_self_,&address,6,0xfff,0x33100001,words[7],0,0,1,1,2):-1;
                printf("\nca_state_probe original_reply_map result=%d address=0x%llx length=6",mapped,(unsigned long long)address);
                if(!mapped){
                    volatile const unsigned char *bytes=(void *)(uintptr_t)address;
                    printf(" bytes=");for(unsigned i=0;i<6;i++)printf("%02x",bytes[i]);
                    long fd=raw?raw(257,-100,(long)"/proc/self/maps",0,0,0,0):-1;
                    char buffer[8192],line[1024];unsigned used=0;long got;
                    unsigned long inode=0;unsigned target_major=0,target_minor=0;int source_shared=0,reader_shared=0;
                    /* Two passes identify the received mapping's inode, then
                     * print the actual source and original reader aliases. */
                    for(int pass=0;pass<2&&fd>=0;pass++){
                        used=0;
                        while((got=raw(0,fd,(long)buffer,sizeof buffer,0,0,0))>0){
                            for(long i=0;i<got;i++){
                                if(buffer[i]=='\n'){
                                    line[used]=0;unsigned long lo=0,hi=0,off=0,ino=0;unsigned major=0,minor=0;char prot[5]={0};
                                    if(scan&&scan(line,"%lx-%lx %4s %lx %x:%x %lu",&lo,&hi,prot,&off,&major,&minor,&ino)==7){
                                        if(!pass&&lo<=address&&address<hi){inode=ino;target_major=major;target_minor=minor;printf("\nca_state_probe received_mapping %s",line);}
                                        if(pass&&inode&&ino==inode&&major==target_major&&minor==target_minor){
                                            printf("\nca_state_probe same_backing %s",line);
                                            source_shared+=prot[1]=='w'&&prot[3]=='s';reader_shared+=prot[0]=='r'&&prot[1]=='-'&&prot[3]=='s';
                                        }
                                    }
                                    used=0;
                                }else if(used<sizeof line-1)line[used++]=buffer[i];
                            }
                        }
                        raw(8,fd,0,0,0,0,0);
                    }
                    if(fd>=0)raw(3,fd,0,0,0,0,0);
                    printf("\nca_state_probe shared_backing inode=%lu writable_source_aliases=%d readonly_aliases=%d",inode,source_shared,reader_shared);
                    int removed=unmap?unmap(mach_task_self_,address,6):-1;
                    printf(" unmap=%d",removed);
                    gate_shared=inode&&source_shared>=1&&reader_shared>=2&&!removed;
                }
                printf("\n");
            }
            destroy_message(words);
        }
        printf("\n"); fflush(0);
    }
    if (reply) destroy_port(mach_task_self_, reply);
    if (server) mach_port_deallocate(mach_task_self_, server);
}

int main(int argc, const char **argv)
{
    if (argc != 2) return 2;
    objc_autoreleasePoolPush();
    printf("ca_state_probe pid=%d original_library_component=1 simulator_acceptance=0 unentitled_owned_client=1\n", getpid());
    const char *names[] = {"CA_FORCE_LOCAL_SERVER", "CA_SERVER_PORT", "CA_RENDER_SERVER",
        "SIMULATOR_FRAMEBUFFER_FRAMEWORK", "XSIM_CA_SOFTWARE_RENDERER"};
    for (unsigned i = 0; i < sizeof(names) / sizeof(names[0]); ++i)
        printf("ca_state_probe environment %s=%s\n", names[i], getenv(names[i]) ? getenv(names[i]) : "(unset)");
    fflush(0);
    void *sfb = dlopen(argv[1], 2);
    void *ca = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", 2);
    void *display_class = ca ? dlsym(ca, "OBJC_CLASS_$_CADisplay") : 0;
    int (*use_xpc)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    int (*use_parent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    void (*set_sfb)(uint32_t) = sfb ? dlsym(sfb, "_SFBSetServerPort") : 0;
    void (*stop)(void) = ca ? dlsym(ca, "CARenderServerShutdown") : 0;
    if (!use_xpc || !use_parent || !set_sfb || !stop ||
        !xsim_apple_image_uuid(display_class, "cfc8fddc7c8a337e85119c201e360279") ||
        !xsim_apple_image_uuid(set_sfb, "2558e10ed0373bedabcdf81a7285e6c9")) return 3;
    if (use_xpc("/usr/lib/system/libxpc.dylib")) return 4;
    uint32_t bootstrap = 0, port = 0;
    int result = task_get_special_port(mach_task_self_, 4, &bootstrap);
    if (result || !bootstrap || use_parent(bootstrap)) return 4;
    result = xsim_bootstrap_legacy_lookup(bootstrap, "com.apple.CoreSimulator.SimFramebufferServer", &port);
    printf("ca_state_probe sfb_lookup result=%d bootstrap=%u port=%u\n", result, bootstrap, port); fflush(0);
    mach_port_deallocate(mach_task_self_, bootstrap);
    if (result || !port) return 4;
    set_sfb(port); mach_port_deallocate(mach_task_self_, port);
    void *server = 0;
    if (enabled("XSIM_CA_STATE_START_LOCAL_SERVER")) {
        void *server_class = dlsym(ca, "OBJC_CLASS_$_CAWindowServer");
        const void *key = CFStringCreateWithCString(0, "local", 0x08000100);
        const void *options = CFDictionaryCreate(0, &key, &kCFBooleanTrue, 1,
            &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        server = objc_msgSend(server_class, sel_registerName("serverWithOptions:"), options);
        CFRelease(options); CFRelease(key);
        unsigned char (*send_bool)(void *, void *) = (void *)objc_msgSend;
        unsigned detected = send_bool(server, sel_registerName("_detectSimDisplays"));
        printf("ca_state_probe local_server object=%p detected=%u\n", server, detected); fflush(0);
        if (!server || !detected) { stop(); return 5; }
    }
    printf("ca_state_probe original_displays_begin=1\n"); fflush(0);
    const void *displays = objc_msgSend(display_class, sel_registerName("displays"));
    long count = displays ? CFArrayGetCount(displays) : -1;
    printf("ca_state_probe original_displays object=%p count=%ld\n", displays, count); fflush(0);
    unsigned (*send_unsigned)(void *, void *) = (void *)objc_msgSend;
    for (long i = 0; i < count; ++i) {
        void *display = (void *)CFArrayGetValueAtIndex(displays, i);
        printf("ca_state_probe display index=%ld object=%p id=%u", i, display,
               send_unsigned(display, sel_registerName("displayId")));
        print_string("name", objc_msgSend(display, sel_registerName("name")));
        print_string("device_name", objc_msgSend(display, sel_registerName("deviceName")));
        printf("\n"); fflush(0);
    }
    void *display = objc_msgSend(display_class, sel_registerName("mainDisplay"));
    printf("ca_state_probe original_mainDisplay object=%p", display);
    if (display) print_string("name", objc_msgSend(display, sel_registerName("name")));
    printf("\n"); fflush(0);
    if (enabled("XSIM_CA_STATE_OBSERVE_HOLD")) {
        printf("ca_state_probe identity_window seconds=5\n"); fflush(0);
        usleep(5000000);
    }
    void *control = 0;
    if (enabled("XSIM_CA_STATE_MEMORY_ENTRY_OBSERVER")) {
        void (*enable)(void) = dlsym((void *)(intptr_t)-2, "xsim_memory_entry_observer_enable");
        if (!enable) return 6;
        enable();
    }
    if (display) {
        printf("ca_state_probe original_stateControl_begin=1\n"); fflush(0);
        control = objc_msgSend(display, sel_registerName("stateControl"));
        printf("ca_state_probe original_stateControl object=%p\n", control); fflush(0);
        if (control) {
            long (*send_long)(void *, void *) = (void *)objc_msgSend;
            long state = send_long(control, sel_registerName("displayState"));
            printf("ca_state_probe original_displayState value=%ld\n", state); fflush(0);
        }
    }
    if (enabled("XSIM_CA_STATE_WIRE_QUERY")) state_shmem_request(ca, display ? send_unsigned(display, sel_registerName("displayId")) : 1);
    if (server) stop();
    printf("ca_state_probe finished mainDisplay_valid=%u stateControl_valid=%u\n", !!display, !!control); fflush(0);
    return !display?10:!control?11:enabled("XSIM_CA_STATE_WIRE_QUERY")&&!gate_shared?12:0;
}
