// SPDX-License-Identifier: MIT
#pragma once
#include "runtime.h"
namespace sinara::stm {
inline uint32_t crc32(const uint8_t *p,size_t n) {
  uint32_t c=~0u;while(n--){c^=*p++;for(int i=0;i<8;i++)c=(c>>1)^(0xedb88320u&(0u-(c&1)));}return ~c;
}
inline uint32_t get32(const uint8_t *b){return uint32_t(b[0])|uint32_t(b[1])<<8|uint32_t(b[2])<<16|uint32_t(b[3])<<24;}
inline void put32(uint8_t *b,uint32_t v){for(int i=0;i<4;i++)b[i]=v>>(8*i);}
class Framing {
 public:
  bool byte(uint8_t b,uint32_t now,Request &r) {
    if(used&&uint32_t(now-start)>=50)used=0;
    if(!used)start=now;
    bytes[used++]=b;
    if(used>=4&&(bytes[0]!='S'||bytes[1]!='T'||bytes[2]!='V'||bytes[3]!='2'))slide();
    if(used<20)return false;
    if(crc32(bytes,16)!=get32(bytes+16)||bytes[7]!=0){slide();return false;}
    r={uint16_t(bytes[4]|uint16_t(bytes[5])<<8),bytes[6],get32(bytes+8),get32(bytes+12)};
    used=0;return true;
  }
  static void encode(const Reply &r,uint8_t *b) {
    b[0]='S';b[1]='T';b[2]='R';b[3]='2';b[4]=r.seq;b[5]=r.seq>>8;
    b[6]=uint8_t(r.result);b[7]=uint8_t(r.state);put32(b+8,r.value);put32(b+12,0);
    put32(b+16,crc32(b,16));
  }
  void reset(){used=0;}
 private:
  void slide(){for(unsigned i=1;i<used;i++)bytes[i-1]=bytes[i];used--;}
  uint8_t bytes[20]{};unsigned used=0;uint32_t start=0;
};
}
