// SPDX-License-Identifier: MIT
#include "board.h"
namespace sinara::stm {
static volatile uint8_t rx_bytes[256];
static volatile uint16_t rx_head=0,rx_tail=0;
static volatile bool rx_overflow=false;
static void pin(GPIO_TypeDef *port,uint32_t pins,uint32_t mode,uint32_t af=0) {
  GPIO_InitTypeDef c{};c.Pin=pins;c.Mode=mode;c.Pull=GPIO_NOPULL;
  c.Speed=GPIO_SPEED_FREQ_HIGH;c.Alternate=af;HAL_GPIO_Init(port,&c);
}
[[noreturn]] void fatal(){__disable_irq();while(true){__NOP();}}
bool Hardware::init() {
  HAL_Init();
  wd.Instance=IWDG1;wd.Init.Prescaler=IWDG_PRESCALER_64;
  wd.Init.Reload=999;wd.Init.Window=IWDG_WINDOW_DISABLE;
  if(HAL_IWDG_Init(&wd)!=HAL_OK)return false;
  // v1.1 HSE crystal 8MHz; 200MHz core, 100MHz AHB, 50MHz APB.
  if(HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY)!=HAL_OK)return false;
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE2);
  uint32_t began=HAL_GetTick();
  while(!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY))if(HAL_GetTick()-began>100)return false;
  RCC_OscInitTypeDef o{};o.OscillatorType=RCC_OSCILLATORTYPE_HSE|RCC_OSCILLATORTYPE_LSI;
  o.HSEState=RCC_HSE_ON;o.LSIState=RCC_LSI_ON;o.PLL.PLLState=RCC_PLL_ON;
  o.PLL.PLLSource=RCC_PLLSOURCE_HSE;o.PLL.PLLM=4;o.PLL.PLLN=200;
  o.PLL.PLLP=2;o.PLL.PLLQ=4;o.PLL.PLLR=2;o.PLL.PLLRGE=RCC_PLL1VCIRANGE_1;
  o.PLL.PLLVCOSEL=RCC_PLL1VCOWIDE;o.PLL.PLLFRACN=0;
  if(HAL_RCC_OscConfig(&o)!=HAL_OK)return false;
  RCC_ClkInitTypeDef c{};c.ClockType=RCC_CLOCKTYPE_SYSCLK|RCC_CLOCKTYPE_HCLK|
    RCC_CLOCKTYPE_D1PCLK1|RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2|RCC_CLOCKTYPE_D3PCLK1;
  c.SYSCLKSource=RCC_SYSCLKSOURCE_PLLCLK;c.SYSCLKDivider=RCC_SYSCLK_DIV1;
  c.AHBCLKDivider=RCC_HCLK_DIV2;c.APB1CLKDivider=RCC_APB1_DIV2;
  c.APB2CLKDivider=RCC_APB2_DIV2;c.APB3CLKDivider=RCC_APB3_DIV2;c.APB4CLKDivider=RCC_APB4_DIV2;
  if(HAL_RCC_ClockConfig(&c,FLASH_LATENCY_2)!=HAL_OK)return false;
  RCC_PeriphCLKInitTypeDef p{};
  p.PeriphClockSelection=RCC_PERIPHCLK_QSPI|RCC_PERIPHCLK_USART3|RCC_PERIPHCLK_SPI1;
  p.QspiClockSelection=RCC_QSPICLKSOURCE_D1HCLK;
  p.Usart234578ClockSelection=RCC_USART234578CLKSOURCE_D2PCLK1;
  p.Spi123ClockSelection=RCC_SPI123CLKSOURCE_CLKP;p.CkperClockSelection=RCC_CLKPSOURCE_HSI;
  p.PeriphClockSelection|=RCC_PERIPHCLK_CKPER;
  if(HAL_RCCEx_PeriphCLKConfig(&p)!=HAL_OK)return false;
  if(HAL_RCC_GetHCLKFreq()!=KERNEL_HZ||HAL_RCC_GetSysClockFreq()!=200000000)return false;
  __HAL_RCC_GPIOC_CLK_ENABLE();__HAL_RCC_GPIOD_CLK_ENABLE();
  __HAL_RCC_GPIOE_CLK_ENABLE();__HAL_RCC_GPIOF_CLK_ENABLE();__HAL_RCC_GPIOG_CLK_ENABLE();
  HAL_GPIO_WritePin(GPIOE,GPIO_PIN_15,GPIO_PIN_RESET);pin(GPIOE,GPIO_PIN_15,GPIO_MODE_OUTPUT_PP);
  HAL_GPIO_WritePin(GPIOG,GPIO_PIN_10,GPIO_PIN_SET);pin(GPIOG,GPIO_PIN_10,GPIO_MODE_OUTPUT_PP);
  // PROGRAM_N remains an input until explicit maintenance acquisition.
  pin(GPIOE,GPIO_PIN_0,GPIO_MODE_INPUT);pin(GPIOE,GPIO_PIN_1,GPIO_MODE_INPUT);
  __HAL_RCC_USART3_CLK_ENABLE();pin(GPIOD,GPIO_PIN_8|GPIO_PIN_9,GPIO_MODE_AF_PP,GPIO_AF7_USART3);
  uart.Instance=USART3;uart.Init.BaudRate=1000000;uart.Init.WordLength=UART_WORDLENGTH_8B;
  uart.Init.StopBits=UART_STOPBITS_1;uart.Init.Parity=UART_PARITY_NONE;
  uart.Init.Mode=UART_MODE_TX_RX;uart.Init.HwFlowCtl=UART_HWCONTROL_NONE;
  uart.Init.OverSampling=UART_OVERSAMPLING_16;uart.Init.OneBitSampling=UART_ONE_BIT_SAMPLE_DISABLE;
  uart.Init.ClockPrescaler=UART_PRESCALER_DIV1;
  if(HAL_UART_Init(&uart)!=HAL_OK)return false;
  HAL_NVIC_SetPriority(USART3_IRQn,1,0);HAL_NVIC_EnableIRQ(USART3_IRQn);
  __HAL_UART_ENABLE_IT(&uart,UART_IT_RXNE);
  __HAL_RCC_SPI1_CLK_ENABLE();pin(GPIOG,GPIO_PIN_9|GPIO_PIN_11,GPIO_MODE_AF_PP,GPIO_AF5_SPI1);
  pin(GPIOD,GPIO_PIN_7,GPIO_MODE_AF_PP,GPIO_AF5_SPI1);
  spi.Instance=SPI1;spi.Init.Mode=SPI_MODE_MASTER;spi.Init.Direction=SPI_DIRECTION_2LINES;
  spi.Init.DataSize=SPI_DATASIZE_8BIT;spi.Init.CLKPolarity=SPI_POLARITY_LOW;
  spi.Init.CLKPhase=SPI_PHASE_1EDGE;spi.Init.NSS=SPI_NSS_SOFT;
  spi.Init.BaudRatePrescaler=SPI_BAUDRATEPRESCALER_64;spi.Init.FirstBit=SPI_FIRSTBIT_MSB;
  spi.Init.TIMode=SPI_TIMODE_DISABLE;spi.Init.CRCCalculation=SPI_CRCCALCULATION_DISABLE;
  spi.Init.NSSPMode=SPI_NSS_PULSE_DISABLE;spi.Init.FifoThreshold=SPI_FIFO_THRESHOLD_01DATA;
  spi.Init.MasterKeepIOState=SPI_MASTER_KEEP_IO_STATE_ENABLE;
  if(HAL_SPI_Init(&spi)!=HAL_OK)return false;
  feed();return true;
}
bool Hardware::start_qspi() {
  if(connected||!done())return false;
  __HAL_RCC_QSPI_CLK_ENABLE();
  pin(GPIOE,GPIO_PIN_7|GPIO_PIN_8|GPIO_PIN_9|GPIO_PIN_10,GPIO_MODE_AF_PP,GPIO_AF10_QUADSPI);
  pin(GPIOF,GPIO_PIN_10,GPIO_MODE_AF_PP,GPIO_AF9_QUADSPI);
  pin(GPIOC,GPIO_PIN_11,GPIO_MODE_AF_PP,GPIO_AF9_QUADSPI);
  qspi.Instance=QUADSPI;qspi.Init.ClockPrescaler=DIVISOR-1;qspi.Init.FifoThreshold=1;
  qspi.Init.SampleShifting=QSPI_SAMPLE_SHIFTING_NONE;qspi.Init.FlashSize=23;
  qspi.Init.ChipSelectHighTime=QSPI_CS_HIGH_TIME_8_CYCLE;qspi.Init.ClockMode=QSPI_CLOCK_MODE_0;
  qspi.Init.FlashID=QSPI_FLASH_ID_2;qspi.Init.DualFlash=QSPI_DUALFLASH_DISABLE;
  qspi_active=HAL_QSPI_Init(&qspi)==HAL_OK;return qspi_active;
}
bool Hardware::abort_and_reset() {
  if(connected)return false;
  if(qspi_active) {
    // HAL abort itself has a bounded timeout. Hard peripheral reset removes
    // BUSY/partial framing even when abort reports failure. CS rises on reset.
    qspi.Timeout=10;HAL_QSPI_Abort(&qspi);
    __HAL_RCC_QSPI_FORCE_RESET();__DSB();__HAL_RCC_QSPI_RELEASE_RESET();
    qspi_active=false;qspi.State=HAL_QSPI_STATE_RESET;
  }
  return start_qspi();
}
bool Hardware::transfer(uint8_t op,uint32_t a,uint8_t dummy,const uint8_t *tx,
                        uint8_t *rx,size_t n,uint32_t timeout) {
  if(!qspi_active||connected||!timeout||!n||n>1024||(bool(tx)==bool(rx)))return false;
  QSPI_CommandTypeDef c{};c.InstructionMode=QSPI_INSTRUCTION_4_LINES;c.Instruction=op;
  c.AddressMode=QSPI_ADDRESS_4_LINES;c.AddressSize=QSPI_ADDRESS_24_BITS;c.Address=a;
  c.AlternateByteMode=QSPI_ALTERNATE_BYTES_NONE;c.DataMode=QSPI_DATA_4_LINES;
  c.DummyCycles=dummy;c.NbData=n;c.DdrMode=QSPI_DDR_MODE_DISABLE;
  c.DdrHoldHalfCycle=QSPI_DDR_HHC_ANALOG_DELAY;c.SIOOMode=QSPI_SIOO_INST_EVERY_CMD;
  uint32_t began=now();qspi.Timeout=timeout;
  if(HAL_QSPI_Command(&qspi,&c,timeout)!=HAL_OK)return false;
  uint32_t elapsed=now()-began;if(elapsed>=timeout)return false;
  return (rx?HAL_QSPI_Receive(&qspi,rx,timeout-elapsed):
    HAL_QSPI_Transmit(&qspi,const_cast<uint8_t*>(tx),timeout-elapsed))==HAL_OK;
}
bool Hardware::receive(uint8_t &b) {
  if(rx_overflow)return false;
  if(rx_head==rx_tail)return false;
  __DMB();b=rx_bytes[rx_tail];rx_tail=(rx_tail+1)&255;return true;
}
bool Hardware::take_link_error() {
  if(!rx_overflow)return false;
  uint32_t saved=__get_PRIMASK();__disable_irq();rx_tail=rx_head;rx_overflow=false;
  __set_PRIMASK(saved);return true;
}
bool Hardware::send(const uint8_t *p,size_t n) {
  if(n==0)return true;
  return n<=1024&&HAL_UART_Transmit(&uart,const_cast<uint8_t*>(p),n,30)==HAL_OK;
}
bool Hardware::maintenance_acquire() {
  if(qspi_active){qspi.Timeout=10;if(HAL_QSPI_Abort(&qspi)!=HAL_OK)return false;}
  qspi_active=false;__HAL_RCC_QSPI_FORCE_RESET();__HAL_RCC_QSPI_RELEASE_RESET();
  HAL_GPIO_WritePin(GPIOE,GPIO_PIN_15,GPIO_PIN_RESET);
  HAL_GPIO_WritePin(GPIOE,GPIO_PIN_0,GPIO_PIN_RESET);pin(GPIOE,GPIO_PIN_0,GPIO_MODE_OUTPUT_PP);
  HAL_GPIO_WritePin(GPIOG,GPIO_PIN_10,GPIO_PIN_SET);HAL_Delay(1);
  if(done())return false;
  HAL_GPIO_WritePin(GPIOE,GPIO_PIN_15,GPIO_PIN_SET);connected=true;return true;
}
void Hardware::maintenance_release() {
  HAL_GPIO_WritePin(GPIOG,GPIO_PIN_10,GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOE,GPIO_PIN_15,GPIO_PIN_RESET);
  HAL_GPIO_WritePin(GPIOE,GPIO_PIN_0,GPIO_PIN_RESET);connected=false;
}
bool Hardware::flash_exchange(const uint8_t *tx,size_t n,uint8_t *rx,size_t r) {
  if(!connected||n>1024||r>1024)return false;
  HAL_GPIO_WritePin(GPIOG,GPIO_PIN_10,GPIO_PIN_RESET);
  uint32_t began=now();bool ok=true;
  for(size_t i=0;i<n+r;i++) {
    uint8_t out=i<n?tx[i]:255,in=0;
    uint32_t elapsed=now()-began;
    if(elapsed>=100||HAL_SPI_TransmitReceive(&spi,&out,&in,1,100-elapsed)!=HAL_OK){ok=false;break;}
    if(i>=n)rx[i-n]=in;
  }
  HAL_GPIO_WritePin(GPIOG,GPIO_PIN_10,GPIO_PIN_SET);
  if(!ok){__HAL_RCC_SPI1_FORCE_RESET();__HAL_RCC_SPI1_RELEASE_RESET();spi.State=HAL_SPI_STATE_RESET;HAL_SPI_Init(&spi);}
  return ok;
}
bool Hardware::boot() {
  // Reacquire only after drain, test WIP on the same dedicated bus, then
  // disconnect 4066 before releasing PROGRAM_N. Failure always holds reset.
  if(!maintenance_acquire())return false;
  uint8_t cmd=5,status=255;bool ok=flash_exchange(&cmd,1,&status,1);
  maintenance_release();if(!ok||(status&1))return false;
  HAL_Delay(1);HAL_GPIO_WritePin(GPIOE,GPIO_PIN_0,GPIO_PIN_SET);
  uint32_t began=now();
  while(!done()) {if(now()-began>=5000){maintenance_release();return false;}feed();}
  return true;
}
extern "C" void USART3_IRQHandler() {
  uint32_t status=USART3->ISR;
  if(status&(USART_ISR_ORE|USART_ISR_NE|USART_ISR_FE|USART_ISR_PE)) {
    USART3->ICR=USART_ICR_ORECF|USART_ICR_NECF|USART_ICR_FECF|USART_ICR_PECF;
    rx_overflow=true;
  }
  if(status&USART_ISR_RXNE_RXFNE) {
    uint8_t b=USART3->RDR;uint16_t next=(rx_head+1)&255;
    if(next==rx_tail)rx_overflow=true;
    else {rx_bytes[rx_head]=b;__DMB();rx_head=next;}
  }
}
}
extern "C" void SysTick_Handler(){HAL_IncTick();}
extern "C" void HardFault_Handler(){sinara::stm::fatal();}
extern "C" void BusFault_Handler(){sinara::stm::fatal();}
extern "C" void UsageFault_Handler(){sinara::stm::fatal();}
