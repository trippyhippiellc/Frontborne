// Frontborne in-match HUD v2 (patches 1500-1539): one set of sizes, spacing and feedback
// curves for the match screen. Header-only and free of game includes except HudLayout (for
// Rect), so the self-test builds on any machine:
//   g++ -std=c++17 -O2 -IShared fork/hud_v2_selftest.cpp -o hud_v2_selftest && ./hud_v2_selftest
//
// The HUD stage is always 900 units high and as wide as the picture's shape makes it (1600 at
// 16:9, 1200 at 4:3, 2100 at 21:9). frame() lays every box out in "design units" (1600 x 900)
// and scales them by H / 900, so 1280x720 is exactly 0.8 of 1600x900. World/Hud.cpp,
// World/Objectives.cpp, World/Radar.cpp, World/Watch.cpp, World/Death.cpp and World/Arms.cpp
// draw in these boxes. Nothing is drawn inside kSafe of a screen edge.
//
// Feedback curves (hit marker, damage arcs, kill-feed rows, medal pop-ups, ammo prompts, the
// BR storm panel and vignette, the scoreboard frame) are pure functions here so the self-test
// can assert them without a window or a GPU. None of them allocates.
#pragma once

#include "Game/HudLayout.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>

namespace lsf::hudv2 {

using hud::Rect;

// ── Scale and spacing (design units: 1600 x 900 stage) ─────────────────────────
inline constexpr float kDesignW = 1600.0f;
inline constexpr float kDesignH = 900.0f;
inline constexpr float kSafe = 18.0f;        // safe margin from every screen edge
inline constexpr float kNarrowDesignW = 1400.0f;  // below this the 4:3 right column stacks down
inline constexpr float kPad = 12.0f;         // inner padding of a panel
inline constexpr float kGap = 8.0f;          // gap between two boxes
inline constexpr float kRowGap = 6.0f;       // gap inside a box
inline constexpr float kPi = 3.14159265358979f;
inline constexpr float kDeg = 0.017453292519943295f;

// ── Font scale (stage units). Nothing on the HUD is drawn below kFontSmall. ─────
inline constexpr float kFontHero = 48.0f;    // health number
inline constexpr float kFontValue = 38.0f;   // ammo numbers
inline constexpr float kFontClock = 32.0f;   // match clock, bomb fuse
inline constexpr float kFontTitle = 24.0f;   // alerts, medals, BR alive count
inline constexpr float kFontHead = 20.0f;    // total, panel headings
inline constexpr float kFontBody = 15.0f;    // names, feed, objective line
inline constexpr float kFontSmall = 12.0f;   // labels and hints
inline constexpr float kFontMin = kFontSmall;

// ── Panel sizes ────────────────────────────────────────────────────────────────
inline constexpr float kRadar = 176.0f;
inline constexpr float kClockH = 56.0f;
inline constexpr float kClockHalfTeams = 190.0f, kClockHalfSolo = 132.0f;
inline constexpr float kRankW = 224.0f, kRankH = 22.0f;
inline constexpr float kHealthW = 294.0f, kHealthH = 94.0f;
inline constexpr float kAmmoW = 292.0f, kAmmoH = 94.0f;
inline constexpr float kFeedW = 480.0f, kFeedRow = 32.0f;
inline constexpr int kFeedMaxRows = 5;
inline constexpr float kHitZoneW = 96.0f, kHitZoneH = 146.0f;
inline constexpr float kTeamW = 188.0f, kTeamRow = 22.0f;
inline constexpr int kTeamMaxRows = 12;
inline constexpr float kBrPanelW = 312.0f, kBrPanelH = 112.0f;
inline constexpr float kObjectiveW = 580.0f, kObjectiveH = 76.0f;
inline constexpr float kPopupW = 560.0f, kPopupH = 180.0f;
inline constexpr float kAlertW = 600.0f, kAlertH = 36.0f;
inline constexpr float kNotesW = 290.0f, kNotesH = 60.0f;
inline constexpr float kReloadW = 200.0f, kReloadH = 24.0f;
inline constexpr float kLowAmmoW = 240.0f, kLowAmmoH = 24.0f;
inline constexpr float kStreakSlotW = 100.0f, kStreakH = 40.0f, kStreakGap = 6.0f;
inline constexpr float kWeaponBarPanelW = 230.0f, kWeaponBarPanelH = 76.0f, kWeaponBarGap = 6.0f, kWeaponBarStackH = 80.0f;
inline constexpr float kPromptW = 400.0f, kPromptH = 26.0f;
inline constexpr float kCaptureW = 320.0f, kCaptureH = 10.0f, kCaptureCaptionH = 16.0f;
inline constexpr float kHitZoneTopFrac = 0.34f;

// Scoreboard (World/Hud.cpp): the original's board pixels on the 900-high stage.
inline constexpr float kBoardPx = 575.0f, kBoardPxH = 517.0f, kRowPx = 29.0f;
inline constexpr float kBoardScale = 1.12f, kBoardTop = 78.0f;
inline constexpr float kBoardStripPx = 35.0f, kBoardResultPx = 125.0f;
inline constexpr float kColMinGapPx = 44.0f;   // least distance between two column centres (board px)

// Spectate, kill cam and death panels.
inline constexpr float kKillcamBarFrac = 0.07f;     // letterbox bar height, share of H
inline constexpr float kKillcamW = 640.0f, kKillcamH = 84.0f;
inline constexpr float kSpectateW = 500.0f, kSpectateH = 52.0f;
inline constexpr float kDeathW = 560.0f, kDeathH = 132.0f, kDeathStripH = 58.0f;
inline constexpr float kWatchW = 360.0f, kWatchH = 66.0f;

// ── The frame: every box of the in-match HUD for one stage size ────────────────
struct Frame {
    float W = 1600, H = 900, s = 1;       // s: stage units per design unit
    float cx = 800, cy = 450;             // the aim point (screen centre)
    Rect radar, health, ammo, clock, rank, objectives, popup, alert, notes, feed, hitzone, br_status;
    Rect team_list, weapon_bar, prompt, reload, low_ammo, streak;
    // Overlays (drawn instead of, or over, the alive HUD).
    Rect killcam_top, killcam_bottom, killcam_panel, spectate, death_panel, death_strip, watch;
    // Scoreboard frame (board + under strip); `match_over` picks the taller result strip.
    Rect board, strip;
    float feed_top = 12, feed_row = 32, feed_life = 6.5f, feed_fade = 0.8f;
    int feed_max_rows = kFeedMaxRows;
    float team_row = 22;
    float capture_w = kCaptureW, capture_h = kCaptureH, capture_caption_h = kCaptureCaptionH;
    float objective_y = 100, objective_line_h = 22, objective_bar_y = 138;
    float popup_words_y = 212, popup_mark_y = 300;
    float bar_w = kWeaponBarPanelW, bar_h = kWeaponBarPanelH, bar_gap = kWeaponBarGap;
    float streak_slot_w = kStreakSlotW;
    float board_s = kBoardScale;          // board pixels -> stage units (same as s here)
};

// W, H: the stage in stage units (1600x900 at 16:9, 1280x720 when the test scales by 0.8).
// team_rows: rows of the left team list (0: none). match_over: the scoreboard's result strip.
inline Frame frame(float W, float H, bool teams, int team_rows, bool match_over = false) {
    Frame f;
    const float s = H / kDesignH;
    f.W = W, f.H = H, f.s = s;
    const float Wd = W / s;
    const bool narrow_ = Wd < kNarrowDesignW;
    const float cx = Wd * 0.5f;
    f.cx = cx * s, f.cy = kDesignH * 0.5f * s;
    auto R = [&](float x0, float y0, float x1, float y1) { return Rect{x0 * s, y0 * s, x1 * s, y1 * s}; };

    // Left edge: radar, then the team list under it.
    f.radar = R(kSafe, kSafe, kSafe + kRadar, kSafe + kRadar);
    const int rows = std::clamp(team_rows, 0, kTeamMaxRows);
    f.team_row = kTeamRow * s;
    f.team_list = rows > 0 ? R(kSafe, kSafe + kRadar + kPad, kSafe + kTeamW, kSafe + kRadar + kPad + kTeamRow * float(rows)) : Rect{};

    // Bottom corners: health and ammo.
    f.health = R(kSafe, kDesignH - kSafe - kHealthH, kSafe + kHealthW, kDesignH - kSafe);
    f.ammo = R(Wd - kSafe - kAmmoW, kDesignH - kSafe - kAmmoH, Wd - kSafe, kDesignH - kSafe);

    // Top centre: clock, rank pill, objective line + bar, medal pop-ups, alerts. The clock starts
    // at the safe margin (18), not at 8 as before.
    const float hw = teams ? kClockHalfTeams : kClockHalfSolo;
    const float clock_y0 = kSafe;
    f.clock = R(cx - hw, clock_y0, cx + hw, clock_y0 + kClockH);                 // 18..74
    f.rank = R(cx - kRankW * 0.5f, clock_y0 + kClockH + 4, cx + kRankW * 0.5f, clock_y0 + kClockH + 4 + kRankH);  // 78..100
    const float obj_w = narrow_ ? 420.0f : kObjectiveW;
    f.objectives = R(cx - obj_w * 0.5f, 104, cx + obj_w * 0.5f, 104 + kObjectiveH);  // 104..180
    f.objective_y = 104 * s;
    f.objective_line_h = 22 * s;
    f.objective_bar_y = 146 * s;
    const float pop_w = narrow_ ? 420.0f : kPopupW;
    f.popup = R(cx - pop_w * 0.5f, 184, cx + pop_w * 0.5f, 354);
    f.popup_words_y = 214 * s;
    f.popup_mark_y = 294 * s;
    const float alert_w = narrow_ ? 520.0f : kAlertW;
    f.alert = R(cx - alert_w * 0.5f, 360, cx + alert_w * 0.5f, 360 + kAlertH);

    // Right edge: kill feed (max five rows), BR status, hit zone diagram, streaks. On a narrow
    // (4:3) stage the feed would run into the clock and objectives: it moves to the right of the
    // centre column (364 wide at 1200) and the right column stacks down from there.
    const float fx1 = Wd - kSafe;
    const float fx0 = narrow_ ? cx + obj_w * 0.5f + kGap : fx1 - kFeedW;
    const float ftop = narrow_ ? f.objectives.y1 / s + kGap : kSafe;
    f.feed_top = ftop * s;
    f.feed_row = kFeedRow * s;
    f.feed_max_rows = kFeedMaxRows;
    f.feed = R(fx0, ftop, fx1, ftop + kFeedRow * float(kFeedMaxRows));
    f.br_status = R(fx1 - kBrPanelW, f.feed.y1 / s + kRowGap, fx1, f.feed.y1 / s + kRowGap + kBrPanelH);
    const float hz_top = narrow_ ? f.br_status.y1 / s + kGap : std::max(kDesignH * kHitZoneTopFrac, f.br_status.y1 / s + 4.0f);
    f.hitzone = R(fx1 - 10 - kHitZoneW, hz_top, fx1 - 10, hz_top + kHitZoneH);
    f.streak_slot_w = narrow_ ? 92.0f : kStreakSlotW;   // 288 wide on 4:3, clear of the weapon bar
    const float streak_w = 3 * f.streak_slot_w + 2 * kStreakGap;
    f.streak = R(fx1 - streak_w, f.hitzone.y1 / s + kPad, fx1, f.hitzone.y1 / s + kPad + kStreakH);

    // Bottom centre: weapon switch bar, interaction prompt, near-crosshair prompts, notes.
    const float avail = std::max(200.0f, Wd - 646.0f);
    f.bar_w = std::min(kWeaponBarPanelW, (avail - 3.0f * kWeaponBarGap) / 4.0f);
    f.bar_h = kWeaponBarPanelH, f.bar_gap = kWeaponBarGap;
    const float total = 4.0f * f.bar_w + 3.0f * kWeaponBarGap;
    const float wx0 = cx - total * 0.5f;
    const float wy1 = kDesignH - 24.0f;
    const float wy0 = wy1 - kWeaponBarPanelH - 2.0f * kWeaponBarStackH;   // 640..876
    f.weapon_bar = R(wx0, wy0, wx0 + total, wy1);
    f.prompt = R(cx - kPromptW * 0.5f, wy0 - 36, cx + kPromptW * 0.5f, wy0 - 10);
    f.reload = R(cx - kReloadW * 0.5f, 450 + 58, cx + kReloadW * 0.5f, 450 + 58 + kReloadH);
    f.low_ammo = R(cx - kLowAmmoW * 0.5f, 450 + 88, cx + kLowAmmoW * 0.5f, 450 + 88 + kLowAmmoH);
    // Mode notes: bottom left, above the health plate and clear of the weapon bar and the chat.
    f.notes = R(kSafe, 660, kSafe + kNotesW, 660 + kNotesH);
    f.capture_w = kCaptureW * s, f.capture_h = kCaptureH * s, f.capture_caption_h = kCaptureCaptionH * s;

    // Overlays.
    const float kb = kKillcamBarFrac * f.H;
    f.killcam_top = {0, 0, W, kb};
    f.killcam_bottom = {0, f.H - kb, W, f.H};
    f.killcam_panel = {f.cx - kKillcamW * 0.5f * s, f.H - kb - (kKillcamH + kSafe) * s, f.cx + kKillcamW * 0.5f * s, f.H - kb - kSafe * s};
    f.spectate = R(cx - kSpectateW * 0.5f, 368, cx + kSpectateW * 0.5f, 368 + kSpectateH);
    f.death_panel = R(cx - kDeathW * 0.5f, kDesignH * 0.58f, cx + kDeathW * 0.5f, kDesignH * 0.58f + kDeathH);
    f.death_strip = R(cx - kDeathW * 0.5f, kDesignH - 190, cx + kDeathW * 0.5f, kDesignH - 190 + kDeathStripH);
    f.watch = R(24, kDesignH - 200, 24 + kWatchW, kDesignH - 200 + kWatchH);

    // Scoreboard: the original 575 x 517 board at 1.12, top 78, with its under strip.
    f.board_s = kBoardScale * s;
    const float bw = kBoardPx * kBoardScale * s, bh = kBoardPxH * kBoardScale * s;
    const float bx0 = W * 0.5f - bw * 0.5f, by0 = kBoardTop * s;
    f.board = {bx0, by0, bx0 + bw, by0 + bh};
    const float strip_px = match_over ? kBoardResultPx : kBoardStripPx;
    f.strip = {bx0, f.board.y1, bx0 + 576.0f * kBoardScale * s, f.board.y1 + strip_px * kBoardScale * s};
    return f;
}

// ── Crosshair: exactly at the edge of the real cone ───────────────────────────
// `cone_deg` is the spread cone from Game/Combat.hpp, `fov_y_deg` the vertical field of view.
// Returns how far from the aim, in stage units, the cone edge lands on screen.
inline constexpr float kCrosshairMaxCone = 30.0f;
inline float cone_edge(float cone_deg, float fov_y_deg, float half_h) {
    const float c = std::clamp(cone_deg, 0.0f, kCrosshairMaxCone) * kDeg;
    const float f = std::max(0.01f, fov_y_deg) * 0.5f * kDeg;
    return std::tan(c) / std::tan(f) * half_h;
}
inline float crosshair_open(float edge, float unit, float gap) {
    return std::max(0.0f, edge / std::max(0.001f, unit) - gap);
}

// ── Hit marker: small white X on a hit, red on a kill, bigger on a head shot ──
inline constexpr float kHitTime = 0.26f;
inline constexpr float kHitGap = 7.0f;       // stage units from the aim to the inner end of the X
inline constexpr float kHitStroke = 8.0f;    // stage units long
inline constexpr float kHitWidth = 2.0f;     // stage units thick
inline constexpr float kHitHeadScale = 1.30f;
struct Marker {
    float alpha = 0.0f;
    float scale = 1.0f;
    float gap = kHitGap;
    bool kill = false;
    bool head = false;
};
inline Marker hit_marker(float age, bool kill, bool head) {
    Marker m;
    m.kill = kill;
    m.head = head;
    if (!(age >= 0.0f) || age >= kHitTime) return m;
    const float t = age / kHitTime;
    m.alpha = 1.0f - t;
    const float pop = std::min(1.0f, age / 0.03f);          // snaps in over 30 ms
    m.scale = (head ? kHitHeadScale : 1.0f) * (0.86f + 0.14f * pop);
    m.gap = kHitGap + t * 9.0f;                             // opens as it fades
    return m;
}

// ── Damage direction arcs ─────────────────────────────────────────────────────
inline constexpr int kArcCount = 8;
inline constexpr float kArcTime = 1.10f;
inline constexpr float kArcHalfDeg = 26.0f;
inline constexpr float kArcRadius = 150.0f;
// angle_deg: 0 front, growing clockwise (right 90, behind 180, left 270).
inline int arc_index(float angle_deg) {
    float a = std::fmod(std::fmod(angle_deg, 360.0f) + 360.0f, 360.0f);
    return int(std::floor((a + 22.5f) / 45.0f)) % kArcCount;
}
inline float arc_alpha(float age) {
    if (!(age >= 0.0f) || age > kArcTime) return 0.0f;
    return std::clamp((kArcTime - age) / (kArcTime * 0.55f), 0.0f, 1.0f);
}

// ── Kill feed: faded rows, at most five ───────────────────────────────────────
inline constexpr float kFeedIn = 0.22f;
struct FeedSlot {
    bool shown = false;
    float y = 0.0f, alpha = 0.0f, slide = 0.0f;
};
inline FeedSlot feed_slot(float age, int index, float row_h, float life = 6.5f, float fade = 0.8f) {
    FeedSlot r;
    if (index < 0 || index >= kFeedMaxRows || !(age >= 0.0f) || age >= life) return r;
    r.shown = true;
    r.y = float(index) * row_h;
    const float in = std::clamp(age / kFeedIn, 0.0f, 1.0f);
    r.slide = 48.0f * (1.0f - in) * (1.0f - in);
    r.alpha = std::min(in, std::clamp((life - age) / std::max(0.01f, fade), 0.0f, 1.0f));
    return r;
}

// ── Medal / streak pop-ups: short ease-out-back scale-in ──────────────────────
inline constexpr float kPopupIn = 0.18f;
inline float popup_scale(float age) {
    if (!(age >= 0.0f)) return 0.0f;
    if (age >= kPopupIn) return 1.0f;
    const float t = age / kPopupIn;
    const float e = 1.0f - (1.0f - t) * (1.0f - t);         // ease-out
    return 0.72f + 0.28f * e + 0.05f * std::sin(t * kPi);   // small overshoot, lands on 1.0
}
inline float popup_alpha(float age, float show, float fade) {
    if (!(age >= 0.0f) || age > show + fade) return 0.0f;
    if (age <= show) return 1.0f;
    return 1.0f - (age - show) / std::max(0.01f, fade);
}

// ── Low ammo and reload prompts ───────────────────────────────────────────────
enum class AmmoPrompt { None, Low, Empty, Reloading };
inline bool low_ammo(int clip, int magazine) { return magazine > 0 && clip <= std::max(1, magazine / 5); }
inline AmmoPrompt ammo_prompt(int clip, int magazine, int reserve, bool reloading) {
    if (reloading) return AmmoPrompt::Reloading;
    if (clip <= 0) return reserve > 0 ? AmmoPrompt::Empty : AmmoPrompt::None;
    if (low_ammo(clip, magazine) && reserve > 0) return AmmoPrompt::Low;
    return AmmoPrompt::None;
}

// ── Capture / defuse / heal progress bar ──────────────────────────────────────
inline float capture_fraction(float progress) { return std::clamp(progress, 0.0f, 1.0f); }
// The bar is at least as wide as its caption plus padding, and never wider than kMax.
inline constexpr float kCaptureMinW = 220.0f, kCaptureMaxW = 420.0f;
inline float capture_bar_w(float caption_w) { return std::clamp(caption_w + 2.0f * kPad, kCaptureMinW, kCaptureMaxW); }

// ── Battle Royale: alive / teams left, storm timer, next phase, vignette ──────
struct BrInfo {
    bool drop = false;
    bool squad_mode = false;     // shows teams left
    int phase = 0, phases = 8;
    float phase_left = 0.0f, drop_left = 0.0f;
    unsigned alive = 0, teams = 0, kills = 0;
    unsigned damage = 0;         // zone damage a second while outside
    float next_radius_m = 0.0f;  // 0: unknown or the final zone
};
struct BrText {
    char headline[48] = {0};     // "42 ALIVE   17 TEAMS"
    char timer[56] = {0};        // "STORM 2/8   SHRINKS IN 0:45"
    char next[56] = {0};         // "NEXT: ZONE 3   R 120 M" / "OUTSIDE  -8 HP/s"
    bool outside = false;
};
inline int ceil_secs(float t) { return t > 0.0f ? int(std::ceil(t)) : 0; }
inline void br_text(const BrInfo& b, BrText& out) {
    out = BrText{};
    const int total = b.phases > 0 ? int(b.phases) : 8;
    if (b.drop || b.drop_left > 0.0f) {
        std::snprintf(out.headline, sizeof out.headline, "%u ALIVE", b.alive);
        const int s = ceil_secs(b.drop_left);
        std::snprintf(out.timer, sizeof out.timer, "DROP PHASE   %d:%02d", s / 60, s % 60);
        std::snprintf(out.next, sizeof out.next, "NO COMBAT");
        return;
    }
    if (b.squad_mode) std::snprintf(out.headline, sizeof out.headline, "%u ALIVE   %u TEAMS", b.alive, b.teams);
    else std::snprintf(out.headline, sizeof out.headline, "%u ALIVE   %u KILLS", b.alive, b.kills);
    const int stage = std::clamp(b.phase / 2, 0, total - 1);
    const bool shrinking = (b.phase & 1) != 0;
    const bool final_zone = b.phase >= total * 2;
    const int secs = ceil_secs(b.phase_left);
    if (final_zone) {
        std::snprintf(out.timer, sizeof out.timer, "FINAL ZONE");
        std::snprintf(out.next, sizeof out.next, "STORM FULLY CLOSED");
    } else if (shrinking) {
        std::snprintf(out.timer, sizeof out.timer, "STORM %d/%d   SHRINKING %d:%02d", stage + 1, total, secs / 60, secs % 60);
        std::snprintf(out.next, sizeof out.next, "STAY INSIDE THE ZONE");
    } else {
        std::snprintf(out.timer, sizeof out.timer, "STORM %d/%d   SHRINKS IN %d:%02d", stage + 1, total, secs / 60, secs % 60);
        if (b.next_radius_m > 0.0f) std::snprintf(out.next, sizeof out.next, "NEXT: ZONE %d   R %.0f M", stage + 2, double(b.next_radius_m));
        else std::snprintf(out.next, sizeof out.next, "NEXT: FINAL ZONE");
    }
    if (b.damage) {
        std::snprintf(out.next, sizeof out.next, "OUTSIDE ZONE   -%u HP/s", b.damage);
        out.outside = true;
    }
}
// Vignette alpha: a steady glow while outside the zone, plus a spike for half a second after
// each zone damage tick (since_damage is seconds since the tick, negative: no tick yet).
inline constexpr float kZoneSteady = 0.22f, kZoneSpike = 0.55f, kZoneSpikeTime = 0.55f;
inline float zone_vignette(float since_damage, bool outside) {
    float a = outside ? kZoneSteady : 0.0f;
    if (since_damage >= 0.0f && since_damage < kZoneSpikeTime) a = std::max(a, kZoneSpike * (1.0f - since_damage / kZoneSpikeTime));
    return a;
}

// ── Scoreboard: board frame and aligned columns ───────────────────────────────
struct ScoreLayout {
    Rect board, strip;
    float scale = kBoardScale;    // board pixel -> stage unit
    float x0 = 0, y0 = 0;
    float name_x = 0, name_right = 0;
    float header_y = 0, row_y0 = 0, row_h = 0;
    float col_x[5] = {0, 0, 0, 0, 0};
    int cols = 0;
    bool ok = true;               // columns are ordered and spaced at least kColMinGapPx apart
};
// name_px, cols_px: positions in the original's 575-px board, as the tab tables hold them.
inline ScoreLayout scoreboard(float W, float H, float name_px, const float* cols_px, int n, bool match_over) {
    ScoreLayout L;
    const float s = kBoardScale * (H / kDesignH);
    L.scale = s;
    L.x0 = W * 0.5f - kBoardPx * s * 0.5f;
    L.y0 = kBoardTop * (H / kDesignH);
    L.board = {L.x0, L.y0, L.x0 + kBoardPx * s, L.y0 + kBoardPxH * s};
    L.strip = {L.x0, L.board.y1, L.x0 + 576.0f * s, L.board.y1 + (match_over ? kBoardResultPx : kBoardStripPx) * s};
    L.name_x = L.x0 + name_px * s;
    L.header_y = L.y0 + 8.0f * s;
    L.row_y0 = L.y0 + 30.0f * s;
    L.row_h = kRowPx * s;
    L.cols = std::clamp(n, 0, 5);
    for (int i = 0; i < L.cols; ++i) L.col_x[i] = L.x0 + cols_px[i] * s;
    for (int i = 1; i < L.cols; ++i)
        if (cols_px[i] - cols_px[i - 1] < kColMinGapPx) L.ok = false;
    L.name_right = L.cols > 0 ? L.col_x[0] - 30.0f * s : L.board.x1 - kPad * s;
    if (L.name_x >= L.name_right) L.ok = false;
    for (int i = 0; i < L.cols; ++i)
        if (L.col_x[i] < L.board.x0 + kPad * s || L.col_x[i] > L.board.x1 - kPad * s) L.ok = false;
    return L;
}

}  // namespace lsf::hudv2
