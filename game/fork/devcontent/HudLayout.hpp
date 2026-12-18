// The in-match HUD's layout (Round 14): where each panel stands on the 900-high HUD stage, as a
// function of the stage's width and height, so nothing overlaps at 1280x720, 1600x900 or a wider
// screen (Hud.cpp, Radar.cpp, Objectives.cpp and Arms.cpp all draw in these boxes). Every value
// is in stage units; the stage scales with the window.
#pragma once

#include <algorithm>

namespace lsf::hud {

struct Rect {
    float x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    float w() const { return x1 - x0; }
    float h() const { return y1 - y0; }
    float cx() const { return (x0 + x1) * 0.5f; }
    float cy() const { return (y0 + y1) * 0.5f; }
    bool overlaps(const Rect& o, float pad = 0.0f) const { return x0 < o.x1 + pad && o.x0 < x1 + pad && y0 < o.y1 + pad && o.y0 < y1 + pad; }
    bool valid() const { return x1 > x0 && y1 > y0; }
};

struct Layout {
    float W = 1600, H = 900;
    Rect radar, health, ammo, clock, feed, hitzone, team_list, weapon_bar, prompt, objectives, reload;
    float feed_top = 12, feed_row = 32, feed_max_lines = 6;
    float wb_panel_w = 230, wb_panel_h = 76, wb_gap = 6, wb_stack_h = 80;
    float objectives_top = 100;
    bool teams = false;
};

// `team_rows`: how many rows the team list has (0: no list).
inline Layout layout(float W, float H, bool teams, int team_rows) {
    Layout L;
    L.W = W;
    L.H = H;
    L.teams = teams;
    L.radar = {18, 18, 194, 194};
    L.health = {18, H - 112, 312, H - 18};
    L.ammo = {W - 310, H - 112, W - 18, H - 18};
    const float hw = teams ? 190.0f : 132.0f;
    L.clock = {W * 0.5f - hw, 8, W * 0.5f + hw, 68};
    // On a narrow (4:3) stage the feed would run into the clock: it starts under the clock then.
    if (W - 494 < L.clock.x1 + 8) L.feed_top = L.clock.y1 + 8, L.feed_max_lines = 4;
    L.feed = {W - 494, L.feed_top, W - 14, L.feed_top + L.feed_max_lines * L.feed_row};
    L.hitzone = {W - 124, H * 0.34f, W - 28, H * 0.34f + 146};
    // The team list lives under the radar, down the left edge.
    L.team_list = team_rows > 0 ? Rect{18, 206, 206, 206 + 22.0f * float(std::min(team_rows, 12))} : Rect{};
    // The weapon switch bar sits between the health and ammo plates along the bottom, with room
    // for the fourth cell's stacked throwables above it.
    const float avail = std::max(200.0f, W - 646.0f);
    L.wb_panel_w = std::min(230.0f, (avail - 3.0f * L.wb_gap) / 4.0f);
    const float total = 4.0f * L.wb_panel_w + 3.0f * L.wb_gap;
    const float wx0 = (W - total) * 0.5f;
    L.weapon_bar = {wx0, H - 24 - L.wb_panel_h - 2.0f * L.wb_stack_h, wx0 + total, H - 24};
    // Interaction prompt, centred, above the switch bar's reserved space.
    L.prompt = {W * 0.5f - 200, L.weapon_bar.y0 - 36, W * 0.5f + 200, L.weapon_bar.y0 - 10};
    L.objectives = {W * 0.5f - 330, L.objectives_top, W * 0.5f + 330, L.objectives_top + 28};
    L.reload = {W * 0.5f - 90, H * 0.5f + 58, W * 0.5f + 90, H * 0.5f + 82};
    return L;
}

}  // namespace lsf::hud
