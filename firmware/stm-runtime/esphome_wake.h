// SPDX-License-Identifier: GPL-3.0-only
#pragma once
namespace esphome {
inline void wake_loop_any_context(){wake_request_set();}
inline void wake_loop_threadsafe(){wake_loop_any_context();}
namespace internal {
inline void wakeable_delay(uint32_t ms) {
  // The control/communications owner must regain service within one ms.
  // A short return is permitted for a wakeable delay.
  if(ms>1)ms=1;
  uint32_t began=millis();while(millis()-began<ms&&!g_wake_requested)__NOP();
}
}
}
