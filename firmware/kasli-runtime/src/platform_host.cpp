// SPDX-License-Identifier: MIT
// Simulation harness only. Ethernet frames travel over UDP loopback, and
// fabric MMIO uses the existing LiteX RemoteServer/Etherbone wire format.
#include "runtime.h"
#include <arpa/inet.h>
#include <sys/socket.h>
#include <poll.h>
#include <unistd.h>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
const uint64_t platform_profile = KASLI_PROFILE;
static int frames_fd = -1, fabric_fd = -1;
static sockaddr_in frame_peer;
static uint32_t feeds;
uint64_t platform_us() {
  return std::chrono::duration_cast<std::chrono::microseconds>(
    std::chrono::steady_clock::now().time_since_epoch()).count();
}
void platform_sleep_us(uint32_t us) { usleep(us); }
void platform_watchdog_feed() { ++feeds; } // counted; NOT a hardware watchdog test
void platform_init() {}
[[noreturn]] void platform_panic(const char *s) { fprintf(stderr, "PANIC %s\n", s); exit(2); }
static bool io(void *buffer, size_t n, bool sending) {
  auto *bytes = static_cast<uint8_t *>(buffer);
  const uint64_t start = platform_us();
  while (n) {
    if (platform_us() - start > 1000000) return false;
    pollfd p{fabric_fd, short(sending ? POLLOUT : POLLIN), 0};
    if (poll(&p, 1, 10) < 0) return false;
    if (!p.revents) continue;
    const auto got = sending ? send(fabric_fd, bytes, n, MSG_NOSIGNAL) : recv(fabric_fd, bytes, n, 0);
    if (got <= 0) return false;
    bytes += got; n -= got;
  }
  return true;
}
static void put(uint8_t *p, uint32_t v) { v = htonl(v); memcpy(p, &v, 4); }
bool platform_read(uint32_t offset, uint32_t &value) {
  if ((offset & 3) || offset >= 0x900) return false;
  uint8_t tx[20] = {0x4e, 0x6f, 0x10, 0x44, 0, 0, 0, 0, 0, 15, 0, 1}, rx[20];
  put(tx + 16, 0x81000000 + offset);
  if (!io(tx, 20, true) || !io(rx, 20, false) || memcmp(tx, rx, 4) || rx[9] != 15 || rx[10] != 1 || rx[11]) return false;
  memcpy(&value, rx + 16, 4); value = ntohl(value); return true;
}
bool platform_write(uint32_t, uint32_t) { return false; } // read-only harness
int platform_receive(uint8_t *frame, size_t capacity) {
  socklen_t len = sizeof(frame_peer);
  const auto n = recvfrom(frames_fd, frame, capacity, MSG_DONTWAIT | MSG_TRUNC,
                         reinterpret_cast<sockaddr *>(&frame_peer), &len);
  return n > int(capacity) ? -1 : (n < 0 ? 0 : int(n));
}
bool platform_transmit(const uint8_t *frame, size_t n) {
  return frame_peer.sin_port && sendto(frames_fd, frame, n, MSG_DONTWAIT,
    reinterpret_cast<sockaddr *>(&frame_peer), sizeof(frame_peer)) == ssize_t(n);
}
int main(int argc, char **argv) {
  if (argc != 2) return 1;
  fabric_fd = socket(AF_INET, SOCK_STREAM, 0);
  sockaddr_in fabric{}; fabric.sin_family = AF_INET; fabric.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  fabric.sin_port = htons(atoi(argv[1]));
  if (connect(fabric_fd, reinterpret_cast<sockaddr *>(&fabric), sizeof(fabric))) platform_panic("connect");
  uint8_t banner[128]; pollfd f{fabric_fd, POLLIN, 0};
  if (poll(&f, 1, 1000) <= 0 || recv(fabric_fd, banner, sizeof(banner), 0) <= 0) platform_panic("banner");
  frames_fd = socket(AF_INET, SOCK_DGRAM, 0); sockaddr_in local{};
  local.sin_family = AF_INET; local.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  if (bind(frames_fd, reinterpret_cast<sockaddr *>(&local), sizeof(local))) platform_panic("bind");
  socklen_t len = sizeof(local); getsockname(frames_fd, reinterpret_cast<sockaddr *>(&local), &len);
  sinara::kasli::Runtime runtime;
  if (!runtime.start()) platform_panic("fabric identity");
  printf("FRAME_PORT=%u\n", ntohs(local.sin_port)); fflush(stdout);
  const auto start = platform_us();
  while (platform_us() - start < 30000000) { runtime.step(); usleep(100); }
  const auto &m = runtime.metrics();
  printf("METRICS loops=%u fabric=%u rx=%u tx=%u drops=%u max_us=%llu overruns=%u feeds=%u heartbeat=%u\n",
    m.loops, m.fabric_reads, m.network_rx, m.network_tx, m.network_drops,
    (unsigned long long)m.max_step_us, m.budget_overruns, feeds, sinara::kasli::application_ticks());
}
