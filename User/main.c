#include "usart/bsp_debug_usart.h"
#include "dwt_delay/core_delay.h"
#include "ESP8266/bsp_esp8266.h"
#include "DHT11/bsp_dht11.h"
#include "beep/bsp_beep.h"
#include "led/bsp_led.h"
#include "onenet/onenet.h"

int main(void)
{
    Debug_USART_Config();
    CPU_TS_TmrInit();
    ESP8266_Init();
    DHT11_GPIO_Config();
    LED_GPIO_Config();
    BEEP_GPIO_Config();
    BEEP_OFF;

    /* Original local phone-control demo disabled:
       ESP8266_ApTcpServer_ConfigTest();
       ESP8266_CheckRecv_SendDataTest(); */
    OneNET_Run();
    for (;;) {}
}
