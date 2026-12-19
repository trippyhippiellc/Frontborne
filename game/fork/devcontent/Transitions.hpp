// Frontborne match transitions (patches 1740-1779): the pure logic behind the loading screen,
// the short fade between screens and the gameplay tips. Header-only and free of game includes so
// the self-test builds on any machine:
//   g++ -std=c++17 -O2 -IShared fork/transitions_selftest.cpp -o transitions_selftest && ./transitions_selftest
//
// The stage of the loading screen is the filled HUD stage: 900 units high and as wide as the
// picture's shape makes it (1600 at 16:9, 1200 at 4:3). loading_layout() lays the screen out in
// design units (1600 x 900) scaled by H / 900, so 1280x720 is exactly 0.8 of 1600x900. Nothing
// is drawn inside kLoadingMargin of a screen edge. None of these functions allocates.
#pragma once

#include <algorithm>

namespace lsf::trans {

// ── Fade: a short dip to dark and back ─────────────────────────────────────────
inline constexpr float kFadeOut = 0.14f;   // seconds from the picture to full dark
inline constexpr float kFadeIn = 0.16f;    // seconds from full dark back to the picture
inline constexpr float kFadeTotal = kFadeOut + kFadeIn;   // 0.30 s

struct Fade {
    enum class Phase { Idle, Out, In };
    Phase phase = Phase::Idle;
    float t = 0.0f;
    float out_s = kFadeOut, in_s = kFadeIn;
    bool dark_hit = false;   // the fade has reached full dark once (set on start when in_s only)

    bool active() const { return phase != Phase::Idle; }
    // 0: the picture, 1: full dark. Rises over out_s, falls over in_s.
    float alpha() const {
        if (phase == Phase::Out) return std::clamp(t / std::max(0.001f, out_s), 0.0f, 1.0f);
        if (phase == Phase::In) return 1.0f - std::clamp(t / std::max(0.001f, in_s), 0.0f, 1.0f);
        return 0.0f;
    }
    // Starts a dip to dark and back. out <= 0 starts straight from dark; in <= 0 ends at dark.
    void start(float out = kFadeOut, float in = kFadeIn) {
        out_s = std::max(0.0f, out);
        in_s = std::max(0.0f, in);
        t = 0.0f;
        dark_hit = out_s <= 0.0f;
        phase = out_s > 0.0f ? Phase::Out : (in_s > 0.0f ? Phase::In : Phase::Idle);
    }
    // Advances the fade. Returns true while it is still running.
    bool tick(float dt) {
        if (phase == Phase::Idle) return false;
        t += std::max(0.0f, dt);
        if (phase == Phase::Out && t >= out_s) {
            dark_hit = true;
            t = (out_s > 0.0f && t > out_s) ? t - out_s : 0.0f;
            phase = in_s > 0.0f ? Phase::In : Phase::Idle;
        }
        if (phase == Phase::In && t >= in_s) {
            phase = Phase::Idle;
            t = 0.0f;
        }
        return active();
    }
    // A key press or click during a fade skips it at once: nobody is locked out.
    void skip() {
        phase = Phase::Idle;
        t = 0.0f;
    }
};

// ── Loading state machine: hidden -> shown -> ready -> hidden ──────────────────
inline constexpr float kLoadMinShow = 0.20f;   // the screen is never a single-frame flash
inline constexpr float kLoadReadyHold = 0.10f; // a brief settle once the map is ready

struct LoadingState {
    enum class Phase { Hidden, Shown, Ready };
    Phase phase = Phase::Hidden;
    float shown = 0.0f;     // seconds since begin()
    float ready_for = 0.0f; // seconds since the map was reported ready

    void begin() {
        phase = Phase::Shown;
        shown = 0.0f;
        ready_for = 0.0f;
    }
    void reset() {
        phase = Phase::Hidden;
        shown = 0.0f;
        ready_for = 0.0f;
    }
    // `ready`: the map loader reports the map is ready. The screen stays up for at least
    // kLoadMinShow in total and kLoadReadyHold after ready, then hides cleanly.
    void tick(float dt, bool ready) {
        if (phase == Phase::Hidden) return;
        const float d = std::max(0.0f, dt);
        shown += d;
        if (phase == Phase::Shown) {
            if (!ready) return;
            phase = Phase::Ready;
            ready_for = 0.0f;
        }
        if (phase == Phase::Ready) {
            ready_for += d;
            if (ready_for >= kLoadReadyHold && shown >= kLoadMinShow) phase = Phase::Hidden;
        }
    }
    bool showing() const { return phase != Phase::Hidden; }
    bool ready() const { return phase == Phase::Ready; }
};

// ── Gameplay tips: one line, rotating, never twice in a row ────────────────────
inline constexpr int kTipCount = 8;
inline constexpr float kTipSeconds = 6.0f;
inline const char* tip_text(int i) {
    static constexpr const char* kTips[kTipCount] = {
        "Crouch in the air as you jump onto ledges (the K-jump).",
        "Headshots and knife kills score extra in Team Deathmatch.",
        "Press Tab for the scores, Enter to talk, Y for team chat.",
        "Z, X and C send radio messages to your team.",
        "In Search & Destroy, guard the bomb once it is planted.",
        "In Battle Royale, stay inside the zone: the storm drains your health.",
        "Mend worn guns in the inventory before they break.",
        "Aim down a sight to tighten your spread on long shots.",
    };
    if (i < 0 || i >= kTipCount) i = 0;
    return kTips[i];
}

struct TipRotator {
    int index = 0;
    float t = 0.0f;   // seconds on the current tip

    // Advances the clock; returns the tip to show. Every kTipSeconds moves to the next tip
    // (wrapping round: with kTipCount >= 2 the next tip is never the one just shown).
    int advance(float dt, float seconds = kTipSeconds) {
        if (!(seconds > 0.0f)) seconds = kTipSeconds;
        t += std::max(0.0f, dt);
        while (t >= seconds) {
            t -= seconds;
            index = (index + 1) % kTipCount;
        }
        return index;
    }
    // Moves to the next tip now (a manual skip).
    int next() {
        index = (index + 1) % kTipCount;
        t = 0.0f;
        return index;
    }
    const char* text() const { return tip_text(index); }
};

// ── Loading screen layout (design units: 1600 x 900 stage, scaled by H / 900) ──
struct Rect {
    float x = 0, y = 0, w = 0, h = 0;
    float x1() const { return x + w; }
    float y1() const { return y + h; }
    bool valid() const { return w > 0.0f && h > 0.0f; }
    bool overlaps(const Rect& o, float margin = 0.0f) const {
        return x < o.x1() + margin && o.x < x1() + margin && y < o.y1() + margin && o.y < y1() + margin;
    }
    bool inside(const Rect& o, float margin = 0.0f) const {
        return x >= o.x - margin && y >= o.y - margin && x1() <= o.x1() + margin && y1() <= o.y1() + margin;
    }
};

inline constexpr float kDesignW = 1600.0f;
inline constexpr float kDesignH = 900.0f;
inline constexpr float kLoadingMargin = 64.0f;     // same margin as Home (UiLayout kMargin)
inline constexpr float kLoadingNarrow = 1400.0f;   // design width below which the screen is compact (4:3)

// Font sizes (design units). Nothing on the loading screen is drawn below kFontKicker (13).
inline constexpr float kFontMode = 54.0f;
inline constexpr float kFontMap = 38.0f;
inline constexpr float kFontTag = 15.0f;
inline constexpr float kFontDetail = 16.0f;
inline constexpr float kFontPercent = 24.0f;
inline constexpr float kFontStatus = 15.0f;
inline constexpr float kFontTip = 16.0f;
inline constexpr float kFontKicker = 13.0f;
inline constexpr float kFontHint = 13.0f;

struct LoadingLayout {
    float W = 0, H = 0, s = 1;       // stage size (or the test's screen) and design scale
    bool compact = false;            // 4:3 (design width under kLoadingNarrow)
    Rect kicker, mode, map, tag, detail, percent, status, bar, tip, hint, emblem;
    Rect safe;                       // the screen less the loading margin
};

// W, H: the screen in its own units (1600x900, 1280x720, 1200x900 for a 4:3 stage). Every
// text band is one full-width row between the margins; rows never overlap and the bar sits
// inside the margins, with the tip line below it and the percent / status line above it.
inline LoadingLayout loading_layout(float W, float H) {
    LoadingLayout L;
    L.W = W;
    L.H = H;
    L.s = std::max(0.01f, H / kDesignH);
    const float s = L.s;
    const float Wd = W / s;
    const float m = kLoadingMargin;
    const float cw = std::max(80.0f, Wd - 2.0f * m);
    L.compact = Wd < kLoadingNarrow;
    auto R = [&](float x, float y, float w, float h) { return Rect{x * s, y * s, w * s, h * s}; };
    L.safe = R(m, m, cw, kDesignH - 2.0f * m);
    L.kicker = R(m, 372, cw, 18);
    L.mode = R(m, 394, cw, 64);
    L.map = R(m, 470, cw, 46);
    L.tag = R(m, 530, cw, 22);
    L.detail = R(m, 564, cw, 20);
    L.percent = R(m, 700, 170, 26);
    const float status_w = std::min(620.0f, std::max(160.0f, cw - 190.0f));
    L.status = R(m + cw - status_w, 700, status_w, 26);
    L.bar = R(m, 734, cw, 14);
    L.tip = R(m, 772, cw, 22);
    L.hint = R(m, 806, cw, 18);
    L.emblem = R(Wd - m - 420.0f, 140, 420, 180);
    return L;
}

}  // namespace lsf::trans
