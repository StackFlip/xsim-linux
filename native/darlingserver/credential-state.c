/* Actual emulated Darwin credential transitions. Caller privilege is the
 * current effective UID; failed operations preserve the complete old state.
 * Group semantics follow xnu-12377.1.9 bsd/kern/kern_credential.c. */
#include <xsim-credentials.h>
#include <string.h>
static int set_ids(uint32_t ids[3],uint32_t operation,uint32_t first,uint32_t second,int privileged)
{
    uint32_t real=ids[XSIM_REAL_ID],effective=ids[XSIM_EFFECTIVE_ID],saved=ids[XSIM_SAVED_ID];
    switch(operation) {
    case XSIM_SETUID:case XSIM_SETGID:
        if(first==UINT32_MAX)return privileged?0:-1;
        if(privileged)real=effective=saved=first;
        else if(first==real||first==saved)effective=first;
        else return -1;
        break;
    case XSIM_SETEUID:case XSIM_SETEGID:
        if(first==UINT32_MAX)return privileged?0:-1;
        if(!privileged&&first!=real&&first!=saved&&first!=effective)return -1;
        effective=first;
        break;
    case XSIM_SETREUID:case XSIM_SETREGID:
        if(first!=UINT32_MAX&&!privileged&&first!=real&&first!=effective&&first!=saved)return -1;
        if(second!=UINT32_MAX&&!privileged&&second!=real&&second!=effective&&second!=saved)return -1;
        /* Pinned Darwin setreuid/setregid preserve the saved ID when either
         * requested ID equals it; otherwise it becomes the new effective ID. */
        if(saved!=first&&saved!=second)saved=second==UINT32_MAX?effective:second;
        if(first!=UINT32_MAX)real=first;
        if(second!=UINT32_MAX)effective=second;
        break;
    default:return -45;
    }
    ids[XSIM_REAL_ID]=real;ids[XSIM_EFFECTIVE_ID]=effective;ids[XSIM_SAVED_ID]=saved;
    return 0;
}
/* kauth_cred_change_egid (kern_credential.c:1865-1919): the effective GID is
 * groups[0]; finding the new GID later in the list swaps it with the old one.
 * Displacement opts out of memberd (kern_credential.c:4074-4079). An unknown
 * list cannot show displacement, so it and its membership stay unknown. */
static void change_egid(struct xsim_credentials *state,uint32_t egid)
{
    if(!state->ngroups)return;
    int displaced=1;
    for(uint32_t i=1;i<state->ngroups;i++)
        if(state->groups[i]==egid){state->groups[i]=state->groups[0];displaced=0;break;}
    state->groups[0]=egid;
    if(displaced){state->flags|=XSIM_CRED_NOMEMBERD|XSIM_CRED_MEMBERSHIP_KNOWN;state->gmuid=XSIM_ID_NONE;}
}
static int same_groups(const struct xsim_credentials *a,const struct xsim_credentials *b)
{
    return a->ngroups==b->ngroups&&a->gmuid==b->gmuid&&a->flags==b->flags&&
        !memcmp(a->groups,b->groups,sizeof(a->groups));
}
int xsim_credentials_apply(struct xsim_credentials *state,uint32_t operation,uint32_t first,uint32_t second,uint32_t *value)
{
    if(!state||!value)return -22;
    *value=0;
    switch(operation) {
    case XSIM_GETUID:*value=state->uid[XSIM_REAL_ID];return 0;
    case XSIM_GETEUID:*value=state->uid[XSIM_EFFECTIVE_ID];return 0;
    case XSIM_GETGID:*value=state->gid[XSIM_REAL_ID];return 0;
    case XSIM_GETEGID:*value=state->gid[XSIM_EFFECTIVE_ID];return 0;
    default:break;
    }
    struct xsim_credentials next=*state;
    int group=operation==XSIM_SETGID||operation==XSIM_SETEGID||operation==XSIM_SETREGID;
    uint32_t *ids=group?next.gid:next.uid;
    int result=set_ids(ids,operation,first,second,state->uid[XSIM_EFFECTIVE_ID]==0);
    if(result)return result;
    if(group&&next.gid[XSIM_EFFECTIVE_ID]!=state->gid[XSIM_EFFECTIVE_ID])change_egid(&next,next.gid[XSIM_EFFECTIVE_ID]);
    /* setuid (kern_prot.c:749-756) records the new UID for group membership
     * unless memberd was opted out; seteuid and setreuid keep it. */
    if(operation==XSIM_SETUID&&(next.flags&XSIM_CRED_MEMBERSHIP_KNOWN)&&!(next.flags&XSIM_CRED_NOMEMBERD))next.gmuid=first;
    if((operation==XSIM_SETREUID||operation==XSIM_SETREGID)&&
       ids[XSIM_SAVED_ID]!=UINT32_MAX&&
       (operation==XSIM_SETREUID?state->uid[XSIM_SAVED_ID]:state->gid[XSIM_SAVED_ID])!=first&&
       (operation==XSIM_SETREUID?state->uid[XSIM_SAVED_ID]:state->gid[XSIM_SAVED_ID])!=second)next.changed=1;
    for(unsigned i=0;i<3;i++)if(next.uid[i]!=state->uid[i]||next.gid[i]!=state->gid[i])next.changed=1;
    if(!same_groups(&next,state))next.changed=1;
    *state=next;
    return 0;
}
/* setgroups_internal (kern_prot.c:1355-1395) after its caller checked the
 * count, copied the list and checked privilege. No groups means [0], so the
 * effective GID becomes 0. kauth_cred_model_setgroups (kern_credential.c:
 * 4134-4161) records gmuid; KAUTH_UID_NONE opts out of memberd. Returns 1
 * when the credential changed. */
int xsim_credentials_setgroups(struct xsim_credentials *state,uint32_t count,const uint32_t *groups,uint32_t gmuid,uint32_t origin)
{
    if(count>XSIM_NGROUPS)return -22;
    struct xsim_credentials next=*state;
    memset(next.groups,0,sizeof(next.groups));
    if(count)memcpy(next.groups,groups,count*sizeof(*groups));
    else count=1;
    next.ngroups=count;
    next.gid[XSIM_EFFECTIVE_ID]=next.groups[0];
    next.gmuid=gmuid;
    next.flags=(next.flags&~XSIM_CRED_NOMEMBERD)|XSIM_CRED_MEMBERSHIP_KNOWN|(gmuid==XSIM_ID_NONE?XSIM_CRED_NOMEMBERD:0);
    next.group_origin=origin;
    int changed=!same_groups(&next,state)||next.gid[XSIM_EFFECTIVE_ID]!=state->gid[XSIM_EFFECTIVE_ID];
    if(changed)next.changed=1;
    *state=next;
    return changed;
}
/* kauth_cred_model_setuidgid (kern_credential.c:4256-4284) for settid: one
 * UID and one GID in every slot, the GID as the only group, and the model's
 * memberd opt-out. The process P_SUGID flag is not part of this credential. */
void xsim_credentials_setuidgid(struct xsim_credentials *out,const struct xsim_credentials *model,uint32_t uid,uint32_t gid)
{
    memset(out,0,sizeof(*out));
    for(unsigned i=0;i<3;i++){out->uid[i]=uid;out->gid[i]=gid;}
    out->ngroups=1;out->groups[0]=gid;
    out->group_origin=XSIM_GROUPS_SETTID;
    out->gmuid=XSIM_ID_NONE;
    if(model->flags&XSIM_CRED_MEMBERSHIP_KNOWN) {
        out->flags=XSIM_CRED_MEMBERSHIP_KNOWN|(model->flags&XSIM_CRED_NOMEMBERD);
        if(!(model->flags&XSIM_CRED_NOMEMBERD))out->gmuid=uid;
    }
}
void xsim_credentials_exec(struct xsim_credentials *state)
{
    state->uid[XSIM_SAVED_ID]=state->uid[XSIM_EFFECTIVE_ID];
    state->gid[XSIM_SAVED_ID]=state->gid[XSIM_EFFECTIVE_ID];
    state->changed=0;
}
