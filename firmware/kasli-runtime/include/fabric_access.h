// SPDX-License-Identifier: MIT
#pragma once
#include "fabric_client.h"
namespace sinara::kasli {
// Read-only consumer of CONTRACTS.md at aa87a85. This defines no new ABI.
// Legacy SCF5 is an explicit simulation baseline, never auto-detected.
class FabricAccess {
 public:
  explicit FabricAccess(fabric::Bus &bus) : bus_(bus), legacy_(bus) {}
  bool identify(uint64_t profile) {
#ifdef KASLI_LEGACY_SCF5
    healthy_ = legacy_.identify(profile);
#else
    (void)profile; // SCF6 publishes capabilities/depth, no profile ID registers.
    uint32_t magic = 0, abi = 0, caps = 0, depth = 0;
    healthy_ = bus_.read(0, magic) && bus_.read(4, abi) &&
      magic == 0x53434636 && abi == 0x00020000 &&
      bus_.read(8, caps) && (caps & 0x00ffff00) == 0x00100800 &&
      (caps & 0x1f) == 0x1f && // allow additive published capabilities, e.g. GPIO-only
      bus_.read(0x2c, depth) && depth >= 2 && depth <= 65535;
#endif
    return healthy_;
  }
  bool read_status(uint32_t &value) {
#ifdef KASLI_LEGACY_SCF5
    constexpr uint32_t address = 8;
#else
    constexpr uint32_t address = 0x0c;
#endif
    healthy_ = healthy_ && bus_.read(address, value);
    return healthy_;
  }
 private:
  fabric::Bus &bus_;
  fabric::Client legacy_;
  bool healthy_ = false;
};
}
