// SPDX-License-Identifier: MIT
#pragma once
#include "platform.h"
#include "fabric_client.h"
#include "fabric_access.h"

namespace sinara::kasli {
// Deliberately single-context: this is NOT an SMP-safe queue.
template<class T, unsigned N> class Queue {
 public:
  bool push(const T &v) { if (count_ == N) { ++drops; return false; }
    values_[(head_ + count_) % N] = v; ++count_;
    if (count_ > high_water) high_water = count_;
    return true; }
  bool pop(T &v) { if (!count_) return false; v = values_[head_];
    head_ = (head_ + 1) % N; --count_; return true; }
  unsigned size() const { return count_; }
  unsigned drops = 0, high_water = 0;
 private:
  T values_[N]{}; unsigned head_ = 0, count_ = 0;
};

class Bus final : public fabric::Bus {
 public:
  bool read(uint32_t a, uint32_t &v) override { return platform_read(a, v); }
  bool write(uint32_t a, uint32_t v) override { return platform_write(a, v); }
  uint32_t now_ms() override { return platform_us() / 1000; }
  void idle() override {} // No recursive lwIP, ESPHome or fabric invocation.
};

struct Request { uint32_t sequence, ip; uint16_t port; };
struct Result { Request request; uint32_t status; bool ok; };
struct Metrics {
  uint32_t loops = 0, fabric_reads = 0, network_rx = 0, network_tx = 0;
  uint32_t network_drops = 0, budget_overruns = 0;
  uint64_t max_step_us = 0;
};

class Runtime {
 public:
  Runtime() : client_(bus_) {}
  bool start();
  void step();
  bool submit(const Request &r) { return requests_.push(r); }
  bool result(Result &r) { return results_.pop(r); }
  bool healthy() const { return healthy_; }
  const Metrics &metrics() const { return metrics_; }
  const Queue<Request, 8> &requests() const { return requests_; }
 private:
  Bus bus_;
  FabricAccess client_; // Sole owner. Never exposed to network or components.
  Queue<Request, 8> requests_;
  Queue<Result, 8> results_;
  bool healthy_ = false;
  Metrics metrics_;
};
void network_start(Runtime &runtime);
void network_poll(Metrics &metrics);
void network_results(Runtime &runtime, Metrics &metrics);
void application_start();
void application_loop();
uint32_t application_ticks();
} // namespace sinara::kasli
