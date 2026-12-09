// SPDX-License-Identifier: MIT
#pragma once
#include "transport.h"
namespace sinara::stm {
enum class State:uint8_t { Unreviewed, Offline, Running, Fault, Draining, Maintenance };
enum class Result:uint8_t { OK, Profile, IO, Busy, Invalid, Timeout };
enum Op:uint8_t { Identify=0, Read=1, Write=2, Recover=3, Flash=4, Boot=5, Status=6, Directions=7 };
struct Request {uint16_t seq;uint8_t op;uint32_t address,value;};
struct Reply {uint16_t seq;Result result;State state;uint32_t value;};
class Board {
 public:
  virtual ~Board()=default;
  virtual uint32_t now()=0;
  virtual bool maintenance_acquire()=0;
  virtual void maintenance_release()=0; // mux off, FPGA stays reset
  virtual bool boot()=0; // WIP=0, mux off, DONE, bounded
};
// Fixed mailboxes; communication never touches the fabric. Cooperative turns,
// no interrupts/ESPHome callbacks may use Bus directly. One request per producer.
class Runtime {
  struct Mailbox {
    bool pending=false,ready=false,cached=false;
    Request request{},last{};Reply reply{},last_reply{};
  };
 public:
  Runtime(v2::Bus &bus,Board &board,bool reviewed):bus(bus),board(board),client(bus),
    state_(reviewed?State::Offline:State::Unreviewed),reviewed_(reviewed) {}
  bool submit(const Request &r) {
    return enqueue(communication,r);
  }
  bool take(Reply &r) {return receive(communication,r);}
  bool submit_local(const Request &r) {
    if(state_!=State::Running)return false;
    if(r.op!=Read&&r.op!=Write&&r.op!=Status)return false;
    return enqueue(application,r);
  }
  bool take_local(Reply &r) {return receive(application,r);}
  State state()const{return state_;}
  uint8_t device_faults()const{return device_faults_;}
  bool maintenance()const{return state_==State::Maintenance;}
  Result boot_maintenance() {
    if(!maintenance())return Result::Busy;
    board.maintenance_release();
    if(board.boot()&&bus.recover()&&client.identify()&&client.has_directions()&&client.quiesce()&&client.disable_and_flush()) {
      reset_owned=false;state_=State::Running;comm=board.now();supervised=comm;return Result::OK;
    }
    board.maintenance_release();client.invalidate();state_=State::Fault;return Result::IO;
  }
  void communication_alive(){comm=board.now();}
  void turn() {
    uint32_t now=board.now();
    if(state_==State::Running&&uint32_t(now-comm)>5000)trip();
    if(state_==State::Running&&uint32_t(now-supervised)>=100) {
      supervised=now;uint32_t status=0;
      if(!bus.read(12,status)||(status&4))trip();
      device_faults_=0;
      for(unsigned s=1;s<=8&&state_==State::Running;s++) {
        if(!bus.read(v2::Client::base(s)+4,status)){trip();break;}
        if(status&0xf0)device_faults_|=1u<<(s-1);
      }
      if(device_faults_)trip();
    }
    if(!communication.pending&&!application.pending)return;
    // Alternate ready producers, preventing host traffic from starving control.
    bool local=application.pending&&(!communication.pending||prefer_local);
    Mailbox &mailbox=local?application:communication;prefer_local=!local;
    Result result=Result::Invalid;uint32_t value=0;
    const auto &r=mailbox.request;
    if(r.op==Status){result=Result::OK;value=uint32_t(state_)|uint32_t(device_faults_)<<8;}
    else if(!reviewed_)result=Result::Profile;
    else if(r.op==Recover||r.op==Identify) {
      if(state_==State::Maintenance||state_==State::Draining)result=Result::Busy;
      else if(bus.recover()&&client.identify()&&client.has_directions()&&client.quiesce()&&client.disable_and_flush()) {
        reset_owned=false;state_=State::Running;comm=now;supervised=now;result=Result::OK;
      }else{state_=State::Fault;client.invalidate();result=Result::IO;}
    }else if(r.op==Flash) {
      // Discard unexecuted application work at the maintenance boundary. Never
      // let it run later against a newly booted FPGA image.
      if(application.pending){application.pending=false;application.ready=true;
        application.reply={application.request.seq,Result::Busy,state_,0};}
      // A failed BOOT/ABI check has already returned the FPGA to our reset.
      // Permit an explicit new maintenance session to restore a verified image,
      // without requiring a working fabric or replaying the failed operation.
      if(state_==State::Fault&&reset_owned) {
        if(board.maintenance_acquire()){state_=State::Maintenance;result=Result::OK;}
        else {board.maintenance_release();result=Result::IO;}
      }
      if(state_==State::Running) {
        if(client.quiesce()){state_=State::Draining;drain_started=now;}
        else {trip();result=Result::IO;}
      }
      if(state_==State::Draining) {
        if(client.stopped()&&client.disable_and_flush()) {
          client.invalidate();
          if(board.maintenance_acquire()){reset_owned=true;state_=State::Maintenance;result=Result::OK;}
          else{board.maintenance_release();state_=State::Fault;result=Result::IO;}
        }else if(uint32_t(now-drain_started)>2000){trip();result=Result::Timeout;}
        else result=Result::Busy;
      }
    }else if(r.op==Boot&&state_==State::Maintenance) {
      result=boot_maintenance();
    }else if(r.op==Directions&&state_==State::Running) {
      if(!client.quiesce()||!client.stopped())result=Result::Busy;
      else if(!bus.write(0x30,1)){trip();result=Result::IO;}
      else {
        uint32_t began=bus.now(),ready=0;result=Result::Timeout;
        do {
          if(!bus.read(0x34,ready)){result=Result::IO;break;}
          if((ready&3)==2){result=Result::OK;break;}
        }while(uint32_t(bus.now()-began)<10);
        if(result!=Result::OK)trip();
      }
    }else if((r.op==Read||r.op==Write)&&state_==State::Running) {
      // Transport/direction maintenance registers are not remotely writable.
      if((r.address&3)||r.address>=0x900)result=Result::Invalid;
      else if(r.op==Read?bus.read(r.address,value):bus.write(r.address,r.value))result=Result::OK;
      else {trip();result=Result::IO;}
    }else result=Result::Busy;
    mailbox.reply={r.seq,result,state_,value};mailbox.ready=true;mailbox.pending=false;
    mailbox.cached=true;mailbox.last=r;mailbox.last_reply=mailbox.reply;
  }
  void trip() {
    // Software blocking is best effort. If transport failed, output safety is
    // provided only by reviewed FPGA interlocks/watchdogs or external circuitry.
    if(!reviewed_)return;
    if(client.valid())client.quiesce();
    client.invalidate();state_=State::Fault;
  }
 private:
  bool enqueue(Mailbox &m,const Request &r) {
    if(m.pending||m.ready)return false;
    if(m.cached&&r.seq==m.last.seq) {
      m.reply={r.seq,Result::Invalid,state_,0};
      if(r.op==m.last.op&&r.address==m.last.address&&r.value==m.last.value)m.reply=m.last_reply;
      m.ready=true;return true;
    }
    m.request=r;m.pending=true;return true;
  }
  static bool receive(Mailbox &m,Reply &r) {
    if(!m.ready)return false;
    r=m.reply;m.ready=false;return true;
  }
  v2::Bus &bus;Board &board;v2::Client client;State state_;const bool reviewed_;
  Mailbox communication{},application{};bool prefer_local=false,reset_owned=false;
  uint32_t comm=0,supervised=0,drain_started=0;
  uint8_t device_faults_=0;
};
}
