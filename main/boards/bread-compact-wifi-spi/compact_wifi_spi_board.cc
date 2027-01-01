
#include "application.h"
#include "button.h"
#include "codecs/no_audio_codec.h"
#include "config.h"
#include "display/oled_display.h"
#include "lamp_controller.h"
#include "led/single_led.h"
#include "mcp_server.h"
#include "power_save_timer.h"
#include "wifi_board.h"

#include <driver/spi_master.h>
#include <esp_lcd_panel_io.h>
#include <esp_lcd_panel_ops.h>
#include <esp_lcd_panel_vendor.h>
#include <esp_log.h>

#define TAG "CompactWifiSpiBoard"

class CompactWifiSpiBoard : public WifiBoard {
private:
    esp_lcd_panel_io_handle_t panel_io_ = nullptr;
    esp_lcd_panel_handle_t panel_ = nullptr;

    Display* display_ = nullptr;
    PowerSaveTimer* power_save_timer_ = nullptr;

    static constexpr char kMusicUrl[] = "http://192.168.100.34:8086/test.ogg";

    Button boot_button_;
    Button touch_button_;

    // ==========================================
    // SPI BUS INITIALIZATION
    // ==========================================

    void InitializeDisplaySpi() {
        spi_bus_config_t bus_config = {};

        bus_config.mosi_io_num = DISPLAY_MOSI_PIN;
        bus_config.miso_io_num = -1;
        bus_config.sclk_io_num = DISPLAY_SCLK_PIN;

        bus_config.quadwp_io_num = -1;
        bus_config.quadhd_io_num = -1;

        bus_config.max_transfer_sz = DISPLAY_WIDTH * DISPLAY_HEIGHT / 8;

        ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus_config, SPI_DMA_CH_AUTO));

        ESP_LOGI(TAG, "OLED SPI bus initialized");
    }

    // ==========================================
    // SSD1306 DISPLAY INITIALIZATION
    // ==========================================

    void InitializeSsd1306Display() {
        esp_lcd_panel_io_spi_config_t io_config = {};

        io_config.cs_gpio_num = DISPLAY_CS_PIN;
        io_config.dc_gpio_num = DISPLAY_DC_PIN;

        io_config.spi_mode = 0;
        io_config.pclk_hz = DISPLAY_SPI_CLOCK_HZ;

        io_config.trans_queue_depth = 10;
        io_config.lcd_cmd_bits = 8;
        io_config.lcd_param_bits = 8;

        // SSD1306 SPI DC configuration
        io_config.flags.dc_high_on_cmd = 0;
        io_config.flags.dc_low_on_data = 0;
        io_config.flags.dc_low_on_param = 1;

        ESP_ERROR_CHECK(
            esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)SPI2_HOST, &io_config, &panel_io_));

        ESP_LOGI(TAG, "Installing SSD1306 SPI driver");

        esp_lcd_panel_dev_config_t panel_config = {};

        panel_config.reset_gpio_num = DISPLAY_RST_PIN;
        panel_config.bits_per_pixel = 1;

        esp_lcd_panel_ssd1306_config_t ssd1306_config = {
            .height = static_cast<uint8_t>(DISPLAY_HEIGHT),
        };

        panel_config.vendor_config = &ssd1306_config;

        ESP_ERROR_CHECK(esp_lcd_new_panel_ssd1306(panel_io_, &panel_config, &panel_));

        ESP_ERROR_CHECK(esp_lcd_panel_reset(panel_));

        ESP_ERROR_CHECK(esp_lcd_panel_init(panel_));

        ESP_ERROR_CHECK(esp_lcd_panel_invert_color(panel_, false));

        ESP_ERROR_CHECK(esp_lcd_panel_disp_on_off(panel_, true));

        display_ = new OledDisplay(panel_io_, panel_, DISPLAY_WIDTH, DISPLAY_HEIGHT,
                                   DISPLAY_MIRROR_X, DISPLAY_MIRROR_Y);

        ESP_LOGI(TAG, "SSD1306 SPI display initialized");
    }

    // ==========================================
    // POWER MANAGEMENT
    // ==========================================

    void InitializePowerSaveTimer() {
        power_save_timer_ = new PowerSaveTimer(-1, -1, -1);

        power_save_timer_->OnEnterSleepMode([this]() { GetDisplay()->SetPowerSaveMode(true); });

        power_save_timer_->OnExitSleepMode([this]() {
            esp_lcd_panel_disp_on_off(panel_, true);
            GetDisplay()->SetPowerSaveMode(false);
        });

        power_save_timer_->OnShutdownRequest(
            [this]() { esp_lcd_panel_disp_on_off(panel_, false); });

        power_save_timer_->SetDeepSleepOnShutdown(BOOT_BUTTON_GPIO);

        power_save_timer_->SetEnabled(true);

        ESP_LOGI(TAG, "Power save timer initialized");
    }

    // ==========================================
    // BUTTON INITIALIZATION
    // ==========================================

    void InitializeButtons() {
        boot_button_.OnClick([this]() {
            auto& app = Application::GetInstance();

            if (app.GetDeviceState() == kDeviceStateStarting) {
                EnterWifiConfigMode();
                return;
            }

            app.ToggleChatState();
        });

        touch_button_.OnPressDown([this]() { Application::GetInstance().StartListening(); });

        touch_button_.OnPressUp([this]() { Application::GetInstance().StopListening(); });

        boot_button_.OnLongPress([]() {
            auto& app = Application::GetInstance();
            app.Schedule([&app]() {
                if (app.HasLocalMusic()) {
                    app.StopLocalMusic();
                } else if (app.GetDeviceState() == kDeviceStateIdle) {
                    app.PlayLocalMusic(kMusicUrl, false);
                }
            });
        });

        ESP_LOGI(TAG, "Buttons initialized");
    }

    // ==========================================
    // MCP TOOLS
    // ==========================================

    void InitializeTools() {
        static LampController lamp(LAMP_GPIO);

        static constexpr char kLocalMusicUrl[] = "http://192.168.100.34:8086/test.ogg";

        auto& mcp = McpServer::GetInstance();

        // ==========================================
        // MUSIC PLAY
        // ==========================================

        mcp.AddTool("self.music.play",
                    "Play the configured local music track on Jarvis. "
                    "Use this tool when the user requests local music. "
                    "Playback begins after the spoken acknowledgement "
                    "has finished. If the result is pending, provide "
                    "a short spoken acknowledgement and end the response.",
                    PropertyList(), [](const PropertyList&) -> ToolResult {
                        auto& app = Application::GetInstance();

                        auto result = app.PlayLocalMusic(kLocalMusicUrl, true);

                        ESP_LOGI(TAG, "MCP music play: %s", result.c_str());

                        return ReturnValue{result};
                    });

        // ==========================================
        // MUSIC STOP
        // ==========================================

        mcp.AddTool("self.music.stop",
                    "Stop local music playback or cancel a pending "
                    "local music request.",
                    PropertyList(), [](const PropertyList&) -> ToolResult {
                        auto result = Application::GetInstance().StopLocalMusic();

                        ESP_LOGI(TAG, "MCP music stop: %s", result.c_str());

                        return ReturnValue{result};
                    });

        // ==========================================
        // MUSIC STATUS
        // ==========================================

        mcp.AddTool("self.music.status",
                    "Get the actual local music playback status, "
                    "including pending, starting, active, stopping, "
                    "idle, or failed.",
                    PropertyList(), [](const PropertyList&) -> ToolResult {
                        auto result = Application::GetInstance().LocalMusicStatus();

                        ESP_LOGI(TAG, "MCP music status: %s", result.c_str());

                        return ReturnValue{result};
                    });

        ESP_LOGI(TAG, "Local music MCP tools registered");
    }

public:
    // ==========================================
    // BOARD CONSTRUCTOR
    // ==========================================

    CompactWifiSpiBoard() : boot_button_(BOOT_BUTTON_GPIO), touch_button_(TOUCH_BUTTON_GPIO) {
        ESP_LOGI(TAG, "Initializing Compact WiFi SPI Board");

        InitializeDisplaySpi();
        InitializeSsd1306Display();
        InitializePowerSaveTimer();
        InitializeButtons();
        InitializeTools();

        ESP_LOGI(TAG, "Board initialization completed");
    }

    // ==========================================
    // LED
    // ==========================================

    virtual Led* GetLed() override {
        static SingleLed led(BUILTIN_LED_GPIO);
        return &led;
    }

    // ==========================================
    // POWER SAVE
    // ==========================================

    virtual bool SupportsDeepSleepPowerOff() override { return true; }

    virtual void SetPowerSaveLevel(PowerSaveLevel level) override {
        if (level != PowerSaveLevel::LOW_POWER) {
            power_save_timer_->WakeUp();
        }

        WifiBoard::SetPowerSaveLevel(level);
    }

    // ==========================================
    // AUDIO CODEC
    // ==========================================

    virtual AudioCodec* GetAudioCodec() override {
#ifdef AUDIO_I2S_METHOD_SIMPLEX

        static NoAudioCodecSimplex audio_codec(
            AUDIO_INPUT_SAMPLE_RATE, AUDIO_OUTPUT_SAMPLE_RATE,

            AUDIO_I2S_SPK_GPIO_BCLK, AUDIO_I2S_SPK_GPIO_LRCK, AUDIO_I2S_SPK_GPIO_DOUT,

            AUDIO_I2S_MIC_GPIO_SCK, AUDIO_I2S_MIC_GPIO_WS, AUDIO_I2S_MIC_GPIO_DIN);

#else

        static NoAudioCodecDuplex audio_codec(AUDIO_INPUT_SAMPLE_RATE, AUDIO_OUTPUT_SAMPLE_RATE,

                                              AUDIO_I2S_GPIO_BCLK, AUDIO_I2S_GPIO_WS,
                                              AUDIO_I2S_GPIO_DOUT, AUDIO_I2S_GPIO_DIN);

#endif

        return &audio_codec;
    }

    // ==========================================
    // DISPLAY
    // ==========================================

    virtual Display* GetDisplay() override { return display_; }
};

// ==============================================
// BOARD REGISTRATION
// ==============================================

DECLARE_BOARD(CompactWifiSpiBoard);
