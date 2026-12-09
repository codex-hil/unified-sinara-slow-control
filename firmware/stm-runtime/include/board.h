// SPDX-License-Identifier: MIT
#pragma once
#include "stm32h7xx_hal.h"
#include "runtime.h"
namespace sinara::stm {
class Hardware final:public Board,public Quad {
 public:
  bool init();
  bool start_qspi();
  bool transfer(uint8_t,uint32_t,uint8_t,const uint8_t*,uint8_t*,size_t,uint32_t)override;
  bool abort_and_reset()override;
  uint32_t now()override{return HAL_GetTick();}
  bool maintenance_acquire()override;
  void maintenance_release()override;
  bool boot()override;
  bool flash_exchange(const uint8_t*,size_t,uint8_t*,size_t);
  bool receive(uint8_t &b);
  bool take_link_error();
  bool send(const uint8_t*,size_t);
  void feed(){HAL_IWDG_Refresh(&wd);}
  bool done(){return HAL_GPIO_ReadPin(GPIOE,GPIO_PIN_1)==GPIO_PIN_SET;}
  static constexpr uint32_t KERNEL_HZ=100000000,FPGA_HZ=100000000,DIVISOR=32;
 private:
  QSPI_HandleTypeDef qspi{};SPI_HandleTypeDef spi{};UART_HandleTypeDef uart{};
  IWDG_HandleTypeDef wd{};bool connected=false,qspi_active=false;
};
[[noreturn]] void fatal();
}
