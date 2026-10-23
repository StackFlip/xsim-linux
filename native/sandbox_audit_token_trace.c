/* Fixture-only transparent observation of original Sandbox's marshalled call.
 * Every result comes from the existing kernel provider, unchanged. This
 * fixture records the full 56-byte call-2 request the original library
 * marshals for both the PID and the audit-token subject variants (the
 * subject-type word at +0x2c and the audit pidversion at +0x30 were
 * established by read-only disassembly of libsystem_sandbox b9728e96);
 * it never alters any byte and never answers for the provider. */
#include <stdint.h>
extern int printf(const char *,...),fflush(void *),__sandbox_ms(const char *,int,void *);
struct header56 {uint64_t result,pid,operation,filter,argument;uint32_t control,reserved,pidversion;};
static int observe(const char *,int,void *);
struct interpose {int(*replacement)(const char *,int,void *);int(*original)(const char *,int,void *);};
__attribute__((used,section("__DATA,__interpose"))) static const struct interpose record={observe,__sandbox_ms};
static void copy_text(char *out,unsigned capacity,uintptr_t address)
{
    unsigned i=0;
    if(address) {
        const unsigned char *text=(const unsigned char *)(uintptr_t)address;
        while(i+1<capacity && text[i]) {out[i]=text[i];++i;}
    }
    out[i]=0;
}
static int observe(const char *policy,int request,void *address)
{
    if(request==2) {
        const struct header56 *h=address;
        const unsigned char *raw=address;
        char operation[64],argument[4096];
        copy_text(operation,sizeof(operation),(uintptr_t)h->operation);
        copy_text(argument,sizeof(argument),(uintptr_t)h->argument);
        printf("SANDBOX_WIRE policy=%s request=%d raw56=",policy,request);
        for(int i=0;i<56;i++)printf("%02x",raw[i]);
        printf(" result_ptr=%llu pid=%llu operation=%s filter=%llu argument=%s control=0x%x flags=%u marker=0x%x reserved=%u pidversion=%u\n",
            (unsigned long long)h->result,(unsigned long long)h->pid,
            h->operation?operation:"NULL",(unsigned long long)h->filter,
            h->argument?argument:"NULL",h->control,h->control&0xffu,h->control&0xffffff00u,h->reserved,h->pidversion);
        fflush(0);
    }
    return ((const volatile struct interpose *)&record)->original(policy,request,address);
}
