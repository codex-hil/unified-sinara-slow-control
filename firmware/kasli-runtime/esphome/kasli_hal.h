// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "platform.h"
#define IRAM_ATTR
#define PROGMEM
namespace esphome {
inline bool in_isr_context() { return false; }
inline void yield() {}
inline void arch_init() {}
inline void arch_feed_wdt() {} // only Runtime::step may feed the real watchdog
inline uint32_t arch_get_cpu_freq_hz() { return 100000000; }
inline uint32_t arch_get_cpu_cycle_count() { return platform_us() * 100; }
inline uint32_t millis() { return platform_us() / 1000; }
inline uint64_t millis_64() { return platform_us() / 1000; }
inline uint32_t micros() { return platform_us(); }
inline void delay(uint32_t ms) { while (ms--) platform_sleep_us(1000); }
inline void delayMicroseconds(uint32_t us) { platform_sleep_us(us); }
}
