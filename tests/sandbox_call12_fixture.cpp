#include "darlingserver/sandbox-call12.hpp"
#include <cstdlib>
#include <string>
#include <sys/syscall.h>
#include <sys/wait.h>
using namespace XsimSandboxCall12;
static int failures, checks;
#define CHECK(x) do { ++checks; if (!(x)) { ++failures; printf("FAIL line=%d %s errno=%d\n",__LINE__,#x,errno); } } while (0)

int main(int argc,char** argv) {
    if (argc!=3) return 2;
    std::string root=argv[2], a=root+"/a", b=root+"/b", moved=root+"/renamed-a";
    CHECK(mkdir(a.c_str(),0700)==0); CHECK(mkdir(b.c_str(),0700)==0);
    Descriptor ad(open(a.c_str(),O_RDONLY|O_DIRECTORY|O_CLOEXEC));
    Descriptor bd(open(b.c_str(),O_RDONLY|O_DIRECTORY|O_CLOEXEC));
    Descriptor file(openat(ad.get(),"file",O_CREAT|O_EXCL|O_RDONLY|O_CLOEXEC,0600));
    CHECK(ad.get()>=0 && bd.get()>=0 && file.get()>=0);
    struct statfs fs{}; CHECK(fstatfs(file.get(),&fs)==0);
    if (fs.f_type!=0x9123683e) { puts("SKIP requires btrfs"); return 77; }
    auto retained=[&](int expected) {
        int p=-1; CHECK(retainParent(file.get(),p)==0);
        Descriptor held(p); struct stat actual{}, wanted{};
        CHECK(p>=0 && fstat(p,&actual)==0 && fstat(expected,&wanted)==0);
        CHECK(actual.st_ino==wanted.st_ino && actual.st_dev==wanted.st_dev);
    };
    if (!strcmp(argv[1],"parent")) {
        retained(ad.get());
        CHECK(rename(a.c_str(),moved.c_str())==0); retained(ad.get());
        CHECK(linkat(ad.get(),"file",bd.get(),"other",0)==0);
        int ambiguous=-1;
        CHECK(retainParent(file.get(),ambiguous)==-45 && ambiguous==-1);
        Descriptor second(openat(bd.get(),"other",O_RDONLY|O_CLOEXEC));
        Handle selected{}, wrong{}; int sm=0, wm=0;
        CHECK(handle(second.get(),true,selected,sm)==0);
        CHECK(handle(ad.get(),false,wrong,wm)==0);
        CHECK(!matchesParent(selected,sm,wrong,wm));
        CHECK(unlinkat(bd.get(),"other",0)==0); retained(ad.get());
        CHECK(renameat(ad.get(),"file",bd.get(),"moved")==0); retained(bd.get());
        CHECK(unlinkat(bd.get(),"moved",0)==0);
        CHECK(retainParent(file.get(),ambiguous)==-45 && ambiguous==-1);
        int rejected=-1;
        CHECK(retainParent(-1,rejected)==-9 && rejected==-1);
        Descriptor null(open("/dev/null",O_RDONLY|O_CLOEXEC));
        CHECK(retainParent(null.get(),rejected)==-45 && rejected==-1);
        CHECK(retainParent(ad.get(),rejected)==-45 && rejected==-1);
    } else if (!strcmp(argv[1],"permissions")) {
        // The DAC evaluation uses the operating credential that performs the
        // file operations (sandbox-call12.hpp), so the synthetic subjects are
        // OperatingCredential values and the real-subject cases read this
        // process's own /proc status through authorizeParent.
        struct stat st{}; CHECK(fstat(ad.get(),&st)==0);
        CHECK(st.st_uid!=0);
        OperatingCredential op{};
        CHECK(captureOperating((long)getpid(),(long)syscall(SYS_gettid),op)==0);
        CHECK(op.uid[3]==st.st_uid); // fixture directory is owned by this uid
        CHECK(op.dacOverride==0);    // the test runs unprivileged
        // Real-subject integration: this process owns the directory.
        CHECK(fchmod(ad.get(),0700)==0); CHECK(authorizeParent(ad.get(),(long)getpid(),(long)syscall(SYS_gettid))==0);
        CHECK(fchmod(ad.get(),0500)==0); CHECK(authorizeParent(ad.get(),(long)getpid(),(long)syscall(SYS_gettid))==-13);
        CHECK(fchmod(ad.get(),0700)==0);
        // Synthetic operating credentials: uid[3] is the filesystem uid.
        // Membership is controlled from zero: the captured real list and the
        // real filesystem gid are replaced by the synthetic cases below.
        op.groupCount=0; op.gid[3]=0xffffffffu;
        op.uid[3]=st.st_uid;
        auto withMode=[&](unsigned m){CHECK(fchmod(ad.get(),m)==0);CHECK(fstat(ad.get(),&st)==0);};
        withMode(0700); CHECK(writePermissionOperating(op,st)==0);
        withMode(0500); CHECK(writePermissionOperating(op,st)==-13);
        op.uid[3]=st.st_uid+1;
        op.gid[3]=st.st_gid+1; // foreign filesystem gid: no membership yet
        withMode(0722); CHECK(writePermissionOperating(op,st)==0);
        withMode(0700); CHECK(writePermissionOperating(op,st)==-13);
        withMode(0720); CHECK(writePermissionOperating(op,st)==-13);
        op.groups[op.groupCount++]=st.st_gid; // membership via the list
        CHECK(writePermissionOperating(op,st)==0);
        op.groups[op.groupCount-1]=st.st_gid+1; CHECK(writePermissionOperating(op,st)==-13);
        op.gid[3]=st.st_gid; op.groupCount=0; // membership via the filesystem gid
        CHECK(writePermissionOperating(op,st)==0);
        op.gid[3]=st.st_gid+1;
        withMode(0702); CHECK(writePermissionOperating(op,st)==0);
        op.gid[3]=st.st_gid; CHECK(writePermissionOperating(op,st)==-13);
        op.uid[3]=0; op.dacOverride=1; // CAP_DAC_OVERRIDE bypasses the bits
        CHECK(writePermissionOperating(op,st)==0);
        op.dacOverride=0; // uid 0 without the override takes the ordinary bits
        CHECK(writePermissionOperating(op,st)==-13);
        // Guest user.* extended attributes are allowed; ACLs and non-user attributes still refuse.
        CHECK(fchmod(ad.get(),0722)==0);
        CHECK(fsetxattr(ad.get(),"user.xsim-call12-user","x",1,0)==0);
        CHECK(authorizeParent(ad.get(),(long)getpid(),(long)syscall(SYS_gettid))==0);
        auto nonUser=[](const char* list,size_t len){
            return visibleNonUserXattrs(0,[=](int,char* b,size_t s)->ssize_t{
                if(s<len){errno=ERANGE;return -1;}
                memcpy(b,list,len);return ssize_t(len);
            });
        };
        CHECK(nonUser("security.selinux\0",17)==1);
        CHECK(nonUser("trusted.overlay.opaque\0",23)==1);
        CHECK(nonUser("user.a\0system.posix_acl_access\0",31)==1);
        CHECK(nonUser("user.a\0user.b\0",14)==0);
        CHECK(nonUser("user.\0",6)==1);
        // A real POSIX ACL is also outside this backend. Linux changes the
        // mode's group bits when it installs the mask; no mode-only grant.
        unsigned char acl[]={2,0,0,0,1,0,7,0,255,255,255,255,
            2,0,7,0,0,0,0,0,4,0,0,0,255,255,255,255,
            16,0,7,0,255,255,255,255,32,0,0,0,255,255,255,255};
        // The named user must be mapped in the test's user namespace. A
        // named owner entry still retains a real extended ACL on Linux.
        const uid_t namedUid=getuid();
        for (unsigned i=0;i<4;++i) acl[16+i]=static_cast<unsigned char>(namedUid>>(8*i));
        CHECK(fsetxattr(ad.get(),"system.posix_acl_access",acl,sizeof(acl),0)==0);
        unsigned char storedAcl[sizeof(acl)]{};
        CHECK(fgetxattr(ad.get(),"system.posix_acl_access",storedAcl,sizeof(storedAcl))==ssize_t(sizeof(acl)) &&
              memcmp(storedAcl,acl,sizeof(acl))==0);
        CHECK(authorizeParent(ad.get(),(long)getpid(),(long)syscall(SYS_gettid))==-45);
        CHECK(fremovexattr(ad.get(),"user.xsim-call12-user")==0);
        CHECK(fremovexattr(ad.get(),"system.posix_acl_access")==0);
        CHECK(authorizeParent(ad.get(),(long)getpid(),(long)syscall(SYS_gettid))==0);
        CHECK(unlinkat(ad.get(),"file",0)==0);
    } else if (!strcmp(argv[1],"pidfd")) {
        Descriptor replacement(openat(bd.get(),"replacement",O_CREAT|O_EXCL|O_RDONLY|O_CLOEXEC,0600));
        CHECK(replacement.get()>=0);
        CHECK(fchmod(bd.get(),0500)==0);
        int original=file.release(), request[2], answer[2];
        CHECK(pipe(request)==0 && pipe(answer)==0);
        pid_t child=fork(); CHECK(child>=0);
        if (!child) {
            close(request[1]);close(answer[0]);char command=0;
            if (read(request[0],&command,1)!=1) _exit(10);
            if (command=='q') _exit(0);
            off_t offset=lseek(original,0,SEEK_CUR);
            close(original);
            if (dup2(replacement.get(),original)!=original) _exit(11);
            if (write(answer[1],&offset,sizeof(offset))!=sizeof(offset)) _exit(12);
            if (read(request[0],&command,1)!=1 || command!='q') _exit(13);
            _exit(0);
        }
        close(request[0]);close(answer[1]);close(original);
        Descriptor pidfd(syscall(SYS_pidfd_open,child,0));
        Descriptor held(pidfd.get()<0?-1:syscall(SYS_pidfd_getfd,pidfd.get(),original,0));
        if (held.get()<0 && (errno==EPERM || errno==ENOSYS)) {
            CHECK(write(request[1],"q",1)==1);int status=0;CHECK(waitpid(child,&status,0)==child && status==0);
            close(request[1]);close(answer[0]);puts("SKIP pidfd_getfd unavailable");return 77;
        }
        CHECK(held.get()>=0); CHECK(lseek(held.get(),17,SEEK_SET)==17);
        CHECK(write(request[1],"r",1)==1);off_t offset=-1;
        CHECK(read(answer[0],&offset,sizeof(offset))==sizeof(offset) && offset==17);
        int retainedFD=-1; CHECK(retainParent(held.get(),retainedFD)==0);
        Descriptor pinned(retainedFD);
        CHECK(authorizeParent(pinned.get(),(long)getpid(),(long)syscall(SYS_gettid))==0);
        Descriptor reused(syscall(SYS_pidfd_getfd,pidfd.get(),original,0));
        int newParent=-1; CHECK(reused.get()>=0 && retainParent(reused.get(),newParent)==0);
        Descriptor denied(newParent);
        CHECK(authorizeParent(denied.get(),(long)getpid(),(long)syscall(SYS_gettid))==-13);
        CHECK(write(request[1],"q",1)==1);int status=0;
        CHECK(waitpid(child,&status,0)==child && status==0);close(request[1]);close(answer[0]);
        CHECK(authorizeParent(pinned.get(),(long)getpid(),(long)syscall(SYS_gettid))==0);
        CHECK(lseek(held.get(),0,SEEK_CUR)==17);
        CHECK(unlinkat(ad.get(),"file",0)==0);
        CHECK(fchmod(bd.get(),0700)==0);CHECK(unlinkat(bd.get(),"replacement",0)==0);
    } else return 2;
    CHECK(rmdir((!strcmp(argv[1],"parent")?moved:a).c_str())==0);
    CHECK(rmdir(b.c_str())==0);
    printf("call12_fixture mode=%s checks=%d failures=%d\n",argv[1],checks,failures);
    return failures?1:0;
}
