// SPDX-License-Identifier: MIT
#pragma once
#include "bus.h"
namespace sinara::stm {
class Quad {
 public:
  virtual ~Quad()=default;
  virtual bool transfer(uint8_t op,uint32_t address,uint8_t dummy,const uint8_t *tx,
                        uint8_t *rx,size_t size,uint32_t timeout)=0;
  virtual bool abort_and_reset()=0;
  virtual uint32_t now()=0;
};
class Transport final:public v2::Bus {
 public:
  Transport(Quad &q,uint32_t kernel,uint32_t divisor,uint32_t sys)
    :q(q),clock_ok(kernel&&divisor&&sys&&uint64_t(kernel)*16<=uint64_t(sys)*divisor),sys(sys) {}
  bool read(uint32_t a,uint32_t &v) override {
    if(fault||!clock_ok||!address(a))return false;
    uint32_t temp=0,status=0;
    if(!raw_read(a,temp)||!raw_read(v2::STATUS,status)||status)return fail();
    v=temp;return true;
  }
  bool write(uint32_t a,uint32_t v) override {
    if(fault||!clock_ok||!address(a))return false;
    uint8_t b[4]={uint8_t(v>>24),uint8_t(v>>16),uint8_t(v>>8),uint8_t(v)};
    uint32_t status=0;
    if(!q.transfer(0x32,a,0,b,nullptr,4,10)||!raw_read(v2::STATUS,status)||status)return fail();
    return true;
  }
  bool recover() override {
    fault=true;
    if(!clock_ok||!q.abort_and_reset())return false;
    uint8_t clear[4]={0,0,0,1};uint32_t status=0,id=0,hz=0;
    if(!q.transfer(0x32,v2::CLEAR,0,clear,nullptr,4,10)||
       !raw_read(v2::STATUS,status)||status||!raw_read(0xf08,id)||
       !raw_read(0xf0c,hz)||id!=v2::TRANSPORT_ID||hz!=sys)return false;
    fault=false;return true;
  }
  uint32_t now() override {return q.now();}
  bool failed()const {return fault;}
 private:
  static bool address(uint32_t a){return !(a&3)&&(a<0x900||(a>=0xf00&&a<=0xf0c));}
  bool raw_read(uint32_t a,uint32_t &v) {
    uint8_t b[4];if(!q.transfer(0x0b,a,8,nullptr,b,4,10))return false;
    v=uint32_t(b[0])<<24|uint32_t(b[1])<<16|uint32_t(b[2])<<8|b[3];return true;
  }
  bool fail(){fault=true;q.abort_and_reset();return false;}
  Quad &q;bool clock_ok;uint32_t sys;bool fault=true;
};
}
