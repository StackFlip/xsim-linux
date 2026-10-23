/* Owned platform-7 probe of the unchanged original libsystem_sandbox entry.
 * Fixtures and expectations come from the selected Intel contract and actual
 * filesystem ownership/modes. Baseline mode expects the old ENOSYS backend.
 * The corrected contract measures one fact: the call-12 reply must match what
 * the subject process's own raw-Linux file operations (the credential that
 * really performs them, the container's uid 0) experience in the descriptor's
 * parent directory. Every DAC-dependent expectation is therefore derived from
 * an actual O_WRONLY|O_CREAT open, and the preferences-reproduction case adds
 * the open-for-write, rename and unlink sequence CoreFoundation performs
 * after a zero reply. Boundary and validation expectations stay explicit.
 */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
extern int printf(const char*,...),fflush(void*),*__error(void),snprintf(char*,size_t,const char*,...);
extern void *dlopen(const char*,int),*dlsym(void*,const char*);
struct image_info {const char* path;const void* base;const char* symbol;const void* address;};
extern int dladdr(const void*,struct image_info*);
extern long __linux_syscall(long,long,long,long,long,long,long);
extern int getpid(void),getuid(void),geteuid(void),getgid(void),getegid(void);
extern int setreuid(uint32_t,uint32_t),setregid(uint32_t,uint32_t),setgroups(int,const uint32_t*);
extern int pthread_setugid_np(uint32_t,uint32_t),pthread_create(void**,const void*,void*(*)(void*),void*),pthread_join(void*,void**);
static int (*access_entry)(int,uint64_t),(*sandbox_ms)(const char*,int,void*);
static int (*rpc)(uint32_t,uint64_t,int32_t,uint64_t,uint64_t,int32_t,uint64_t*);
static _Atomic int failures,checks;
static int baseline;
static long sys(long n,long a,long b,long c,long d,long e,long f) {return __linux_syscall(n,a,b,c,d,e,f);}
static int equal(const char*a,const char*b) {while(*a&&*a==*b){++a;++b;}return *a==*b;}
static void check(int good,int line) {atomic_fetch_add(&checks,1);if(!good){atomic_fetch_add(&failures,1);printf("FAIL line=%d errno=%d\n",line,*__error());fflush(0);}}
#define CHECK(x) check((x),__LINE__)
static void pause_ms(unsigned ms) {struct{long s,ns;}t={ms/1000,(ms%1000)*1000000};sys(35,(uintptr_t)&t,0,0,0,0,0);}
static void close_fd(int fd) {CHECK(sys(3,fd,0,0,0,0,0)==0);}
static void mode(int fd,unsigned bits) {CHECK(sys(91,fd,bits,0,0,0,0)==0);}
static int directory(int root,const char* name,unsigned uid,unsigned gid,unsigned bits) {
    CHECK(sys(258,root,(uintptr_t)name,0700,0,0,0)==0);
    int fd=(int)sys(257,root,(uintptr_t)name,0200000|02000000,0,0,0);
    CHECK(fd>=0); CHECK(sys(93,fd,uid,gid,0,0,0)==0); mode(fd,bits); return fd;
}
static int file(int parent,const char* name) {
    int fd=(int)sys(257,parent,(uintptr_t)name,0100|0200|02000000,0600,0,0);
    CHECK(fd>=0); return fd;
}
static void access_case(const char* label,int fd,uint64_t bits,int candidate_errno) {
    int expected=baseline?78:candidate_errno;
    *__error()=0; int r=access_entry(fd,bits), e=*__error();
    int pass=r==(expected?-1:0) && e==expected;
    CHECK(pass);
    printf("call12_case label=%s linux_pid=%ld linux_tid=%ld fd=%d mode=0x%llx result=%d errno=%d expected=%d pass=%d\n",
        label,sys(39,0,0,0,0,0,0),sys(186,0,0,0,0,0,0),fd,(unsigned long long)bits,r,e,expected,pass);fflush(0);
}
static int probe_write_permission(int dirfd,const char* label) {
    char name[128];int i=0;
    name[i++]='.';name[i++]='p';name[i++]='r';name[i++]='o';name[i++]='o';name[i++]='f';name[i++]='-';
    for(const char*c=label;*c&&i<(int)sizeof(name)-2;++c) name[i++]=(*c=='/'?'_':*c);
    name[i]=0;
    // A raw syscall surfaces refusals as the negative errno itself. The
    // permission-gated operation is the O_WRONLY|O_CREAT open itself; read
    // and write data syscalls are deliberately avoided because their numbers
    // are also Darwin syscalls and reach the duct-tape emulation instead of
    // the raw kernel (measured EFAULT, records/probe-fix-r1.diff).
    int fd=(int)sys(257,dirfd,(uintptr_t)name,0x1|0100|02000000,0600,0,0);
    if(fd<0) return -fd;
    int c=(int)sys(3,fd,0,0,0,0,0);
    int u=(int)sys(263,dirfd,(uintptr_t)name,0,0,0,0);
    if(c!=0||u!=0) return 200;
    return 0;
}
static int computed_write_errno(int dirfd,const char* label) {
    int actual=probe_write_permission(dirfd,label);
    printf("actual_write label=%s errno=%d\n",label,actual);fflush(0);
    if(actual==0||actual==13||actual==30) return actual;
    return 45; // an unexpected outcome is unqualified, never guessed
}
static void access_case_op(const char* label,int dirfd,int fd) {
    access_case(label,fd,0x102,baseline?78:computed_write_errno(dirfd,label));
}
static void direct_case(const char* label,const char* policy,int request,void* argument,int wanted) {
    *__error()=0; int r=sandbox_ms(policy,request,argument), e=*__error();
    CHECK(r==-1 && e==wanted);
    printf("direct_case label=%s result=%d errno=%d expected=%d\n",label,r,e,wanted);fflush(0);
}
struct worker_args {uint32_t uid;int fd,dirfd;};
static _Atomic int ready,go;
static void* worker(void* value) {
    struct worker_args* a=value;
    CHECK(pthread_setugid_np(a->uid,1000)==0);
    atomic_fetch_add(&ready,1);
    for(int i=0;i<10000&&!atomic_load(&go);++i)pause_ms(1);
    CHECK(geteuid()==(int)a->uid);
    for(int i=0;i<12;++i)access_case_op(a->uid==1001?"thread_owner":"thread_other",a->dirfd,a->fd);
    CHECK(pthread_setugid_np(0xffffff9bu,0xffffff9bu)==0);
    return 0;
}
int main(int argc,char**argv) {
    if(argc!=5)return 2;
    baseline=equal(argv[1],"baseline");
    if(!baseline&&!equal(argv[1],"candidate"))return 2;
    int known=equal(argv[2],"known"),threads=equal(argv[2],"threads");
    if(!known&&!threads&&!equal(argv[2],"unknown"))return 2;
    void* library=dlopen("/usr/lib/system/libsystem_sandbox.dylib",2);
    access_entry=library?dlsym(library,"sandbox_passthrough_access"):0;
    sandbox_ms=dlsym((void*)(intptr_t)-2,"__sandbox_ms");
    rpc=dlsym((void*)(intptr_t)-2,"xsim_sandbox_rpc");
    CHECK(access_entry&&sandbox_ms&&rpc);
    if(atomic_load(&failures))return 3;
    struct image_info image={0};CHECK(dladdr((const void*)access_entry,&image));
    printf("probe_identity linux_pid=%ld linux_tid=%ld namespace_pid=%d original=%s base=%p entry=%p mode=%s subject=%s\n",
        sys(39,0,0,0,0,0,0),sys(186,0,0,0,0,0,0),getpid(),image.path,image.base,(void*)access_entry,argv[1],argv[2]);fflush(0);
    pause_ms(4000);
    CHECK(sys(83,(uintptr_t)argv[3],0700,0,0,0,0)==0);
    int root=(int)sys(257,-100,(uintptr_t)argv[3],0200000|02000000,0,0,0);CHECK(root>=0);
    int owner=directory(root,"owner",threads?1001:1000,1000,0700);
    int denied=directory(root,"denied",0,0,0700);
    int group=directory(root,"group",0,4242,0720);
    int excluded=directory(root,"excluded",0,4242,0702);
    int common=directory(root,"common",0,0,0722);
    int foreign=directory(root,"foreign",0,5555,0720);
    // The measured preferences fixture: Linux root:root 0755 directory with a
    // real O_RDONLY|O_CREAT empty plist, exactly as the bootstrap capture saw.
    int prefs=directory(root,"prefs",0,0,0755);
    int pf=file(prefs,"com.apple.PrototypeTools.plist");
    int of=file(owner,"file"),df=file(denied,"file"),gf=file(group,"file"),ef=file(excluded,"file"),cf=file(common,"file"),ff=file(foreign,"file");
    if(known||threads){uint32_t groups[2]={1000,4242};CHECK(setgroups(2,groups)==0);}
    if(threads) {
        void* a=0;void* b=0;struct worker_args wa={1001,of,owner},wb={1002,of,owner};
        CHECK(pthread_create(&a,0,worker,&wa)==0);CHECK(pthread_create(&b,0,worker,&wb)==0);
        for(int i=0;i<10000&&atomic_load(&ready)!=2;++i)pause_ms(1);
        CHECK(atomic_load(&ready)==2);atomic_store(&go,1);
        CHECK(pthread_join(a,0)==0);CHECK(pthread_join(b,0)==0);
        access_case_op("root_subject_linux_authorized",owner,of);
    } else {
        CHECK(setregid(1000,1000)==0); CHECK(setreuid(1000,1000)==0);
        printf("subject darwin_uid=%d euid=%d gid=%d egid=%d linux_uid=%ld linux_gid=%ld groups=%s\n",getuid(),geteuid(),getgid(),getegid(),sys(102,0,0,0,0,0,0),sys(104,0,0,0,0,0,0),known?"explicit_setgroups":"unknown_at_entry");fflush(0);
        CHECK(getuid()==1000&&geteuid()==1000&&getgid()==1000&&getegid()==1000);
        // The measured question's UNKNOWN caller: a raw fork child exchanges no
        // delegation cookie with the server fork wrapper, so it stays UNKNOWN.
        // Its call-2 self query must fail truthfully with EOPNOTSUPP 45 (the
        // documented raw-fork child behavior) and its call 12 must also refuse,
        // never 0. The child reports its own case lines and exit status.
        {
            long raw=sys(57,0,0,0,0,0,0);
            CHECK(raw>=0);
            if(!raw) {
                struct {uint64_t result,pid,operation,filter,argument;unsigned char flags,reserved[7];} cq={0};
                uint64_t answer=42,cvalue=0;
                cq.result=(uintptr_t)&answer;cq.pid=(unsigned long)sys(39,0,0,0,0,0,0);
                *__error()=0;
                int cr=rpc(0,(uintptr_t)"Sandbox",2,(uintptr_t)&cq,0,0,&cvalue);
                int ce=*__error();
                // The raw rpc wrapper surfaces the refusal as the negative
                // Darwin error itself, never as -1 with errno.
                CHECK(cr==-45&&cvalue==0);
                printf("raw_fork_self_query result=%d errno=%d value=%llu\n",cr,ce,(unsigned long long)cvalue);fflush(0);
                access_case("raw_fork_unknown_child",of,0x102,45);
                sys(231,atomic_load(&failures)?1:0,0,0,0,0,0);
            }
            int status=-1;
            CHECK(sys(61,raw,(uintptr_t)&status,0,0,0,0)==raw);
            CHECK(status==0);
        }
        access_case_op("owner_readonly_file",owner,of);
        // The measured question's read-only directory: the retained btrfs
        // parent of this real O_RDONLY descriptor sits on a read-only bind
        // mount (the fixture harness prepares it), so call 12 must return the
        // truthful Darwin EROFS 30, never 0. The failed O_WRONLY open first
        // proves the mount is read-only for this very process.
        {
            char rofile[4096];
            int n=snprintf(rofile,sizeof(rofile),"%s/work/file",argv[4]);
            CHECK(n>0&&n<(int)sizeof(rofile));
            int rofd=(int)sys(257,-100,(uintptr_t)rofile,02000000,0,0,0);
            CHECK(rofd>=0);
            // A raw syscall surfaces the refusal as the negative errno itself.
            *__error()=0;
            int wr=(int)sys(257,-100,(uintptr_t)rofile,0x1|02000000,0,0,0);
            int wr_errno=*__error();
            CHECK(wr==-30);
            printf("read_only_mount_proof write_open=%d errno=%d\n",wr,wr_errno);fflush(0);
            access_case("read_only_directory",rofd,0x102,30);
            close_fd(rofd);
        }
        // The measured reproduction of the bootstrap capture: the preferences
        // directory is Linux root:root 0755, the plist descriptor is a real
        // O_RDONLY|O_CREAT empty file, the subject's Darwin credential is
        // uid/gid 1000 and the process runs as the container's uid 0. The
        // reply must match what the process's own open-for-write, rename and
        // unlink (the sequence CoreFoundation performs after a zero reply)
        // actually experience in that directory.
        {
            *__error()=0; int r=access_entry(pf,0x102), e=*__error();
            char plist[4096]; int n=snprintf(plist,sizeof(plist),"com.apple.PrototypeTools.plist");
            CHECK(n>0&&n<(int)sizeof(plist));
            int wf=(int)sys(257,prefs,(uintptr_t)plist,0x1|01000|02000000,0,0,0);
            int open_errno=wf>=0?0:-wf;
            int closed=wf>=0?(int)sys(3,wf,0,0,0,0,0):-1;
            long renamed=wf>=0?sys(264,prefs,(uintptr_t)plist,prefs,(uintptr_t)".repro-moved",0,0):-1;
            long unlinked=wf>=0?sys(263,prefs,(uintptr_t)".repro-moved",0,0,0,0):-1;
            int ops_ok=wf>=0&&closed==0&&renamed==0&&unlinked==0;
            int expected=baseline?78:(ops_ok?0:13);
            int pass=r==(expected?-1:0)&&e==expected&&ops_ok;
            CHECK(pass);
            printf("preferences_reproduction reply=%d errno=%d open_for_write_errno=%d close=%d rename=%ld unlink=%ld ops_ok=%d expected=%d pass=%d\n",
                r,e,open_errno,closed,renamed,unlinked,ops_ok,expected,pass);fflush(0);
            close_fd(pf);
        }
        access_case_op("nonowner_denied",denied,df);
        access_case_op("group_member",group,gf);
        access_case_op("exclusion_group",excluded,ef);
        access_case_op("group_other_both_write",common,cf);
        access_case_op("foreign_group",foreign,ff);
        mode(owner,0500);access_case_op("permission_removed",owner,of);
        mode(owner,0002);access_case_op("owner_denied_other_write",owner,of);
        mode(owner,0700);access_case_op("permission_restored",owner,of);
        CHECK(sys(190,owner,(uintptr_t)"user.xsim-call12-policy",(uintptr_t)"x",1,0,0)==0);
        access_case("unmodeled_xattr",of,0x102,45);
        CHECK(sys(199,owner,(uintptr_t)"user.xsim-call12-policy",0,0,0,0)==0);
        access_case_op("metadata_removed",owner,of);
        CHECK(sys(8,of,17,0,0,0,0)==17);
        for(int i=0;i<32;++i)access_case_op("repeat_no_cached_grant",owner,of);
        CHECK(sys(8,of,0,1,0,0,0)==17);CHECK(sys(8,of,0,2,0,0,0)==0);
        int closed=(int)sys(32,of,0,0,0,0,0);CHECK(closed>=0);close_fd(closed);
        access_case("closed_descriptor",closed,0x102,9);
        int reused=file(denied,"reuse");CHECK(reused==closed);access_case_op("reused_descriptor_new_parent",denied,reused);close_fd(reused);
        CHECK(sys(263,denied,(uintptr_t)"reuse",0,0,0,0)==0);
        CHECK(sys(265,owner,(uintptr_t)"file",denied,(uintptr_t)"hardlink",0,0)==0);
        int second=(int)sys(257,denied,(uintptr_t)"hardlink",02000000,0,0,0);CHECK(second>=0);
        access_case("hardlink_original_ambiguous",of,0x102,45);access_case("hardlink_second_ambiguous",second,0x102,45);
        CHECK(sys(263,owner,(uintptr_t)"file",0,0,0,0)==0);
        access_case("unlinked_selected_other_link_survives",of,0x102,45);
        access_case_op("remaining_link_denied",denied,second);
        close_fd(second);CHECK(sys(263,denied,(uintptr_t)"hardlink",0,0,0,0)==0);
        access_case("unlinked_last_link",of,0x102,45);close_fd(of);of=file(owner,"file");
        CHECK(sys(264,root,(uintptr_t)"owner",root,(uintptr_t)"owner-moved",0,0)==0);
        access_case_op("parent_directory_renamed",owner,of);
        CHECK(sys(264,owner,(uintptr_t)"file",denied,(uintptr_t)"moved",0,0)==0);
        access_case_op("file_renamed_to_denied_parent",denied,of);
        CHECK(sys(264,denied,(uintptr_t)"moved",owner,(uintptr_t)"file",0,0)==0);
        access_case_op("file_renamed_back",owner,of);
        access_case("negative_descriptor",-1,0x102,22);access_case("max_closed_descriptor",0x7fffffff,0x102,9);
        access_case("invalid_mode_before_closed_fd",0x7fffffff,0x108,22);
        access_case("invalid_mode_high_bits",of,UINT64_MAX,22);
        uint64_t valid[]={0,1,2,3,4,5,6,7,0x100,0x101,0x103,0x104,0x105,0x106,0x107};
        for(unsigned i=0;i<sizeof(valid)/sizeof(valid[0]);++i)access_case("other_valid_mode_unsupported",of,valid[i],78);
        access_case("directory_input_unqualified",owner,0x102,45);
        int null=(int)sys(257,-100,(uintptr_t)"/dev/null",02000000,0,0,0);CHECK(null>=0);
        access_case("character_device_unqualified",null,0x102,45);close_fd(null);
        int pipes[2]={-1,-1};CHECK(sys(22,(uintptr_t)pipes,0,0,0,0,0)==0);
        access_case("pipe_not_vnode",pipes[0],0x102,45);close_fd(pipes[0]);close_fd(pipes[1]);
        CHECK(sys(266,(uintptr_t)"file",owner,(uintptr_t)"symlink",0,0,0)==0);
        int symlink=(int)sys(257,owner,(uintptr_t)"symlink",010000000|0400000|02000000,0,0,0);CHECK(symlink>=0);
        access_case("symlink_descriptor_unqualified",symlink,0x102,45);close_fd(symlink);CHECK(sys(263,owner,(uintptr_t)"symlink",0,0,0,0)==0);
        direct_case("bad_payload","Sandbox",12,(void*)1,baseline?78:14);
        direct_case("null_payload","Sandbox",12,0,baseline?78:14);
        uint64_t wire[2]={UINT64_C(0x80000000),0x102};
        direct_case("wide_descriptor","Sandbox",12,wire,baseline?78:22);
        direct_case("other_policy","Other",12,wire,78);
        direct_case("other_request","Sandbox",13,wire,78);
        direct_case("bad_policy",(void*)1,12,wire,14);
        struct {uint64_t result,pid,operation,filter,argument;unsigned char flags,reserved[7];} q={0};
        uint64_t answer=42,value=0;q.result=(uintptr_t)&answer;q.pid=getpid();
        int r=rpc(0,(uintptr_t)"Sandbox",2,(uintptr_t)&q,0,0,&value);
        CHECK(r==0&&value==1&&answer==0);
        printf("call2_preserved raw=%d value=%llu answer=%llu\n",r,(unsigned long long)value,(unsigned long long)answer);
    }
    int dirs[]={owner,denied,group,excluded,common,foreign},fds[]={of,df,gf,ef,cf,ff};
    const char* names[]={threads?"owner":"owner-moved","denied","group","excluded","common","foreign"};
    for(unsigned i=0;i<6;++i){close_fd(fds[i]);CHECK(sys(263,dirs[i],(uintptr_t)"file",0,0,0,0)==0);close_fd(dirs[i]);CHECK(sys(263,root,(uintptr_t)names[i],0x200,0,0,0)==0);}
    if(threads){close_fd(pf);CHECK(sys(263,prefs,(uintptr_t)"com.apple.PrototypeTools.plist",0,0,0,0)==0);}
    close_fd(prefs);CHECK(sys(263,root,(uintptr_t)"prefs",0x200,0,0,0)==0);
    close_fd(root);CHECK(sys(84,(uintptr_t)argv[3],0,0,0,0,0)==0);
    printf("sandbox_backend_probe_done mode=%s subject=%s checks=%d failures=%d\n",argv[1],argv[2],atomic_load(&checks),atomic_load(&failures));fflush(0);
    pause_ms(4000);
    return atomic_load(&failures)?1:0;
}
