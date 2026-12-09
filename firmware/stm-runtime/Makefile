# SDK inputs pinned in docs/STM_RUNTIME.md. No download or programming target.
ROOT := ../..
SDK ?= $(ROOT)/work/sdk
TOOLCHAIN ?= arm-none-eabi-
OUT ?= $(ROOT)/work/stm-runtime
CC := $(TOOLCHAIN)gcc
CXX := $(TOOLCHAIN)g++
FLAGS := -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard -Os -g3 -ffunction-sections -fdata-sections -MMD -MP -Wall -Wextra
CPPFLAGS := -DSTM32H743xx -DUSE_HAL_DRIVER -DHSE_VALUE=8000000UL -DSTM_V11_REVIEWED=0 -I. -Iinclude -I../fabric_v2 -I$(SDK)/hal/Inc -I$(SDK)/device/Include -I$(SDK)/cmsis
HAL := hal hal_cortex hal_dma hal_dma_ex hal_mdma hal_flash hal_flash_ex hal_gpio hal_iwdg hal_pwr hal_pwr_ex hal_qspi hal_rcc hal_rcc_ex hal_spi hal_spi_ex hal_uart hal_uart_ex
CSRC := $(addprefix $(SDK)/hal/Src/stm32h7xx_,$(addsuffix .c,$(HAL))) $(SDK)/device/Source/Templates/system_stm32h7xx.c
CXXSRC := board.cpp main.cpp syscalls.cpp $(EXTRA_CXX)
OBJS := $(addprefix $(OUT)/,$(notdir $(CSRC:.c=.o))) $(addprefix $(OUT)/,$(notdir $(CXXSRC:.cpp=.o))) $(OUT)/startup.o
vpath %.c $(SDK)/hal/Src $(SDK)/device/Source/Templates
vpath %.cpp . $(dir $(EXTRA_CXX))
.PHONY: all clean
all: $(OUT)/stm-v11-runtime.elf $(OUT)/stm-v11-runtime.bin
$(OUT):
	mkdir -p $@
$(OUT)/%.o: %.c | $(OUT)
	$(CC) $(FLAGS) $(CPPFLAGS) -std=c11 -c $< -o $@
$(OUT)/%.o: %.cpp | $(OUT)
	$(CXX) $(FLAGS) $(CPPFLAGS) $(EXTRA_FLAGS) -std=c++20 -fno-exceptions -fno-rtti -fno-threadsafe-statics -c $< -o $@
$(OUT)/startup.o: $(SDK)/device/Source/Templates/gcc/startup_stm32h743xx.s | $(OUT)
	$(CC) $(FLAGS) -c $< -o $@
$(OUT)/stm-v11-runtime.elf: $(OBJS) link.ld
	$(CXX) $(FLAGS) -nostartfiles --specs=nosys.specs -Wl,--gc-sections,--no-undefined,-Map=$(OUT)/runtime.map -T link.ld $(OBJS) -Wl,--start-group -lc -lm -lstdc++ -Wl,--end-group -o $@
	$(TOOLCHAIN)size $@
	@test -z "$$($(TOOLCHAIN)nm -u $@)"
$(OUT)/stm-v11-runtime.bin: $(OUT)/stm-v11-runtime.elf
	$(TOOLCHAIN)objcopy -O binary $< $@
clean:
	rm -f $(OUT)/*.o $(OUT)/*.elf $(OUT)/*.bin $(OUT)/*.map
-include $(OBJS:.o=.d)
