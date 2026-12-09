// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <cstdint>
#include "stm32h7xx_hal.h"
#define IRAM_ATTR
#define PROGMEM
namespace esphome {
inline bool in_isr_context(){return __get_IPSR()!=0;}
inline void yield(){__NOP();}
void delay(uint32_t ms);
uint32_t micros();
uint32_t millis();
inline uint64_t millis_64(){return Millis64Impl::compute(millis());}
void delayMicroseconds(uint32_t us);
inline uint32_t arch_get_cpu_cycle_count(){return DWT->CYCCNT;}
inline uint32_t arch_get_cpu_freq_hz(){return SystemCoreClock;}
inline void arch_init(){}
// Main runtime governs watchdog refresh after communication AND control turn.
inline void arch_feed_wdt(){}
}
