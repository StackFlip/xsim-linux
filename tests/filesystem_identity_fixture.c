/* C++ fixture uses the production registry and real descriptors. */
#ifndef XSIM_CLIENT_MAIN
#include "../native/darlingserver/filesystem-identity.hpp"
#include <fcntl.h>
extern "C" {
void* registry_new(unsigned ceiling,unsigned last) { return new Xsim::FilesystemIdentity(ceiling,last); }
void registry_delete(void* p) { delete static_cast<Xsim::FilesystemIdentity*>(p); }
void registry_close(void* p) { static_cast<Xsim::FilesystemIdentity*>(p)->shutdown(); }
unsigned long long registry_epoch(void* p) { return static_cast<Xsim::FilesystemIdentity*>(p)->epoch(); }
unsigned registry_size(void* p) { return static_cast<Xsim::FilesystemIdentity*>(p)->size(); }
int registry_lookup(void* p,int fd,int admitted,unsigned long long expected,
                    unsigned long long* epoch,unsigned* low,unsigned* high) {
    uint64_t e=0;uint32_t l=0,h=0;
    int result=static_cast<Xsim::FilesystemIdentity*>(p)->lookup(fd,admitted,expected,e,l,h);
    *epoch=e;*low=l;*high=h;return result;
}
}
#endif
#ifdef XSIM_CLIENT_MAIN
extern "C" int open(const char*,int,...);
extern "C" int close(int);
#define O_RDONLY 0
extern "C" int xsim_filesystem_identity(int,unsigned*);
extern "C" long xsim_identity_fstat(int,void*,int);
extern "C" long xsim_identity_getfsstat(void*,unsigned long,int,int);
extern "C" int public_fstat64(int,void*) __asm__("_fstat64");
extern "C" int public_fstat_inode(int,void*) __asm__("_fstat$INODE64");
extern "C" int public_fstatfs_inode(int,void*) __asm__("_fstatfs$INODE64");
extern "C" int public_getfsstat_inode(void*,int,int) __asm__("_getfsstat$INODE64");
extern "C" int printf(const char*,...);
int main(int argc,char** argv) {
 if(argc!=2)return 2;
 int fd=open(argv[1],O_RDONLY);if(fd<0)return 3;
 unsigned pair[2]={0};int result=xsim_filesystem_identity(fd,pair);
 unsigned char record[144]={0};long stat=xsim_identity_fstat(fd,record,1);
 unsigned device=0;__builtin_memcpy(&device,record,4);
 long enumeration=xsim_identity_getfsstat(nullptr,0,2,1);
 printf("identity_rc=%d pair=%u,%u fstat_rc=%ld st_dev=%u getfsstat_rc=%ld\n",result,pair[0],pair[1],stat,device,enumeration);
 unsigned char public_record[144]={0}, public_fs[2168]={0};
 int public_stat=public_fstat64(fd,public_record);unsigned public_device=0;
 __builtin_memcpy(&public_device,public_record,4);
 int inode=public_fstat_inode(fd,public_record);
 int fs=public_fstatfs_inode(fd,public_fs);unsigned fs_low=0;
 __builtin_memcpy(&fs_low,public_fs+48,4);
 int table=public_getfsstat_inode(nullptr,0,2);
 printf("public_stat64=%d public_inode64=%d public_dev=%u public_fstatfs=%d fs_low=%u public_getfsstat=%d\n",public_stat,inode,public_device,fs,fs_low,table);
 close(fd);
#ifdef XSIM_HOST_DIRECT_ONLY
 return result || stat || !pair[0] || device!=pair[0] || enumeration!=-45;
#else
 return result || stat || !pair[0] || device!=pair[0] || enumeration!=-45 || public_stat || inode || public_device!=pair[0] || fs || fs_low!=pair[0] || table!=-1;
#endif
}
#endif
#ifdef XSIM_CLIENT_STUB
static uint64_t stub_epoch=11,stub_expected;
static int stub_result;
extern "C" {
void client_response(uint64_t epoch,int result){stub_epoch=epoch;stub_result=result;}
uint64_t client_expected(){return stub_expected;}
int xsim_filesystem_identity_rpc(int fd,uint64_t expected,uint64_t* epoch,uint32_t* low,uint32_t* high){
 (void)fd;stub_expected=expected;*epoch=stub_epoch;*low=7;*high=1;return stub_result;
}
}
#endif
