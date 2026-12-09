// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stddef.h>
namespace sinara::v2 {
constexpr uint32_t MAGIC=0x53434636, ABI=0x00020000;
constexpr uint32_t TRANSPORT_ID=0x53544d32, STATUS=0xf00, CLEAR=0xf04;
class Bus {
 public:
  virtual ~Bus()=default;
  virtual bool read(uint32_t address,uint32_t &value)=0;
  virtual bool write(uint32_t address,uint32_t value)=0;
  virtual bool recover()=0; // reset local peripheral/framing, never replay a write
  virtual uint32_t now()=0;
};
// Small, allocation-free lifecycle client shared by native targets. All callers
// must use the single runtime owner. Slot numbers here are physical 1..8.
class Client {
 public:
  explicit Client(Bus &b):bus(b) {}
  bool identify() {
    uint32_t m=0,a=0,c=0,depth=0;
    identified=bus.read(0,m)&&bus.read(4,a)&&bus.read(8,c)&&
      bus.read(0x2c,depth)&&m==MAGIC&&a==ABI&&(c&0xffffdf)==0x10081f&&depth>=2&&depth<=65535;
    directions=identified&&(c&32);
    return identified;
  }
  static uint32_t base(unsigned slot) {return 0x100*slot;}
  bool quiesce() {
    if(!identified)return false;
    // Block admission while permitting queued work to drain. Never disable
    // an owner: hardware watchdog bounds an incomplete/open CS transaction.
    for(unsigned s=1;s<=8;s++) {
      uint32_t ctrl=0;
      if(!bus.read(base(s),ctrl)||!bus.write(base(s),ctrl|1))return false;
    }
    return true;
  }
  bool stopped() {
    uint32_t global=0;
    if(!identified||!bus.read(12,global)||(global&256))return false;
    for(unsigned s=1;s<=8;s++) {
      uint32_t levels=0,status=0;
      if(!bus.read(base(s)+16,levels)||!bus.read(base(s)+4,status)||
          (levels&65535)||(status&12))return false;
    }
    return true;
  }
  bool disable_and_flush() {
    if(!stopped())return false;
    for(unsigned s=1;s<=8;s++)
      if(!bus.write(base(s),1)||!bus.write(base(s)+0x34,1))return false;
    return true;
  }
  void invalidate() {identified=false;}
  bool valid() const {return identified;}
  bool has_directions()const{return directions;}
 private: Bus &bus; bool identified=false,directions=false;
};
}
