/* Compiles the actual doWork epilogue with a forced waker holding the XNU
 * lock. The before case tests the initial handoff against the old epilogue,
 * not a claim that the accepted server already held this new lock. */
#include <atomic>
#include <mutex>
#include <queue>
#include <thread>
#include <cstdio>
#include <stdexcept>
#include <libsimple/lock.h>
static libsimple_lock_t publication;
static libsimple_lock_t *unlockMeWhenSuspending=&publication;
static std::mutex xnu_lock;
static std::atomic<bool> attempted, resumed, notified;
static void *currentThreadVar;
static void dtape_thread_exiting(void *) {}
struct DummyLog { template<class T> DummyLog& operator<<(const T&) {return *this;} DummyLog& debug(){return *this;} int endLog; } threadLog;
struct DummyCond { void notify_all(){} };
struct DummyServer { static DummyServer& sharedInstance(){static DummyServer s;return s;}void scheduleThread(int){} };
namespace DarlingServer { using Server=DummyServer; }
using Server=DummyServer;
struct Subject {
 std::mutex _rwlock;
 bool _running=true,_dead=false,_terminating=true;
 int _activeCall=0,_pendingCall=0;void *_dtapeThread=nullptr;
 std::queue<int> _pendingInterrupts;
 DummyCond _runningCondvar;
 int shared_from_this(){return 0;}
 void notifyDead(){std::lock_guard<std::mutex> l(xnu_lock);notified=true;}
 void epilogue(){
#include "epilogue.inc"
 (void)canRelease;
 }
};
int main(){Subject s;libsimple_lock_init(&publication);libsimple_lock_lock(&publication);s._rwlock.lock();std::thread w([&]{std::lock_guard<std::mutex> x(xnu_lock);attempted=true;libsimple_lock_lock(&publication);{std::lock_guard<std::mutex> l(s._rwlock);resumed=!s._running;}libsimple_lock_unlock(&publication);});while(!attempted)std::this_thread::yield();s.epilogue();w.join();std::printf("resumed=%d notified=%d publication_released=%d\n",int(resumed),int(notified),unlockMeWhenSuspending==nullptr);return resumed&&notified&&unlockMeWhenSuspending==nullptr?0:5;}
