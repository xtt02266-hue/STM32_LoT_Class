/* DHT11 single-wire interface on the course board's PE3. */
#include "DHT11/bsp_dht11.h"
#include "dwt_delay/core_delay.h"

#define DHT11_EDGE_TIMEOUT_US 120u
#define DHT11_ONE_PULSE_US 45u

void DHT11_GPIO_Config(void)
{
    GPIO_InitTypeDef config;

    RCC_AHB1PeriphClockCmd(DHT11_CLK, ENABLE);
    /* Release the bus before switching the pin to open-drain output.
       IDR remains readable in output mode. */
    GPIO_SetBits(DHT11_PORT, DHT11_PIN);
    config.GPIO_Pin = DHT11_PIN;
    config.GPIO_Mode = GPIO_Mode_OUT;
    config.GPIO_OType = GPIO_OType_OD;
    config.GPIO_PuPd = GPIO_PuPd_UP;
    config.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(DHT11_PORT, &config);
}

static uint8_t wait_for_level(BitAction level, uint32_t timeout_ticks)
{
    uint32_t start = CPU_TS_TmrRd();
    while (DHT11_DATA_IN() != level) {
        if (CPU_TS_TmrRd() - start >= timeout_ticks) {
            return 0;
        }
    }
    return 1;
}

uint8_t Read_DHT11(DHT11_Data_TypeDef *data)
{
    const uint32_t ticks_per_us = SystemCoreClock / 1000000u;
    const uint32_t timeout = DHT11_EDGE_TIMEOUT_US * ticks_per_us;
    const uint32_t one_pulse = DHT11_ONE_PULSE_US * ticks_per_us;
    uint8_t frame[5] = {0};
    unsigned int bit;

    GPIO_ResetBits(DHT11_PORT, DHT11_PIN);
    Delay_us(20000);
    GPIO_SetBits(DHT11_PORT, DHT11_PIN);

    /* Wait for the released line to rise, then for the sensor's low/high response. */
    if (!wait_for_level(Bit_SET, timeout) || !wait_for_level(Bit_RESET, timeout)
        || !wait_for_level(Bit_SET, timeout) || !wait_for_level(Bit_RESET, timeout)) {
        return 0;
    }

    for (bit = 0; bit < 40; ++bit) {
        uint32_t high_start;
        if (!wait_for_level(Bit_SET, timeout)) {
            return 0;
        }
        high_start = CPU_TS_TmrRd();
        if (!wait_for_level(Bit_RESET, timeout)) {
            return 0;
        }
        frame[bit / 8] <<= 1;
        if (CPU_TS_TmrRd() - high_start >= one_pulse) {
            frame[bit / 8] |= 1;
        }
    }

    if (frame[4] != (uint8_t)(frame[0] + frame[1] + frame[2] + frame[3])) {
        return 0;
    }

    data->humi_int = frame[0];
    data->humi_deci = frame[1];
    data->temp_int = frame[2];
    data->temp_deci = frame[3];
    data->check_sum = frame[4];
    return 1;
}
