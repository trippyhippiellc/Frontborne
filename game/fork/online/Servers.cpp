// Frontborne Servers screen (Round 12): the online multiplayer front door in the Home look
// (dark gunmetal, slate panels, one signal-orange accent). One click hosts a match on this PC
// (FrontborneServer.exe on the match port, registered with the Frontborne service), one click
// joins a server from the list: the service list, servers found on the local network by UDP
// broadcast, and servers added by IP and port.
#include "Game/Screens/Screens.hpp"

#include "Engine/Core/FileSystem.hpp"
#include "Engine/Core/Strings.hpp"
#include "Game/Ui/Ui.hpp"

#include <vangui/vangui.h>

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace lsf {

using namespace ui;

namespace {

constexpr float kL = 64.0f;
constexpr float kR = 1536.0f;
constexpr float kTop = 136.0f;
constexpr float kBottom = 786.0f;

// ── Home's look, kept local to this screen ─────────────────────────────────────

void icon(VanDrawList* dl, int kind, float cx, float cy, float r, VanU32 ink, float thick = 2.4f) {
    const VanVec2 c = stage(cx, cy);
    const float u = px(r), t = px(thick);
    auto L = [&](float ax, float ay, float bx, float by) { dl->AddLine({c.x + ax * u, c.y + ay * u}, {c.x + bx * u, c.y + by * u}, ink, t); };
    switch (kind) {
        case 0:   // crosshair
            dl->AddCircle(c, u * 0.72f, ink, 24, t);
            dl->AddCircleFilled(c, u * 0.10f, ink, 10);
            L(-1, 0, -0.42f, 0); L(1, 0, 0.42f, 0); L(0, -1, 0, -0.42f); L(0, 1, 0, 0.42f);
            break;
        case 3:   // profile
            dl->AddCircle({c.x, c.y - u * 0.36f}, u * 0.34f, ink, 18, t);
            L(-0.68f, 0.72f, -0.48f, 0.28f); L(0.68f, 0.72f, 0.48f, 0.28f); L(-0.48f, 0.28f, 0.48f, 0.28f);
            break;
        case 9:   // servers
            for (int k = 0; k < 3; ++k) {
                const float y = -0.72f + float(k) * 0.52f;
                L(-0.8f, y, 0.8f, y); L(-0.8f, y, -0.8f, y + 0.36f); L(0.8f, y, 0.8f, y + 0.36f); L(-0.8f, y + 0.36f, 0.8f, y + 0.36f);
                dl->AddCircleFilled({c.x - u * 0.5f, c.y + u * (y + 0.18f)}, u * 0.06f, ink, 8);
            }
            break;
        case 10:  // refresh (circular arrow)
            dl->AddCircle(c, u * 0.72f, ink, 24, t);
            L(0.72f, -0.1f, 0.72f, -0.55f); L(0.72f, -0.55f, 0.3f, -0.5f);
            break;
        default: break;
    }
}

void emblem(VanDrawList* dl, float cx, float cy, float s, float alpha = 1.0f) {
    const VanVec2 c = stage(cx, cy);
    const float u = px(s);
    const VanU32 orange = col(pal().gold, alpha), white = col(pal().text, alpha), dark = col(pal().ink, alpha);
    auto P = [&](float x, float y) { return VanVec2{c.x + x * u, c.y + y * u}; };
    const VanVec2 pts[4] = {P(0, -1), P(0.86f, 0), P(0, 1), P(-0.86f, 0)};
    for (int k = 0; k < 4; ++k) dl->AddLine(pts[k], pts[(k + 1) % 4], orange, px(3.0f));
    const VanVec2 in[4] = {P(0, -0.64f), P(0.55f, 0), P(0, 0.64f), P(-0.55f, 0)};
    for (int k = 0; k < 4; ++k) dl->AddLine(in[k], in[(k + 1) % 4], dark, px(1.2f));
    dl->AddLine(P(-0.2f, -0.34f), P(0.3f, -0.34f), white, px(3.2f));
    dl->AddLine(P(-0.2f, -0.34f), P(-0.2f, 0.38f), white, px(3.2f));
    dl->AddLine(P(-0.2f, 0.02f), P(0.18f, 0.02f), white, px(2.8f));
    dl->AddCircleFilled(P(0.4f, 0.36f), px(s) * 0.1f, orange, 10);
}

bool hit(const char* id, float x, float y, float w, float h, bool* hovered = nullptr) {
    VanGui::SetCursorScreenPos(stage(x, y));
    const bool pressed = VanGui::InvisibleButton(id, {px(w), px(h)});
    if (hovered) *hovered = VanGui::IsItemHovered();
    return pressed;
}

bool chip(const char* id, float x, float y, float w, float h, const char* label, bool active = false, bool enabled = true) {
    const Palette& p = pal();
    bool hovered = false;
    const bool pressed = hit(id, x, y, w, h, &hovered) && enabled;
    const float warm = enabled ? follow((std::string("srv.chip.") + id).c_str(), hovered ? 1.0f : 0.0f, 0.12f) : 0.0f;
    VanDrawList* dl = VanGui::GetWindowDrawList();
    const VanVec2 a = stage(x, y), b = stage(x + w, y + h);
    const VanVec4 base = !enabled ? VanVec4(0.045f, 0.058f, 0.072f, 0.85f) : active ? VanVec4(0.150f, 0.190f, 0.225f, 0.98f) : VanVec4(0.072f, 0.096f, 0.122f, 0.95f);
    const VanVec4 fill = mix(base, VanVec4(0.26f, 0.18f, 0.11f, 0.98f), warm * 0.6f);
    dl->AddRectFilled(a, b, col(fill));
    dl->AddRect(a, b, col(active ? p.gold : p.bevel, 0.75f + 0.25f * warm), 0, 0, px(1.1f));
    if (active) dl->AddRectFilled(a, stage(x + w, y + 3), col(p.gold));
    text(dl, font_bold(), 13, x + w * 0.5f, y + (h - 14.0f) * 0.5f, col(enabled && (active || warm > 0.5f) ? p.text : p.text_dim), label, Align::Center);
    if (pressed) click_sound();
    return pressed;
}

bool nav_item(const char* id, float x, float y, float w, const char* label, bool active, int ic) {
    const Palette& p = pal();
    bool hovered = false;
    const bool pressed = hit(id, x, y, w, 54, &hovered);
    const float warm = follow((std::string("srv.nav.") + id).c_str(), hovered ? 1.0f : 0.0f, 0.12f);
    VanDrawList* dl = VanGui::GetWindowDrawList();
    const VanVec2 a = stage(x, y), b = stage(x + w, y + 54);
    dl->AddRectFilled(a, b, col(mix(active ? VanVec4(0.14f, 0.18f, 0.215f, 0.98f) : VanVec4(0.06f, 0.08f, 0.10f, 0.9f), VanVec4(0.24f, 0.18f, 0.12f, 0.95f), warm * 0.5f)));
    dl->AddRect(a, b, col(mix(active ? p.gold : p.bevel, p.gold_bright, warm), 0.7f + 0.3f * warm), 0, 0, px(1.1f));
    if (active) dl->AddRectFilled(a, stage(x + w, y + 3), col(p.gold));
    icon(dl, ic, x + 26, y + 27, 12.0f, col(active || warm > 0.5f ? p.gold_bright : p.text_dim));
    text(dl, font_bold(), 14, x + 48, y + 18, col(active || warm > 0.5f ? p.text : p.text_dim), label);
    if (pressed) click_sound();
    return pressed;
}

void heading(VanDrawList* dl, float x, float y, const char* kicker, const char* title) {
    const Palette& p = pal();
    dl->AddRectFilled(stage(x, y + 3), stage(x + 4, y + 14), col(p.gold));
    text(dl, font_bold(), 12, x + 12, y + 1, col(p.gold_bright), kicker);
    text(dl, font_display(), 36, x, y + 22, col(p.text), title);
}

std::string upper(std::string s) {
    for (char& c : s) c = char(std::toupper((unsigned char)c));
    return s;
}

std::string to_lower(std::string s) {
    for (char& c : s) c = char(std::tolower((unsigned char)c));
    return s;
}

// The game types that have a map on this PC (Training is practice only: not a hosted match type).
std::vector<Mode> host_modes(App& app) {
    std::vector<Mode> out;
    for (int k = 0; k < int(Mode::Count); ++k) {
        const Mode m = Mode(k);
        if (m == Mode::Training) continue;
        if (!app.maps_for(m).empty()) out.push_back(m);
    }
    if (out.empty()) out.push_back(Mode::TeamDeathmatch);
    return out;
}

// The concrete maps a game type offers (no "all random" entries).
std::vector<std::string> host_maps(App& app, Mode mode) {
    std::vector<std::string> out;
    for (const std::string& id : app.maps_for(mode))
        if (!is_random_map(id)) out.push_back(id);
    if (out.empty()) out = app.maps_for(mode);
    if (out.empty()) out.push_back(std::string("killhouse"));
    return out;
}

std::string mode_short(Mode m) { return mode_info(m).short_name; }

const char* condition(float fill) { return fill > 0.9f ? "Full" : fill > 0.6f ? "Busy" : fill > 0.3f ? "Normal" : "Smooth"; }

void join_ip_modal(App& app) {
    ScreenState& st = app.state();
    if (!VanGui::IsPopupOpen("Join by IP")) ui::open_modal("Join by IP");
    bool open = true;
    if (!ui::begin_modal("Join by IP", "JOIN BY IP", 500, 360, &open)) {
        st.join_ip_open = false;
        return;
    }
    VanGui::PushTextWrapPos(0);
    VanGui::TextColored(pal().text_dim, "Type the host's IP address (or host name) and UDP port. On the same network the Servers screen usually finds the match already.");
    VanGui::PopTextWrapPos();
    VanGui::Dummy({0, px(6)});
    VanGui::TextUnformatted("Address");
    ui::input("##joinip_host", "192.168.1.20", st.join_ip_host, 460);
    VanGui::TextUnformatted("Port (UDP)");
    const bool enter_port = ui::input("##joinip_port", "27240", st.join_ip_port, 460, false, VanGuiInputTextFlags_EnterReturnsTrue);
    VanGui::TextUnformatted("Name (optional)");
    ui::input("##joinip_name", "a name for this server", st.join_ip_name, 460);
    const std::string host(eng::str::trim(st.join_ip_host));
    const std::string port_text(eng::str::trim(st.join_ip_port));
    int port = 0;
    const bool port_ok = eng::str::parse_int(port_text, port) && port > 0 && port <= 65535;
    const bool valid = !host.empty() && port_ok;
    VanGui::Dummy({0, px(8)});
    if (!st.join_ip_host.empty() && !valid) VanGui::TextColored(pal().bad, "Enter an address and a port from 1 to 65535.");
    const std::string endpoint = host + ":" + (port_ok ? std::to_string(port) : port_text);
    const std::string name = st.join_ip_name.empty() ? endpoint : eng::str::sanitize_line(st.join_ip_name, 48);
    if (ui::button("Join now", 210, 42, Style::Primary, valid) || (enter_port && valid)) {
        App::ServerRow row;
        row.id = 0;
        row.name = name;
        row.address = host;
        row.port = u16(port);
        row.direct = true;
        st.join_ip_open = false;
        VanGui::CloseCurrentPopup();
        ui::end_modal();
        app.connect(row);
        return;
    }
    VanGui::SameLine();
    if (ui::button("Save to list", 200, 42, Style::Ghost, valid)) {
        bool exists = false;
        for (const ServerEntry& e : app.settings().servers) exists = exists || to_lower(e.address) == to_lower(endpoint) || to_lower(e.address) == to_lower(host);
        if (!exists) {
            const ServerEntry e{name, endpoint};
            app.settings().servers.push_back(e);
            app.save_settings();
            app.add_direct_server(e);
        }
        ui::toast(ui::Toast::Good, "Saved %s to the server list.", name.c_str());
        st.join_ip_open = false;
        VanGui::CloseCurrentPopup();
        ui::end_modal();
        return;
    }
    VanGui::SameLine();
    if (ui::button("Cancel", 150, 42) || !open) {
        st.join_ip_open = false;
        VanGui::CloseCurrentPopup();
        ui::end_modal();
        return;
    }
    ui::end_modal();
}

}  // namespace

void draw_servers(App& app) {
    ScreenState& st = app.state();
    Session& s = app.session();
    const Palette& p = pal();

    // The service list: asked for on arriving and again every half a minute. LAN discovery runs in
    // Session::poll all the time (UDP broadcast every 2 s), so same-network servers add themselves.
    if (!s.servers_loading && app.now() - s.servers_at > 30.0) s.request_servers(app.now());

    // Backdrop (Home's): gunmetal gradient, faint tactical grid, orange corner cuts and the mark.
    VanDrawList* bg = VanGui::GetBackgroundDrawList();
    bg->AddRectFilledMultiColor(stage(0, 0), stage(kStageW, kStageH), VAN_COL32(16, 23, 33, 255), VAN_COL32(11, 16, 23, 255), VAN_COL32(5, 8, 12, 255), VAN_COL32(6, 9, 14, 255));
    bg->AddRectFilledMultiColor(stage(0, 0), stage(kStageW, 420), VAN_COL32(34, 48, 64, 130), VAN_COL32(20, 30, 42, 60), VAN_COL32(0, 0, 0, 0), VAN_COL32(0, 0, 0, 0));
    for (float gx = 0; gx <= kStageW; gx += 80.0f) bg->AddLine(stage(gx, 0), stage(gx, kStageH), VAN_COL32(255, 255, 255, 7), px(1.0f));
    for (float gy = 0; gy <= kStageH; gy += 80.0f) bg->AddLine(stage(0, gy), stage(kStageW, gy), VAN_COL32(255, 255, 255, 7), px(1.0f));
    emblem(bg, 1400, 470, 250.0f, 0.055f);
    bg->AddRectFilled(stage(0, 0), stage(kStageW, 4), col(p.gold));
    bg->AddRectFilledMultiColor(stage(0, 0), stage(kStageW, 100), VAN_COL32(10, 15, 21, 245), VAN_COL32(10, 15, 21, 245), VAN_COL32(10, 15, 21, 170), VAN_COL32(10, 15, 21, 170));
    bg->AddLine(stage(0, 100), stage(kStageW, 100), col(p.bevel, 0.8f), px(1.0f));

    // The rows: app.servers() (This PC, the service list, LAN-discovered and saved direct entries).
    const auto rows_src = app.servers();
    std::vector<int> shown;
    for (int i = 0; i < int(rows_src.size()); ++i) {
        const App::ServerRow& r = rows_src[size_t(i)];
        if (st.server_list_tab == 1 && !r.lan) continue;
        if (st.server_list_tab == 2 && !r.direct) continue;
        shown.push_back(i);
    }
    if (!shown.empty() && std::find(shown.begin(), shown.end(), st.server_sel) == shown.end()) st.server_sel = shown.front();
    const App::ServerRow* chosen = st.server_sel >= 0 && st.server_sel < int(rows_src.size()) ? &rows_src[size_t(st.server_sel)] : nullptr;

    auto open_sign_in = [&] {
        st.login_open = true;
        st.login_error.clear();
        ui::open_modal("Sign in");
    };
    auto enter = [&] {
        if (st.joining || s.tv.busy) return;
        if (!s.tv.signed_in) return open_sign_in();
        if (s.tv.code_name.empty() || s.tv.free_rename) return app.go(Screen::CodeName);
        if (!chosen) return;
        if (chosen->locked && s.tv.global_role == 0) {
            app.pick_server(*chosen);
            st.server_password_open = true;
            return;
        }
        app.connect(*chosen);
    };

    const bool open = begin_area("##frontborne_servers", 0, 0, kStageW, kStageH);
    if (open) {
        VanDrawList* dl = VanGui::GetWindowDrawList();

        // Header: mark and name on the left, the player card on the right (as Home).
        emblem(dl, 66, 50, 26.0f);
        text(dl, font_display(), 40, 104, 24, col(p.text), "FRONTBORNE");
        text(dl, font_bold(), 11, 106, 70, col(p.gold_bright), "SERVERS  /  ONLINE MULTIPLAYER");
        const float px0 = 1150, py0 = 20, pw = 386, ph = 62;
        dl->AddRectFilled(stage(px0, py0), stage(px0 + pw, py0 + ph), VAN_COL32(13, 19, 27, 235));
        dl->AddRect(stage(px0, py0), stage(px0 + pw, py0 + ph), col(p.bevel, 0.7f), 0.0f, 0, px(1.0f));
        dl->AddRectFilled(stage(px0, py0), stage(px0 + 4, py0 + ph), col(p.gold));
        dl->AddCircleFilled(stage(px0 + 38, py0 + 31), px(18.0f), col(p.steel), 24);
        icon(dl, 3, px0 + 38, py0 + 31, 12.0f, col(p.text_dim));
        text(dl, font_heading(), 22, px0 + 68, py0 + 10, col(p.text), (s.tv.signed_in && !s.tv.code_name.empty() ? s.tv.code_name : s.dev_profile() ? "Recruit" : "Guest").c_str());
        const std::string sub = s.dev_profile() ? "LOCAL PROFILE" : s.tv.signed_in ? (std::string("ONLINE  /  ") + rank_name(s.rank())) : "NOT SIGNED IN";
        text(dl, font_bold(), 11, px0 + 68, py0 + 39, col(p.text_dim), upper(sub).c_str());

        // ── Left: the server list ───────────────────────────────────────────────
        const float lx = kL, ly = kTop, lw = 1000.0f, lh = kBottom - kTop;
        dl->AddRectFilled(stage(lx, ly), stage(lx + lw, ly + lh), VAN_COL32(9, 13, 19, 225));
        dl->AddRect(stage(lx, ly), stage(lx + lw, ly + lh), col(p.bevel, 0.6f), 0.0f, 0, px(1.0f));
        dl->AddRectFilled(stage(lx, ly), stage(lx + 4, ly + lh), col(p.gold));
        heading(dl, lx + 32, ly + 22, "SERVER BROWSER", "SERVERS");

        // Filter chips.
        struct Tab {
            const char* label;
            int id;
        };
        const Tab tabs[] = {{"ALL", 0}, {"LAN", 1}, {"SAVED / IP", 2}};
        for (int i = 0; i < 3; ++i) {
            if (chip((std::string("##srvtab") + std::to_string(i)).c_str(), lx + 32 + float(i) * 128.0f, ly + 94, 120, 30, tabs[i].label, st.server_list_tab == tabs[i].id)) st.server_list_tab = tabs[i].id;
        }
        // LAN status + refresh on the right of the chips row.
        const bool any_lan = std::any_of(rows_src.begin(), rows_src.end(), [](const ListedServer& r) { return r.lan; });
        text(dl, font_bold(), 11, lx + lw - 32, ly + 96, col(any_lan ? p.good : p.text_mute), any_lan ? "LAN SCAN: SERVERS FOUND ON THIS NETWORK" : "LAN SCAN: SEARCHING THIS NETWORK...", Align::Right);
        if (chip("##srvrefresh", lx + lw - 196, ly + 118, 164, 26, s.servers_loading ? "REFRESHING..." : "REFRESH LIST", false, !s.servers_loading)) s.request_servers(app.now());

        // Column titles.
        const float hy = ly + 152;
        const float cx0 = lx + 32, c_state = cx0, c_name = cx0 + 108, c_map = cx0 + 470, c_play = cx0 + 660, c_ping = cx0 + 800;
        text(dl, font_bold(), 11, c_state, hy, col(p.text_mute), "STATE");
        text(dl, font_bold(), 11, c_name, hy, col(p.text_mute), "SERVER");
        text(dl, font_bold(), 11, c_map, hy, col(p.text_mute), "MAP / MODE");
        text(dl, font_bold(), 11, c_play, hy, col(p.text_mute), "PLAYERS");
        text(dl, font_bold(), 11, c_ping, hy, col(p.text_mute), "PING");
        dl->AddLine(stage(cx0, hy + 20), stage(lx + lw - 30, hy + 20), col(p.bevel, 0.7f), px(1.0f));

        // Rows (scroll with the wheel over the list).
        const float ry0 = hy + 28, row_h = 46.0f;
        const float list_bottom = ly + lh - 74.0f;
        const int visible = std::max(1, int((list_bottom - ry0) / row_h));
        VanGuiIO& io = VanGui::GetIO();
        const VanVec2 mouse = io.MousePos;
        const VanVec2 la = stage(lx, ry0), lb = stage(lx + lw, list_bottom);
        const bool over_list = mouse.x >= la.x && mouse.x <= lb.x && mouse.y >= la.y && mouse.y <= lb.y;
        if (over_list && io.MouseWheel != 0.0f) st.server_scroll -= io.MouseWheel * row_h * 2.0f;
        const float max_scroll = std::max(0.0f, float(int(shown.size()) - visible)) * row_h;
        st.server_scroll = std::clamp(st.server_scroll, 0.0f, max_scroll);

        if (shown.empty()) {
            text(dl, font_body(), 15, lx + 32, ry0 + 40, col(p.text_dim),
                 st.server_list_tab == 1 ? "No servers found on this network yet. Start a host on another PC here, or use JOIN BY IP."
                                         : "No servers yet. Host a match on the right, or join by IP. Players signed in to the same service also see each other's hosted matches.",
                 Align::Left);
        }
        dl->PushClipRect(la, lb, true);
        static double last_click = -10.0;
        static int last_click_sel = -1;
        for (int vi = 0; vi < int(shown.size()); ++vi) {
            const float y = ry0 + float(vi) * row_h - st.server_scroll;
            if (y + row_h < ry0 + 2 || y > list_bottom - 4) continue;
            const int idx = shown[size_t(vi)];
            const App::ServerRow& r = rows_src[size_t(idx)];
            const bool sel = st.server_sel == idx;
            bool hovered = false;
            const bool pressed = hit((std::string("##srvrow") + std::to_string(idx)).c_str(), lx + 24, y, lw - 48, row_h - 4, &hovered);
            const float warm = follow((std::string("srv.row.") + std::to_string(idx)).c_str(), hovered && !sel ? 1.0f : 0.0f, 0.10f);
            const VanVec2 a = stage(lx + 24, y), b = stage(lx + lw - 24, y + row_h - 4);
            dl->AddRectFilled(a, b, col(sel ? p.select : mix(VanVec4(0.060f, 0.082f, 0.108f, 0.85f), VanVec4(0.16f, 0.12f, 0.08f, 0.9f), warm)));
            dl->AddRect(a, b, col(sel ? p.gold : p.bevel, sel ? 0.95f : 0.45f + 0.3f * warm), 0, 0, px(sel ? 1.4f : 1.0f));
            if (sel) dl->AddRectFilled(a, stage(lx + 28, y + row_h - 4), col(p.gold));
            if (pressed) {
                const double t = app.now();
                const bool dbl = last_click_sel == idx && t - last_click < 0.4;
                last_click = t;
                last_click_sel = idx;
                st.server_sel = idx;
                if (dbl) enter();
            }
            const bool live = r.local ? (app.hosting() || app.hosting_online()) : r.answered;
            const float fill = r.slots ? float(r.players) / float(r.slots) : 0.0f;
            const VanVec4 ping_colour = !live ? p.text_mute : r.ping_ms < 0 ? p.text_dim : r.ping_ms < 90 ? p.good : r.ping_ms < 180 ? p.gold : p.bad;
            const char* state = r.local ? ((app.hosting() || app.hosting_online()) ? "Open" : "Ready") : r.lan ? "LAN" : live && r.slots ? condition(fill) : "-";
            text(dl, font_bold(), 13, c_state, y + 13, col(r.local || r.lan ? p.good : ping_colour), state);
            std::string name = r.name;
            if (r.official) name += "  [Official]";
            else if (r.tier == u8(proto::Tier::Verified)) name += "  [Verified]";
            if (r.locked) name += "  [Locked]";
            if (r.lan) name += "  [LAN]";
            if (r.direct && !r.lan) name += "  (" + r.endpoint() + ")";
            text(dl, font_bold(), 14, c_name, y + 6, col(r.official ? p.gold : p.text), name);
            const std::string ep = r.local ? std::string("This PC") : r.endpoint();
            const std::string map_show = r.map.empty() ? std::string("-") : app.map_title(r.map);
            text(dl, font_body(), 11, c_name, y + 24, col(p.text_dim), ep + "   /   " + map_show + (r.mode.empty() ? "" : "  /  " + r.mode));
            text(dl, font_bold(), 12, c_map, y + 8, col(p.text_dim), r.map.empty() ? std::string("-") : upper(app.map_title(r.map)));
            text(dl, font_body(), 11, c_map, y + 24, col(p.text_mute), r.mode.empty() ? std::string("") : upper(r.mode));
            text(dl, font_heading(), 18, c_play, y + 9, col(p.text), r.slots ? eng::str::format("%u / %u", unsigned(r.players), unsigned(r.slots)) : std::string("-"));
            text(dl, font_heading(), 18, c_ping, y + 9, col(ping_colour), r.local ? std::string("0") : live && r.ping_ms >= 0 ? std::to_string(r.ping_ms) : std::string("-"));
        }
        dl->PopClipRect();

        // Bottom strip of the list: who is signed in, what the list is doing.
        std::string status;
        if (s.dev_profile()) status = "Local profile (offline): sign in to join online servers.";
        else if (s.tv.signed_in) status = s.tv.code_name.empty() ? "Signed in: choose your code name." : "Signed in as " + s.tv.code_name + "  (" + rank_name(s.rank()) + ")";
        else if (s.tv.busy) status = "Signing in...";
        else status = "Not signed in.";
        if (s.servers_loading) status += "   |   Asking the service for servers...";
        else if (!s.servers_error.empty()) status += "   |   " + s.servers_error;
        else if (s.tv.status_known && s.tv.down) status += "   |   Frontborne service is down.";
        text(dl, font_body(), 12, cx0, ly + lh - 46, col(p.text_dim), status);

        // ── Right: host panel and join by IP ────────────────────────────────────
        const float rx = 1084, rw = kR - rx, rh = kBottom - kTop;
        dl->AddRectFilled(stage(rx, kTop), stage(rx + rw, kBottom), VAN_COL32(9, 13, 19, 225));
        dl->AddRect(stage(rx, kTop), stage(rx + rw, kBottom), col(p.bevel, 0.6f), 0.0f, 0, px(1.0f));
        dl->AddRectFilled(stage(rx, kTop), stage(rx + 4, kTop + rh), col(p.gold));
        const Hosting::Info* info = app.host_info();
        heading(dl, rx + 32, kTop + 22, info ? "LIVE" : "ONE CLICK", "HOST A MATCH");

        const std::vector<Mode> modes = host_modes(app);
        int mode_idx = 0;
        for (int i = 0; i < int(modes.size()); ++i)
            if (modes[size_t(i)] == st.host_mode) mode_idx = i;
        const Mode hmode = modes[size_t(mode_idx)];
        const std::vector<std::string> maps = host_maps(app, hmode);
        int map_idx = 0;
        for (int i = 0; i < int(maps.size()); ++i)
            if (maps[size_t(i)] == st.host_map) map_idx = i;
        if (st.host_map.empty() && !maps.empty()) st.host_map = maps.front();

        if (!info) {
            const float x0 = rx + 32, cw = rw - 64;
            float y = kTop + 106;
            text(dl, font_bold(), 11, x0, y, col(p.text_mute), "GAME TYPE");
            VanGui::SetCursorScreenPos(stage(x0, y + 16));
            if (ui::stepper("##hostmode", upper(mode_name(hmode)).c_str(), mode_idx, int(modes.size()), cw, 36)) {
                st.host_mode = modes[size_t(std::clamp(mode_idx, 0, int(modes.size()) - 1))];
                st.host_map = host_maps(app, st.host_mode).front();
                click_sound();
            }
            y += 66;
            text(dl, font_bold(), 11, x0, y, col(p.text_mute), "MAP");
            VanGui::SetCursorScreenPos(stage(x0, y + 16));
            if (ui::stepper("##hostmap", upper(app.map_title(maps[size_t(map_idx)])).c_str(), map_idx, int(maps.size()), cw, 36)) {
                st.host_map = maps[size_t(std::clamp(map_idx, 0, int(maps.size()) - 1))];
                click_sound();
            }
            y += 66;
            text(dl, font_bold(), 11, x0, y, col(p.text_mute), "SLOTS");
            static const u8 slot_choices[] = {2, 4, 6, 8, 12, 16};
            int slot_idx = 3;
            for (int i = 0; i < 6; ++i)
                if (slot_choices[i] == st.host_slots) slot_idx = i;
            VanGui::SetCursorScreenPos(stage(x0, y + 16));
            if (ui::stepper("##hostslots", eng::str::format("%u PLAYERS", unsigned(st.host_slots)).c_str(), slot_idx, 6, cw, 36)) {
                st.host_slots = slot_choices[size_t(std::clamp(slot_idx, 0, 5))];
                click_sound();
            }
            y += 66;
            text(dl, font_bold(), 11, x0, y, col(p.text_mute), "MATCH NAME");
            VanGui::SetCursorScreenPos(stage(x0, y + 16));
            ui::input("##hostname", "your match name", st.host_name, cw - 20);
            y += 62;

            VanGui::SetCursorScreenPos(stage(x0, y));
            if (ui::button(s.tv.signed_in ? "HOST MATCH  (1 CLICK)" : "SIGN IN TO HOST", cw, 50, Style::Primary, !st.joining && !s.tv.busy)) {
                if (!s.tv.signed_in) {
                    open_sign_in();
                } else if (!app.hosting_online()) {
                    st.host_error.clear();
                    Hosting::Request r;
                    r.service = s.tvas().address();
                    r.token = s.tvas().token();
                    const std::string who = s.tv.code_name.empty() ? std::string("Player") : s.tv.code_name;
                    r.name = eng::str::sanitize_line(st.host_name.empty() ? (who + "'s match") : st.host_name, 48);
                    r.map = maps[size_t(map_idx)];
                    r.mode = mode_short(hmode);
                    r.port = u16(kDefaultPort);
                    r.slots = st.host_slots;
                    r.exe_dir = eng::fs::executable_directory();
                    r.data_dir = app.data().root();
                    std::string why;
                    if (!app.start_hosting(r, &why)) {
                        st.host_error = why;
                    } else if (const Hosting::Info* hi = app.host_info()) {
                        st.host_name = r.name;
                        st.host_map = r.map;
                        st.host_mode = hmode;
                        st.host_error.clear();
                        // Join our own hosted server; the lobby opens the room with this mode, map and slots.
                        App::ServerRow row;
                        row.id = hi->server_id;
                        row.name = hi->name;
                        row.address = "127.0.0.1";
                        row.port = hi->port;
                        row.direct = true;
                        st.home_mode = hmode;
                        st.home_auto_join = true;
                        st.host_auto_room = true;
                        app.connect(row);
                    }
                }
            }
            y += 60;
            if (!st.host_error.empty()) {
                dl->PushClipRect(stage(x0, y), stage(x0 + cw, y + 76), true);
                VanGui::SetCursorScreenPos(stage(x0, y));
                VanGui::PushTextWrapPos(stage(x0 + cw, 0).x);
                VanGui::TextColored(p.bad, "%s", st.host_error.c_str());
                VanGui::PopTextWrapPos();
                dl->PopClipRect();
                y += 82;
            }
            dl->PushClipRect(stage(x0, y), stage(x0 + cw, kBottom - 160), true);
            VanGui::SetCursorScreenPos(stage(x0, y));
            VanGui::PushTextWrapPos(stage(x0 + cw, 0).x);
            VanGui::TextColored(p.text_dim,
                                "Starts FrontborneServer.exe on UDP %u and the local Frontborne service if it is not running. Your match is listed for players who use the same service address, and found on this network by LAN discovery.",
                                unsigned(kDefaultPort));
            VanGui::PopTextWrapPos();
            dl->PopClipRect();
        } else {
            // Hosting: address, service, copy buttons, firewall note, stop.
            const float x0 = rx + 32, cw = rw - 64;
            float y = kTop + 102;
            text(dl, font_heading(), 20, x0, y, col(p.text), info->name.c_str());
            const std::string line = app.map_title(info->map) + "  /  " + (info->mode.empty() ? std::string("TDM") : info->mode) + eng::str::format("  /  %u SLOTS", unsigned(info->slots));
            text(dl, font_bold(), 11, x0, y + 28, col(p.text_dim), upper(line).c_str());
            y += 58;
            dl->AddRectFilled(stage(x0, y), stage(x0 + cw, y + 76), VAN_COL32(15, 21, 29, 235));
            dl->AddRect(stage(x0, y), stage(x0 + cw, y + 76), col(p.gold, 0.8f), 0.0f, 0, px(1.2f));
            text(dl, font_bold(), 11, x0 + 16, y + 10, col(p.text_mute), "YOUR IP AND PORT  (give this to friends)");
            const std::string ipport = info->ip + ":" + std::to_string(unsigned(info->port));
            text(dl, font_heading(), 28, x0 + 16, y + 30, col(p.gold_bright), ipport.c_str());
            if (chip("##copyipport", x0 + cw - 140, y + 26, 124, 30, "COPY IP:PORT")) {
                VanGui::SetClipboardText(ipport.c_str());
                ui::toast(ui::Toast::Good, "Copied %s", ipport.c_str());
            }
            y += 88;
            dl->AddRectFilled(stage(x0, y), stage(x0 + cw, y + 76), VAN_COL32(15, 21, 29, 235));
            dl->AddRect(stage(x0, y), stage(x0 + cw, y + 76), col(p.bevel, 0.8f), 0.0f, 0, px(1.0f));
            text(dl, font_bold(), 11, x0 + 16, y + 10, col(p.text_mute), "SERVICE ADDRESS  (friends set this in the launcher SERVICE URL)");
            text(dl, font_heading(), 20, x0 + 16, y + 32, col(p.text), info->service.c_str());
            if (chip("##copysvc", x0 + cw - 140, y + 26, 124, 30, "COPY URL")) {
                VanGui::SetClipboardText(info->service.c_str());
                ui::toast(ui::Toast::Good, "Copied %s", info->service.c_str());
            }
            y += 90;
            text(dl, font_bold(), 11, x0, y, col(p.good), info->local_service ? "LOCAL SERVICE STARTED BY THE GAME  /  MATCH LISTED" : "MATCH LISTED WITH THE SERVICE");
            y += 22;
            dl->PushClipRect(stage(x0, y), stage(x0 + cw, y + 96), true);
            VanGui::SetCursorScreenPos(stage(x0, y));
            VanGui::PushTextWrapPos(stage(x0 + cw, 0).x);
            VanGui::TextColored(p.text_dim,
                                "Same network (LAN): the match also shows on other PCs' Servers screen by itself. Different networks: open UDP %u and UDP 27241 on the host's router and Windows Firewall to this PC, and share the IP above.",
                                unsigned(info->port));
            VanGui::PopTextWrapPos();
            dl->PopClipRect();
            y += 88;
#ifdef _WIN32
            if (chip("##fwbtn", x0, y, 252, 34, "ALLOW IN WINDOWS FIREWALL")) {
                std::string why;
                if (app.hosting_handle().allow_firewall(&why)) ui::toast(ui::Toast::Good, "The firewall now lets the server in.");
                else ui::toast(ui::Toast::Bad, "%s", why.c_str());
            }
            y += 46;
#endif
            if (chip("##stophost", x0, y, 252, 38, "STOP HOSTING")) {
                if (s.state() != Session::State::Offline) s.disconnect("left");
                app.stop_hosting();
                st.host_auto_room = false;
                st.joining = false;
                ui::toast(ui::Toast::Info, "Hosting stopped.");
            }
            text(dl, font_body(), 12, x0 + 266, y + 12, col(p.text_dim), "Server id " + std::to_string((unsigned long long)info->server_id));
        }

        // Join by IP (always available).
        {
            const float by = kBottom - 136;
            if (chip("##joinipbtn", rx + 32, by, rw - 64, 40, "JOIN BY IP / PORT")) {
                st.join_ip_open = true;
                ui::open_modal("Join by IP");
            }
            if (s.tv.signed_in && !s.dev_profile()) {
                if (chip("##authbtn", rx + 32, by + 50, rw - 64, 40, "SIGN OUT")) s.tv_sign_out();
            } else if (!s.dev_profile()) {
                if (chip("##authbtn", rx + 32, by + 50, rw - 64, 40, "SIGN IN", false, !s.tv.busy)) open_sign_in();
            }
        }

        // Join selected: bottom of the list panel.
        VanGui::SetCursorScreenPos(stage(lx + lw - 292, ly + lh - 54));
        if (ui::button(s.tv.signed_in ? "JOIN SELECTED" : "SIGN IN TO JOIN", 220, 40, Style::Primary, !st.joining && !s.tv.busy && (chosen != nullptr || !s.tv.signed_in))) enter();

        // Footer navigation.
        const float fy = 822.0f;
        float fx = kL;
        auto nav = [&](const char* id, const char* label, bool active, int ic) {
            const bool pressed = nav_item(id, fx, fy, 172, label, active, ic);
            fx += 178.0f;
            return pressed;
        };
        if (nav("##nav_home", "HOME", false, 3)) app.go(Screen::Home);
        if (nav("##nav_join", "JOIN BY IP", st.join_ip_open, 0)) {
            st.join_ip_open = true;
            ui::open_modal("Join by IP");
        }
        if (nav("##nav_refresh", "REFRESH", false, 10)) s.request_servers(app.now());
        if (nav_item("##srv_exit", 1434, fy, 102, "EXIT", false, 10)) st.confirm_quit = true;
    }
    end_area();

    const bool modal_up = st.login_open || st.joining || st.server_password_open || st.change_password_open || st.join_ip_open || s.switch_request;
    if (VanGui::IsKeyPressed(VanGuiKey_Enter) && !modal_up && !VanGui::GetIO().WantTextInput) enter();

    // Right-click a saved direct server: remove it from the list.
    if (chosen && chosen->direct && !chosen->lan && VanGui::IsMouseClicked(1) && !modal_up) {
        // Only when the pointer is over the row list panel.
        const VanVec2 m = VanGui::GetIO().MousePos;
        const VanVec2 a = stage(kL, kTop), b = stage(64 + 1000, kBottom);
        if (m.x >= a.x && m.x <= b.x && m.y >= a.y && m.y <= b.y) {
            auto& mine = app.settings().servers;
            std::erase_if(mine, [&](const ServerEntry& e) { return to_lower(e.address) == to_lower(chosen->endpoint()) || e.name == chosen->name; });
            app.save_settings();
            std::erase_if(s.servers, [&](const ListedServer& o) { return o.direct && o.name == chosen->name; });
            ui::toast(ui::Toast::Info, "Removed %s from the server list.", chosen->name.c_str());
        }
    }

    handle_nav(app, Nav::None);

    // Signing in comes first: the window opens by itself until there is an account to play as.
    if (!s.tv.signed_in && !s.tv.busy && !st.login_open && !st.sign_in_dismissed && app.screen_time() > 0.6 && app.options().autotest.empty()) {
        st.login_open = true;
        st.sign_in_dismissed = true;
    }
    if (s.tv.signed_in && st.change_password_open) change_password_modal(app);
    else if (st.login_open && !s.tv.signed_in) {
        if (!VanGui::IsPopupOpen("Sign in")) ui::open_modal("Sign in");
        sign_in_modal(app);
    } else if (st.server_password_open) server_password_modal(app);
    else if (st.joining) join_modal(app);
    if (st.join_ip_open) join_ip_modal(app);
}

}  // namespace lsf
