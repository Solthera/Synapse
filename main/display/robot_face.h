#pragma once
#include <lvgl.h>
#include <cstdint>

// ADAPTIVE_OLED_FACE_V1
// All methods run under the display lock or in the LVGL timer.
class RobotFace {
public:
    enum class Mode { Busy, Idle, Listening, Thinking, Speaking };
    enum class Emotion { Neutral, Happy, Sad, Angry, Sleepy };

    void Create(lv_obj_t* parent) {
        for (auto& eye : eyes_) eye = MakePart(parent);
        for (auto& bar : bars_) bar = MakePart(parent);
    }

    void Render(int width, int height, Mode mode, Emotion emotion, uint32_t tick) {
        if (!eyes_[0] || !eyes_[1]) return;
        const bool small = height <= 32;
        const bool talking = mode == Mode::Speaking;
        const bool thinking = mode == Mode::Thinking || mode == Mode::Busy;
        const bool sleeping = emotion == Emotion::Sleepy;
        const bool blink = tick % 4300u < 120u || sleeping;

        int eye_w = small ? 20 : 29;
        int eye_h = small ? (height <= 16 ? 11 : 20) : 34;
        if (mode == Mode::Listening && height > 16) eye_h += 3;
        if (thinking || emotion == Emotion::Happy ||
            emotion == Emotion::Sad || emotion == Emotion::Angry) {
            eye_h = eye_h * 2 / 3;
        }
        if (blink) eye_h = small ? 2 : 3;

        const bool show_bars = (talking || thinking) && !sleeping;
        int eye_zone = height - (show_bars ? (height <= 16 ? 5 : 10) : 0);
        if (eye_h > eye_zone) eye_h = eye_zone;
        if (eye_h < 1) eye_h = 1;
        int offset = 0;
        if (!sleeping && (mode == Mode::Idle || thinking)) {
            int phase = static_cast<int>((tick / (thinking ? 130u : 300u)) % 13u);
            offset = (phase <= 6 ? phase : 12 - phase) - 3;
        }
        int gap = small ? 12 : 23;
        int start = (width - eye_w * 2 - gap) / 2 + offset;
        for (int i = 0; i < 2; ++i) {
            int y = (eye_zone - eye_h) / 2;
            if (!blink && emotion == Emotion::Sad && i == 0 && y > 1) y += 1;
            if (!blink && emotion == Emotion::Angry && i == 1 && y > 1) y -= 1;
            lv_obj_set_pos(eyes_[i], start + i * (eye_w + gap), y);
            lv_obj_set_size(eyes_[i], eye_w, eye_h);
            lv_obj_set_style_radius(eyes_[i], blink ? 1 : (small ? 4 : 8), 0);
        }

        for (int i = 0; i < 7; ++i) {
            if (!show_bars || (thinking && (i < 2 || i > 4))) {
                lv_obj_add_flag(bars_[i], LV_OBJ_FLAG_HIDDEN);
                continue;
            }
            lv_obj_remove_flag(bars_[i], LV_OBJ_FLAG_HIDDEN);
            int bh = 2;
            if (talking) {
                // Deliberately decorative: not an audio amplitude measurement.
                bh = 2 + static_cast<int>((tick / 80u + i * 3u) % (height <= 16 ? 3u : 7u));
            } else {
                bh = (static_cast<int>((tick / 260u) % 3u) == i - 2) ? 4 : 2;
            }
            int bar_w = talking ? 2 : 3;
            lv_obj_set_size(bars_[i], bar_w, bh);
            lv_obj_set_pos(bars_[i], width / 2 - 15 + i * 5, height - bh - 1);
        }
    }

private:
    lv_obj_t* eyes_[2] = {};
    lv_obj_t* bars_[7] = {};

    static lv_obj_t* MakePart(lv_obj_t* parent) {
        auto* obj = lv_obj_create(parent);
        lv_obj_remove_style_all(obj);
        lv_obj_remove_flag(obj, LV_OBJ_FLAG_SCROLLABLE);
        lv_obj_set_style_bg_color(obj, lv_color_black(), 0);
        lv_obj_set_style_bg_opa(obj, LV_OPA_COVER, 0);
        lv_obj_set_style_radius(obj, 2, 0);
        return obj;
    }
};
