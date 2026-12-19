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

// Round 14: join a friend's match by its short code. The service looks the code up and answers
// with the match's address, port, map, mode and state; Session hands that row back to App, which
// connects and enters the room.
void join_code_modal(App& app) {
    ScreenState& st = app.state();
    Session& s = app.session();
    const Palette& p = pal();
    if (!VanGui::IsPopupOpen("Join with code")) ui::open_modal("Join with code");
    bool open = true;
    if (!ui::begin_modal("Join with code", "JOIN A FRIEND'S MATCH", 500, 320, &open)) {
        st.join_code_open = false;
        return;
    }
    VanGui::PushTextWrapPos(0);
    VanGui::TextColored(p.text_dim, "Type the join code the host sees in their room (5 letters or digits). It works on the same Wi-Fi and over the internet.");
    VanGui::PopTextWrapPos();
    VanGui::Dummy({0, px(8)});
    VanGui::TextUnformatted("Join code");
    const bool enter = ui::input("##joincode", "ABC12", st.join_code_text, 460, false, VanGuiInputTextFlags_EnterReturnsTrue);
    const std::string code(eng::str::trim(st.join_code_text));
    const bool valid = code.size() >= 4 && code.size() <= 8;
    if (!s.join_code_error.empty() && !s.join_code_busy) VanGui::TextColored(p.bad, "%s", s.join_code_error.c_str());
    if (s.join_code_busy) VanGui::TextColored(p.text_dim, "Looking up the code...");
    VanGui::Dummy({0, px(8)});
    if (ui::button(s.join_code_busy ? "Looking up..." : "Join", 210, 42, Style::Primary, valid && !s.join_code_busy) || (enter && valid && !s.join_code_busy)) {
        s.join_code_error.clear();
        s.redeem_join_code(code);
    }
    VanGui::SameLine();
    if (ui::button("Cancel", 150, 42) || !open) {
        st.join_code_open = false;
        s.join_code_error.clear();
        VanGui::CloseCurrentPopup();
        ui::end_modal();
        return;
    }
    ui::end_modal();
}

}  // namespace
