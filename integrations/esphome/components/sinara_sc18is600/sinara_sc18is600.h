// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "bridge.h"
#include "esphome/components/i2c/i2c.h"
#include "esphome/components/spi/spi.h"
#include "esphome/core/component.h"
#include "esphome/core/hal.h"
namespace esphome::sinara_sc18is600 {
class BridgeBus : public Component, public i2c::I2CBus,
    public spi::SPIDevice<spi::BIT_ORDER_MSB_FIRST,spi::CLOCK_POLARITY_HIGH,spi::CLOCK_PHASE_TRAILING,spi::DATA_RATE_1MHZ>,
    public sinara::sc18is600::Port {
 public:
  BridgeBus():bridge_(*this) {}
  void set_timeout_ms(uint32_t ms) {bridge_.timeout(ms);}
  float get_setup_priority() const override {return setup_priority::BUS-1;}
  void setup() override {spi_setup();}
  bool frame(const uint8_t *tx,size_t nt,uint8_t *rx,size_t nr) override {
    if(is_failed()||!spi_is_ready())return false;
    enable();write_array(tx,nt);if(nr)read_array(rx,nr);disable();
    // Conservative CS-high gap; timing still requires independent HIL observation.
    delayMicroseconds(10);
    return spi_is_ready();
  }
  uint32_t now() override {return millis();}
  void wait() override {delay(1);}
  i2c::ErrorCode write_readv(uint8_t a,const uint8_t *w,size_t nw,uint8_t *r,size_t nr) override {
    using sinara::sc18is600::Result;
    auto result=bridge_.write_read(a,w,nw,r,nr);
    if(!bridge_.healthy()){status_set_error(LOG_STR("SC18IS600 uncertain failure; no replay"));mark_failed();}
    switch(result) {
      case Result::OK:return i2c::ERROR_OK;
      case Result::NACK:return i2c::ERROR_NOT_ACKNOWLEDGED;
      case Result::TIMEOUT:return i2c::ERROR_TIMEOUT;
      case Result::INVALID:return i2c::ERROR_INVALID_ARGUMENT;
      case Result::TOO_LARGE:return i2c::ERROR_TOO_LARGE;
      default:return i2c::ERROR_UNKNOWN;
    }
  }
 private:
  sinara::sc18is600::Bridge bridge_;
};
}
