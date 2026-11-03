/* Read-only original LaunchServices status request in the owned Simulator. */
#include <stddef.h>
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern char *dlerror(void);
extern int printf(const char *, ...), fflush(void *);

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    void *library = dlopen(argv[1], 2);
    if (!library) { printf("SEED_STATUS dlopen_error=%s\n", dlerror()); return 3; }
    void *(*get_class)(const char *) = dlsym((void *)-2, "objc_getClass");
    void *(*selector)(const char *) = dlsym((void *)-2, "sel_registerName");
    void *send = dlsym((void *)-2, "objc_msgSend");
    if (!get_class || !selector || !send) return 4;
    void *workspace_class = get_class("LSApplicationWorkspace");
    if (!workspace_class) return 5;
    void *workspace = ((void *(*)(void *, void *))send)(workspace_class, selector("defaultWorkspace"));
    if (!workspace) return 6;
    /* CoreServices0x484bf -> _LSGetStatus0x105457 -> original lsd read service. */
    unsigned char rebuild = ((unsigned char (*)(void *, void *))send)(
        workspace, selector("_LSPrivateDatabaseNeedsRebuild"));
    printf("SEED_STATUS needs_rebuild=%u\n", (unsigned)rebuild);
    fflush(0);
    return 0;
}
