// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
namespace esphome {
inline void wake_loop_threadsafe() { wake_request_set(); } // single context only
inline void wake_loop_any_context() { wake_request_set(); }
inline bool wake_register_fd(int) { return false; }
inline void wake_unregister_fd(int) {}
inline bool wake_fd_ready(int) { return false; }
inline void wake_setup() {}
inline void wake_drain_notifications() {}
namespace internal {
inline void wakeable_delay(uint32_t ms) { delay(ms); }
}
}
