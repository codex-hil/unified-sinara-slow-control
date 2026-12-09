// SPDX-License-Identifier: MIT
#pragma once
#include "framing.h"
namespace sinara::stm {
// Wire-compatible C++ adapter for the retained Rust serprog baseline. NOR
// algorithms/backups/verify remain in existing host FPGAFlash + flashrom.
// Runs only after Runtime drained/disabled all slots and acquired reset/mux.
template<class Port> class Serprog {
 public:
  explicit Serprog(Port &b):b(b) {}
  void set_active(bool active) {
    if(active==in_mode)return;
    in_mode=active;enabled=false;last=b.now();
    if(active)b.maintenance_release();
  }
  bool turn(Runtime &runtime) {
    if(b.take_link_error()){b.maintenance_release();enabled=false;quiet();return false;}
    uint8_t op=0;if(!b.receive(op)) {
      if(enabled&&b.now()-last>=5000){b.maintenance_release();enabled=false;}
      return true;
    }
    start=b.now();last=start;uint8_t ack=6,nak=0x15;
    uint8_t small[33]{};small[0]=ack;
    bool ok=false;
    switch(op) {
      case 0:ok=b.send(&ack,1);break;
      case 1:small[1]=1;ok=b.send(small,3);break;
      case 2: {
        const uint8_t commands[]={0,1,2,3,4,5,8,0x10,0x11,0x12,0x13,0x14,0x15};
        for(uint8_t c:commands)small[1+c/8]|=1<<(c%8);
        ok=b.send(small,33);break;
      }
      case 3:ok=b.send(reinterpret_cast<const uint8_t*>("\x06Sinara-SPI1\0\0\0\0\0"),17);break;
      case 4:small[1]=1;ok=b.send(small,3);break;
      case 5:small[1]=8;ok=b.send(small,2);break;
      case 8:small[2]=2;ok=b.send(small,4);break;
      case 0x10:small[0]=nak;small[1]=ack;ok=b.send(small,2);break;
      case 0x11:small[2]=4;ok=b.send(small,4);break;
      case 0x12:
        if(!read(small,1))break;
        ok=b.send(small[0]==8?&ack:&nak,1);break;
      case 0x14:
        if(!read(small+1,4))break;
        if(get32(small+1)<1000000){ok=b.send(&nak,1);break;}
        put32(small+1,1000000);ok=b.send(small,5);break;
      case 0x15:
        if(!read(small,1))break;
        if(small[0]==0){b.maintenance_release();enabled=false;ok=b.send(&ack,1);}
        else if(small[0]==1&&b.maintenance_acquire()){enabled=true;ok=b.send(&ack,1);}
        break;
      case 0x13: {
        if(!read(small,6))break;
        uint32_t n=uint32_t(small[0])|uint32_t(small[1])<<8|uint32_t(small[2])<<16;
        uint32_t r=uint32_t(small[3])|uint32_t(small[4])<<8|uint32_t(small[5])<<16;
        if(n>1024||r>1024){b.send(&nak,1);break;}
        if(!read(tx,n))break;
        if(!enabled){ok=b.send(&nak,1);break;}
        if(!b.flash_exchange(tx,n,rx,r))break;
        ok=b.send(&ack,1)&&b.send(rx,r);break;
      }
      case 0x80: {
        if(!read(small,4))break;
        if(enabled||get32(small)!=0x544f4f42){ok=b.send(&nak,1);break;}
        if(runtime.boot_maintenance()==Result::OK)ok=b.send(&ack,1);
        break;
      }
      default:ok=b.send(&nak,1);break;
    }
    if(!ok){b.maintenance_release();enabled=false;quiet();}
    return ok;
  }
 private:
  bool read(uint8_t *p,size_t n) {
    for(size_t i=0;i<n;i++)while(!b.receive(p[i]))if(b.now()-start>=500)return false;
    return true;
  }
  void quiet(){uint8_t x;uint32_t began=b.now(),last=began;
    while(b.now()-last<20&&b.now()-began<500)if(b.receive(x))last=b.now();}
  Port &b;uint32_t start=0,last=0;bool enabled=false,in_mode=false;
  uint8_t tx[1024]{},rx[1024]{};
};
}
