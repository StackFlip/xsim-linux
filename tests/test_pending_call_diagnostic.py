"""Compile and execute the patched production guard with synthetic host calls."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '.cache/large/kernel-springboard-csidentity-20261109-r1/source/darlingserver'
PATCH = ROOT / 'native/patches/darlingserver-pending-call-diagnostic.patch'


class PendingCallDiagnosticTests(unittest.TestCase):
    def test_production_guard_preserves_calls_and_interrupt_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            for name in ('src/thread.cpp', 'internal-include/darlingserver/call.hpp'):
                target = p / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((BASE / name).read_bytes())
            subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(p), '-i', str(PATCH)], check=True, capture_output=True)
            source = (p / 'src/thread.cpp').read_text()
            guard = source[source.index('void DarlingServer::Thread::setPendingCall'):source.index('std::shared_ptr<DarlingServer::Call> DarlingServer::Thread::activeCall')]
            header = (p / 'internal-include/darlingserver/call.hpp').read_text()
            clock = header[header.index('const std::chrono::steady_clock::time_point _diagnosticCreated'):].split(';', 1)[0] + ';'
            accessors = header[header.index('auto diagnosticCreated()'):header.index('std::shared_ptr<Thread> thread() const;')]
            code = r'''
#include <chrono>
#include <cassert>
#include <memory>
#include <mutex>
#include <queue>
#include <stack>
#include <sstream>
#include <stdexcept>
#include <thread>
#include "saved_reply_ring.hpp"
namespace DarlingServer {
struct Header {int pid=17,tid=23;};
using dserver_rpc_callhdr_t=Header;
struct Call {
 enum class Number:unsigned {Wait=60,InterruptEnter=14,Exit=15};
 Header _header;
 CLOCK
 ACCESSORS
 Number n; explicit Call(Number v):n(v){}
 Number number()const{return n;}
 static const char* callNumberToString(Number n){return n==Number::Wait?"wait":"exit";}
};
struct Process {int id(){return 117;}int nsid(){return 17;}};
struct Thread {
 std::mutex _rwlock;
 std::shared_ptr<Call> _pendingCall,_activeCall;
 std::shared_ptr<Process> _process=std::make_shared<Process>();
 std::queue<std::shared_ptr<Call>> _pendingInterrupts;
 std::stack<int> _interrupts;
 int _tid=123,_nstid=23,_eid=900;
 bool _interruptedForSignal=false,_running=false,_suspended=false,_dead=false,_terminating=false;
 SavedReplyCapture::Ring _replyEvents;
 void _recordReply(const char* kind){SavedReplyCapture::Event e;e.kind=kind;_replyEvents.record(e);}
 void setPendingCall(std::shared_ptr<Call>);
};
struct Log {std::ostringstream out;std::ostream& warning(){return out;}const char* endLog="\n";};
Log threadLog;
}
GUARD
int main(){using namespace DarlingServer;
 Thread t;auto old=std::make_shared<Call>(Call::Number::Wait);
 t.setPendingCall(old);std::this_thread::sleep_for(std::chrono::milliseconds(2));
 auto enter=std::make_shared<Call>(Call::Number::InterruptEnter);
 t.setPendingCall(enter);assert(t._pendingInterrupts.front()==enter);assert(t._pendingCall==old);
 assert(threadLog.out.str().empty());
 auto incoming=std::make_shared<Call>(Call::Number::Exit);
 for(bool frame:{false,true}) {
  if(frame)t._interrupts.push(1);
  try {t.setPendingCall(incoming);assert(false);}catch(const std::runtime_error& e){
   assert(std::string(e.what())=="Thread's pending call overwritten while active");}
  assert(t._pendingCall==old);assert(t._pendingInterrupts.size()==1);
 }
 auto out=threadLog.out.str();
 for(auto token:{"pid=117 darwin_pid=17 tid=123 darwin_tid=23 lifetime=900", "interrupt_active=0", "interrupt_active=1", "existing number=60", "incoming number=15", "request_pid=17 request_tid=23", "pending-call-overwrite seq="})assert(out.find(token)!=std::string::npos);
 auto start=out.find("existing number=60 name=wait age_us=");
 assert(start!=std::string::npos);start+=std::string("existing number=60 name=wait age_us=").size();assert(std::stoll(out.substr(start))>=1000);
 t.setPendingCall(nullptr);assert(!t._pendingCall);
 t.setPendingCall(incoming);assert(t._pendingCall==incoming);
}
'''.replace('CLOCK', clock).replace('ACCESSORS', accessors).replace('GUARD', guard)
            (p / 'test.cpp').write_text(code)
            result = subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-fsanitize=undefined', '-I', str(ROOT / 'tools'), str(p / 'test.cpp'), '-o', str(p / 'test')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            subprocess.run([str(p / 'test')], check=True, capture_output=True)

    def test_patch_is_diagnostic_only(self):
        changes = [line for line in PATCH.read_text().splitlines() if line.startswith(('+', '-')) and not line.startswith(('+++', '---'))]
        self.assertFalse(any(line.startswith('-') for line in changes))
        self.assertFalse(any('throw ' in line or '_pendingCall =' in line for line in changes))
