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
        struct stat st{}; CHECK(fstat(ad.get(),&st)==0);
        xsim_credentials subject{};
        subject.uid[XSIM_EFFECTIVE_ID]=st.st_uid;
        CHECK(subject.uid[XSIM_EFFECTIVE_ID]!=0);
        CHECK(fchmod(ad.get(),0700)==0); CHECK(authorizeParent(ad.get(),subject)==0);
        CHECK(fchmod(ad.get(),0500)==0); CHECK(authorizeParent(ad.get(),subject)==-13);
        CHECK(fchmod(ad.get(),0700)==0);
        subject.uid[XSIM_EFFECTIVE_ID]=st.st_uid+1;
        CHECK(fchmod(ad.get(),0722)==0); CHECK(authorizeParent(ad.get(),subject)==0);
        CHECK(fchmod(ad.get(),0700)==0); CHECK(authorizeParent(ad.get(),subject)==-13);
        CHECK(fchmod(ad.get(),0720)==0); CHECK(authorizeParent(ad.get(),subject)==-45);
        subject.flags=XSIM_CRED_MEMBERSHIP_KNOWN|XSIM_CRED_NOMEMBERD;
        subject.group_origin=XSIM_GROUPS_SETGROUPS; subject.gmuid=XSIM_KAUTH_UID_NONE;
        subject.ngroups=1; subject.groups[0]=st.st_gid;
        CHECK(authorizeParent(ad.get(),subject)==0);
        subject.groups[0]=st.st_gid+1; CHECK(authorizeParent(ad.get(),subject)==-13);
        CHECK(fchmod(ad.get(),0702)==0); CHECK(authorizeParent(ad.get(),subject)==0);
        subject.groups[0]=st.st_gid; CHECK(authorizeParent(ad.get(),subject)==-13);
        subject.flags=0; CHECK(authorizeParent(ad.get(),subject)==-45);
        CHECK(fsetxattr(ad.get(),"user.xsim-call12-unmodeled","x",1,0)==0);
        CHECK(fchmod(ad.get(),0722)==0); CHECK(authorizeParent(ad.get(),subject)==-45);
        CHECK(fremovexattr(ad.get(),"user.xsim-call12-unmodeled")==0);
        CHECK(authorizeParent(ad.get(),subject)==0);
        // A real POSIX ACL is also outside this backend. Linux changes the
        // mode's group bits when it installs the mask; no mode-only grant.
        const unsigned char acl[]={2,0,0,0,1,0,7,0,255,255,255,255,
            2,0,7,0,208,7,0,0,4,0,0,0,255,255,255,255,
            16,0,7,0,255,255,255,255,32,0,0,0,255,255,255,255};
        CHECK(fsetxattr(ad.get(),"system.posix_acl_access",acl,sizeof(acl),0)==0);
        CHECK(authorizeParent(ad.get(),subject)==-45);
        CHECK(fremovexattr(ad.get(),"system.posix_acl_access")==0);
        subject.uid[XSIM_EFFECTIVE_ID]=0; CHECK(authorizeParent(ad.get(),subject)==-45);
        CHECK(unlinkat(ad.get(),"file",0)==0);
    } else if (!strcmp(argv[1],"pidfd")) {
        xsim_credentials subject{};
        subject.uid[XSIM_EFFECTIVE_ID]=getuid()?getuid():1000;
        if (!getuid()) CHECK(fchown(ad.get(),1000,1000)==0);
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
        Descriptor pinned(retainedFD); CHECK(authorizeParent(pinned.get(),subject)==0);
        Descriptor reused(syscall(SYS_pidfd_getfd,pidfd.get(),original,0));
        int newParent=-1; CHECK(reused.get()>=0 && retainParent(reused.get(),newParent)==0);
        Descriptor denied(newParent); CHECK(authorizeParent(denied.get(),subject)==-13);
        CHECK(write(request[1],"q",1)==1);int status=0;
        CHECK(waitpid(child,&status,0)==child && status==0);close(request[1]);close(answer[0]);
        CHECK(authorizeParent(pinned.get(),subject)==0);
        CHECK(lseek(held.get(),0,SEEK_CUR)==17);
        CHECK(unlinkat(ad.get(),"file",0)==0);
        CHECK(fchmod(bd.get(),0700)==0);CHECK(unlinkat(bd.get(),"replacement",0)==0);
    } else return 2;
    CHECK(rmdir((!strcmp(argv[1],"parent")?moved:a).c_str())==0);
    CHECK(rmdir(b.c_str())==0);
    printf("call12_fixture mode=%s checks=%d failures=%d\n",argv[1],checks,failures);
    return failures?1:0;
}
