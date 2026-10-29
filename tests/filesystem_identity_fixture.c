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
#define STAT_ALIAS(label,symbol) extern "C" int label(const char*,void*) __asm__(symbol);
STAT_ALIAS(alias_stat,"_stat")
STAT_ALIAS(alias_lstat,"_lstat")
STAT_ALIAS(alias_stat64,"_stat64")
STAT_ALIAS(alias_lstat64,"_lstat64")
STAT_ALIAS(alias_stat_inode,"_stat$INODE64")
STAT_ALIAS(alias_lstat_inode,"_lstat$INODE64")
STAT_ALIAS(alias_statfs,"_statfs")
STAT_ALIAS(alias_statfs64,"_statfs64")
STAT_ALIAS(alias_statfs_inode,"_statfs$INODE64")
extern "C" int alias_fstat(int,void*) __asm__("_fstat");
extern "C" int alias_fstatfs(int,void*) __asm__("_fstatfs");
extern "C" int alias_fstatfs64(int,void*) __asm__("_fstatfs64");
extern "C" int alias_getfsstat(void*,int,int) __asm__("_getfsstat");
extern "C" int alias_getfsstat64(void*,int,int) __asm__("_getfsstat64");
extern "C" int alias_fstatat(int,const char*,void*,int) __asm__("_fstatat");
extern "C" int alias_fstatat64(int,const char*,void*,int) __asm__("_fstatat64");
extern "C" int alias_fstatat_inode(int,const char*,void*,int) __asm__("_fstatat$INODE64");
extern "C" int alias_getattrlist(const char*,const void*,void*,unsigned long,unsigned long) __asm__("_getattrlist");
extern "C" int alias_getmntinfo64(void**,int) __asm__("_getmntinfo64");
extern "C" int printf(const char*,...);
extern "C" int* __error(void);
int main(int argc,char** argv) {
 if(argc!=2)return 2;
 int fd=open(argv[1],O_RDONLY);if(fd<0)return 3;
 unsigned pair[2]={0};int result=xsim_filesystem_identity(fd,pair);
 unsigned char record[144]={0};long stat=xsim_identity_fstat(fd,record,1);
 unsigned device=0;__builtin_memcpy(&device,record,4);
 long enumeration=xsim_identity_getfsstat(nullptr,0,2,1);
 unsigned char table_records[2168*128]={0};
 long filled=xsim_identity_getfsstat(table_records,sizeof(table_records),2,1);
 printf("mapped_count=%ld mapped_fill=%ld first_low=%u\n",enumeration,filled,*(unsigned*)(table_records+48));
 printf("identity_rc=%d pair=%u,%u fstat_rc=%ld st_dev=%u getfsstat_rc=%ld\n",result,pair[0],pair[1],stat,device,enumeration);
 unsigned char public_record[144]={0}, public_fs[2168]={0};
 int public_stat=public_fstat64(fd,public_record);unsigned public_device=0;
 __builtin_memcpy(&public_device,public_record,4);
 int inode=public_fstat_inode(fd,public_record);
 int fs=public_fstatfs_inode(fd,public_fs);unsigned fs_low=0;
 __builtin_memcpy(&fs_low,public_fs+48,4);
 int table=public_getfsstat_inode(nullptr,0,2);
 printf("public_stat64=%d public_inode64=%d public_dev=%u public_fstatfs=%d fs_low=%u public_getfsstat=%d\n",public_stat,inode,public_device,fs,fs_low,table);

#if defined(XSIM_EXPECT_PUBLIC) || defined(XSIM_EXPECT_ENUMERATION)
 unsigned char abi_record[2168]={0};int failures=0;
 struct attr_request {unsigned short count,reserved;unsigned common,volume,dir,file,fork;};
 attr_request attributes={5,0,4,0,0,0,0};unsigned packed[3]={0};
 int attr_rc=alias_getattrlist(argv[1],&attributes,packed,sizeof(packed),0);
 printf("public_getattrlist_rc=%d length=%u packed_fsid=%u,%u expected=%u,%u\n",attr_rc,packed[0],packed[1],packed[2],pair[0],pair[1]);
 failures+=attr_rc || packed[0]!=12 || packed[1]!=pair[0] || packed[2]!=pair[1];
 struct path_call {const char* name;int (*call)(const char*,void*);unsigned offset;};
 path_call calls[]={{"stat",alias_stat,0},{"lstat",alias_lstat,0},{"stat64",alias_stat64,0},{"lstat64",alias_lstat64,0},{"stat$INODE64",alias_stat_inode,0},{"lstat$INODE64",alias_lstat_inode,0},{"statfs",alias_statfs,48},{"statfs64",alias_statfs64,48},{"statfs$INODE64",alias_statfs_inode,48}};
 for(auto c:calls){__builtin_memset(abi_record,0,sizeof(abi_record));int rc=c.call(argv[1],abi_record);unsigned low=0;__builtin_memcpy(&low,abi_record+c.offset,4);printf("alias=%s rc=%d errno=%d low=%u expected=%u\n",c.name,rc,rc?*__error():0,low,pair[0]);failures+=rc!=0 || low!=pair[0];}
 struct fd_call {const char* name;int (*call)(int,void*);unsigned offset;};
 fd_call fds[]={{"fstat",alias_fstat,0},{"fstat64",public_fstat64,0},{"fstat$INODE64",public_fstat_inode,0},{"fstatfs",alias_fstatfs,48},{"fstatfs64",alias_fstatfs64,48},{"fstatfs$INODE64",public_fstatfs_inode,48}};
 for(auto c:fds){__builtin_memset(abi_record,0,sizeof(abi_record));int rc=c.call(fd,abi_record);unsigned low=0;__builtin_memcpy(&low,abi_record+c.offset,4);printf("alias=%s rc=%d errno=%d low=%u expected=%u\n",c.name,rc,rc?*__error():0,low,pair[0]);failures+=rc!=0 || low!=pair[0];}
 struct at_call {const char* name;int (*call)(int,const char*,void*,int);};
 at_call ats[]={{"fstatat",alias_fstatat},{"fstatat64",alias_fstatat64},{"fstatat$INODE64",alias_fstatat_inode}};
 for(auto c:ats){__builtin_memset(abi_record,0,sizeof(abi_record));int rc=c.call(-2,argv[1],abi_record,0);unsigned low=0;__builtin_memcpy(&low,abi_record,4);printf("alias=%s rc=%d errno=%d low=%u expected=%u\n",c.name,rc,rc?*__error():0,low,pair[0]);failures+=rc!=0 || low!=pair[0];}
 struct table_call {const char* name;int (*call)(void*,int,int);};
 table_call tables[]={{"getfsstat",alias_getfsstat},{"getfsstat64",alias_getfsstat64},{"getfsstat$INODE64",public_getfsstat_inode}};
 for(auto c:tables){int count=c.call(nullptr,0,2);printf("alias=%s count=%d\n",c.name,count);failures+=count!=enumeration;}
 void* mount_records=nullptr;int mount_count=alias_getmntinfo64(&mount_records,2);int matched=0;
 for(int i=0;i<mount_count;i++){unsigned low=0;__builtin_memcpy(&low,(char*)mount_records+i*2168+48,4);matched+=low==pair[0];}
 printf("getmntinfo64_count=%d mapped_count=%ld same_filesystem_rows=%d\n",mount_count,enumeration,matched);
 failures+=mount_count!=enumeration || !matched || filled!=enumeration;
 close(fd);
#ifdef XSIM_EXPECT_ENUMERATION
 return result || stat || attr_rc || packed[0]!=12 || packed[1]!=pair[0] || packed[2]!=pair[1] || mount_count!=enumeration || filled!=enumeration || !matched;
#else
 return failures || result || stat || public_stat || inode || public_device!=pair[0] || fs || fs_low!=pair[0];
#endif
#endif
 close(fd);
#ifdef XSIM_HOST_DIRECT_ONLY
 return result || stat || !pair[0] || device!=pair[0];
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
