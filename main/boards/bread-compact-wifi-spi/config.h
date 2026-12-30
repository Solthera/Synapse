#ifndef _BOARD_CONFIG_H_
#define _BOARD_CONFIG_H_

#include <driver/gpio.h>

// ==============================
// AUDIO CONFIGURATION
// ==============================

#define AUDIO_INPUT_SAMPLE_RATE  16000
#define AUDIO_OUTPUT_SAMPLE_RATE 24000

#define AUDIO_I2S_METHOD_SIMPLEX

#ifdef AUDIO_I2S_METHOD_SIMPLEX

#define AUDIO_I2S_MIC_GPIO_WS   GPIO_NUM_4
#define AUDIO_I2S_MIC_GPIO_SCK  GPIO_NUM_5
#define AUDIO_I2S_MIC_GPIO_DIN  GPIO_NUM_6

#define AUDIO_I2S_SPK_GPIO_DOUT GPIO_NUM_7
#define AUDIO_I2S_SPK_GPIO_BCLK GPIO_NUM_15
#define AUDIO_I2S_SPK_GPIO_LRCK GPIO_NUM_16

#else

#define AUDIO_I2S_GPIO_WS   GPIO_NUM_4
#define AUDIO_I2S_GPIO_BCLK GPIO_NUM_5
#define AUDIO_I2S_GPIO_DIN  GPIO_NUM_6
#define AUDIO_I2S_GPIO_DOUT GPIO_NUM_7

#endif

// ==============================
// BUTTON AND LED
// ==============================

#define BUILTIN_LED_GPIO  GPIO_NUM_48
#define BOOT_BUTTON_GPIO  GPIO_NUM_0
#define TOUCH_BUTTON_GPIO GPIO_NUM_47

// Physical volume buttons removed

// ==============================
// OLED SPI CONFIGURATION
// ==============================

#define DISPLAY_MOSI_PIN GPIO_NUM_41
#define DISPLAY_SCLK_PIN GPIO_NUM_42
#define DISPLAY_RST_PIN  GPIO_NUM_38
#define DISPLAY_DC_PIN   GPIO_NUM_39
#define DISPLAY_CS_PIN   GPIO_NUM_40

#define DISPLAY_SPI_CLOCK_HZ 1000000

#define DISPLAY_WIDTH  128
#define DISPLAY_HEIGHT 64

#define DISPLAY_MIRROR_X true
#define DISPLAY_MIRROR_Y true

// ==============================
// MCP TOOLS
// ==============================

#define LAMP_GPIO GPIO_NUM_18

#endif