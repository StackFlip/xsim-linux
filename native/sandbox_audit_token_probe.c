/* Owned platform-7 probe of the unchanged original libsystem_sandbox
 * audit-token and PID check entries. The measured question: what does the
 * Sandbox call-2 backend answer CoreFoundation's sandbox-message validator
 * queries for a NONE task whose Darwin credential is uid/gid 1000 while its
 * file operations run as the container's uid 0 (the captured cfprefsd split).
 *
 * CoreFoundation's exact call shapes (read-only disassembly of the original
 * image): the "is sender sandboxed" query is (token, NULL, NO_REPORT);
 * user-preference-write is (token, "user-preference-write",
 * NO_REPORT|ALLOW_APPROVAL|filter type 6, path); file-write-data is (token,
 * "file-write-data", CANONICAL|ALLOW_APPROVAL|filter type 1, path). The
 * public constants and the by-value audit token are read from the original
 * library itself; nothing is invented. Baseline mode expects the v82
 * replies, candidate mode the corrected v83 ones; every other control is
 * identical in both modes. The bundled trace fixture (compiled into this
 * probe alone) records the exact wire request and forwards it unchanged.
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
extern int setreuid(uint32_t,uint32_t),setregid(uint32_t,uint32_t);
extern int task_info(uint32_t,int,void*,uint32_t*);
extern uint32_t mach_task_self_;
typedef struct {uint32_t val[8];} audit_token_t;
extern int sandbox_check_by_audit_token(audit_token_t,const char*,int,...);
static int (*check_pid)(int,const char*,int,...);
static int (*rpc)(uint32_t,uint64_t,int32_t,uint64_t,uint64_t,int32_t,uint64_t*);
static _Atomic int failures,checks;
static int candidate,baseline;
static audit_token_t parent_token; /* inherited by the raw-fork child */
static long sys(long n,long a,long b,long c,long d,long e,long f) {return __linux_syscall(n,a,b,c,d,e,f);}
static int equal(const char*a,const char*b) {while(*a&&*a==*b){++a;++b;}return *a==*b;}
static void check(int good,int line) {atomic_fetch_add(&checks,1);if(!good){atomic_fetch_add(&failures,1);printf("FAIL line=%d errno=%d\n",line,*__error());fflush(0);}}
#define CHECK(x) check((x),__LINE__)
static void pause_ms(unsigned ms) {struct{long s,ns;}t={ms/1000,(ms%1000)*1000000};sys(35,(uintptr_t)&t,0,0,0,0,0);}
static int constant(void* library,const char* name) {const int* address=dlsym(library,name);return address?*address:-1;}static void verdict(const char* kind,const char* label,const char* operation,unsigned flags,
                    const char* argument,int result,int error,int wanted) {
    int pass=wanted==0?(result==0&&error==0):(result==-1&&error==wanted);
    CHECK(pass);
    printf("%s label=%s operation=%s flags=0x%x argument=%s result=%d errno=%d expected=%d pass=%d\n",
        kind,label,operation?operation:"NULL",flags,argument?argument:"0",result,error,wanted,pass);
    fflush(0);
}
static void token_case(const char* label,audit_token_t token,const char* operation,int flags,const void* argument,
                       int baseline_errno,int candidate_errno) {
    int wanted=candidate?candidate_errno:baseline_errno;
    *__error()=0;
    int result=sandbox_check_by_audit_token(token,operation,flags,argument),error=*__error();
    verdict("token_case",label,operation,(unsigned)flags,(const char*)argument,result,error,wanted);
}
static void pid_case(const char* label,const char* operation,int flags,const void* argument,
                     int baseline_errno,int candidate_errno) {
    int wanted=candidate?candidate_errno:baseline_errno;
    *__error()=0;
    int result=check_pid(getpid(),operation,flags,argument),error=*__error();
    verdict("pid_case",label,operation,(unsigned)flags,(const char*)argument,result,error,wanted);
}
int main(int argc,char**argv) {
    if(argc!=3)return 2;
    baseline=equal(argv[1],"baseline");
    candidate=equal(argv[1],"candidate");
    if(baseline==candidate)return 2;
    void* library=dlopen("/usr/lib/system/libsystem_sandbox.dylib",2);
    check_pid=library?dlsym(library,"sandbox_check"):0;
    rpc=dlsym((void*)(intptr_t)-2,"xsim_sandbox_rpc");
    CHECK(library&&check_pid&&rpc);
    if(atomic_load(&failures))return 3;
    struct image_info image={0};CHECK(dladdr((const void*)&sandbox_check_by_audit_token,&image));
    if(atomic_load(&failures))return 4;
    int no_report=constant(library,"SANDBOX_CHECK_NO_REPORT");
    int canonical=constant(library,"SANDBOX_CHECK_CANONICAL");
    int allow_approval=constant(library,"SANDBOX_CHECK_ALLOW_APPROVAL");
    CHECK(no_report==0x40000000&&canonical==0x20000000&&allow_approval==0x08000000);
    audit_token_t own={{0}};
    uint32_t count=8;
    *__error()=0;
    int token_result=task_info(mach_task_self_,15,own.val,&count),token_error=*__error();
    CHECK(token_result==0&&count==8&&own.val[5]==(uint32_t)getpid()&&own.val[7]!=0);
    printf("probe_identity linux_pid=%ld linux_tid=%ld namespace_pid=%d original=%s base=%p mode=%s "
           "task_info=%d errno=%d token_pid=%u token_version=%u constants=0x%x/0x%x/0x%x\n",
        sys(39,0,0,0,0,0,0),sys(186,0,0,0,0,0,0),getpid(),image.path,image.base,argv[1],
        token_result,token_error,own.val[5],own.val[7],no_report,canonical,allow_approval);
    fflush(0);
    if(atomic_load(&failures))return 4;
    pause_ms(4000);
    /* The captured cfprefsd subject split: Darwin credential uid/gid 1000,
     * Linux credential the container's uid 0. */
    CHECK(setregid(1000,1000)==0); CHECK(setreuid(1000,1000)==0);
    CHECK(getuid()==1000&&geteuid()==1000&&getgid()==1000&&getegid()==1000);
    printf("subject darwin_uid=%d euid=%d gid=%d egid=%d linux_uid=%ld linux_gid=%ld\n",
        getuid(),geteuid(),getgid(),getegid(),sys(102,0,0,0,0,0,0),sys(104,0,0,0,0,0,0));
    fflush(0);
    /* A preferences-identical fixture: a root-owned 0755 directory with a
     * real empty plist, so the path argument is the real canonical path. */
    CHECK(sys(83,(uintptr_t)argv[2],0700,0,0,0,0)==0);
    int root=(int)sys(257,-100,(uintptr_t)argv[2],0200000|02000000,0,0,0);CHECK(root>=0);
    CHECK(sys(258,root,(uintptr_t)"prefs",0755,0,0,0)==0);
    int prefs=(int)sys(257,root,(uintptr_t)"prefs",0200000|02000000,0,0,0);CHECK(prefs>=0);
    int plist=(int)sys(257,prefs,(uintptr_t)"com.apple.PrototypeTools.plist",0100|02000000,0600,0,0);
    CHECK(plist>=0);
    char path[4096];
    int n=snprintf(path,sizeof(path),"%s/prefs/com.apple.PrototypeTools.plist",argv[2]);
    CHECK(n>0&&n<(int)sizeof(path));
    /* The four measured questions. (a) CoreFoundation's is-sandboxed query;
     * (b) user-preference-write with CoreFoundation's constants; (c)
     * file-write-data with CoreFoundation's constants; (d) the same three
     * shapes by PID. v82 is expected to answer 78 for all of them; the
     * corrected backend answers 0 for a NONE subject. */
    token_case("is_sandboxed_no_report",own,0,no_report,0,78,0);
    token_case("user_preference_write",own,"user-preference-write",no_report|allow_approval|6,path,78,0);
    token_case("file_write_data",own,"file-write-data",canonical|allow_approval|1,path,78,0);
    pid_case("is_sandboxed_no_report_pid",0,no_report,0,78,0);
    pid_case("user_preference_write_pid","user-preference-write",no_report|allow_approval|6,path,78,0);
    pid_case("file_write_data_pid","file-write-data",canonical|allow_approval|1,path,78,0);
    /* Existing call-2 self-query contracts keep their answers in both
     * modes: the library's mach-lookup and mach-task-name preflights and
     * the direct RPC self query. */
    pid_case("mach_lookup_preserved","mach-lookup",no_report|2,"com.apple.runningboard",0,0);
    pid_case("mach_task_name_preserved","mach-task-name",no_report,0,0,0);
    {
        struct {uint64_t result,pid,operation,filter,argument;unsigned char flags,reserved[7];} q={0};
        uint64_t answer=42,value=0;q.result=(uintptr_t)&answer;q.pid=getpid();
        int r=rpc(0,(uintptr_t)"Sandbox",2,(uintptr_t)&q,0,0,&value);
        CHECK(r==0&&value==1&&answer==0);
        printf("call2_preserved raw=%d value=%llu answer=%llu\n",r,(unsigned long long)value,(unsigned long long)answer);
        fflush(0);
    }
    /* Narrowness controls: near-miss shapes that were never measured stay
     * unsupported in both modes. */
    token_case("file_write_data_missing_approval",own,"file-write-data",canonical|1,path,78,78);
    token_case("user_preference_write_missing_approval",own,"user-preference-write",no_report|6,path,78,78);
    pid_case("null_operation_canonical",0,canonical,0,78,78);
    /* Subject-resolution controls. A stale pidversion resolves to no
     * current registered task (78 both modes). An unregistered pid keeps
     * the v82 cross-process refusal 45 and the corrected token contract 78. */
    {
        audit_token_t stale=own; stale.val[7]^=1;
        token_case("stale_pidversion",stale,0,no_report,0,78,78);
        audit_token_t unregistered=own; unregistered.val[5]=999999;
        token_case("unregistered_pid",unregistered,0,no_report,0,45,78);
    }
    /* The UNKNOWN controls. A raw-fork child exchanges no delegation cookie,
     * so it stays an UNKNOWN task: its direct self query refuses (45, both
     * modes) and its audit-token query against the NONE parent's token also
     * refuses through the requester gate (45, both modes). A raw-fork child
     * cannot task_info itself and inherited pipe descriptors are not
     * reliable across its first Darling calls, so the parent names the live
     * child (whose namespace pid equals the raw fork return) in a bounded
     * pidversion scan while the child stays alive: the child's true version
     * resolves the registered UNKNOWN subject and refuses with 45, every
     * other version resolves no current task and keeps 78, and none may
     * ever answer 0. */
    {
        parent_token=own;
        long raw=sys(57,0,0,0,0,0,0);CHECK(raw>=0);
        if(!raw) {
            long mypid=sys(39,0,0,0,0,0,0);
            printf("child_identity raw_pid=%ld\n",mypid);fflush(0);
            token_case("unknown_requests_none_subject",parent_token,0,no_report,0,45,45);
            {
                struct {uint64_t result,pid,operation,filter,argument;unsigned char flags,reserved[7];} cq={0};
                uint64_t answer=42,cvalue=0;
                cq.result=(uintptr_t)&answer;cq.pid=(unsigned long)mypid;
                int cr=rpc(0,(uintptr_t)"Sandbox",2,(uintptr_t)&cq,0,0,&cvalue);
                CHECK(cr==-45&&cvalue==0);
                printf("child_self_query result=%d value=%llu\n",cr,(unsigned long long)cvalue);fflush(0);
            }
            for(unsigned i=0;i<80;++i) {if(i%10==0)printf("child_alive seconds=%u failures=%d\n",i/10,atomic_load(&failures));fflush(0);pause_ms(100);}
            sys(231,atomic_load(&failures)?1:0,0,0,0,0,0);
        }
        uint32_t child_pid=(uint32_t)raw;
        printf("child_pid=%u parent_version=%u\n",child_pid,parent_token.val[7]);fflush(0);
        CHECK(child_pid!=own.val[5]);
        pause_ms(2000);
        int resolved=0,other=0;
        for(unsigned step=1;step<=24;++step) {
            audit_token_t probe_token=own;
            probe_token.val[5]=child_pid;
            probe_token.val[7]=own.val[7]+step;
            *__error()=0;
            int result=sandbox_check_by_audit_token(probe_token,0,no_report,0),error=*__error();
            int pass=baseline?(result==-1&&error==45):(result==-1&&(error==45||error==78));
            CHECK(pass);
            if(error==45)++resolved;
            else ++other;
            printf("token_case label=unknown_subject_version_scan version=%u result=%d errno=%d pass=%d\n",
                own.val[7]+step,result,error,pass);
            fflush(0);
        }
        CHECK((candidate&&resolved==1&&other==23)||(baseline&&resolved==24));
        int status=-1;
        CHECK(sys(61,raw,(uintptr_t)&status,0,0,0,0)==raw);
        CHECK(status==0);
    }
    CHECK(sys(3,plist,0,0,0,0,0)==0);
    CHECK(sys(263,prefs,(uintptr_t)"com.apple.PrototypeTools.plist",0,0,0,0)==0);
    CHECK(sys(3,prefs,0,0,0,0,0)==0);
    CHECK(sys(263,root,(uintptr_t)"prefs",0x200,0,0,0)==0);
    CHECK(sys(3,root,0,0,0,0,0)==0);CHECK(sys(84,(uintptr_t)argv[2],0,0,0,0,0)==0);
    printf("sandbox_audit_token_probe_done mode=%s checks=%d failures=%d\n",argv[1],atomic_load(&checks),atomic_load(&failures));
    fflush(0);
    pause_ms(4000);
    return atomic_load(&failures)?1:0;
}
