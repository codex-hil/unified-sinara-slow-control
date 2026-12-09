// SPDX-License-Identifier: MIT
#pragma once
#include <stddef.h>
#include <stdint.h>
// Polling, single hart only. No ISR may call these or ESPHome/lwIP.
uint64_t platform_us();
void platform_init();
void platform_watchdog_feed();
[[noreturn]] void platform_panic(const char *reason);
bool platform_read(uint32_t offset, uint32_t &value);
bool platform_write(uint32_t offset, uint32_t value);
int platform_receive(uint8_t *frame, size_t capacity);
bool platform_transmit(const uint8_t *frame, size_t length);
void platform_sleep_us(uint32_t us);
extern const uint64_t platform_profile;
