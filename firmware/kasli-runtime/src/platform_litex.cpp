// SPDX-License-Identifier: MIT
#include "platform.h"
#include "fabric_buses.h"
#include <generated/csr.h>
#include <generated/soc.h>
#include <generated/mem.h>
#include <cstdio>
#include <cstring>
#include <cerrno>
#include <sys/stat.h>

#ifndef CSR_TIMER0_UPTIME_CYCLES_ADDR
#error "Runtime requires LiteX timer uptime, not the reprogrammable delay timer"
#endif
#ifndef CSR_WATCHDOG_CONTROL_ADDR
#error "Runtime requires the SoC watchdog (not an ESPHome feed hook)"
#endif
static_assert(CONFIG_CPU_COUNT == 1, "First runtime is single-hart only");
#ifdef KASLI_LEGACY_SCF5
static_assert(SINARA_FABRIC_ABI == 5, "Legacy simulation requires an SCF5 SoC");
#else
static_assert(SINARA_FABRIC_ABI == 0x00020000, "Runtime and generated SoC ABI mismatch");
#endif
const uint64_t platform_profile = (uint64_t(SINARA_FABRIC_ID_HI) << 32) | SINARA_FABRIC_ID_LO;
uint64_t platform_us() {
  timer0_uptime_latch_write(1);
  return timer0_uptime_cycles_read() / (CONFIG_CLOCK_FREQUENCY / 1000000);
}
void platform_sleep_us(uint32_t us) {
  const uint64_t start = platform_us();
  while (platform_us() - start < us) asm volatile("nop");
}
static uint32_t clock_ms() { return platform_us() / 1000; }
static void idle() {}
static sinara::fabric::MMIOBus fabric_bus(SINARA_FABRIC_BASE, clock_ms, idle);
bool platform_read(uint32_t a, uint32_t &v) { return fabric_bus.read(a, v); }
bool platform_write(uint32_t a, uint32_t v) { return fabric_bus.write(a, v); }
void platform_init() {
  // Interrupts remain disabled. BIOS must have trained DDR before entry.
  asm volatile("csrw mie, zero\n csrci mstatus, 8" ::: "memory");
  ethmac_sram_writer_ev_enable_write(0);
  ethmac_sram_reader_ev_enable_write(0);
  watchdog_cycles_write(CONFIG_CLOCK_FREQUENCY); // one second, reset SoC
  watchdog_control_write(0x10101);
}
void platform_watchdog_feed() { watchdog_control_write(0x10101); }
[[noreturn]] void platform_panic(const char *reason) {
  printf("PANIC %s\n", reason);
  // Stop feeding; hardware watchdog resets even if MMIO/CPU hangs.
  for (;;) asm volatile("nop");
}
int platform_receive(uint8_t *frame, size_t capacity) {
  if (!(ethmac_sram_writer_ev_pending_read() & 1)) return 0;
  const unsigned slot = ethmac_sram_writer_slot_read();
  const unsigned n = ethmac_sram_writer_length_read();
  const bool valid = slot < ETHMAC_RX_SLOTS && n >= 14 && n <= capacity && n <= 1514;
  if (valid) memcpy(frame, reinterpret_cast<const void *>(ETHMAC_RX_BASE + slot * ETHMAC_SLOT_SIZE), n);
  // Exactly one descriptor is released even on malformed/oversize packets.
  ethmac_sram_writer_ev_pending_write(1);
  return valid ? int(n) : -1;
}
bool platform_transmit(const uint8_t *frame, size_t n) {
  if (n < 14 || n > 1514 || !ethmac_sram_reader_ready_read() ||
      ethmac_sram_reader_level_read() != 0) return false;
  // Single outstanding TX, no DMA, SRAM is uncached. Switch owns padding/FCS.
  memcpy(reinterpret_cast<void *>(ETHMAC_TX_BASE), frame, n);
  asm volatile("fence iorw,iorw" ::: "memory");
  ethmac_sram_reader_slot_write(0); ethmac_sram_reader_length_write(n);
  ethmac_sram_reader_start_write(1); return true;
}

extern "C" {
extern char _heap_start[], _heap_end[];
static char *heap_cursor = _heap_start;
void *_sbrk(ptrdiff_t amount) {
  if (amount < 0 || size_t(amount) > size_t(_heap_end - heap_cursor)) { errno = ENOMEM; return (void *)-1; }
  char *old = heap_cursor; heap_cursor += amount; return old;
}
int _write(int fd, const void *data, size_t n) {
  if (fd != 1 && fd != 2) { errno = EBADF; return -1; }
  auto *bytes = static_cast<const uint8_t *>(data);
  // Diagnostic UART is lossy/nonblocking; it cannot starve the watchdog.
  for (size_t i = 0; i < n; ++i) if (!uart_txfull_read()) uart_rxtx_write(bytes[i]);
  return n;
}
int _read(int, void *, size_t) { errno = ENOSYS; return -1; }
int _close(int) { errno = EBADF; return -1; }
int _fstat(int, struct stat *s) { s->st_mode = S_IFCHR; return 0; }
int _isatty(int) { return 1; }
int _lseek(int, int, int) { errno = ESPIPE; return -1; }
int _getpid() { return 1; }
int _kill(int, int) { errno = ENOSYS; return -1; }
[[noreturn]] void _exit(int) { platform_panic("exit"); }
void _init() {}
void _fini() {}
void __libc_init_array();
void litex_startup_init() { __libc_init_array(); }
void isr() { platform_panic("trap / bus fault"); }
}
