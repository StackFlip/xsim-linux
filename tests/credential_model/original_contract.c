/* Expectations come from read-only XNU xnu-12377.1.9, independently of the
 * implementation header: kauth.h:64-65, kern_prot.c:726-755,805-812,
 * 861-915,974-989,1038-1046,1098-1151,1188-1204 and 1355-1394;
 * kern_credential.c:4019-4044,4075-4089,4155-4162. No daemon executes.
 */
#include <darlingserver/duct-tape.h>
#include <stdio.h>
#include <string.h>
#include "model_env.h"
extern long xsim_sys_settid(uint32_t,uint32_t),xsim_sys_gettid(uint32_t*,uint32_t*);
extern long xsim_sys_getuid(void),xsim_sys_geteuid(void),xsim_sys_getegid(void);
extern long xsim_sys_initgroups(uint32_t,const uint32_t*,uint32_t);
extern long xsim_sys_getgroups(uint32_t,uint32_t*);
static int checks,failures;
#define CHECK(label,condition) do {int ok=!!(condition);checks++;failures+=!ok;printf("contract name=%s pass=%d\n",label,ok);} while(0)
static struct xsim_credentials root(void) {
    struct xsim_credentials c={0};c.gmuid=0xffffff9bu;return c;
}
int main(void) {
    const uint32_t real_none=0xffffff9bu,minus_one=0xffffffffu;
    for(int privilege=0;privilege<2;privilege++) for(int override=0;override<2;override++)
    for(int sentinel=0;sentinel<2;sentinel++) {
        dtape_task_t task;dtape_thread_t t;struct xsim_credentials c=root();
        model_task_init(&task,100,&c);model_thread_init(&t,&task,100);model_use(&task,&t,100);
        if(override)CHECK("setup_override",xsim_sys_settid(501,20)==0);
        if(!privilege)for(int i=0;i<3;i++)task.credentials.uid[i]=1000;
        struct xsim_credentials prior=t.thread_credential.cred;
        long result=xsim_sys_settid(sentinel?minus_one:real_none,real_none);
        int expected=!privilege?-1:sentinel?(override?-1:0):(override?0:-1);
        CHECK("settid_result",result==expected);
        if(result)CHECK("settid_refusal_preserves",t.thread_credential.present==(unsigned)override&&
            !memcmp(&prior,&t.thread_credential.cred,sizeof(prior)));
        else if(!sentinel)CHECK("real_revert_removes_override",!t.thread_credential.present);
        else CHECK("minus_one_is_override_identity",t.thread_credential.present&&
            t.thread_credential.cred.uid[1]==0xffffffffu&&t.thread_credential.cred.gid[1]==0xffffff9bu);
    }
    dtape_task_t nd;dtape_thread_t worker;struct xsim_credentials c=root();
    model_task_init(&nd,200,&c);model_thread_init(&worker,&nd,200);model_use(&nd,&worker,200);
    const uint32_t saved[]={0,1,2};
    /* Host notifyd _path_stat's captured call order. Its directory-based
     * getgroups$DARWIN_EXTSN is represented by the independent saved list. */
    for(unsigned client=0;client<2;client++) {
        uint32_t uid=client?501:1000,gid=client?30:20,groups[]={gid,4242};
        CHECK("path_stat_initgroups_client",xsim_sys_initgroups(2,groups,uid)==0);
        CHECK("path_stat_assume_client",xsim_sys_settid(uid,gid)==0);
        CHECK("path_stat_checks_this_client",xsim_sys_getuid()==uid&&xsim_sys_getegid()==gid);
        CHECK("path_stat_revert_literal",xsim_sys_settid(0xffffff9bu,0xffffff9bu)==0);
        CHECK("path_stat_restore_initgroups",xsim_sys_initgroups(3,saved,0)==0);
        uint32_t list[16]={0},u=0,g=0;
        CHECK("path_stat_override_absent",xsim_sys_gettid(&u,&g)==-3);
        CHECK("path_stat_process_restored",xsim_sys_getuid()==0&&xsim_sys_getegid()==0&&
            nd.credentials.ngroups==3&&!memcmp(nd.credentials.groups,saved,sizeof(saved)));
        CHECK("path_stat_thread_groups_restored",xsim_sys_getgroups(16,list)==3&&!memcmp(list,saved,sizeof(saved)));
    }
    CHECK("gmuid_none_initgroups",xsim_sys_initgroups(3,saved,0xffffff9bu)==0&&
        nd.credentials.gmuid==0xffffff9bu&&(nd.credentials.flags&1u));
    CHECK("gmuid_minus_one_participates",xsim_sys_initgroups(3,saved,0xffffffffu)==0&&
        nd.credentials.gmuid==0xffffffffu&&!(nd.credentials.flags&1u));
    for(unsigned op=XSIM_SETUID;op<=XSIM_SETREGID;op++) {
        for(int privilege=0;privilege<2;privilege++)for(int sentinel=0;sentinel<2;sentinel++) {
            struct xsim_credentials state=root();uint32_t value=9;
            state.uid[0]=state.uid[1]=state.uid[2]=privilege?0:1000;
            state.gid[0]=state.gid[1]=state.gid[2]=20;
            state.gmuid=1000;state.flags=2u;
            struct xsim_credentials before=state;
            uint32_t a=sentinel?minus_one:real_none;
            int dual=op==XSIM_SETREUID||op==XSIM_SETREGID;
            int expected=privilege||dual?0:-1;
            int result=xsim_credentials_apply(&state,op,a,a,&value);
            CHECK("identity_setter_permission",result==expected);
            if(result)CHECK("identity_refusal_preserves",!memcmp(&state,&before,sizeof(state)));
            else {
                const uint32_t *ids=op==XSIM_SETGID||op==XSIM_SETEGID||op==XSIM_SETREGID?state.gid:state.uid;
                const uint32_t *old=op==XSIM_SETGID||op==XSIM_SETEGID||op==XSIM_SETREGID?before.gid:before.uid;
                CHECK("api_specific_none",ids[0]==((sentinel&&!dual&&(op==XSIM_SETUID||op==XSIM_SETGID))?minus_one:old[0])&&
                    ids[1]==(sentinel&&!dual?minus_one:old[1]));
                if(dual)CHECK("no_change_sentinel_keeps_sugid_clear",state.changed==0);
                if(op==XSIM_SETUID)CHECK("setuid_gmuid",state.gmuid==a&&((state.flags&1u)!=0)==!sentinel);
            }
        }
    }
    printf("contract checks=%d failures=%d\n",checks,failures);return failures?1:0;
}
