// SPDX-License-Identifier: MIT
#include "board.h"
#include "framing.h"
#include "serprog.h"
#include "application_port.h"
#ifndef STM_V11_REVIEWED
#define STM_V11_REVIEWED 0
#endif
// No YAML, network stack, RTIO, guessed module initialization or upstream board
// setup. Native ESPHome applications register their bounded control-turn hook.
extern "C" void sinara_esphome_setup() __attribute__((weak));
extern "C" void sinara_esphome_loop() __attribute__((weak));
static sinara::stm::Runtime *runtime_view=nullptr;
extern "C" uint32_t sinara_runtime_state(){return runtime_view?uint32_t(runtime_view->state()):0;}
extern "C" uint32_t sinara_device_faults(){return runtime_view?runtime_view->device_faults():255;}
extern "C" bool sinara_fabric_submit(uint16_t seq,uint8_t op,uint32_t a,uint32_t v) {
  return runtime_view&&runtime_view->submit_local({seq,op,a,v});
}
extern "C" bool sinara_fabric_reply(uint16_t *seq,uint8_t *result,uint32_t *value) {
  sinara::stm::Reply reply{};
  if(!runtime_view||!seq||!result||!value||!runtime_view->take_local(reply))return false;
  *seq=reply.seq;*result=uint8_t(reply.result);*value=reply.value;return true;
}
extern "C" int main() {
  using namespace sinara::stm;
  Hardware hardware;if(!hardware.init())fatal();
  Transport transport(hardware,Hardware::KERNEL_HZ,Hardware::DIVISOR,Hardware::FPGA_HZ);
  Runtime runtime(transport,hardware,STM_V11_REVIEWED==1);
  runtime_view=&runtime;
  Framing framing;Serprog serprog(hardware);
  if(sinara_esphome_setup)sinara_esphome_setup();
  while(true) {
    // Communication turn: IRQ only fills bounded RX ring; parser queues work.
    // Control turn below is the ONLY owner of QSPI/client and maintenance SPI.
    serprog.set_active(runtime.maintenance());
    if(runtime.maintenance()){serprog.turn(runtime);hardware.feed();continue;}
    if(hardware.take_link_error()){framing.reset();runtime.trip();}
    uint8_t byte=0;Request request{};
    for(unsigned n=0;n<32&&hardware.receive(byte);n++) {
      if(framing.byte(byte,hardware.now(),request)) {
        runtime.communication_alive();
        if(!runtime.submit(request)) {
          uint8_t out[20];Framing::encode({request.seq,Result::Busy,runtime.state(),0},out);
          hardware.send(out,20);
        }
      }
    }
    runtime.turn();
    // Keep diagnostics alive in Offline/Fault/Unreviewed. Application mailbox
    // admission remains gated by Runtime, so this cannot issue fabric traffic.
    if(sinara_esphome_loop&&runtime.state()!=State::Draining&&
       runtime.state()!=State::Maintenance)sinara_esphome_loop();
    Reply reply{};if(runtime.take(reply)) {
      uint8_t out[20];Framing::encode(reply,out);
      if(!hardware.send(out,20))runtime.trip();
    }
    // Refresh only after both turns returned. A stalled HAL/ISR/hook resets MCU.
    hardware.feed();
  }
}
