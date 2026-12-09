// SPDX-License-Identifier: MIT
#include <cassert>
#include <map>
#include <vector>
#include <deque>
#include "framing.h"
#include "serprog.h"
using namespace sinara;
struct Quad:stm::Quad {
  std::map<uint32_t,uint32_t> regs{{0xf00,0},{0xf08,v2::TRANSPORT_ID},{0xf0c,100000000}};
  unsigned calls=0,writes=0,aborts=0,fail_call=0;uint32_t tick=0;
  bool transfer(uint8_t op,uint32_t a,uint8_t dummy,const uint8_t *tx,uint8_t *rx,size_t n,uint32_t timeout)override {
    calls++;assert(n==4&&timeout==10);
    if(op==0x32){assert(tx&&!rx&&dummy==0);writes++;}
    else assert(op==0x0b&&!tx&&rx&&dummy==8);
    if(fail_call==calls)return false;
    if(tx){uint32_t v=uint32_t(tx[0])<<24|uint32_t(tx[1])<<16|uint32_t(tx[2])<<8|tx[3];
      regs[a]=v;if(a==0xf04)regs[0xf00]=0;
    }else{uint32_t v=regs[a];for(int i=0;i<4;i++)rx[i]=v>>(24-8*i);}
    return true;
  }
  bool abort_and_reset()override{aborts++;return true;}
  uint32_t now()override{return tick++;}
};
struct Bus:v2::Bus {
  std::map<uint32_t,uint32_t> regs{{0,v2::MAGIC},{4,v2::ABI},{8,0x10083f},{0x2c,16}};
  std::vector<std::pair<uint32_t,uint32_t>> writes;
  uint32_t tick=0;bool fail=false;unsigned reads=0,recoveries=0;
  bool read(uint32_t a,uint32_t &v)override{reads++;if(fail)return false;v=regs[a];return true;}
  bool write(uint32_t a,uint32_t v)override{writes.push_back({a,v});if(fail)return false;regs[a]=v;return true;}
  bool recover()override{recoveries++;return !fail;}
  uint32_t now()override{return tick;}
};
struct Board:stm::Board {
  uint32_t tick=0;unsigned acquired=0,released=0,boots=0;bool boot_ok=true;
  uint32_t now()override{return tick;}
  bool maintenance_acquire()override{acquired++;return true;}
  void maintenance_release()override{released++;}
  bool boot()override{boots++;return boot_ok;}
};
struct FlashPort:Board {
  std::deque<uint8_t> in;std::vector<uint8_t> out;
  unsigned exchanges=0;bool io_ok=true;
  uint32_t now()override{return tick++;}
  bool receive(uint8_t &v){if(in.empty())return false;v=in.front();in.pop_front();return true;}
  bool send(const uint8_t *p,size_t n){out.insert(out.end(),p,p+n);return io_ok;}
  bool take_link_error(){return false;}
  bool flash_exchange(const uint8_t *tx,size_t n,uint8_t *rx,size_t r){
    assert(n==1);exchanges++;
    if(tx[0]==0x9f){assert(r==3);rx[0]=0xef;rx[1]=0x40;rx[2]=0x18;}
    else assert(tx[0]==0x06&&r==0);
    return io_ok;
  }
};
static stm::Reply command(stm::Runtime &r,uint16_t seq,uint8_t op,uint32_t a=0,uint32_t v=0) {
  assert(r.submit({seq,op,a,v}));r.turn();stm::Reply result{};assert(r.take(result));return result;
}
int main() {
  // Every phase of read/write/status/recovery can fail. An accepted write
  // followed by a lost status response must never be resubmitted implicitly.
  for(unsigned phase=1;phase<=2;phase++) {
    Quad q;stm::Transport t(q,100000000,32,100000000);assert(t.recover());
    q.fail_call=q.calls+phase;unsigned before=q.writes;
    assert(!t.write(0x108,0x89abcdef));assert(t.failed());
    unsigned calls=q.calls;assert(!t.write(0x108,0x89abcdef)&&q.calls==calls);
    assert(q.writes==before+1);q.fail_call=0;assert(t.recover());
    assert(q.regs[0x108]==(phase==2?0x89abcdefu:0u));
  }
  for(unsigned phase=1;phase<=2;phase++) {
    Quad q;stm::Transport t(q,100000000,32,100000000);assert(t.recover());
    q.fail_call=q.calls+phase;uint32_t out=0xdeadbeef;
    assert(!t.read(0x100,out)&&out==0xdeadbeef);
  }
  for(unsigned phase=1;phase<=4;phase++) {
    Quad q;q.fail_call=phase;stm::Transport t(q,100000000,32,100000000);
    assert(!t.recover()&&t.failed());
  }
  {Quad q;stm::Transport fast(q,100000000,15,100000000);assert(!fast.recover()&&q.calls==0);}
  {Quad q;stm::Transport t(q,100000000,32,100000000);assert(t.recover());
   q.regs[0xf00]=2;assert(!t.write(0x108,3));assert(t.failed());assert(t.recover());
   q.regs[0xf08]=0;assert(!t.recover());}
  {Bus bus;Board b;stm::Runtime r(bus,b,false);
   r.trip();
   assert(command(r,1,stm::Recover).result==stm::Result::Profile);assert(bus.recoveries==0&&bus.reads==0);
   assert(command(r,2,stm::Flash).result==stm::Result::Profile&&b.acquired==0);}
  {Bus bus;Board b;stm::Runtime r(bus,b,true);
   bus.regs[0]=0x53434635;assert(command(r,1,stm::Recover).result==stm::Result::IO);
   bus.regs[0]=v2::MAGIC;assert(command(r,2,stm::Recover).result==stm::Result::OK);
   assert(command(r,3,stm::Write,0x108,123).result==stm::Result::OK);
   unsigned writes=bus.writes.size();assert(command(r,3,stm::Write,0x108,123).result==stm::Result::OK);
   assert(bus.writes.size()==writes);assert(command(r,3,stm::Write,0x108,124).result==stm::Result::Invalid);
   bus.fail=true;assert(command(r,4,stm::Write,0x108,456).result==stm::Result::IO);
   writes=bus.writes.size();assert(command(r,5,stm::Write,0x108,456).result==stm::Result::Busy);
   assert(bus.writes.size()==writes);bus.fail=false;
   assert(command(r,6,stm::Recover).result==stm::Result::OK);
   bus.regs[12]=256;assert(command(r,7,stm::Flash).result==stm::Result::Busy&&b.acquired==0);
   bus.regs[12]=0;assert(command(r,8,stm::Flash).result==stm::Result::OK&&b.acquired==1);
   writes=bus.writes.size();assert(command(r,9,stm::Write,0x108,0).result==stm::Result::Busy);
   assert(bus.writes.size()==writes);b.boot_ok=false;
   assert(command(r,10,stm::Boot).result==stm::Result::IO&&b.boots==1);
   assert(r.state()==stm::State::Fault);assert(command(r,11,stm::Recover).result==stm::Result::OK);
   b.tick=6000;r.turn();assert(r.state()==stm::State::Fault);
  }
  {Bus bus;Board b;stm::Runtime r(bus,b,true);assert(command(r,1,stm::Recover).result==stm::Result::OK);
   assert(command(r,2,stm::Flash).result==stm::Result::OK);bus.regs[0]=0x53434635;
   assert(command(r,3,stm::Boot).result==stm::Result::IO);assert(b.released>=2);}
  {Bus bus;Board b;stm::Runtime r(bus,b,true);
   assert(command(r,1,stm::Recover).result==stm::Result::OK);
   assert(command(r,2,stm::Flash).result==stm::Result::OK);
   bus.regs[0]=0x53434635;assert(command(r,3,stm::Boot).result==stm::Result::IO);
   unsigned writes=bus.writes.size();
   assert(command(r,4,stm::Flash).result==stm::Result::OK);
   assert(bus.writes.size()==writes); // reset-owned recovery needs no fabric writes
   bus.regs[0]=v2::MAGIC;assert(command(r,5,stm::Boot).result==stm::Result::OK);
  }
  {Bus bus;Board b;stm::Runtime r(bus,b,true);
   bus.regs[8]=0x10081f;assert(command(r,1,stm::Recover).result==stm::Result::IO);
   bus.regs[8]=0x10083f;assert(command(r,2,stm::Recover).result==stm::Result::OK);
   bus.regs[0x34]=6;assert(command(r,3,stm::Directions).result==stm::Result::OK);
   assert(bus.regs[0x30]==1);
  }
  {Bus bus;FlashPort p;stm::Runtime r(bus,p,true);stm::Serprog<FlashPort> s(p);
   assert(command(r,1,stm::Recover).result==stm::Result::OK);
   assert(command(r,2,stm::Flash).result==stm::Result::OK);s.set_active(true);
   assert(p.released==1);
   p.in={0x15,1};assert(s.turn(r)&&p.acquired==2);
   p.out.clear();p.in={0x13,1,0,0,3,0,0,0x9f};assert(s.turn(r));
   assert(p.exchanges==1&&(p.out==std::vector<uint8_t>{6,0xef,0x40,0x18}));
   p.out.clear();p.in={0x13,1,0,0,0,0,0,0x06};assert(s.turn(r));
   assert(p.exchanges==2&&(p.out==std::vector<uint8_t>{6}));
   p.in={0x80,'B','O','O','T'};p.out.clear();assert(s.turn(r));
   assert(p.boots==0&&p.out[0]==0x15); // refuse BOOT while mux owned
   p.in={0x13,1};assert(!s.turn(r)&&p.released>=2); // truncated command disconnects
   p.in={0x80,'B','O','O','T'};p.out.clear();assert(s.turn(r));
   assert(p.boots==1&&r.state()==stm::State::Running&&p.out[0]==6);
  }
  {stm::Framing f;uint8_t bytes[20]={'S','T','V','2',1,0,stm::Read,0};
   assert(stm::crc32(reinterpret_cast<const uint8_t*>("123456789"),9)==0xcbf43926);
   stm::put32(bytes+8,0x108);stm::put32(bytes+16,stm::crc32(bytes,16));stm::Request r{};
   f.byte(0xff,0,r);bool got=false;for(uint8_t x:bytes)got=f.byte(x,0,r)||got;
   assert(got&&r.seq==1&&r.address==0x108);
   bytes[10]^=1;got=false;for(uint8_t x:bytes)got=f.byte(x,1,r)||got;assert(!got);
   f.reset();for(unsigned i=0;i<10;i++)assert(!f.byte(bytes[i],0,r));
   for(unsigned i=10;i<20;i++)assert(!f.byte(bytes[i],60,r));
   stm::Reply reply{44,stm::Result::IO,stm::State::Fault,0x1234};stm::Framing::encode(reply,bytes);
   assert(stm::get32(bytes+16)==stm::crc32(bytes,16)&&bytes[4]==44&&bytes[6]==2);
  }
  {Bus bus;Board b;stm::Runtime r(bus,b,true);stm::Reply reply{};
   assert(command(r,1,stm::Recover).result==stm::Result::OK);
   assert(r.submit({2,stm::Write,0x118,11}));assert(r.submit_local({22,stm::Write,0x218,22}));
   r.turn();assert(r.take_local(reply)&&reply.seq==22);assert(!r.take(reply));
   assert(bus.regs[0x218]==22);r.turn();assert(r.take(reply)&&reply.seq==2);
   assert(bus.regs[0x118]==11);
   // Consume one local turn so the next grant belongs to communication.
   assert(r.submit_local({23,stm::Status,0,0}));r.turn();assert(r.take_local(reply));
   assert(r.submit_local({24,stm::Write,0x318,33}));assert(r.submit({3,stm::Flash,0,0}));
   r.turn();assert(r.take(reply)&&reply.result==stm::Result::OK);
   assert(r.take_local(reply)&&reply.result==stm::Result::Busy&&bus.regs[0x318]==0);
   assert(!r.submit_local({25,stm::Read,0,0}));
   assert(r.boot_maintenance()==stm::Result::OK);r.turn();assert(bus.regs[0x318]==0);
  }
}
