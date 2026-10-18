/* Narrow system-logger socket lifetime probe: reproduces original launchd_sim's
 * exact bind contract (AF_UNIX SOCK_DGRAM, BSD sockaddr 106, service-shaped
 * absolute guest path, unlink-then-bind) against the installed bind
 * translation, and measures cross-process holder lifetime cases. No Apple
 * file is read or modified; this is our own diagnostic program. */
#include <stddef.h>
#include <stdint.h>
extern int printf(const char *,...),snprintf(char *,size_t,const char *,...),fflush(void *);
extern void *memset(void *,int,size_t),*memcpy(void *,const void *,size_t);
extern int socket(int,int,int),bind(int,const void *,unsigned),unlink(const char *);
extern int mkdir(const char *,unsigned),getsockname(int,void *,unsigned *);
extern unsigned sleep(unsigned);
extern int *__error(void);
extern int atoi(const char *);
extern int strcmp(const char *,const char *);
struct addr {unsigned char length,family;char path[104];};
#define SERVICE1 "org.xsim.device.51ab6f0c-2d3e-4f50-9a6b-7c8d9e0f1a23.launchd_sim"
#define SERVICE2 "org.xsim.device.63c1d2e3-4f50-6a7b-8c9d-0e1f2a3b4c5d.launchd_sim"
static void address(struct addr *a,const char *service)
{
    memset(a,0,sizeof(*a));a->length=106;a->family=1;
    snprintf(a->path,sizeof(a->path),"/private/var/tmp/%s/syslogsock",service);
}
static void report(const char *case_name,int result,const struct addr *a)
{
    printf("case=%s bind_result=%d errno=%d guest_path=%s sockaddr_106=1\n",
           case_name,result,result?*__error():0,a->path);fflush(0);
}
static void name(int fd)
{
    struct addr out;memset(&out,0,sizeof(out));unsigned length=sizeof(out);
    int result=getsockname(fd,&out,&length);
    printf("getsockname_result=%d errno=%d returned_length=%u returned_path=%s\n",
           result,result?*__error():0,length,out.path);fflush(0);
}
int main(int argc,char **argv)
{
    if(argc<2)return 64;
    const char *case_name=argv[1];
    struct addr a;int fresh=!strcmp(case_name,"fresh");
    address(&a,fresh?SERVICE2:SERVICE1);
    if(strcmp(case_name,"afterdeath")) {
        char directory[192];
        snprintf(directory,sizeof(directory),"/private/var/tmp/%s",fresh?SERVICE2:SERVICE1);
        int error=mkdir("/private/var/tmp",0700);(void)error;
        error=mkdir(directory,0700);
        printf("case=%s mkdir_result=%d errno=%d\n",case_name,error,error?*__error():0);fflush(0);
        int unlinked=unlink(a.path);
        printf("case=%s unlink_result=%d unlink_errno=%d\n",case_name,unlinked,unlinked?*__error():0);fflush(0);
    }
    if(!strcmp(case_name,"trace"))sleep(25); /* allow an external observer to attach before the bind */
    int fd=socket(1,2,0);
    if(fd<0){printf("case=%s socket_errno=%d\n",case_name,*__error());return 3;}
    int result=bind(fd,&a,106);
    report(case_name,result,&a);
    if(!result)name(fd);
    if(!strcmp(case_name,"first") && argc>2)sleep((unsigned)atoi(argv[2])); /* hold the bound socket */
    return 0;
}