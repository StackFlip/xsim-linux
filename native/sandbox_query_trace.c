/* Fixture-only transparent observation of original Sandbox's marshalled call.
 * Every result comes from the existing kernel provider, unchanged. */
#include <stdint.h>
extern int printf(const char *,...),fflush(void *),__sandbox_ms(const char *,int,void *);
struct header {uint64_t result,pid,operation,filter,argument;uint8_t flags,reserved[7];};
static int observe(const char *,int,void *);
struct interpose {int(*replacement)(const char *,int,void *);int(*original)(const char *,int,void *);};
__attribute__((used,section("__DATA,__interpose"))) static const struct interpose record={observe,__sandbox_ms};
static int observe(const char *policy,int request,void *address)
{
 struct header *h=address;
 printf("ORIGINAL_SANDBOX_HEADER policy=%s request=%d pid=%llu operation=%s filter=%llu argument=%llu flags=%u\n",policy,request,(unsigned long long)h->pid,h->operation?(const char *)(uintptr_t)h->operation:"NULL",(unsigned long long)h->filter,(unsigned long long)h->argument,h->flags);fflush(0);
 return ((const volatile struct interpose *)&record)->original(policy,request,address);
}
