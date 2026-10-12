/* Check original QuartzCore provenance and its actual Metal-decline boundary.
 * This is a compositor component probe, not a Simulator boot or render test. */
#include <stdint.h>
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern const char *dlerror(void);
extern int printf(const char *, ...);
extern int fflush(void *);
struct DlInfo { const char *path; void *base; const char *symbol; void *address; };
extern int dladdr(const void *, struct DlInfo *);
extern char *getenv(const char *);

int main(int argc, const char **argv)
{
    if (argc != 2) { printf("usage: ca-software-probe <original-QuartzCore>\n"); return 2; }
    const char *enabled = getenv("XSIM_CA_SOFTWARE_RENDERER");
    if (!enabled || enabled[0] != '1' || enabled[1]) return 3;
    int (*check)(const void *) = dlsym((void *)(intptr_t)-2, "xsim_ca_software_check_image");
    if (!check) { printf("missing checked software adapter\n"); return 4; }
    printf("ca_software_probe_entered_main=1\n"); fflush(0);
    void *library = dlopen(argv[1], 1);
    if (!library) { printf("QuartzCore load failed: %s\n", dlerror()); return 5; }
    /* CAMetalContextCreate is local in the supplied image. Obtain the base
     * through the exported original CALayer class, then use only the fully
     * UUID/branch-byte-gated private function. */
    void *layerClass = dlsym(library, "OBJC_CLASS_$_CALayer");
    struct DlInfo info;
    if (!layerClass || !dladdr(layerClass, &info) || check(info.base)) {
        printf("unsupported QuartzCore image\n"); return 6;
    }
    void *(*create)(void) = (void *)((unsigned char *)info.base + 0x2ed293);
    printf("original_quartzcore_path=%s\noriginal_quartzcore_uuid=cfc8fddc7c8a337e85119c201e360279\n", info.path);
    fflush(0);
    void *device = create();
    printf("original_ca_metal_context_returned_null=%d\n", device == 0);
    return device ? 7 : 0;
}
