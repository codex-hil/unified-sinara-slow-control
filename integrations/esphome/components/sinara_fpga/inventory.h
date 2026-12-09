// SPDX-License-Identifier: MIT
#pragma once
#include <cstdint>
#include <cstddef>
#include <string>
#include <vector>
namespace sinara::inventory {
struct Product {
  std::string manufacturer, model, revision, serial;
  bool operator==(const Product &p) const {
    return manufacturer==p.manufacturer && model==p.model && revision==p.revision && serial==p.serial;
  }
};
// IPMI FRU v1 common header + product area, English ASCII fields only.
// This parser deliberately rejects unsupported encodings instead of guessing.
inline bool parse_fru(const uint8_t *p, size_t n, Product &out) {
  auto checksum=[&](size_t a,size_t b) {unsigned sum=0;for(size_t i=a;i<b;i++)sum+=p[i];return (sum&255)==0;};
  if(n<8 || p[0]!=1 || p[6]!=0 || !checksum(0,8) || p[4]==0)return false;
  size_t start=size_t(p[4])*8;
  if(start+3>n || p[start]!=1 || p[start+2]!=0)return false;
  size_t end=start+size_t(p[start+1])*8;
  if(end>n || end<start+8 || !checksum(start,end))return false;
  std::vector<std::string> fields;size_t pos=start+3;bool terminated=false;
  while(pos<end-1) {
    uint8_t type=p[pos++];if(type==0xc1){terminated=true;break;}
    size_t len=type&63;
    if((type>>6)!=3 || pos+len>end-1)return false;
    std::string s;
    for(size_t i=0;i<len;i++){if(p[pos+i]<32 || p[pos+i]>126)return false;s+=char(p[pos+i]);}
    fields.push_back(s);pos+=len;
  }
  if(!terminated || fields.size()<7)return false;
  for(;pos<end-1;pos++)if(p[pos]!=0)return false;
  Product result{fields[0],fields[1],fields[3],fields[4]};
  if(result.manufacturer.empty()||result.model.empty()||result.serial.empty())return false;
  out=result;return true;
}
class Reader {
 public:
  virtual ~Reader()=default;
  // Slot is public 1..8. BSP supplies ONLY a reviewed, documented FRU path.
  // Bound I/O, validate checksums with parse_fru; no SPI probing/initialization.
  virtual bool product(uint8_t slot,Product &out)=0;
};
struct Expected {uint8_t slot;Product product;};
inline bool verify(Reader *reader,const std::vector<Expected> &expected,uint8_t &mask) {
  mask=0;uint8_t checked=0;
  if(!reader || expected.empty())return false;
  for(const auto &e:expected) {
    if(e.slot<1||e.slot>8 || (checked&(1u<<(e.slot-1))))return false;
    Product actual;if(!reader->product(e.slot,actual)||!(actual==e.product))return false;
    checked|=1u<<(e.slot-1);
  }
  mask=checked;return true;
}
} // namespace sinara::inventory
