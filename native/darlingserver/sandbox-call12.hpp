/* Intel Sandbox 300.0 call 12, mode 0x102 only.
 * The caller retains the requesting Process, Thread and saved Darwin subject.
 * No Linux credential, descriptor open mode or NONE profile supplies a grant.
 *
 * XNU xnu-12377.1.9 reference, not a matching kernel build:
 * bsd/vfs/vfs_subr.c:9293-9420,9789-9819,10292-10317.
 */
#ifndef XSIM_SANDBOX_CALL12_HPP
#define XSIM_SANDBOX_CALL12_HPP
#include "xsim-credentials.h"
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <linux/fs.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/vfs.h>
#include <sys/xattr.h>
#include <unistd.h>

namespace XsimSandboxCall12 {
class Descriptor {
    int value_;
public:
    explicit Descriptor(int value = -1) : value_(value) {}
    ~Descriptor() { if (value_ >= 0) close(value_); }
    Descriptor(const Descriptor&) = delete;
    Descriptor& operator=(const Descriptor&) = delete;
    int get() const { return value_; }
    int release() { int result=value_; value_=-1; return result; }
};

// Negative Darwin errors, never unconverted Linux errno values.
inline int error(int linuxError) {
    switch (linuxError) {
        case EBADF: return -9;
        case ENOENT: return -2;
        case ESRCH: return -3;
        case EACCES: return -13;
        case EMFILE: return -24;
        case ENFILE: return -23;
        case ENOMEM: return -12;
        case EAGAIN: return -35;
        default: return -45; // backend or error semantics not qualified
    }
}

struct Handle { unsigned bytes=128; int type=0; unsigned char data[128]{}; };
static_assert(sizeof(unsigned)==4 && sizeof(int)==4);
inline int handle(int fd, bool connectable, Handle& out, int& mount) {
    out=Handle{};
    char proc[64];
    snprintf(proc, sizeof(proc), "/proc/self/fd/%d", fd);
    // Following this procfs magic link retains the fd's actual f_path. Never
    // feed the readlink text to this operation. AT_HANDLE_CONNECTABLE is 0x2.
    int result=name_to_handle_at(connectable ? AT_FDCWD : fd,
        connectable ? proc : "", reinterpret_cast<file_handle*>(&out), &mount,
        connectable ? AT_SYMLINK_FOLLOW|0x2 : AT_EMPTY_PATH);
    return result ? error(errno) : 0;
}
inline uint64_t u64(const unsigned char* p) { uint64_t v; memcpy(&v,p,8); return v; }
inline uint32_t u32(const unsigned char* p) { uint32_t v; memcpy(&v,p,4); return v; }

// Linux btrfs exportfs encodes the dentry's parent under its dentry lock.
// Only the ordinary filesystem tree, root object ID 5, is qualified here.
// A candidate pathname is just a hint. This full parent identity is required.
inline bool matchesParent(const Handle& file, int fm, const Handle& parent, int pm) {
    return fm==pm && file.type==0x1004e && file.bytes==32 &&
        parent.type==0x4d && parent.bytes==20 && u64(file.data+8)==5 &&
        u64(parent.data+8)==5 && u64(file.data+20)==u64(parent.data) &&
        u32(file.data+28)==u32(parent.data+16);
}
inline int retainParent(int file, int& result) {
    result=-1;
    struct stat st{}; struct statfs fs{};
    if (fstat(file,&st) || fstatfs(file,&fs)) return error(errno);
    if (!S_ISREG(st.st_mode) || st.st_nlink!=1 || fs.f_type!=0x9123683e) return -45;
    char proc[64], path[4096];
    snprintf(proc,sizeof(proc),"/proc/self/fd/%d",file);
    ssize_t size=readlink(proc,path,sizeof(path)-1);
    if (size<=0) return error(errno);
    if (size==ssize_t(sizeof(path)-1)) return -45;
    path[size]=0;
    char* slash=strrchr(path,'/');
    if (!slash || slash==path) return -45;
    *slash=0;
    const char* name=slash+1;
    Descriptor parent(open(path,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NONBLOCK));
    if (parent.get()<0) return -45; // an unavailable hint is not a missing vnode
    // Require a connected, single-link entry. Darwin's cached vnode-parent
    // choice under multiple links or after unlink is outside this subset.
    Descriptor entry(openat(parent.get(),name,O_PATH|O_NOFOLLOW|O_CLOEXEC));
    if (entry.get()<0) return -45;
    Handle pf{}, ff{}, ef{}; int pm=0, fm=0, em=0;
    int code=handle(parent.get(),false,pf,pm);
    if (!code) code=handle(entry.get(),false,ef,em);
    if (!code) code=handle(file,true,ff,fm);
    if (code) return code;
    if (!matchesParent(ff,fm,pf,pm) || fm!=em || ef.type!=0x4d || ef.bytes!=20 ||
        memcmp(ff.data,ef.data,20)!=0) return -45;
    struct stat after{};
    if (fstat(file,&after)) return error(errno);
    if (after.st_nlink!=1) return -45;
    result=parent.release();
    return 0;
}

// The ADD_FILE|ADD_SUBDIRECTORY residual is VWRITE. Unknown membership is
// harmless only if ownership decides, or group and other give the same result.
inline int writePermission(const xsim_credentials& subject, const struct stat& st) {
    if (subject.flags & XSIM_CRED_FORK_UNRESOLVED) return -45;
    uint32_t uid=subject.uid[XSIM_EFFECTIVE_ID];
    if (uid==0) return -45; // root, securelevel and entitlement rules unqualified
    if (uid==st.st_uid) return st.st_mode&S_IWUSR ? 0 : -13;
    bool group=st.st_mode&S_IWGRP, other=st.st_mode&S_IWOTH;
    if (group==other) return group ? 0 : -13;
    if (!(subject.flags&XSIM_CRED_MEMBERSHIP_KNOWN) ||
        !(subject.flags&XSIM_CRED_NOMEMBERD) ||
        subject.gmuid!=XSIM_KAUTH_UID_NONE || subject.ngroups<1 ||
        subject.ngroups>XSIM_NGROUPS || subject.group_origin==XSIM_GROUPS_UNKNOWN_AT_ENTRY)
        return -45;
    bool member=false;
    for (uint32_t i=0;i<subject.ngroups;++i) member|=subject.groups[i]==st.st_gid;
    return (member ? group : other) ? 0 : -13;
}
inline bool sameMetadata(const struct stat& a, const struct stat& b) {
    return a.st_dev==b.st_dev && a.st_ino==b.st_ino && a.st_mode==b.st_mode &&
        a.st_uid==b.st_uid && a.st_gid==b.st_gid && a.st_nlink==b.st_nlink &&
        a.st_ctim.tv_sec==b.st_ctim.tv_sec && a.st_ctim.tv_nsec==b.st_ctim.tv_nsec &&
        a.st_mtim.tv_sec==b.st_mtim.tv_sec && a.st_mtim.tv_nsec==b.st_mtim.tv_nsec;
}
inline int authorizeParent(int parent, const xsim_credentials& subject) {
    struct stat before{}, after{}; struct statfs fs{}; struct statvfs mount{};
    if (fstat(parent,&before) || fstatfs(parent,&fs) || fstatvfs(parent,&mount)) return error(errno);
    if (!S_ISDIR(before.st_mode) || fs.f_type!=0x9123683e) return -45;
    if (mount.f_flag&ST_RDONLY) return -30;
    long flags=0;
    if (ioctl(parent,FS_IOC_GETFLAGS,&flags)) return -45;
    // Do not translate Linux flags into invented Darwin immutability answers.
    // The normal btrfs directory has zero flags; EXTENTS is non-policy metadata.
    if (flags & ~long(FS_EXTENT_FL)) return -45;
    // ACLs, Apple security metadata and other policy extensions are unmodeled.
    // Refuse even when ordinary mode bits would grant the operation.
    if (flistxattr(parent,nullptr,0)!=0) return -45;
    if (fstat(parent,&after)) return error(errno);
    if (!sameMetadata(before,after)) return -35;
    return writePermission(subject,after);
}
}
#endif
