#include "inventory.h"
#include "bridge.h"
#include <cassert>
#include <vector>
using namespace sinara;
struct Reader:inventory::Reader {
  inventory::Product value{"Vendor","Board","1.0","SN1"};bool present=true;
  bool product(uint8_t slot,inventory::Product &p) override {assert(slot==7);p=value;return present;}
};
struct Port:sc18is600::Port {
  std::vector<std::vector<uint8_t>> frames;uint32_t time=0;uint8_t status=0xf0;
  unsigned fail_at=0;
  bool frame(const uint8_t *tx,size_t nt,uint8_t *rx,size_t nr) override {
    frames.emplace_back(tx,tx+nt);
    if(fail_at==frames.size())return false;
    if(nt==2 && tx[0]==0x21){assert(tx[1]==4 && nr==1);*rx=status;}
    else if(nt==1 && tx[0]==6){for(size_t i=0;i<nr;i++)rx[i]=0x19+i;}
    else assert(nr==0);
    return true;
  }
  uint32_t now() override {return time;}
  void wait() override {++time;}
};
int main() {
  Reader reader;uint8_t mask=255;
  std::vector<inventory::Expected> e{{7,reader.value}};
  assert(inventory::verify(&reader,e,mask)&&mask==64);
  reader.value.serial="other";assert(!inventory::verify(&reader,e,mask)&&mask==0);
  reader.present=false;assert(!inventory::verify(&reader,e,mask));
  assert(!inventory::verify(nullptr,e,mask));
  e.push_back(e.front());assert(!inventory::verify(&reader,e,mask));
  uint8_t w=0,r[2]={0xaa,0xbb};
  {
    Port p;sc18is600::Bridge b(p);
    assert(b.write_read(0x48,&w,1,r,2)==sc18is600::Result::OK);
    assert((p.frames[1]==std::vector<uint8_t>{2,1,2,0x90,0,0x91}));
    assert(p.frames.back()==std::vector<uint8_t>{6} && r[0]==0x19 && r[1]==0x1a);
    assert(b.write_read(0x48,&w,1,nullptr,0)==sc18is600::Result::OK);
    assert((p.frames[p.frames.size()-2]==std::vector<uint8_t>{0,1,0x90,0}));
    assert(b.write_read(0x48,nullptr,0,r,2)==sc18is600::Result::OK);
    assert((p.frames[p.frames.size()-3]==std::vector<uint8_t>{1,2,0x91}));
    auto count=p.frames.size();
    assert(b.write_read(0x48,nullptr,0,nullptr,0)==sc18is600::Result::INVALID);
    assert(b.write_read(0x48,&w,97,r,2)==sc18is600::Result::TOO_LARGE);
    assert(p.frames.size()==count);
  }
  for(unsigned failure=1;failure<=4;failure++) {
    Port p;p.fail_at=failure;sc18is600::Bridge b(p);r[0]=0xaa;r[1]=0xbb;
    assert(b.write_read(0x48,&w,1,r,2)==sc18is600::Result::IO);
    assert(r[0]==0xaa && r[1]==0xbb && !b.healthy());
    auto count=p.frames.size();assert(b.write_read(0x48,&w,1,r,2)==sc18is600::Result::IO);
    assert(p.frames.size()==count);
  }
  {
    Port p;p.status=0xf1;sc18is600::Bridge b(p);
    assert(b.write_read(0x48,&w,1,r,2)==sc18is600::Result::NACK && b.healthy());
  }
  for(uint8_t status:{0xf3,0xf8,0xff}) {
    Port p;p.status=status;p.time=0xfffffffd;sc18is600::Bridge b(p);b.timeout(5);
    auto result=b.write_read(0x48,&w,1,r,2);
    assert(result==(status==0xff?sc18is600::Result::IO:sc18is600::Result::TIMEOUT));
    assert(!b.healthy());
  }
}
