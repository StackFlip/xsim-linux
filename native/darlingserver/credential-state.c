/* Actual emulated Darwin credential transitions. Caller privilege is the
 * current effective UID; failed operations preserve the complete old state. */
#include <xsim-credentials.h>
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
    uint32_t *ids=(operation==XSIM_SETGID||operation==XSIM_SETEGID||operation==XSIM_SETREGID)?next.gid:next.uid;
    int result=set_ids(ids,operation,first,second,state->uid[XSIM_EFFECTIVE_ID]==0);
    if(result)return result;
    if((operation==XSIM_SETREUID||operation==XSIM_SETREGID)&&
       ids[XSIM_SAVED_ID]!=UINT32_MAX&&
       (operation==XSIM_SETREUID?state->uid[XSIM_SAVED_ID]:state->gid[XSIM_SAVED_ID])!=first&&
       (operation==XSIM_SETREUID?state->uid[XSIM_SAVED_ID]:state->gid[XSIM_SAVED_ID])!=second)next.changed=1;
    for(unsigned i=0;i<3;i++)if(next.uid[i]!=state->uid[i]||next.gid[i]!=state->gid[i])next.changed=1;
    *state=next;
    return 0;
}
void xsim_credentials_exec(struct xsim_credentials *state)
{
    state->uid[XSIM_SAVED_ID]=state->uid[XSIM_EFFECTIVE_ID];
    state->gid[XSIM_SAVED_ID]=state->gid[XSIM_EFFECTIVE_ID];
    state->changed=0;
}
