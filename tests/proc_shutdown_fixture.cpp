#include <cassert>
#include <atomic>
#include <deque>
#include <mutex>
#include <sys/mman.h>
#include <sys/wait.h>
#include "proc_dirty_state.h"
#include "process_signal.hpp"
#include "process_signal_numbers.h"

struct Event { unsigned events; long data; void *newKqchan; };
constexpr unsigned NOTE_SIGNAL=0x08000000;
struct Note {
    std::mutex _mutex; unsigned _flags=NOTE_SIGNAL|15;
    std::deque<Event> _events; bool _socket=false;
    void _sendNotification() {}
    void notify(unsigned event,long data);
    long take() { if (_events.empty()) return 0; auto n=_events.front().data; _events.pop_front(); return n; }
};
#include "actual_note.inc"

struct task_requested_policy { int trp_terminated; };
struct task_effective_policy {
    int tep_darwinbg,tep_lowpri_cpu,tep_io_tier,tep_tal_engaged;
    int tep_suppressed_cpu,tep_qos_clamp,tep_qos_ceiling,tep_terminated,tep_role;
};
struct task {
    int active,suspend_count,user_stop_count,locked;
    task_requested_policy requested_policy;
    task_effective_policy effective_policy;
};
using task_t=task*;
struct dtape_task_t { task xnu_task; };
constexpr int TASK_UNSPECIFIED=0;
static void task_lock(task_t t) { assert(!t->locked); t->locked=1; }
static void task_unlock(task_t t) { assert(t->locked); t->locked=0; }
#include "actual_terminate.inc"

static volatile sig_atomic_t handled, sender, code;
static void handler(int, siginfo_t *info, void *) { ++handled; sender=info->si_pid; code=info->si_code; }
struct Child { int pid,fd,command,status; };
static Child child(bool blocked) {
    int command[2],status[2]; assert(!pipe(command) && !pipe(status));
    int pid=fork(); assert(pid>=0);
    if (!pid) {
        close(command[1]); close(status[0]);
        if (blocked) {
            struct sigaction action{}; action.sa_sigaction=handler; action.sa_flags=SA_SIGINFO;
            sigemptyset(&action.sa_mask); assert(!sigaction(SIGTERM,&action,nullptr));
            sigset_t set; sigemptyset(&set); sigaddset(&set,SIGTERM); assert(!sigprocmask(SIG_BLOCK,&set,nullptr));
        }
        char c='R'; assert(write(status[1],&c,1)==1);
        while (read(command[0],&c,1)==1) {
            if (c=='P') { sigset_t pending; assert(!sigpending(&pending)); c=sigismember(&pending,SIGTERM)?'Y':'N'; assert(write(status[1],&c,1)==1); }
            if (c=='U') {
                sigset_t set; sigemptyset(&set); sigaddset(&set,SIGTERM); assert(!sigprocmask(SIG_UNBLOCK,&set,nullptr));
                int r[3]={handled,sender,code}; assert(write(status[1],r,sizeof(r))==sizeof(r));
            }
            if (c=='Q') _exit(0);
        }
        _exit(0);
    }
    close(command[0]);close(status[1]);char ready;assert(read(status[0],&ready,1)==1 && ready=='R');
    int fd=syscall(SYS_pidfd_open,pid,0);assert(fd>=0);
    return {pid,fd,command[1],status[0]};
}
static void reaped(Child c,int signal) {
    int status; assert(waitpid(c.pid,&status,0)==c.pid);
    if (signal) assert(WIFSIGNALED(status) && WTERMSIG(status)==signal);
    else assert(WIFEXITED(status) && !WEXITSTATUS(status));
    close(c.fd);close(c.command);close(c.status);
}
static void notes() {
    auto c=child(true);Note one,two;
    auto publish=[&](int sig) { one.notify(NOTE_SIGNAL,sig);two.notify(NOTE_SIGNAL,sig); };
    assert(!Xsim::sendProcessSignal(c.fd,0,0,publish));assert(one.take()==0);
    assert(Xsim::sendProcessSignal(-1,15,15,publish)<0);assert(one.take()==0);
    assert(!Xsim::sendProcessSignal(c.fd,15,15,publish));
    assert(one.take()==1 && two.take()==1); // one successful blocked send
    assert(write(c.command,"P",1)==1);char pending;assert(read(c.status,&pending,1)==1 && pending=='Y');
    for (int i=0;i<3;++i) assert(!Xsim::sendProcessSignal(c.fd,15,15,publish));
    assert(one.take()==3 && two.take()==3); // generation counts despite Linux coalescing
    assert(write(c.command,"U",1)==1);int result[3];assert(read(c.status,result,sizeof(result))==sizeof(result));
    assert(result[0]==1 && result[1]==getpid() && result[2]==SI_USER);
    if (Xsim::signalNeedsHandlerPublication(result[2],result[1],getpid())) publish(15);
    assert(one.take()==0 && two.take()==0); // unblocking does not double-publish
    assert(Xsim::signalNeedsHandlerPublication(SI_USER,getpid()+1,getpid()));
    assert(Xsim::signalNeedsHandlerPublication(SI_QUEUE,getpid()+1,getpid()));
    assert(!Xsim::signalNeedsHandlerPublication(SI_TKILL,getpid()+1,getpid()));
    assert(!Xsim::signalNeedsHandlerPublication(SI_KERNEL,getpid()+1,getpid()));
    assert(write(c.command,"Q",1)==1);reaped(c,0);
}
static int change(xsim_dirty_state &s,int op,unsigned arg,int self=1) {
    int signal=0;int r=xsim_dirty_control(&s,op,arg,self,&signal);assert(!signal);return r;
}
static void state() {
    xsim_dirty_state s{};assert(change(s,3,0)==0);assert(change(s,2,1)==-22);
    assert(change(s,1,2)==-22);assert(change(s,1,7)==0);assert(s.flags==7);
    assert(change(s,3,0)==3);assert(change(s,1,9)==0);assert(change(s,3,0)==11);
    assert(change(s,2,1)==0);assert(change(s,3,0)==15);assert(change(s,2,1)==-37);
    assert(change(s,4,12)==0);assert(s.flags==3 && change(s,3,0)==7);
    assert(change(s,2,0)==0);assert(change(s,3,0)==3);assert(change(s,2,0)==-37);
    assert(change(s,1,19)==0);assert(s.flags==19);assert(change(s,4,16)==0 && s.flags==3);
    assert(change(s,1,23)==-22);assert(change(s,1,64)==-45);assert(change(s,4,1)==-22);
    assert(change(s,2,1,0)==0);assert(change(s,3,0)==3 && xsim_dirty_signal(&s)==15);
    int signal=0;assert(!xsim_dirty_control(&s,2,0,0,&signal) && signal==9 && s.terminated);
    assert(change(s,1,1)==-16 && change(s,2,1)==-16);
    s={};assert(change(s,1,1)==0 && change(s,2,1)==0);assert(change(s,1,32)==0);
    assert(!xsim_dirty_control(&s,2,0,1,&signal) && signal==9);
}
static int deliver(void *context,int signal) {
    auto c=static_cast<Child*>(context);
    return Xsim::sendProcessSignal(c->fd,signal,signal,[](int){});
}
static void terminate() {
    for (int dirty=0;dirty<2;++dirty) {
        auto c=child(false);xsim_dirty_state s{};assert(change(s,1,7)==0);
        if (dirty) assert(change(s,2,1)==0);
        dtape_task_t task{};task.xnu_task.active=1;
        int signal=xsim_dirty_signal(&s);assert(signal==(dirty?15:9));
        assert(xsim_terminate_task(&task,signal,deliver,&c)==signal);reaped(c,signal);
    }
    auto c=child(true);xsim_dirty_state s{};assert(change(s,1,1)==0 && change(s,2,1)==0);
    dtape_task_t task{};task.xnu_task.active=1;
    assert(xsim_terminate_task(&task,xsim_dirty_signal(&s),deliver,&c)==15);s.terminated=1;
    assert(write(c.command,"P",1)==1);char pending;assert(read(c.status,&pending,1)==1 && pending=='Y');
    int signal=0;assert(!xsim_dirty_control(&s,2,0,1,&signal) && signal==9);
    assert(!deliver(&c,signal));reaped(c,9);
    auto failure=[](void*,int){return -1;};
    task={};task.xnu_task.active=1;task.xnu_task.suspend_count=1;
    assert(xsim_terminate_task(&task,15,failure,nullptr)==-45);
    task={};task.xnu_task.active=1;task.xnu_task.effective_policy.tep_role=3;
    assert(xsim_terminate_task(&task,9,failure,nullptr)==-1);
    assert(!task.xnu_task.requested_policy.trp_terminated && task.xnu_task.effective_policy.tep_role==3);
    task.xnu_task.effective_policy.tep_qos_clamp=2;
    assert(xsim_terminate_task(&task,9,failure,nullptr)==-45);
}
int main(int argc,char **argv) { assert(argc==2); if(argv[1][0]=='n') notes();else if(argv[1][0]=='s') state();else terminate(); }
