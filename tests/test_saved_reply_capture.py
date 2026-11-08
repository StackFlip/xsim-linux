"""Qualify bounded ring, production guard and Darwin interrupt probe."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from tools.observe_saved_reply import instrument
from tools import build_saved_reply_provider, run_saved_reply_probe
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'.cache/large/kernel-thread-policy-get-20261108-r1/source/darlingserver'
class SavedReplyTests(unittest.TestCase):
 def test_probe_compiles(self):
  with tempfile.TemporaryDirectory() as d:
   subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-c',str(ROOT/'tools/saved_reply_probe.c'),'-o',d+'/p.o'],check=True,capture_output=True)
 def test_guard_and_ring(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)
   for name in ['src/thread.cpp','src/call.cpp','internal-include/darlingserver/thread.hpp']:
    (p/name).parent.mkdir(parents=True,exist_ok=True)
    (p/name).write_bytes((BASE/name).read_bytes())
   instrument(p)
   src=(p/'src/call.cpp').read_text()
   start=src.index('if (thread->_interrupts.top().savedReply)')
   end=src.index('\n\t\t\t\tthread->_recordReply("save-client"',start)
   guard=src[start:end]
   methods=(p/'src/thread.cpp').read_text().split('// Called only while this thread')[1]
   methods='// Called only while this thread'+methods
   code='''
#include "saved_reply_ring.hpp"
#include <cassert>
#include <iostream>
#include <optional>
#include <stack>
#include <queue>
#include <memory>
#include <vector>
#include <stdexcept>
#include <filesystem>
#include <fstream>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
namespace DarlingServer {
struct Log {Log(const char*){} const char* endLog="\\n";std::ostream& warning(){return std::cout;}};
struct Address {sockaddr_un value{};size_t size=0;const sockaddr_un& raw()const{return value;}size_t rawSize()const{return size;}};
struct Message {
 std::vector<unsigned char> bytes;Address addr;
 Message(unsigned n,int c,Address a):bytes(8),addr(a){memcpy(bytes.data(),&n,4);memcpy(bytes.data()+4,&c,4);}
 const auto& data()const{return bytes;}std::vector<int> descriptors()const{return {7,8};}Address address()const{return addr;}
};
struct Call {int number(){return 60;}};
struct Process {int id(){return getpid();}int nsid(){return 143;}};
struct Frame {std::optional<Message> savedReply;std::shared_ptr<Call> interruptedCall;};
struct Thread {
 SavedReplyCapture::Ring _replyEvents;
 std::stack<Frame> _interrupts;std::queue<int> _pendingInterrupts;
 std::shared_ptr<Process> _process=std::make_shared<Process>();
 std::shared_ptr<Call> _activeCall,_pendingCall;std::optional<Message> _pendingSavedReply;
 unsigned _eid=42;int _tid=12,_nstid=13;
 void _recordReply(const char*,const Message* = nullptr);
 void _dumpReplyCollision(const Message&);
};
}
'''+methods+'''
int main(){using namespace DarlingServer;Thread t;auto thread=&t;
 Address a;a.value.sun_family=AF_UNIX;
 auto name="reply-fixture-"+std::to_string(getpid());
 memcpy(a.value.sun_path+1,name.data(),name.size());a.size=offsetof(sockaddr_un,sun_path)+1+name.size();
 int fd=socket(AF_UNIX,SOCK_DGRAM,0);assert(fd>=0);assert(bind(fd,(sockaddr*)&a.value,a.size)==0);
 Message replyToSave(14,0,a);
 SavedReplyCapture::recordUnowned(replyToSave);
 for(int i=0;i<80;++i)t._recordReply("older");
 t._interrupts.push(Frame{Message(60,14,a),std::make_shared<Call>()});
 try {
'''+guard+'''
 assert(false);
 }catch(const std::runtime_error& e){assert(std::string(e.what())=="Client-pushed reply overwriting existing saved reply");}
 unsigned number;memcpy(&number,t._interrupts.top().savedReply->data().data(),4);assert(number==60);
 close(fd);
}
'''
   (p/'test.cpp').write_text(code)
   subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=undefined','-I',str(ROOT/'tools'),str(p/'test.cpp'),'-o',str(p/'test')],check=True,capture_output=True)
   r=subprocess.run([str(p/'test')],check=True,capture_output=True,text=True)
   self.assertEqual(sum(' seq=' in line for line in r.stdout.splitlines()),65)
   self.assertIn('collision-existing',r.stdout)
   self.assertIn('number=60 code=14 length=8 descriptors=2',r.stdout)
   self.assertIn('sender_socket fd=',r.stdout)
   self.assertIn(' inode=',r.stdout)
   self.assertIn('collision-incoming',r.stdout)
   self.assertIn('send-unowned',r.stdout)
   self.assertIn('pid=-1 darwin_pid=-1 tid=-1 darwin_tid=-1',r.stdout)
   if __import__('os').environ.get('XSIM_SAVE_REPLY_FIXTURE'):
    Path(__import__('os').environ['XSIM_SAVE_REPLY_FIXTURE']).write_text(r.stdout)
 def test_runner_cli(self):
  subprocess.run(['python3','-m','tools.run_saved_reply_probe','--help'],cwd=ROOT,check=True,capture_output=True)
