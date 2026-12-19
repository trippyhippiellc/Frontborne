// Frontborne match transitions (patches 1740-1779): the full-screen loading screen, the short
// fade between menu and match, the loading screen while joining a server, and the Home menu
// backdrop treatment. Code-drawn only (VanGui draw lists, the Home palette and fonts): no
// textures, no renderer change, no allocation per frame on the gameplay path.
// The pure timing, state and layout live in Game/Transitions.hpp (fork/devcontent/Transitions.hpp).
#include "Game/Screens/Screens.hpp"

#include "Game/Transitions.hpp"
#include "Game/Ui/Ui.hpp"
#include "Game/World/GameWorld.hpp"

#include "Engine/Core/Strings.hpp"
#include "Engine/Platform/Input.hpp"
#include "Engine/Platform/Keys.hpp"

#include <vangui/vangui.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>
#include <string_view>

namespace lsf::trans {

namespace {

Fade g_fade;
LoadingState g_loading;
TipRotator g_tips;
bool g_exit_started = false;   // the fade before the match begins
bool g_enter_pending = false;  // the fade reached dark: go to the match now

// Loading screen text, built once when a load starts (no per-frame allocation for it).
std::string g_kicker, g_mode, g_map, g_tag, g_detail;

// Join loading screen text, rebuilt only when the server row changes.
std::string g_join_key, g_join_mode, g_join_map, g_join_tag;

bool world_screen(Screen s) {
    return s == Screen::Loading || s == Screen::Match || s == Screen::Result || s == Screen::Replay;
}

std::string lower_ascii(std::string_view s) {
    std::string out(s);
    for (char& c : out)
        if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
    return out;
}

// The Frontborne mark (same diamond, F chevron and dot as the Home emblem), at any size/alpha.
void emblem_mark(VanDrawList* dl, float cx, float cy, float size, float alpha) {
    const ui::Palette& p = ui::pal();
    const VanVec2 c = ui::stage(cx, cy);
    const float u = ui::px(size);
    const VanU32 orange = ui::col(p.gold, alpha), white = ui::col(p.text, alpha), dark = ui::col(p.ink, alpha);
    auto P = [&](float x, float y) { return VanVec2{c.x + x * u, c.y + y * u}; };
    const VanVec2 pts[4] = {P(0, -1), P(0.86f, 0), P(0, 1), P(-0.86f, 0)};
    for (int k = 0; k < 4; ++k) dl->AddLine(pts[k], pts[(k + 1) % 4], orange, ui::px(3.0f));
    const VanVec2 in[4] = {P(0, -0.64f), P(0.55f, 0), P(0, 0.64f), P(-0.55f, 0)};
    for (int k = 0; k < 4; ++k) dl->AddLine(in[k], in[(k + 1) % 4], dark, ui::px(1.2f));
    dl->AddLine(P(-0.2f, -0.34f), P(0.3f, -0.34f), white, ui::px(3.2f));
    dl->AddLine(P(-0.2f, -0.34f), P(-0.2f, 0.38f), white, ui::px(3.2f));
    dl->AddLine(P(-0.2f, 0.02f), P(0.18f, 0.02f), white, ui::px(2.8f));
    dl->AddCircleFilled(P(0.4f, 0.36f), u * 0.1f, orange, 10);
}

void cache_load_text(App& app) {
    GameWorld* w = app.world();
    g_mode = w ? eng::str::upper(mode_name(w->room().mode)) : std::string("TEAM DEATHMATCH");
    g_map = w ? eng::str::upper(app.map_title(w->map_id())) : std::string();
    g_kicker = "DEPLOYING";
    const App::ServerRow& row = app.server_row();
    if (row.local || row.address.empty()) g_tag = "OFFLINE  /  THIS PC";
    else g_tag = row.name.empty() ? std::string("SERVER  /  ONLINE") : "SERVER  /  " + eng::str::upper(row.name);
    if (w) {
        const RoomSettings& room = w->room();
        g_detail = eng::str::format("%s  /  %s  /  %d PLAYERS", eng::str::upper(time_of_day_name(room.time_of_day)).c_str(),
                                    eng::str::upper(view_mode_name(room.view_mode)).c_str(), int(room.max_players));
    } else {
        g_detail.clear();
    }
}

std::string join_mode_label(std::string_view mode) {
    const std::string m = lower_ascii(mode);
    if (m == "tdm" || m == "teamdeathmatch") return "TEAM DEATHMATCH";
    if (m == "sd" || m == "teambattle") return "SEARCH & DESTROY";
    if (m == "br" || m == "battleroyale") return "BATTLE ROYALE";
    if (m == "ffa" || m == "freeforall" || m == "free-for-all") return "FREE-FOR-ALL";
    if (m == "singlebattle") return "SINGLE BATTLE";
    if (m == "sniper") return "SNIPER";
    if (m == "training") return "TRAINING";
    return "MULTIPLAYER";
}

struct LoadingView {
    const char* kicker = "";
    const char* mode = "";
    const char* map = "";
    const char* tag = "";
    const char* detail = "";
    const char* percent = "";
    const char* status = "";
    const char* tip = "";
    const char* hint = "";
    float progress = 0.0f;
    bool indeterminate = false;
};

// Draws the full-screen loading screen: dark tactical background, slow diagonal grid and
// scanline, faint emblem watermark, mode / map / tag, progress bar and the rotating tip.
// All shapes are static or a few lines moved by the clock: no allocation, no texture.
void render_loading(App& app, const LoadingView& v) {
    const ui::Palette& p = ui::pal();
    VanDrawList* dl = VanGui::GetForegroundDrawList();
    const float W = ui::stage_w(), H = ui::stage_h();
    const LoadingLayout L = loading_layout(W, H);
    const float s = L.s;
    const float time = float(app.now());
    auto S = [](float x, float y) { return ui::stage(x, y); };

    // Dark tactical background and a soft vignette on the four edges.
    dl->AddRectFilledMultiColor(S(0, 0), S(W, H), VAN_COL32(16, 23, 33, 255), VAN_COL32(12, 18, 27, 255), VAN_COL32(5, 8, 12, 255),
                                VAN_COL32(7, 10, 16, 255));
    dl->AddRectFilledMultiColor(S(0, 0), S(W, 360 * s), VAN_COL32(34, 48, 64, 120), VAN_COL32(20, 30, 42, 55), 0, 0);
    const float vw = 340.0f * s, vh = 220.0f * s;
    dl->AddRectFilledMultiColor(S(0, 0), S(vw, H), VAN_COL32(0, 0, 0, 100), 0, 0, VAN_COL32(0, 0, 0, 100));
    dl->AddRectFilledMultiColor(S(W - vw, 0), S(W, H), 0, VAN_COL32(0, 0, 0, 100), VAN_COL32(0, 0, 0, 100), 0);
    dl->AddRectFilledMultiColor(S(0, 0), S(W, vh), VAN_COL32(0, 0, 0, 90), VAN_COL32(0, 0, 0, 90), 0, 0);
    dl->AddRectFilledMultiColor(S(0, H - vh), S(W, H), 0, 0, VAN_COL32(0, 0, 0, 110), VAN_COL32(0, 0, 0, 110));

    // Slow diagonal grid (a few dozen 1-pixel lines drifting down and right).
    const float spacing = 96.0f * s;
    const float off = std::fmod(time * 9.0f, spacing);
    for (float c = -H - spacing + off; c < W + spacing; c += spacing) {
        const float xs = std::max(0.0f, c), xe = std::min(W, c + H);
        if (xe <= xs) continue;
        dl->AddLine(S(xs, xs - c), S(xe, xe - c), VAN_COL32(255, 255, 255, 8), ui::px(1.0f));
    }
    // One soft scanline crossing the screen every few seconds.
    const float scan = std::fmod(time * 18.0f, H + 160.0f * s) - 80.0f * s;
    dl->AddRectFilledMultiColor(S(0, scan - 36 * s), S(W, scan), 0, 0, ui::col(p.gold, 0.045f), ui::col(p.gold, 0.045f));
    dl->AddRectFilled(S(0, scan), S(W, scan + 1.5f), ui::col(p.gold, 0.18f));

    // Faint emblem watermark on the right, and corner brackets inside the margins.
    emblem_mark(dl, L.emblem.x + L.emblem.w * 0.5f, L.emblem.y + L.emblem.h * 0.5f, L.emblem.h * 0.42f, 0.085f);
    const float bx0 = L.safe.x, by0 = L.safe.y, bx1 = L.safe.x1(), by1 = L.safe.y1(), bl = 22.0f * s;
    const VanU32 bracket = ui::col(p.gold, 0.40f);
    dl->AddLine(S(bx0, by0), S(bx0 + bl, by0), bracket, ui::px(1.6f));
    dl->AddLine(S(bx0, by0), S(bx0, by0 + bl), bracket, ui::px(1.6f));
    dl->AddLine(S(bx1, by0), S(bx1 - bl, by0), bracket, ui::px(1.6f));
    dl->AddLine(S(bx1, by0), S(bx1, by0 + bl), bracket, ui::px(1.6f));
    dl->AddLine(S(bx0, by1), S(bx0 + bl, by1), bracket, ui::px(1.6f));
    dl->AddLine(S(bx0, by1), S(bx0, by1 - bl), bracket, ui::px(1.6f));
    dl->AddLine(S(bx1, by1), S(bx1 - bl, by1), bracket, ui::px(1.6f));
    dl->AddLine(S(bx1, by1), S(bx1, by1 - bl), bracket, ui::px(1.6f));

    // Top mark and name (above the margin, like the Home header).
    emblem_mark(dl, L.safe.x + 12 * s, 44 * s, 11 * s, 0.95f);
    ui::text(dl, ui::font_display(), 22 * s, L.safe.x + 32 * s, 31 * s, ui::col(p.text), "FRONTBORNE");
    ui::text(dl, ui::font_bold(), 13 * s, L.safe.x1(), 36 * s, ui::col(p.gold_bright), "MATCH LOADING", ui::Align::Right);
    dl->AddLine(S(L.safe.x, 64 * s), S(L.safe.x1(), 64 * s), ui::col(p.bevel, 0.65f), ui::px(1.0f));

    // Clipped text inside a layout band.
    auto line = [&](const Rect& r, VanFont* f, float size, float x, float y, VanU32 colour, std::string_view str, ui::Align al = ui::Align::Left) {
        if (str.empty()) return;
        dl->PushClipRect(S(r.x, r.y - 2 * s), S(r.x + r.w, r.y + r.h + 6 * s), true);
        ui::text(dl, f, size, x, y, colour, str, al);
        dl->PopClipRect();
    };

    line(L.kicker, ui::font_bold(), kFontKicker * s, L.kicker.x, L.kicker.y, ui::col(p.gold_bright), v.kicker);
    line(L.mode, ui::font_display(), kFontMode * s, L.mode.x, L.mode.y, ui::col(p.text), v.mode);
    line(L.map, ui::font_heading(), kFontMap * s, L.map.x, L.map.y + 2 * s, ui::col(p.gold_bright), v.map);
    // Tag line with a small orange marker.
    if (v.tag && *v.tag) {
        dl->AddRectFilled(S(L.tag.x, L.tag.y + 5 * s), S(L.tag.x + 9 * s, L.tag.y + 5 * s + 9 * s), ui::col(p.gold));
        dl->PushClipRect(S(L.tag.x, L.tag.y - 2 * s), S(L.tag.x + L.tag.w, L.tag.y + L.tag.h + 4 * s), true);
        ui::text(dl, ui::font_bold(), kFontTag * s, L.tag.x + 18 * s, L.tag.y + 1 * s, ui::col(p.text_dim), v.tag);
        dl->PopClipRect();
    }
    line(L.detail, ui::font_body(), kFontDetail * s, L.detail.x, L.detail.y, ui::col(p.text_dim), v.detail);

    // Percent and status above the bar.
    line(L.percent, ui::font_heading(), kFontPercent * s, L.percent.x, L.percent.y - 2 * s, ui::col(p.gold_bright), v.percent);
    line(L.status, ui::font_body(), kFontStatus * s, L.status.x + L.status.w, L.status.y, ui::col(p.text_dim), v.status, ui::Align::Right);

    // Progress bar inside the margins: real load progress, or a moving segment for an
    // indeterminate wait (joining a server).
    const VanVec2 a = S(L.bar.x, L.bar.y), b = S(L.bar.x + L.bar.w, L.bar.y + L.bar.h);
    dl->AddRectFilled(a, b, VAN_COL32(6, 9, 13, 235));
    dl->AddRect(a, b, ui::col(p.bevel, 0.6f), 0.0f, 0, ui::px(1.0f));
    for (int i = 1; i < 10; ++i) {
        const float tx = S(L.bar.x + L.bar.w * float(i) / 10.0f, L.bar.y).x;
        dl->AddLine({tx, a.y + ui::px(1.0f)}, {tx, b.y - ui::px(1.0f)}, VAN_COL32(255, 255, 255, 14), ui::px(1.0f));
    }
    float fx = L.bar.x, fw = 0.0f;
    if (v.indeterminate) {
        fw = L.bar.w * 0.22f;
        fx = L.bar.x + (L.bar.w - fw) * (0.5f + 0.5f * std::sin(time * 2.4f));
    } else {
        fw = L.bar.w * std::clamp(v.progress, 0.0f, 1.0f);
    }
    if (fw > 0.5f) {
        dl->AddRectFilledMultiColor(S(fx + 1, L.bar.y + 1), S(fx + fw - 1, L.bar.y + L.bar.h - 1), ui::col(p.gold_bright), ui::col(p.gold),
                                    ui::col(ui::mix(p.gold, p.ink, 0.35f)), ui::col(ui::mix(p.gold, p.ink, 0.35f)));
        if (fw > 8.0f * s) dl->AddRectFilled(S(fx + fw - 3 * s, L.bar.y), S(fx + fw, L.bar.y + L.bar.h), ui::col(p.gold_bright));
    }

    // Rotating gameplay tip, and an optional hint line (join: press Esc to cancel).
    line(L.tip, ui::font_body(), kFontTip * s, L.tip.x + L.tip.w * 0.5f, L.tip.y, ui::col(p.text_dim, 0.92f), v.tip, ui::Align::Center);
    line(L.hint, ui::font_bold(), kFontHint * s, L.hint.x + L.hint.w * 0.5f, L.hint.y, ui::col(p.text_mute), v.hint, ui::Align::Center);
}

}  // namespace

// ── Screen flow ────────────────────────────────────────────────────────────────

void screen_changed(App& app, Screen from, Screen to) {
    if (to == Screen::Loading) {
        // A map load begins: the loading screen starts from zero and its text is cached.
        g_fade.skip();
        g_loading.begin();
        g_tips = TipRotator{};
        g_exit_started = false;
        g_enter_pending = false;
        cache_load_text(app);
        return;
    }
    if (to == Screen::Match && from == Screen::Loading) {
        // The loading screen already dipped to dark; do not restart the fade.
        if (!g_fade.active()) g_fade.start();
        return;
    }
    if (from == Screen::Match && to == Screen::Result) {
        // The match has ended: a short dip to dark and back.
        g_fade.start();
        return;
    }
    if (world_screen(from) && !world_screen(to)) {
        // Returning to the menus from a match (or its results): a short dip to dark and back.
        g_fade.start();
    }
}

// Once per frame, after the session and the world have been updated: advance the fade, skip it
// on any key or mouse press, and drive the loading state machine and tip rotation.
void frame(App& app) {
    const float dt = std::max(0.0f, app.dt());
    if (g_fade.active() && app.window().input().first_pressed() != 0) g_fade.skip();
    g_fade.tick(dt);
    if (app.screen() == Screen::Loading && app.world()) {
        g_tips.advance(dt);
        g_loading.tick(dt, app.world()->ready());
        if (g_loading.phase == LoadingState::Phase::Hidden && !g_exit_started) {
            // Map ready: fade the loading screen to dark, then enter the match fading in.
            g_exit_started = true;
            g_fade.start();
        }
        if (g_exit_started && (!g_fade.active() || g_fade.dark_hit)) g_enter_pending = true;
    }
}

void draw_fade(App& app) {
    const float a = g_fade.alpha();
    if (a <= 0.002f) return;
    VanDrawList* dl = VanGui::GetForegroundDrawList();
    dl->AddRectFilled({0, 0}, {float(std::max(1, app.window().width())), float(std::max(1, app.window().height()))},
                      VAN_COL32(0, 0, 0, int(std::clamp(a, 0.0f, 1.0f) * 255.0f)));
}

void draw_loading(App& app) {
    GameWorld* w = app.world();
    const std::string status = w ? w->status() : std::string();
    const float prog = w ? std::clamp(w->progress(), 0.0f, 1.0f) : 0.0f;
    char pct[16];
    std::snprintf(pct, sizeof pct, "%d%%", int(prog * 100.0f + 0.5f));
    LoadingView v;
    v.kicker = g_kicker.empty() ? "DEPLOYING" : g_kicker.c_str();
    v.mode = g_mode.c_str();
    v.map = g_map.c_str();
    v.tag = g_tag.c_str();
    v.detail = g_detail.c_str();
    v.percent = pct;
    v.status = status.c_str();
    v.tip = g_tips.text();
    v.progress = prog;
    v.indeterminate = false;
    render_loading(app, v);
    if (g_enter_pending) {
        g_enter_pending = false;
        app.go(Screen::Match);
    }
}

// Full-screen loading screen while joining a server from the server list (TDM, S&D, BR, ...).
// A download prompt (session content) keeps the normal window so the player can answer it.
// Returns true when it drew the screen.
bool draw_join(App& app) {
    ScreenState& st = app.state();
    Session& s = app.session();
    if (!st.joining || s.content) return false;
    if (app.window().input().key_pressed(VK_ESCAPE)) {
        s.disconnect("cancelled");
        st.joining = false;
        if (st.join_toast) ui::resolve(st.join_toast, false, "Cancelled."), st.join_toast = 0;
        return false;
    }
    const App::ServerRow& row = app.server_row();
    const std::string key = row.endpoint() + "|" + row.name + "|" + row.mode + "|" + row.map;
    if (key != g_join_key) {
        g_join_key = key;
        g_join_mode = join_mode_label(row.mode);
        if (!row.map.empty()) g_join_map = eng::str::upper(app.map_title(row.map));
        else g_join_map = row.name.empty() ? std::string("SERVER") : eng::str::upper(row.name);
        if (row.local) g_join_tag = "OFFLINE  /  THIS PC";
        else if (row.lan) g_join_tag = row.name.empty() ? std::string("LAN SERVER") : "LAN SERVER  /  " + eng::str::upper(row.name);
        else g_join_tag = row.name.empty() ? std::string("ONLINE SERVER") : "ONLINE SERVER  /  " + eng::str::upper(row.name);
    }
    const double wait = std::max(0.0, app.now() - st.join_started);
    int dots = int(std::fmod(wait * 2.0, 4.0));
    if (dots < 0) dots = 0;
    if (dots > 3) dots = 3;
    const char* what = "Connecting";
    switch (s.join_stage()) {
        case Session::JoinStage::Ticket: what = "Getting your entry ticket"; break;
        case Session::JoinStage::Joining: what = "Checking your ticket with the server"; break;
        case Session::JoinStage::Manifest: what = "Reading what this server adds"; break;
        case Session::JoinStage::Mounting: what = "Checking and loading the packs"; break;
        case Session::JoinStage::Entering: what = "Entering"; break;
        default: what = "Connecting"; break;
    }
    char status[96];
    std::snprintf(status, sizeof status, "%s%.*s", what, dots, "...");
    g_tips.advance(app.dt());
    LoadingView v;
    v.kicker = "JOINING SERVER";
    v.mode = g_join_mode.c_str();
    v.map = g_join_map.c_str();
    v.tag = g_join_tag.c_str();
    v.detail = "CONNECTING TO THE HOST  /  PLEASE WAIT";
    v.percent = "";
    v.status = status;
    v.tip = g_tips.text();
    v.hint = "PRESS ESC TO CANCEL";
    v.progress = 0.0f;
    v.indeterminate = true;
    render_loading(app, v);
    return true;
}

// ── Home menu backdrop ─────────────────────────────────────────────────────────

// The Home menu backdrop behind the panels: soft vignette, faint diagonal grid, topographic
// contour rings and the Frontborne emblem watermark. Static shapes on the 1600x900 stage,
// drawn in the Home palette: no allocation, no blur pass, a couple of hundred lines at most.
void home_backdrop(VanDrawList* bg) {
    const ui::Palette& p = ui::pal();
    const float W = ui::kStageW, H = ui::kStageH;
    auto S = [](float x, float y) { return ui::stage(x, y); };
    // Soft vignette on the four edges (darkening the corners behind the panels).
    const float vw = 300.0f, vh = 190.0f;
    bg->AddRectFilledMultiColor(S(0, 0), S(vw, H), VAN_COL32(0, 0, 0, 95), 0, 0, VAN_COL32(0, 0, 0, 95));
    bg->AddRectFilledMultiColor(S(W - vw, 0), S(W, H), 0, VAN_COL32(0, 0, 0, 95), VAN_COL32(0, 0, 0, 95), 0);
    bg->AddRectFilledMultiColor(S(0, 0), S(W, vh), VAN_COL32(0, 0, 0, 80), VAN_COL32(0, 0, 0, 80), 0, 0);
    bg->AddRectFilledMultiColor(S(0, H - vh), S(W, H), 0, 0, VAN_COL32(0, 0, 0, 105), VAN_COL32(0, 0, 0, 105));
    // Faint diagonal grid (every 112 units, two directions).
    const float sp = 112.0f;
    for (float c = -H + sp; c < W; c += sp) {
        const float xs = std::max(0.0f, c), xe = std::min(W, c + H);
        if (xe > xs) bg->AddLine(S(xs, xs - c), S(xe, xe - c), VAN_COL32(255, 255, 255, 6), ui::px(1.0f));
    }
    for (float c = sp; c < W + H; c += sp) {
        const float xs = std::max(0.0f, c - H), xe = std::min(W, c);
        if (xe > xs) bg->AddLine(S(xs, c - xs), S(xe, c - xe), VAN_COL32(255, 255, 255, 6), ui::px(1.0f));
    }
    // Topographic-style contour rings behind the panels on the right (static lines).
    const float cx = 1290.0f, cy = 470.0f;
    for (int ring = 0; ring < 4; ++ring) {
        const float rx = 220.0f + float(ring) * 64.0f, ry = 140.0f + float(ring) * 44.0f;
        VanVec2 prev{};
        for (int i = 0; i <= 44; ++i) {
            const float ang = float(i) / 44.0f * 6.2831853f;
            const float wob = 1.0f + 0.035f * std::sin(ang * 3.0f + float(ring) * 1.7f);
            const VanVec2 pt = S(cx + std::cos(ang) * rx * wob, cy + std::sin(ang) * ry * wob);
            if (i > 0) bg->AddLine(prev, pt, ui::col(p.bevel, 0.16f + 0.02f * float(3 - ring)), ui::px(1.0f));
            prev = pt;
        }
    }
    // Frontborne emblem watermark.
    emblem_mark(bg, 1400.0f, 470.0f, 250.0f, 0.060f);
}

}  // namespace lsf::trans
