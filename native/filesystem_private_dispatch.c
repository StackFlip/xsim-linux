/* Descriptor-pinned producers. XNU stat.h:167-183,209-237 and mount.h:114-172
 * define the two LP64 layouts. No Apple implementation or table is modified.
 * An authored build must route its private dispatch explicitly to these names.
 */
#include "filesystem_private_dispatch.h"
#include "filesystem_identity.h"
#include <stdint.h>
#include <limits.h>
extern int __linux_syscall(int,long,long,long,long,long,long);
extern void *malloc(size_t);
extern void free(void *);
struct times {int64_t sec,nano;};
struct sx_time {int64_t sec;uint32_t nano,pad;};
struct sx {
 uint32_t mask,blksize;uint64_t attrs;uint32_t links,uid,gid;uint16_t mode,pad;
 uint64_t ino,size,blocks,attrs_mask;struct sx_time atime,btime,ctime,mtime;
 uint32_t rmajor,rminor,major,minor;uint64_t mount_id,rest[13];
};
struct stat64_record {
 uint32_t dev;uint16_t mode,links;uint64_t ino;uint32_t uid,gid,rdev;
 struct times access,modify,change,birth;int64_t size,blocks;int32_t blksize;
 uint32_t flags,gen,spare;int64_t reserved[2];
};
struct stat_record {
 uint32_t dev,ino;uint16_t mode,links;uint32_t uid,gid,rdev;
 struct times access,modify,change;int64_t size,blocks;int32_t blksize;
 uint32_t flags,gen,spare;int64_t reserved[2];
};
struct fs64_record {
 uint32_t bsize;int32_t iosize;uint64_t blocks,bfree,bavail,files,ffree;
 uint32_t fsid[2],owner,type,flags,subtype;char typename[16],on[1024],from[1024];uint32_t reserved[8];
};
struct fs_record {
 int16_t otype,oflags;int64_t bsize,iosize,blocks,bfree,bavail,files,ffree;
 uint32_t fsid[2],owner;int16_t reserved1,type;int64_t flags,reserved2[2];
 char typename[16],on[90],from[90],reserved3;int64_t reserved4[4];
};
_Static_assert(sizeof(struct sx)==256,"statx");
_Static_assert(sizeof(struct stat64_record)==144,"stat64");
_Static_assert(sizeof(struct stat_record)==120,"legacy stat");
_Static_assert(sizeof(struct fs64_record)==2168,"statfs64");
_Static_assert(sizeof(struct fs_record)==336,"legacy statfs");
struct path_args {char path[4096];unsigned flags;int directory;};
static int translate(int result) {
 int (*fn)(int)=(void *)((uintptr_t)&__linux_syscall+XSIM_ERRNO_POINTER_DELTA);
 return fn(result);
}
static int copy(void *out,const void *in,size_t n,int write) {
 struct {void *p;size_t n;} local={write?(void *)in:out,n}, remote={write?out:(void *)in,n};
 int pid=__linux_syscall(39,0,0,0,0,0,0);
 return __linux_syscall(write?311:310,pid,(long)&local,1,(long)&remote,1,0)==(int)n?0:-14;
}
static int pin(int directory,const char *path,int nofollow) {
 struct path_args args;size_t i;
 if(!path)return -14;
 for(i=0;i<4096;i++) {if(copy(args.path+i,path+i,1,0))return -14;if(!args.path[i])break;}
 if(i==4096)return -63;
 if(!i)return -2;
 int (*atfd)(int)=(void *)((uintptr_t)&__linux_syscall+XSIM_ATFD_POINTER_DELTA);
 int (*expand)(void *)=(void *)((uintptr_t)&__linux_syscall+XSIM_VCHROOT_POINTER_DELTA);
 args.directory=atfd(directory);args.flags=nofollow?0:1;
 if(args.path[0]!='/' && args.directory!=-100 && __linux_syscall(72,args.directory,1,0,0,0,0)<0)return -9;
 int rc=expand(&args);if(rc<0)return translate(rc);
 rc=__linux_syscall(257,args.directory,(long)args.path,0x280000|(nofollow?0x20000:0),0,0,0);
 return rc<0?translate(rc):rc;
}
static int sx(int fd,struct sx *s) {
 int rc=__linux_syscall(332,fd,(long)"",0x1100,0x1fff,(long)s,0);
 return rc<0?translate(rc):0;
}
static struct times time_value(struct sx_time t) {struct times r={t.sec,t.nano};return r;}
static long stat_fd(int fd,void *output,int abi) {
 struct sx s={0};uint32_t pair[2];int rc=sx(fd,&s);
 if(rc)return rc;
 if((s.mask&0x7ff)!=0x7ff)return -45;
 if(s.links>65535 || s.rmajor>255 || s.rminor>0xffffff || s.blksize>INT32_MAX)return -84;
 if(s.size>INT64_MAX || s.blocks>INT64_MAX)return -84;
 rc=xsim_filesystem_identity(fd,pair);if(rc)return rc;
 struct stat64_record r={0};r.dev=pair[0];r.mode=s.mode;r.links=(uint16_t)s.links;r.ino=s.ino;
 r.uid=s.uid;r.gid=s.gid;r.rdev=(s.rmajor<<24)|s.rminor;
 r.access=time_value(s.atime);r.modify=time_value(s.mtime);r.change=time_value(s.ctime);
 if(s.mask&0x800)r.birth=time_value(s.btime);
 r.size=(int64_t)s.size;r.blocks=(int64_t)s.blocks;r.blksize=(int32_t)s.blksize;
 if(abi==1)return copy(output,&r,sizeof(r),1);
 if(abi!=0)return -22;
 if(s.ino>UINT32_MAX)return -84;
 struct stat_record old={0};old.dev=r.dev;old.ino=(uint32_t)r.ino;old.mode=r.mode;old.links=r.links;
 old.uid=r.uid;old.gid=r.gid;old.rdev=r.rdev;old.access=r.access;old.modify=r.modify;old.change=r.change;
 old.size=r.size;old.blocks=r.blocks;old.blksize=r.blksize;
 return copy(output,&old,sizeof(old),1);
}
long xsim_identity_statat(int directory,const char *path,void *output,int flags,int abi) {
 if(flags&~0x20)return -45;
 int fd=pin(directory,path,flags&0x20);if(fd<0)return fd;
 long rc=stat_fd(fd,output,abi);__linux_syscall(3,fd,0,0,0,0,0);return rc;
}
long xsim_identity_fstat(int fd,void *output,int abi) {
 int held=__linux_syscall(72,fd,1030,0,0,0,0);if(held<0)return translate(held);
 long rc=stat_fd(held,output,abi);__linux_syscall(3,held,0,0,0,0,0);return rc;
}

#define MOUNT_LIMIT (1024U*1024U)
static size_t length(const char *p) {size_t n=0;while(p[n])n++;return n;}
static int equal(const char *a,const char *b,size_t n) {for(size_t i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static int mount_table(char **out,size_t *size) {
 char *p=malloc(MOUNT_LIMIT+1);if(!p)return -12;
 int fd=__linux_syscall(257,-100,(long)"/proc/self/mountinfo",0x80000,0,0,0);
 if(fd<0){free(p);return translate(fd);}
 size_t n=0;int error=0;
 while(n<MOUNT_LIMIT) {int rc=__linux_syscall(0,fd,(long)(p+n),MOUNT_LIMIT-n,0,0,0);
  if(rc<0){error=translate(rc);break;}if(!rc)break;n+=(size_t)rc;}
 __linux_syscall(3,fd,0,0,0,0,0);
 if(n==MOUNT_LIMIT)error=-84;
 if(error){free(p);return error;}p[n]=0;*out=p;*size=n;return 0;
}
static int unchanged(const char *before,size_t n) {
 char *after;size_t m;int rc=mount_table(&after,&m);if(rc)return rc;
 rc=(m==n && equal(before,after,n))?0:-70;free(after);return rc;
}
struct mount_row {uint64_t id;char on[4096],from[4096],type[64];};
static int decode(char *out,size_t capacity,const char *start,const char *end) {
 size_t n=0;
 while(start<end) {
  unsigned c=(unsigned char)*start++;
  if(c=='\\') {
   if(end-start<3)return -5;
   c=0;for(unsigned i=0;i<3;i++){if(start[i]<'0'||start[i]>'7')return -5;c=(c<<3)|(unsigned)(start[i]-'0');}
   start+=3;if(!c || c>255)return -5;
  }
  if(n+1>=capacity)return -63;
  out[n++]=(char)c;
 }
 out[n]=0;return 0;
}
static int row(const char *start,const char *end,struct mount_row *r) {
 const char *token[128],*stop[128];size_t count=0;
 while(start<end) {
  if(count==128)return -84;
  while(start<end && *start==' ')start++;
  if(start==end)break;
  token[count]=start;
  while(start<end && *start!=' ')start++;
  stop[count++]=start;
 }
 if(count<10)return -5;
 r->id=0;
 for(const char *p=token[0];p<stop[0];p++) {
  if(*p<'0'||*p>'9'||r->id>(UINT64_MAX-9)/10)return -5;
  r->id=r->id*10+(unsigned)(*p-'0');
 }
 size_t dash=6;while(dash<count && !(stop[dash]-token[dash]==1 && *token[dash]=='-'))dash++;
 if(dash+3>=count)return -5;
 int rc=decode(r->on,sizeof(r->on),token[4],stop[4]);if(rc)return rc;
 rc=decode(r->type,sizeof(r->type),token[dash+1],stop[dash+1]);if(rc)return rc;
 return decode(r->from,sizeof(r->from),token[dash+2],stop[dash+2]);
}
/* A pathname-visible table excludes an attachment only with positive proof:
 * opening its recorded path reached a different mount in this same table,
 * whose mountpoint covers that path. Failed opens are never omissions.
 * This is narrower than XNU's global mount-object list. Bind aliases remain
 * separate rows when each path still reaches its own attachment. */
static int visible_row(const char *table,size_t n,const struct mount_row *r,uint64_t actual) {
 if(actual==r->id)return 1;
 int found=0,covered=0;
 for(const char *p=table;p<table+n;) {
  const char *end=p;while(end<table+n && *end!='\n')end++;
  struct mount_row other;int rc=row(p,end,&other);if(rc)return rc;
  if(other.id==actual) {
   found++;size_t m=length(other.on),k=length(r->on);
   covered=m<=k && equal(other.on,r->on,m) &&
    (m==k || (m==1 && other.on[0]=='/') || r->on[m]=='/');
  }
  p=end<table+n?end+1:end;
 }
 return found==1 && covered?0:-70;
}
static int namespace_name(char *out,size_t capacity,const char *in,int convert) {
 char scratch[4120]={0};size_t n=length(in);if(n>=4096)return -63;
 for(size_t i=0;i<=n;i++)scratch[i]=in[i];
 if(convert) {
  int (*fn)(void *)=(void *)((uintptr_t)&__linux_syscall+XSIM_UNEXPAND_POINTER_DELTA);
  int rc=fn(scratch);if(rc<0)return translate(rc);
 }
 n=length(scratch);if(n>=capacity)return -63;
 for(size_t i=0;i<=n;i++)out[i]=scratch[i];
 return 0;
}
static int fs_fd(int fd,const struct mount_row *r,struct fs64_record *out) {
 struct sx st={0};int rc=sx(fd,&st);if(rc)return rc;
 if(!(st.mask&0x1000) || st.mount_id!=r->id)return -70;
 uint64_t fs[15]={0};rc=__linux_syscall(138,fd,(long)fs,0,0,0,0);
 if(rc<0)return translate(rc);
 uint32_t pair[2];rc=xsim_filesystem_identity(fd,pair);if(rc)return rc;
 struct fs64_record value={0};
 if(fs[1]>INT32_MAX)return -84;
 value.bsize=(uint32_t)fs[1];value.iosize=(int32_t)fs[1];
 value.blocks=fs[2];value.bfree=fs[3];value.bavail=fs[4];value.files=fs[5];value.ffree=fs[6];
 value.fsid[0]=pair[0];value.fsid[1]=pair[1];
 value.flags=(fs[10]&1?1:0)|(fs[10]&2?8:0)|(fs[10]&4?4:0)|(fs[10]&8?2:0);
 rc=namespace_name(value.on,sizeof(value.on),r->on,1);if(rc)return rc;
 rc=namespace_name(value.from,sizeof(value.from),r->from,r->from[0]=='/');if(rc)return rc;
 rc=namespace_name(value.typename,sizeof(value.typename),r->type,0);if(rc)return rc;
 *out=value;return 0;
}
static int legacy_fs_error(const struct fs64_record *r) {
 if(length(r->on)>=90 || length(r->from)>=90)return -63;
 if(r->blocks>INT64_MAX || r->bfree>INT64_MAX || r->bavail>INT64_MAX || r->files>INT64_MAX || r->ffree>INT64_MAX)return -84;
 return 0;
}
static int pack_fs(void *output,const struct fs64_record *r,int abi) {
 if(abi==1)return copy(output,r,sizeof(*r),1);
 if(abi!=0)return -22;
 int rc=legacy_fs_error(r);if(rc)return rc;
 struct fs_record old={0};old.bsize=r->bsize;old.iosize=r->iosize;
 old.blocks=r->blocks;old.bfree=r->bfree;old.bavail=r->bavail;old.files=r->files;old.ffree=r->ffree;
 old.fsid[0]=r->fsid[0];old.fsid[1]=r->fsid[1];old.flags=r->flags;
 for(size_t i=0;i<16;i++)old.typename[i]=r->typename[i];
 for(size_t i=0;i<=length(r->on);i++)old.on[i]=r->on[i];
 for(size_t i=0;i<=length(r->from);i++)old.from[i]=r->from[i];
 return copy(output,&old,sizeof(old),1);
}
static long pack_fs_table(void *output,size_t bytes,const struct fs64_record *records,size_t count,int abi) {
 if(bytes>INT_MAX || (abi!=0 && abi!=1))return -22;
 size_t stride=abi?sizeof(struct fs64_record):sizeof(struct fs_record);
 size_t copied=output?(bytes/stride<count?bytes/stride:count):0;
 // Reject deterministic legacy conversion failures before copying any row.
 if(!abi)for(size_t i=0;i<copied;i++){int rc=legacy_fs_error(&records[i]);if(rc)return rc;}
 for(size_t i=0;i<copied;i++){int rc=pack_fs((char *)output+i*stride,&records[i],abi);if(rc)return rc;}
 return (long)(output?copied:count);
}
static long statfs_fd(int fd,void *output,int abi) {
 struct sx st={0};int rc=sx(fd,&st);if(rc)return rc;
 if(!(st.mask&0x1000))return -45;
 char *table;size_t n;rc=mount_table(&table,&n);if(rc)return rc;
 struct fs64_record packed={0};int found=0;
 for(const char *p=table;p<table+n;) {
  const char *end=p;while(end<table+n && *end!='\n')end++;
  struct mount_row r;rc=row(p,end,&r);if(rc)break;
  if(r.id==st.mount_id){found++;rc=fs_fd(fd,&r,&packed);if(rc)break;}
  p=end<table+n?end+1:end;
 }
 if(!rc && found!=1)rc=-70;
 if(!rc)rc=unchanged(table,n);
 free(table);return rc?rc:pack_fs(output,&packed,abi);
}
long xsim_identity_statfs(const char *path,void *output,int abi) {
 int fd=pin(-2,path,0);if(fd<0)return fd;
 long rc=statfs_fd(fd,output,abi);__linux_syscall(3,fd,0,0,0,0,0);return rc;
}
long xsim_identity_fstatfs(int fd,void *output,int abi) {
 int held=__linux_syscall(72,fd,1030,0,0,0,0);if(held<0)return translate(held);
 long rc=statfs_fd(held,output,abi);__linux_syscall(3,held,0,0,0,0,0);return rc;
}
long xsim_identity_getfsstat(void *output,size_t bytes,int flags,int abi) {
 if(bytes>INT_MAX || (flags!=1 && flags!=2) || (abi!=0 && abi!=1))return -22;
 char *table;size_t n;int rc=mount_table(&table,&n);if(rc)return rc;
 size_t count=0;for(size_t i=0;i<n;i++)if(table[i]=='\n')count++;
 if(count>4096){free(table);return -23;}
 struct fs64_record *records=malloc((count?count:1)*sizeof(*records));
 if(!records){free(table);return -12;}
 size_t index=0;
 for(const char *p=table;p<table+n;) {
  const char *end=p;while(end<table+n && *end!='\n')end++;
  struct mount_row r;rc=row(p,end,&r);if(rc)break;
  // Linux namespace lookup, without translating the already-Linux mount path.
  int fd=__linux_syscall(257,-100,(long)r.on,0x280000,0,0,0);
  if(fd<0){rc=translate(fd);break;}
  struct sx st={0};rc=sx(fd,&st);
  int visible=rc?rc:(!(st.mask&0x1000)?-45:visible_row(table,n,&r,st.mount_id));
  if(visible<0)rc=visible;
  else if(visible)rc=fs_fd(fd,&r,&records[index]);
  __linux_syscall(3,fd,0,0,0,0,0);
  if(rc)break;
  if(visible)index++;
  p=end<table+n?end+1:end;
 }
 if(!rc)rc=unchanged(table,n);
 free(table);
 // Unsupported rows fail the whole query, including count queries. No raw
 // IDs pass through; only positively covered rows are outside this domain.
 long result=rc?rc:pack_fs_table(output,bytes,records,index,abi);
 free(records);return result;
}
