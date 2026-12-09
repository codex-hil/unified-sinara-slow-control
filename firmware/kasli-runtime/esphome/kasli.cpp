// SPDX-License-Identifier: GPL-3.0-or-later
#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"
#include "esphome/core/preferences.h"
namespace esphome {
#ifndef ESPHOME_THREAD_SINGLE
#error "Kasli port is single-context only"
#endif
// Same semantics as ESPHome's existing single-threaded platform mutexes.
Mutex::Mutex() : handle_(nullptr) {}
Mutex::~Mutex() = default;
void Mutex::lock() {}
bool Mutex::try_lock() { return true; }
void Mutex::unlock() {}
volatile uint8_t g_wake_requested = 0;
ESPPreferences *global_preferences = nullptr; // persistent storage deliberately unsupported
[[noreturn]] void arch_restart() { platform_panic("ESPHome restart"); }
bool random_bytes(uint8_t *, size_t) { return false; } // no entropy source; fail closed
void get_mac_address_raw(uint8_t *mac) { const uint8_t id[6] = {2, 0x53, 0x43, 0, 0, 1}; memcpy(mac, id, 6); }
}
