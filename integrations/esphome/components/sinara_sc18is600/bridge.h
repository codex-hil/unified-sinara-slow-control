// SPDX-License-Identifier: MIT
#pragma once
#include <cstdint>
#include <cstddef>
#include <cstring>
namespace sinara::sc18is600 {
enum class Result {OK,NACK,TIMEOUT,IO,INVALID,TOO_LARGE};
class Port {
 public:
  virtual ~Port()=default;
  // One hardware CS frame; data returned after the command bytes.
  virtual bool frame(const uint8_t *tx,size_t nt,uint8_t *rx,size_t nr)=0;
  virtual uint32_t now()=0;
  virtual void wait()=0;
};
class Bridge {
 public:
  explicit Bridge(Port &port):port_(port) {}
  void timeout(uint32_t ms) {timeout_=ms;}
  bool healthy() const {return !failed_;}
  Result write_read(uint8_t address,const uint8_t *w,size_t nw,uint8_t *r,size_t nr) {
    if(failed_)return Result::IO;
    if(address<8||address>119||(!nw&&!nr)||(nw&&!w)||(nr&&!r))return Result::INVALID;
    if(nw>96||nr>96)return Result::TOO_LARGE;
    // No address scan/zero-byte probes. No automatic replay, reset or bus clear.
    Result pre=complete();if(pre==Result::TIMEOUT||pre==Result::IO)return pre;
    uint8_t command[101];size_t n=0;
    if(nw&&nr){command[n++]=2;command[n++]=nw;command[n++]=nr;command[n++]=address<<1;}
    else {command[n++]=nr?1:0;command[n++]=nr?nr:nw;command[n++]=(address<<1)|(nr?1:0);}
    if(nw){std::memcpy(command+n,w,nw);n+=nw;}
    if(nw&&nr)command[n++]=(address<<1)|1;
    if(!port_.frame(command,n,nullptr,0))return fail(Result::IO);
    Result result=complete();if(result!=Result::OK)return result;
    if(nr){uint8_t read=6;uint8_t data[96];
      if(!port_.frame(&read,1,data,nr))return fail(Result::IO);
      std::memcpy(r,data,nr);
    }
    return Result::OK;
  }
 private:
  Result fail(Result r) {failed_=true;return r;}
  Result complete() {
    uint32_t start=port_.now();
    while(true) {
      uint8_t cmd[]={0x21,4},status=0;
      if(!port_.frame(cmd,2,&status,1))return fail(Result::IO);
      if(status==0xf0)return Result::OK;
      if(status==0xf1||status==0xf2)return Result::NACK;
      if(status==0xf8)return fail(Result::TIMEOUT);
      if(status!=0xf3)return fail(Result::IO);
      if(uint32_t(port_.now()-start)>=timeout_)return fail(Result::TIMEOUT);
      port_.wait();
    }
  }
  Port &port_;uint32_t timeout_=100;bool failed_=false;
};
}
