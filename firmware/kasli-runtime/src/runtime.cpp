// SPDX-License-Identifier: MIT
#include "runtime.h"
namespace sinara::kasli {
bool Runtime::start() {
  healthy_ = client_.identify(platform_profile);
  if (!healthy_) return false;
  // No output-enable, latch clear, replay or peripheral initialization here.
  network_start(*this);
  application_start();
  return true;
}
void Runtime::step() {
  const uint64_t start = platform_us();
  network_poll(metrics_); // One bounded RX frame, then lwIP timers.
  Request request;
  if (requests_.pop(request)) {
    uint32_t status = 0;
    const bool ok = healthy_ && client_.read_status(status);
    ++metrics_.fabric_reads;
    healthy_ = healthy_ && ok;
    // At most eight accepted requests and eight results, no retry after failure.
    if (!results_.push({request, status, ok})) ++metrics_.network_drops;
  }
  network_results(*this, metrics_);
  application_loop(); // All ESPHome components stay in this context.
  ++metrics_.loops;
  const uint64_t elapsed = platform_us() - start;
  if (elapsed > metrics_.max_step_us) metrics_.max_step_us = elapsed;
  if (elapsed > 10000) ++metrics_.budget_overruns;
  // Never feed from interrupt, delay, network callback, or fabric busy loop.
  if (healthy_ && elapsed < 100000) platform_watchdog_feed();
}
} // namespace sinara::kasli
