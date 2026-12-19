// Frontborne in-match HUD v2 self-test (patches 1500-1539).
// Checks the shared header Game/HudFeedback.hpp: every HUD box at 1280x720, 1600x900, 4:3 and
// 21:9 (inside the safe margins, no overlaps, minimum sizes), the scoreboard frame and its
// columns for all nine tab tables, and every feedback curve (hit marker, damage arcs, kill-feed
// rows, medal pop-ups, ammo prompts, capture bar, Battle Royale storm text and vignette, the
// crosshair cone edge). Header-only, no GPU, no game data.
// Build and run from a prepared source tree:
//   g++ -std=c++17 -O2 -IShared fork/hud_v2_selftest.cpp -o hud_v2_selftest && ./hud_v2_selftest
#include "Game/HudFeedback.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace lsf::hudv2;

static int g_checks = 0, g_failures = 0;

static void check(bool ok, const std::string& what) {
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::printf("  [FAIL] %s\n", what.c_str());
    }
}
static bool near(float a, float b, float eps = 1e-3f) { return std::fabs(a - b) <= eps; }

// ── Layout at every stage size ─────────────────────────────────────────────────
struct Case {
    const char* name;
    float W, H;
    bool teams;
    int rows;
};
static const Case kCases[] = {
    {"1600x900 16:9 team game", 1600, 900, true, 5},
    {"1280x720 16:9 team game", 1280, 720, true, 5},
    {"1600x900 16:9 full 12-row team list", 1600, 900, true, 12},
    {"1280x720 16:9 full 12-row team list", 1280, 720, true, 12},
    {"1200x900 4:3 stage", 1200, 900, true, 5},
    {"2100x900 21:9 stage", 2100, 900, true, 5},
    {"1600x900 solo (no team list)", 1600, 900, false, 0},
    {"1280x720 solo (no team list)", 1280, 720, false, 0},
};

static void layout_case(const Case& c) {
    const Frame f = frame(c.W, c.H, c.teams, c.rows);
    const float s = c.H / kDesignH;
    const float m = kSafe * s - 0.01f;
    check(near(s, c.H / kDesignH), std::string(c.name) + ": uniform scale");

    struct Box {
        const char* name;
        Rect r;
    };
    std::vector<Box> boxes = {
        {"radar", f.radar},       {"health", f.health},     {"ammo", f.ammo},         {"clock", f.clock},     {"rank", f.rank},
        {"objectives", f.objectives}, {"popup", f.popup},   {"alert", f.alert},        {"notes", f.notes},     {"feed", f.feed},
        {"hitzone", f.hitzone},   {"br status", f.br_status}, {"weapon bar", f.weapon_bar}, {"prompt", f.prompt}, {"reload", f.reload},
        {"low ammo", f.low_ammo}, {"streaks", f.streak},
    };
    if (c.rows > 0) boxes.push_back({"team list", f.team_list});

    for (const Box& b : boxes) {
        check(b.r.valid(), std::string(c.name) + ": " + b.name + " is a real box");
        check(b.r.x0 >= m && b.r.y0 >= m && b.r.x1 <= c.W - m && b.r.y1 <= c.H - m,
              std::string(c.name) + ": " + b.name + " stays inside the safe margin");
    }
    for (size_t i = 0; i < boxes.size(); ++i)
        for (size_t j = i + 1; j < boxes.size(); ++j)
            if (boxes[i].r.overlaps(boxes[j].r))
                std::printf("    overlap at %s: %s with %s\n", c.name, boxes[i].name, boxes[j].name);
    for (size_t i = 0; i < boxes.size(); ++i)
        for (size_t j = i + 1; j < boxes.size(); ++j)
            check(!boxes[i].r.overlaps(boxes[j].r), std::string(c.name) + ": " + boxes[i].name + " vs " + boxes[j].name);

    // Reading order and the key separations.
    check(f.radar.y1 <= f.team_list.y0 + (c.rows > 0 ? 0.01f : 1e9f), std::string(c.name) + ": team list starts under the radar");
    check(f.clock.y1 < f.rank.y0 && f.rank.y1 < f.objectives.y0 && f.objectives.y1 < f.popup.y0 && f.popup.y1 < f.alert.y0,
          std::string(c.name) + ": top-centre stack reads clock, rank, objective, pop-up, alert");
    check(f.alert.y1 < f.cy - 40.0f * s, std::string(c.name) + ": alert stays above the aim");
    check(f.reload.y0 > f.cy + 40.0f * s && f.low_ammo.y0 > f.reload.y1 && f.prompt.y0 > f.low_ammo.y1,
          std::string(c.name) + ": reload, low-ammo and prompt stack under the aim");
    check(f.prompt.y1 < f.weapon_bar.y0, std::string(c.name) + ": prompt sits above the weapon switch bar");
    check(f.notes.y0 > f.prompt.y1 && f.notes.y1 < f.health.y0, std::string(c.name) + ": notes sit between prompt and health");
    check(f.health.x1 <= f.weapon_bar.x0 && f.weapon_bar.x1 <= f.ammo.x0, std::string(c.name) + ": weapon bar fits between health and ammo");
    check(f.feed.y1 <= f.br_status.y0 && f.br_status.y1 <= f.hitzone.y0 && f.hitzone.y1 <= f.streak.y0,
          std::string(c.name) + ": right column stacks feed, BR status, hit zone, streaks");
    check(f.streak.y1 < f.health.y0, std::string(c.name) + ": streaks stay above the bottom plates");

    // Minimum sizes (design units).
    check(f.radar.w() / s >= 150.0f, std::string(c.name) + ": radar is at least 150 wide");
    check(f.health.w() / s >= 280.0f && f.health.h() / s >= 88.0f, std::string(c.name) + ": health plate is at least 280 x 88");
    check(f.ammo.w() / s >= 280.0f && f.ammo.h() / s >= 88.0f, std::string(c.name) + ": ammo plate is at least 280 x 88");
    check(f.feed_row / s >= 30.0f && f.feed_max_rows == 5, std::string(c.name) + ": feed rows are 30 or taller, max 5");
    check(f.clock.h() / s >= 56.0f, std::string(c.name) + ": clock panel is at least 56 tall");
    check(f.hitzone.w() / s >= 90.0f && f.hitzone.h() / s >= 140.0f, std::string(c.name) + ": hit zone diagram is at least 90 x 140");
    check(f.capture_w / s >= kCaptureMinW && f.capture_h / s >= 8.0f, std::string(c.name) + ": capture bar is at least 220 x 8");
    check(f.team_row / s >= 20.0f, std::string(c.name) + ": team list rows are at least 20 tall");
    check(kFontMin >= 12.0f, "no HUD text is drawn below 12 stage units");

    // Throwable counts (World/Hud.cpp draw_frag_hud): four short rows above the ammo plate, inside
    // the safe margin, clear of the ammo plate and of the right column.
    check(kThrowRowCount == 4, std::string(c.name) + ": throwable HUD has three counts and the cycle hint row");
    check(f.ammo.y0 - kThrowRowLift * s >= f.streak.y1 + kGap * s, std::string(c.name) + ": throwable rows start below the right column");
    for (int i = 0; i < kThrowRowCount; ++i) {
        const float top = f.ammo.y0 - (kThrowRowLift - kThrowRowPitch * float(i)) * s;
        const float bottom = top + kFontSmall * s;
        check(top >= m && bottom <= f.ammo.y0 - 1.0f * s,
              std::string(c.name) + ": throwable row " + std::to_string(i) + " stays above the ammo plate inside the safe margin");
    }
}

static void test_layout() {
    std::printf("Layout:\n");
    for (const Case& c : kCases) layout_case(c);

    // 1280x720 is exactly 0.8 of 1600x900.
    const Frame a = frame(1600, 900, true, 5), b = frame(1280, 720, true, 5);
    const Rect ra[] = {a.radar, a.health, a.ammo, a.clock, a.rank, a.objectives, a.popup, a.alert, a.feed, a.hitzone, a.br_status, a.team_list, a.weapon_bar, a.prompt, a.reload, a.low_ammo, a.notes, a.streak};
    const Rect rb[] = {b.radar, b.health, b.ammo, b.clock, b.rank, b.objectives, b.popup, b.alert, b.feed, b.hitzone, b.br_status, b.team_list, b.weapon_bar, b.prompt, b.reload, b.low_ammo, b.notes, b.streak};
    for (size_t i = 0; i < sizeof(ra) / sizeof(ra[0]); ++i)
        check(near(rb[i].x0, ra[i].x0 * 0.8f) && near(rb[i].y0, ra[i].y0 * 0.8f) && near(rb[i].x1, ra[i].x1 * 0.8f) && near(rb[i].y1, ra[i].y1 * 0.8f),
              "1280x720 box " + std::to_string(i) + " is 0.8 of the 1600x900 box");
    // The 4:3 right column moves down so the feed never runs into the clock or objectives.
    const Frame q = frame(1200, 900, true, 5);
    check(q.feed.y0 > q.objectives.y1, "4:3: feed starts under the objectives");
    check(q.objectives.x1 <= q.feed.x1, "4:3: objectives and feed share the right side without touching");
}

// ── Scoreboard frame and aligned columns ───────────────────────────────────────
static void test_scoreboard() {
    std::printf("Scoreboard:\n");
    // The nine tab tables of World/Hud.cpp (column middles in the original 575-px board).
    struct Tab {
        const char* name;
        float name_x;
        float cols[5];
        int n;
    };
    const Tab tabs[] = {
        {"team", 151, {290, 359, 426, 479}, 4},      {"deathmatch", 146, {287, 345, 413, 489}, 4}, {"priv", 151, {350, 419, 479}, 3},
        {"prac", 156, {338, 427, 499}, 3},           {"ctc", 146, {287, 356, 427, 489}, 4},        {"occupy", 150, {268, 319, 381, 453, 522}, 5},
        {"zombie", 107, {270, 356, 451, 525}, 4},    {"zombie2", 126, {285, 356, 416, 467, 515}, 5}, {"pirate", 122, {283, 357, 436, 516}, 4},
    };
    for (const Tab& t : tabs) {
        for (float sc : {1.0f, 0.8f}) {
            const float W = 1600 * sc, H = 900 * sc, m = kSafe * sc - 0.01f;
            const ScoreLayout L = scoreboard(W, H, t.name_x, t.cols, t.n, false);
            const std::string tag = std::string(t.name) + (sc < 1.0f ? " 1280x720" : " 1600x900");
            check(L.ok, tag + ": columns ordered, spaced and clear of the name");
            check(L.board.x0 >= m && L.board.y0 >= m && L.board.x1 <= W - m && L.board.y1 <= H - m, tag + ": board inside the safe margin");
            check(L.col_x[0] > L.name_x && L.name_x >= L.board.x0 + kPad * L.scale, tag + ": names start inside the board before column 1");
            for (int i = 1; i < L.cols; ++i) check(L.col_x[i] > L.col_x[i - 1], tag + ": column centres ascend");
            check(L.header_y > L.board.y0 && L.row_y0 > L.header_y && L.row_y0 + L.row_h <= L.board.y1, tag + ": header and first row fit the board");
            const ScoreLayout R = scoreboard(W, H, t.name_x, t.cols, t.n, true);
            check(R.strip.y1 <= H - m && R.strip.y0 == R.board.y1, tag + ": result strip fits under the board");
            check(R.strip.y1 > L.strip.y1, tag + ": result strip is taller than the game-info strip");
        }
    }
}

// ── Feedback curves ────────────────────────────────────────────────────────────
static void test_feedback() {
    std::printf("Feedback:\n");
    // Crosshair cone edge.
    check(near(cone_edge(0.0f, 50.0f, 450.0f), 0.0f), "cone 0 deg: edge on the aim");
    const float e22 = cone_edge(2.2f, 50.0f, 450.0f);
    check(near(e22, std::tan(2.2f * kDeg) / std::tan(25.0f * kDeg) * 450.0f, 1e-3f) && e22 > 35.0f && e22 < 40.0f, "cone 2.2 deg at 50 deg fov: edge is tan/tan*H/2");
    check(cone_edge(4.0f, 50.0f, 450.0f) > e22, "a wider cone opens the crosshair");
    check(near(cone_edge(90.0f, 50.0f, 450.0f), cone_edge(30.0f, 50.0f, 450.0f)), "cone is capped at 30 deg");
    check(near(crosshair_open(e22, 1.0f, 3.0f), e22 - 3.0f, 1e-3f), "crosshair open is edge minus the shape's gap");
    check(near(crosshair_open(1.0f, 1.0f, 3.0f), 0.0f), "crosshair open never goes negative");

    // Hit marker.
    const Marker h0 = hit_marker(0.0f, false, false);
    check(h0.alpha == 1.0f && !h0.kill && !h0.head && h0.scale > 0.85f && h0.scale <= 1.0f, "hit: white X starts on the aim");
    const Marker hk = hit_marker(0.05f, true, false);
    check(hk.kill && hk.alpha > 0.5f && hk.alpha < 1.0f && hk.scale > 0.95f && hk.scale <= 1.01f, "kill: red X, fading");
    const Marker hh = hit_marker(0.05f, false, true);
    check(hh.head && hh.scale > hk.scale * 1.20f, "head shot: bigger than a body hit");
    check(hit_marker(kHitTime, true, true).alpha == 0.0f, "hit marker is gone after kHitTime");
    check(hit_marker(-1.0f, false, false).alpha == 0.0f, "hit marker before the hit is empty");
    const Marker late = hit_marker(0.2f, false, false);
    check(late.gap > h0.gap, "hit marker opens as it fades");

    // Damage direction arcs.
    check(arc_index(0.0f) == 0 && arc_index(10.0f) == 0 && arc_index(-10.0f) == 0, "arc 0: from the front");
    check(arc_index(90.0f) == 2, "arc 2: from the right");
    check(arc_index(180.0f) == 4, "arc 4: from behind");
    check(arc_index(270.0f) == 6, "arc 6: from the left");
    check(arc_index(45.0f) == 1 && arc_index(315.0f) == 7, "arcs 1 and 7: the diagonals");
    check(arc_index(-90.0f) == 6 && arc_index(450.0f) == 2, "arc index wraps");
    check(arc_alpha(0.0f) == 1.0f && arc_alpha(kArcTime) == 0.0f && arc_alpha(1.0f) > 0.0f && arc_alpha(-1.0f) == 0.0f, "arc fades out over kArcTime");

    // Kill feed.
    const FeedSlot f0 = feed_slot(0.0f, 0, 32.0f);
    check(f0.shown && near(f0.y, 0.0f) && f0.alpha < 0.05f && f0.slide > 40.0f, "feed row 0 slides in from the right");
    const FeedSlot f1 = feed_slot(2.0f, 1, 32.0f);
    check(f1.shown && near(f1.y, 32.0f) && f1.alpha == 1.0f && f1.slide == 0.0f, "feed row 1 settled at one row pitch");
    const FeedSlot f4 = feed_slot(2.0f, 4, 32.0f);
    check(f4.shown && near(f4.y, 128.0f), "feed row 4 is the fifth row");
    check(!feed_slot(2.0f, 5, 32.0f).shown, "feed row 5 is dropped (max 5)");
    check(!feed_slot(7.0f, 0, 32.0f).shown && feed_slot(6.2f, 0, 32.0f).alpha < 0.6f, "feed row fades out before it goes");
    check(!feed_slot(-1.0f, 0, 32.0f).shown, "feed row not shown before it arrives");

    // Medal / streak pop-ups.
    check(near(popup_scale(0.0f), 0.72f), "pop-up starts at 72 %");
    const float mid = popup_scale(kPopupIn * 0.5f);
    check(mid > 0.72f && mid < 1.06f, "pop-up scales in between 72 % and 106 %");
    check(near(popup_scale(kPopupIn), 1.0f) && near(popup_scale(1.0f), 1.0f), "pop-up lands on 100 % and stays");
    check(popup_scale(-0.1f) == 0.0f, "pop-up before it starts is hidden");
    check(popup_alpha(0.5f, 1.8f, 0.2f) == 1.0f && popup_alpha(1.9f, 1.8f, 0.2f) < 0.6f && popup_alpha(2.1f, 1.8f, 0.2f) == 0.0f, "pop-up holds then fades");

    // Ammo prompts.
    check(ammo_prompt(30, 30, 90, false) == AmmoPrompt::None, "full magazine: no prompt");
    check(ammo_prompt(6, 30, 90, false) == AmmoPrompt::Low, "6 of 30 (20 %): low ammo");
    check(ammo_prompt(7, 30, 90, false) == AmmoPrompt::None, "7 of 30: no low-ammo prompt");
    check(ammo_prompt(0, 30, 90, false) == AmmoPrompt::Empty, "empty magazine with reserve: reload prompt");
    check(ammo_prompt(0, 30, 0, false) == AmmoPrompt::None, "empty magazine and no reserve: no reload prompt");
    check(ammo_prompt(6, 30, 90, true) == AmmoPrompt::Reloading, "reloading takes over the prompt");
    check(low_ammo(1, 5) && !low_ammo(2, 5), "low ammo threshold is max(1, magazine / 5)");

    // Capture / defuse bar.
    check(capture_fraction(-1.0f) == 0.0f && capture_fraction(0.5f) == 0.5f && capture_fraction(2.0f) == 1.0f, "capture progress is clamped");
    check(capture_bar_w(0.0f) == kCaptureMinW, "short caption: bar is the minimum width");
    check(near(capture_bar_w(300.0f), 324.0f), "long caption: bar grows with its caption plus padding");
    check(capture_bar_w(900.0f) == kCaptureMaxW, "very long caption: bar is capped");
    const Frame fr = frame(1600, 900, true, 5);
    check(kCaptureMaxW <= fr.objectives.w(), "the widest capture bar fits the objective box");

    // Battle Royale storm panel.
    BrInfo br;
    br.phase = 4, br.phases = 8, br.phase_left = 45.0f, br.alive = 42, br.kills = 3;
    BrText t;
    br_text(br, t);
    check(std::string(t.headline) == "42 ALIVE   3 KILLS", "BR solo: alive and kills");
    check(std::string(t.timer) == "STORM 3/8   SHRINKS IN 0:45", "BR: phase timer counts down to the next shrink");
    check(std::string(t.next) == "NEXT: FINAL ZONE" && !t.outside, "BR: next-phase text when the radius is unknown");
    br.next_radius_m = 120.0f;
    br_text(br, t);
    check(std::string(t.next) == "NEXT: ZONE 4   R 120 M", "BR: next phase names the next zone and radius");
    br.squad_mode = true, br.teams = 17;
    br_text(br, t);
    check(std::string(t.headline) == "42 ALIVE   17 TEAMS", "BR squads: alive and teams left");
    br.phase = 5, br.phase_left = 12.0f;
    br_text(br, t);
    check(std::string(t.timer) == "STORM 3/8   SHRINKING 0:12" && std::string(t.next) == "STAY INSIDE THE ZONE", "BR: shrinking phase text");
    br.phase = 16;
    br_text(br, t);
    check(std::string(t.timer) == "FINAL ZONE", "BR: final zone text");
    br.phase = 2, br.damage = 8;
    br_text(br, t);
    check(t.outside && std::string(t.next) == "OUTSIDE ZONE   -8 HP/s", "BR: outside-zone damage line");
    BrInfo drop;
    drop.drop = true, drop.drop_left = 20.0f, drop.alive = 48;
    br_text(drop, t);
    check(std::string(t.headline) == "48 ALIVE" && std::string(t.timer) == "DROP PHASE   0:20" && std::string(t.next) == "NO COMBAT" && !t.outside,
          "BR: drop phase text");
    BrText big;
    BrInfo many;
    many.phase = 3, many.phases = 12, many.phase_left = 3599.0f, many.alive = 199, many.teams = 50, many.squad_mode = true;
    br_text(many, big);
    check(std::strlen(big.headline) < sizeof big.headline && std::strlen(big.timer) < sizeof big.timer && std::strlen(big.next) < sizeof big.next,
          "BR: buffers hold the longest line");

    // Zone vignette.
    check(zone_vignette(-1.0f, false) == 0.0f, "inside the zone, no tick: no vignette");
    check(near(zone_vignette(-1.0f, true), kZoneSteady), "outside the zone: steady vignette");
    check(near(zone_vignette(0.0f, true), kZoneSpike) && zone_vignette(0.2f, true) < kZoneSpike && zone_vignette(kZoneSpikeTime, true) == kZoneSteady,
          "zone damage tick: vignette spikes then settles");
    check(zone_vignette(0.0f, false) > 0.0f && zone_vignette(kZoneSpikeTime, false) == 0.0f, "zone damage tick alone shows a short spike");
}

int main() {
    std::printf("Frontborne HUD v2 self-test (patches 1500-1539)\n\n");
    test_layout();
    std::printf("\n");
    test_scoreboard();
    std::printf("\n");
    test_feedback();
    std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
