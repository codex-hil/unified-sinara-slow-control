"""Finite single-context runtime failure/overload contract; no board claim."""
from pathlib import Path
import subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class KasliRuntime(unittest.TestCase):
 def test_queue_fault_and_watchdog_progress(self):
  source=r'''
#include "runtime.h"
#include <cassert>
using namespace sinara::kasli;
const uint64_t platform_profile=0x1234;
static uint64_t now;
static unsigned feeds,reads,writes,apps;
static bool fail_status=false,bad_abi=false;
static uint32_t capabilities=0x0010085f; // published additive GPIO-only bit
uint64_t platform_us(){return now;}
void platform_init(){}
void platform_watchdog_feed(){++feeds;}
void platform_sleep_us(uint32_t n){now+=n;}
[[noreturn]] void platform_panic(const char*){__builtin_trap();}
bool platform_read(uint32_t a,uint32_t& v){++reads;if(a==0)v=0x53434636;else if(a==4)v=bad_abi?5:0x20000;else if(a==56)v=0x1234;else if(a==60)v=0;else if(a==8)v=capabilities;else if(a==0x2c)v=64;else if(a==12){v=0xdead;return !fail_status;}else return false;return true;}
bool platform_write(uint32_t,uint32_t){++writes;return true;}
namespace sinara::kasli {
void network_start(Runtime&){}
void network_poll(Metrics&){}
void network_results(Runtime&,Metrics&){}
void application_start(){}
void application_loop(){++apps;now+=10;}
}
int main(){
 Queue<unsigned,8> q;for(unsigned i=0;i<8;i++)assert(q.push(i));
 assert(!q.push(99)&&q.drops==1&&q.high_water==8);
 unsigned v;for(unsigned i=0;i<8;i++){assert(q.pop(v)&&v==i);assert(q.push(i+8));}
 for(unsigned i=8;i<16;i++)assert(q.pop(v)&&v==i);
 assert(!q.pop(v));
 Runtime r;assert(r.start());for(unsigned i=0;i<8;i++)assert(r.submit({i,0,0}));
 assert(!r.submit({9,0,0}));for(unsigned i=0;i<8;i++)r.step();
 assert(feeds==8&&apps==8&&writes==0&&r.healthy());
 Result result;for(unsigned i=0;i<8;i++){assert(r.result(result));assert(result.ok&&result.status==0xdead&&result.request.sequence==i);}
 assert(!r.result(result));
 fail_status=true;assert(r.submit({8,0,0}));r.step();
 assert(!r.healthy()&&feeds==8&&r.result(result)&&!result.ok);
 // No implicit re-identify, retry or output writes after a bus error.
 auto before=reads;assert(r.submit({9,0,0}));r.step();assert(reads==before&&feeds==8&&writes==0);
 bad_abi=true;Runtime wrong;assert(!wrong.start());assert(writes==0);
 bad_abi=false;capabilities=0x0010105f;Runtime slots;assert(!slots.start());
 capabilities=0x0010085e;Runtime missing;assert(!missing.start());
}
'''
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'contract.cpp').write_text(source)
   subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(ROOT/'firmware/kasli-runtime/include'),'-I'+str(ROOT/'integrations/esphome/components/sinara_fpga'),str(p/'contract.cpp'),str(ROOT/'firmware/kasli-runtime/src/runtime.cpp'),'-o',str(p/'contract')],check=True)
   subprocess.run([str(p/'contract')],check=True,timeout=5)
