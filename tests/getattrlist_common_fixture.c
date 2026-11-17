#define _GNU_SOURCE
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <sys/syscall.h>
static unsigned clear_statx_mask;
static int close_before_statx;
static int flags_override, flags_calls;
static long flags_value, flags_error;
static int raw(int n,long a,long b,long c,long d,long e,long f) {
    if(n==16 && b==0x80086601UL && flags_override) {
        flags_calls++;
        if(flags_error)return (int)flags_error;
        *(uint64_t *)c=(uint64_t)flags_value;
        return 0;
    }
    if(n==332 && close_before_statx)close((int)a);
    long r=syscall(n,a,b,c,d,e,f);
    if(n==332 && r==0)*(uint32_t *)e &= ~clear_statx_mask;
    return r==-1?-errno:(int)r;
}
#define __linux_syscall raw
int *__error(void) {return &errno;}
static int fixture_atfd(int n) {return n==-2?-100:n;}
struct lookup {char path[4096];unsigned flags;int directory;};
static const char *root;
static int fixture_expand(struct lookup *p) {
    if(root && !strncmp(p->path,"/fixture/",9)) {
        char tmp[4096];int n=snprintf(tmp,sizeof(tmp),"%s/%s",root,p->path+9);
        if(n<0 || n>=(int)sizeof(tmp))return -36;
        memcpy(p->path,tmp,(size_t)n+1);
    }
    return 0;
}
static int fixture_unexpand(void *p) {(void)p;return 0;}
static int fixture_translate(int n) {
    switch(-n){case ENAMETOOLONG:return -63;case ELOOP:return -62;
        case EOPNOTSUPP:return -45;case ENOSYS:return -78;default:return n;}
}
static int legacy_calls;
static long fixture_original(void) {legacy_calls++;return -45;}
#define XSIM_VCHROOT_POINTER_DELTA ((intptr_t)fixture_expand-(intptr_t)raw)
#define XSIM_ATFD_POINTER_DELTA ((intptr_t)fixture_atfd-(intptr_t)raw)
#define XSIM_UNEXPAND_POINTER_DELTA ((intptr_t)fixture_unexpand-(intptr_t)raw)
#define XSIM_GETATTRLISTAT_POINTER_DELTA ((intptr_t)fixture_original-(intptr_t)raw)
#define XSIM_ERRNO_POINTER_DELTA ((intptr_t)fixture_translate-(intptr_t)raw)
#ifdef XSIM_TEST_IDENTITY
#define XSIM_FILESYSTEM_IDENTITY
static int identity_error;
int xsim_filesystem_identity(int fd,uint32_t pair[2]) {
    if(identity_error)return identity_error;
    if(raw(72,fd,1,0,0,0,0)<0)return -9;
    pair[0]=0x12345678;pair[1]=0x10203040;return 0;
}
void fixture_identity_error(int value){identity_error=value;}
#endif
#include "../native/filesystem.c"
#ifdef XSIM_TEST_IDENTITY
#include "../native/filesystem_private_dispatch.c"
int fixture_visible(const char *table,const char *path,uint64_t expected,uint64_t actual) {
    struct mount_row r={0};r.id=expected;
    snprintf(r.on,sizeof(r.on),"%s",path);
    return visible_row(table,strlen(table),&r,actual);
}
long fixture_attachment(int fd,uint64_t attachment) {
    struct mount_row row={0};struct fs64_record output={0};
    row.id=attachment;
    return fs_fd(fd,&row,&output);
}
long fixture_fs_table(void *output,size_t bytes,int abi,int defect) {
    struct fs64_record records[2]={0};
    for(size_t i=0;i<2;i++) {
        records[i].bsize=4096;records[i].iosize=4096;records[i].blocks=7;
        records[i].fsid[0]=(uint32_t)i+1;
        memcpy(records[i].on,"/fixture",9);memcpy(records[i].from,"device",7);
    }
    if(defect==1)records[1].blocks=UINT64_MAX;
    if(defect==2)memset(records[1].on,'a',90);
    return pack_fs_table(output,bytes,records,2,abi);
}
#endif
long fixture_call(int fd,const char *path,const struct xsim_attrs *a,void *b,size_t n,unsigned long opt) {
    return xsim_sys_getattrlistat(fd,path,a,b,n,opt);
}
int fixture_legacy_calls(void){return legacy_calls;}
void fixture_root(const char *value){root=value;}

void fixture_clear_statx_mask(unsigned mask){clear_statx_mask=mask;}

void fixture_close_before_statx(int value){close_before_statx=value;}

void fixture_flags_override(int enabled,long value,long error) {
    flags_override=enabled;flags_value=value;flags_error=error;flags_calls=0;
}
int fixture_flags(int fd,uint32_t *flags) {
    struct attr_linux_statx st={0};
    int rc=raw(332,fd,(long)"",0x1100,0x1fff,(long)&st,0);
    return rc<0?rc:attr_flags(fd,&st,flags);
}
