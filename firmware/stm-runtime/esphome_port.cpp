// SPDX-License-Identifier: GPL-3.0-only
#include "esphome/core/application.h"
#include "esphome/core/component.h"
#include "esphome/core/helpers.h"
#include "esphome/core/hal.h"
#include <new>
#include <cerrno>
#include "application_port.h"
extern "C" uint32_t sinara_runtime_state();
extern "C" uint32_t sinara_device_faults();
namespace esphome {
volatile uint8_t g_wake_requested=0;
void delay(uint32_t ms){HAL_Delay(ms);}
uint32_t millis(){return HAL_GetTick();}
uint32_t micros() {
  uint32_t before,after,val;
  do{before=HAL_GetTick();val=SysTick->VAL;after=HAL_GetTick();}while(before!=after);
  return before*1000+(SysTick->LOAD-val)/(SystemCoreClock/1000000);
}
void delayMicroseconds(uint32_t us) {
  // Bounded slices avoid multiplication overflow and DWT counter wrap.
  while(us){uint32_t n=us>1000?1000:us;uint32_t start=DWT->CYCCNT;
    while(uint32_t(DWT->CYCCNT-start)<n*(SystemCoreClock/1000000)){}us-=n;}
}
[[noreturn]] void arch_restart(){NVIC_SystemReset();while(true){}}
Mutex::Mutex():handle_(nullptr){}
Mutex::~Mutex()=default;
void Mutex::lock(){}
bool Mutex::try_lock(){return true;}
void Mutex::unlock(){}
InterruptLock::InterruptLock(){state_=__get_PRIMASK();__disable_irq();}
InterruptLock::~InterruptLock(){__set_PRIMASK(state_);}
// Restricted scheduler needs a seed, but this port provides no cryptographic
// RNG and explicitly reports failure. TLS/API/crypto components are excluded.
bool random_bytes(uint8_t *p,size_t n){while(n--)*p++=0;return false;}
class FabricHealth final:public PollingComponent {
 public:
  FabricHealth():PollingComponent(100){}
  void update()override {
    if(sinara_runtime_state()!=2||sinara_device_faults())status_set_warning();
    if(!pending)pending=sinara_fabric_submit(++sequence,1,0x0c,0);
  }
  void loop()override {
    uint16_t seq=0;uint8_t result=0;uint32_t status=0;
    if(!pending||!sinara_fabric_reply(&seq,&result,&status))return;
    pending=false;
    if(result||seq!=sequence||(status&4)||sinara_device_faults())status_set_warning();
    else status_clear_warning();
  }
 private: uint16_t sequence=0;bool pending=false;
};
static FabricHealth health;
}
void setup() {
  CoreDebug->DEMCR|=CoreDebug_DEMCR_TRCENA_Msk;DWT->CTRL|=DWT_CTRL_CYCCNTENA_Msk;
  new (&esphome::App) esphome::Application();
  esphome::App.pre_setup("sinara-stm-v11",13,"",0);
  esphome::App.looping_components_.init(1);
  esphome::App.set_loop_interval(0);
  esphome::App.register_component_(&esphome::health);
  esphome::App.setup();
}
extern "C" void sinara_esphome_setup(){setup();}
extern "C" void sinara_esphome_loop(){esphome::App.loop();}
