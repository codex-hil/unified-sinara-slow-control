// SPDX-License-Identifier: MIT
#include "runtime.h"
#include <cstdio>
#ifdef KASLI_ESPHOME
#include "esphome/core/application.h"
namespace {
// Uses the genuine Application/Component scheduler, with no background threads.
class Heartbeat final : public esphome::Component {
 public:
  void setup() override { set_interval("heartbeat", 1000, [this]() { ++ticks_; }); }
  void loop() override {}
  uint32_t ticks() const { return ticks_; }
 private: uint32_t ticks_ = 0;
};
Heartbeat heartbeat;
}
// Match the codegen entry point: setup() is Application's registration friend.
void setup() {
  esphome::App.pre_setup("kasli-runtime", 13, "Kasli runtime", 13);
  esphome::App.register_component_(&heartbeat);
  esphome::App.set_loop_interval(0);
  esphome::App.setup();
}
#endif
namespace sinara::kasli {
void application_start() {
#ifdef KASLI_ESPHOME
  ::setup();
  puts("ESPHome App.setup complete");
#else
  puts("C++ application started");
#endif
}
void application_loop() {
#ifdef KASLI_ESPHOME
  esphome::App.loop();
#endif
}
uint32_t application_ticks() {
#ifdef KASLI_ESPHOME
  return heartbeat.ticks();
#else
  return 0;
#endif
}
}
