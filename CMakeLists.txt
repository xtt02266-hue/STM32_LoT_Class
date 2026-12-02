cmake_minimum_required(VERSION 3.20)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Debug CACHE STRING "Build type" FORCE)
endif()

project(OneNET LANGUAGES C ASM)

set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
set(CMAKE_C_STANDARD 99)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)

set(PROJECT_DIR "${CMAKE_CURRENT_SOURCE_DIR}")
set(STARTUP_SOURCES
    cmake/startup_stm32f407.S
)

set(CMSIS_SOURCES
    Libraries/CMSIS/Device/ST/STM32F4xx/Source/Templates/system_stm32f4xx.c
)

set(STM32F4XX_STDPERIPH_DRIVER_SOURCES
    Libraries/STM32F4xx_StdPeriph_Driver/src/misc.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_adc.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_can.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_cec.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_crc.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_cryp.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_cryp_aes.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_cryp_des.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_cryp_tdes.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_dac.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_dbgmcu.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_dcmi.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_dma.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_exti.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_flash.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_flash_ramfunc.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_fmpi2c.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_fsmc.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_gpio.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_hash.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_hash_md5.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_hash_sha1.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_i2c.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_iwdg.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_pwr.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_qspi.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_rcc.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_rng.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_rtc.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_sai.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_sdio.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_spdifrx.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_spi.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_syscfg.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_tim.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_usart.c
    Libraries/STM32F4xx_StdPeriph_Driver/src/stm32f4xx_wwdg.c
)

set(USER_SOURCES
    User/main.c
    User/stm32f4xx_it.c
    User/usart/bsp_debug_usart.c
    User/DHT11/bsp_dht11.c
    User/systick/bsp_SysTick.c
    User/Common/Common.c
    User/led/bsp_led.c
    User/beep/bsp_beep.c
    User/ESP8266/bsp_esp8266.c
    User/onenet/onenet.c
    User/dwt_delay/core_delay.c
)

set(TARGET_FLAGS
    -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=softfp
)

set(PROJECT_SOURCES
    ${STARTUP_SOURCES}
    ${CMSIS_SOURCES}
    ${STM32F4XX_STDPERIPH_DRIVER_SOURCES}
    ${USER_SOURCES}
)

add_executable(${PROJECT_NAME}.elf ${PROJECT_SOURCES})

set(LINKER_SCRIPT "${PROJECT_DIR}/cmake/stm32f407-flash.ld")
set_property(TARGET ${PROJECT_NAME}.elf PROPERTY LINK_DEPENDS ${LINKER_SCRIPT})

target_include_directories(${PROJECT_NAME}.elf PRIVATE
    Libraries/CMSIS/Device/ST/STM32F4xx/Include
    Libraries/STM32F4xx_StdPeriph_Driver/inc
    Libraries/CMSIS/Include
    User
)

target_compile_definitions(${PROJECT_NAME}.elf PRIVATE
    USE_STDPERIPH_DRIVER
    STM32F40_41xxx
)

target_compile_options(${PROJECT_NAME}.elf PRIVATE
    ${TARGET_FLAGS}
    $<$<COMPILE_LANGUAGE:C>:-ffunction-sections>
    $<$<COMPILE_LANGUAGE:C>:-fdata-sections>
    $<$<AND:$<CONFIG:Debug>,$<COMPILE_LANGUAGE:C>>:-Og>
    $<$<AND:$<CONFIG:Debug>,$<COMPILE_LANGUAGE:C>>:-g3>
)

target_link_options(${PROJECT_NAME}.elf PRIVATE
    ${TARGET_FLAGS}
    -T${LINKER_SCRIPT}
    -Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/${PROJECT_NAME}.map
    -Wl,--gc-sections
    --specs=nano.specs
    --specs=nosys.specs
)

set(BIN_FILE "${PROJECT_NAME}.bin")
set(HEX_FILE "${PROJECT_NAME}.hex")

add_custom_command(TARGET ${PROJECT_NAME}.elf POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE_NAME:${PROJECT_NAME}.elf> ${BIN_FILE}
    COMMAND ${CMAKE_OBJCOPY} -O ihex $<TARGET_FILE_NAME:${PROJECT_NAME}.elf> ${HEX_FILE}
    COMMAND ${CMAKE_SIZE} --format=berkeley $<TARGET_FILE_NAME:${PROJECT_NAME}.elf>
    BYPRODUCTS ${BIN_FILE} ${HEX_FILE}
    COMMENT "Generating OneNET binary and Intel HEX"
    VERBATIM
)
