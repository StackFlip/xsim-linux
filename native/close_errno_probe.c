/* Successful close cleanup must retain the caller's errno; actual failures
 * must still report EBADF. Exercise public close with real descriptors. */
#include <stddef.h>
#include <stdint.h>
extern int printf(const char *,...);
extern int *__error(void);
extern int open(const char *,int,...),close(int),pipe(int *),kqueue(void);
extern int kevent64(int,const void *,int,void *,int,unsigned,const void *);
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
struct event64 {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;uint64_t udata,ext[2];};
static int failed;
static int failure_errno_ok=1;
static void check_close(const char *name,int fd,int expected_result,int expected_errno)
{
    *__error()=34;
    int result=close(fd),error=*__error();
    printf("%s result=%d errno=%d expected_result=%d expected_errno=%d\n",name,result,error,expected_result,expected_errno);
    failed|=result!=expected_result || error!=expected_errno;
    if(expected_result<0)failure_errno_ok&=result==expected_result && error==expected_errno;
}
int main(void)
{
    struct image_info libc={0},kernel={0};
    if(!dladdr((const void *)printf,&libc)||!dladdr((const void *)close,&kernel))return 6;
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;
    unsigned count=*(const unsigned *)(header+16),platform=0;
    for(unsigned i=0;i<count;i++) {
        if(*(const unsigned *)cursor==0x32)platform=*(const unsigned *)(cursor+8);
        cursor+=*(const unsigned *)(cursor+4);
    }
    printf("main_platform=%u public_close=1 libc_provider=%s close_provider=%s\n",platform,libc.path,kernel.path);
#ifdef XSIM_CLOSE_SIMULATOR
    if(platform!=7)return 7;
    static const unsigned char expected[16]={0xf4,0xaa,0x8b,0x6f,0xd3,0x34,0x33,0xae,0x9a,0x49,0x1b,0x6f,0x37,0xf1,0x22,0x4b};
    header=libc.base;cursor=header+32;count=*(const unsigned *)(header+16);int match=0;
    for(unsigned i=0;i<count;i++) {
        if(*(const unsigned *)cursor==0x1b) {
            match=1;for(unsigned j=0;j<16;j++)if(cursor[8+j]!=expected[j])match=0;
        }
        cursor+=*(const unsigned *)(cursor+4);
    }
    printf("genuine_apple_libc_uuid=%d\n",match);if(!match)return 8;
#endif
    int q=kqueue();if(q<0)return 2;
    int file=open("/dev/null",0);if(file<0)return 3;
    check_close("unregistered_file",file,0,34);
    check_close("double_close",file,-1,9);
    check_close("invalid_fd",-1,-1,9);
    int p[2];if(pipe(p))return 4;
    struct event64 add={.ident=(uint64_t)p[0],.filter=-1,.flags=1};
    if(kevent64(q,&add,1,0,0,0,0))return 5;
    check_close("registered_pipe_read",p[0],0,34);
    check_close("unregistered_pipe_write",p[1],0,34);
    check_close("kqueue_descriptor",q,0,34);
    printf("successful_close_errno_preserved=%d real_EBADF_preserved=%d\n",!failed,failure_errno_ok);
    return failed?1:0;
}
