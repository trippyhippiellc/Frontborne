// Frontborne Home menu: the modern landing screen. It replaces the old lobby backdrop for the
// player's first screen and routes into the existing game screens (This PC server, channels,
// lobby, rooms, bots, shops and matches) without changing them.
//
// Tiles: the game types this build really supports (Team Deathmatch, Single Battle, Team Battle,
// Sniper Mode, Training), Settings, and a Social area for Friends and Clans. Battle Royale and
// Ranked are not game modes in OpenSF's protocol yet, so they are named as not present rather
// than shown as fake buttons. The Social area is honest about being offline in the dev profile.
#include "Game/Screens/Screens.hpp"

#include "Game/Ui/Ui.hpp"

#include "Engine/Core/Strings.hpp"

#include <vangui/vangui.h>

#include <algorithm>
#include <string>

namespace lsf {

using namespace ui;

namespace {

constexpr float kLeftX = 64.0f;
constexpr float kColX = 600.0f;
constexpr float kTileW = 456.0f;
constexpr float kTileH = 150.0f;
constexpr float kGap = 20.0f;

bool home_tile(const char* id, float x, float y, float w, float h, const char* kicker, const char* title, const char* desc, const char* action,
               bool primary) {
    const Palette& p = pal();
    VanGui::SetCursorScreenPos(stage(x, y));
    const bool pressed = VanGui::InvisibleButton(id, {px(w), px(h)});
    const bool hovered = VanGui::IsItemHovered();
    const bool held = VanGui::IsItemActive();
    const std::string warm_key = std::string("home.warm.") + id;
    const float warm = follow(warm_key.c_str(), hovered ? 1.0f : 0.0f, 0.12f);
    VanDrawList* dl = VanGui::GetWindowDrawList();
    const VanVec2 a = stage(x, y), b = stage(x + w, y + h);
    VanVec4 top = primary ? VanVec4(0.19f, 0.24f, 0.16f, 1.0f) : VanVec4(0.12f, 0.145f, 0.125f, 1.0f);
    VanVec4 bot = primary ? VanVec4(0.085f, 0.105f, 0.08f, 1.0f) : VanVec4(0.06f, 0.072f, 0.063f, 1.0f);
    top = mix(top, VanVec4(0.38f, 0.31f, 0.16f, 1.0f), warm * 0.55f);
    bot = mix(bot, VanVec4(0.15f, 0.13f, 0.075f, 1.0f), warm * 0.55f);
    if (held) top = mix(top, VanVec4(0.04f, 0.04f, 0.035f, 1.0f), 0.5f);
    dl->AddRectFilled(stage(x + 3, y + 4), stage(x + w + 3, y + h + 4), VAN_COL32(0, 0, 0, 120));
    dl->AddRectFilledMultiColor(a, b, col(top), col(top), col(bot), col(bot));
    dl->AddRectFilled(stage(x + 1, y + 1), stage(x + w - 1, y + 3), col(mix(p.gold, p.gold_bright, warm), 0.55f + 0.45f * warm));
    dl->AddRect(a, b, col(mix(primary ? p.gold : VanVec4(0.23f, 0.27f, 0.23f, 1.0f), p.gold_bright, warm), 0.45f + 0.55f * warm), 0.0f, 0, px(1.5f));
    dl->AddRectFilled(stage(x + 1, y + 1), stage(x + 5, y + h - 1), col(mix(p.gold, p.gold_bright, warm)));
    text(dl, font_bold(), 13, x + 24, y + 18, col(warm > 0.5f ? p.gold_bright : p.gold), kicker);
    text(dl, font_heading(), 30, x + 24, y + 40, col(p.text), title);
    if (desc && *desc) text(dl, font_body(), 15, x + 24, y + 86, col(p.text_dim), desc);
    if (action && *action) text(dl, font_bold(), 14, x + w - 24, y + h - 34, col(mix(p.gold, p.gold_bright, warm)), action, Align::Right);
    if (pressed) click_sound();
    return pressed;
}

bool home_chip(const char* id, float x, float y, float w, float h, const char* label, const char* sub, bool active) {
    const Palette& p = pal();
    VanGui::SetCursorScreenPos(stage(x, y));
    const bool pressed = VanGui::InvisibleButton(id, {px(w), px(h)});
    const bool hovered = VanGui::IsItemHovered();
    const std::string warm_key = std::string("home.chip.") + id;
    const float warm = follow(warm_key.c_str(), hovered ? 1.0f : 0.0f, 0.12f);
    VanDrawList* dl = VanGui::GetWindowDrawList();
    const VanVec2 a = stage(x, y), b = stage(x + w, y + h);
    const VanVec4 base = active ? VanVec4(0.22f, 0.25f, 0.14f, 1.0f) : VanVec4(0.10f, 0.12f, 0.105f, 0.95f);
    const VanVec4 fill = mix(base, VanVec4(0.34f, 0.28f, 0.15f, 1.0f), warm * 0.55f);
    dl->AddRectFilled(a, b, col(fill));
    dl->AddRect(a, b, col(mix(active ? p.gold : VanVec4(0.24f, 0.28f, 0.24f, 1.0f), p.gold_bright, warm), 0.6f + 0.4f * warm), 0.0f, 0, px(1.5f));
    text(dl, font_bold(), 16, x + 18, y + 12, col(active || warm > 0.4f ? p.gold_bright : p.text), label);
    if (sub && *sub) text(dl, font_body(), 12, x + 18, y + 36, col(p.text_dim), sub);
    if (pressed) click_sound();
    return pressed;
}

void start_mode(App& app, Mode mode) {
    ScreenState& st = app.state();
    st.home_social = 0;
    st.home_mode = mode;
    st.home_auto_join = true;
    st.home_auto_room = true;
    for (const App::ServerRow& row : app.servers()) {
        if (row.local) {
            app.connect(row);
            return;
        }
    }
    st.home_auto_join = false;
    st.home_auto_room = false;
    toast(Toast::Bad, "This build cannot start a local This PC server.");
}

void draw_social(App& app, VanDrawList* dl) {
    ScreenState& st = app.state();
    Session& s = app.session();
    const Palette& p = pal();
    const float x = kColX, y = 140.0f, w = kTileW * 2 + kGap, h = 500.0f;
    dl->AddRectFilled(stage(x + 4, y + 5), stage(x + w + 4, y + h + 5), VAN_COL32(0, 0, 0, 120));
    dl->AddRectFilledMultiColor(stage(x, y), stage(x + w, y + h), col(VanVec4(0.10f, 0.13f, 0.11f, 1.0f)), col(VanVec4(0.10f, 0.13f, 0.11f, 1.0f)),
                                col(VanVec4(0.055f, 0.068f, 0.06f, 1.0f)), col(VanVec4(0.055f, 0.068f, 0.06f, 1.0f)));
    dl->AddRectFilled(stage(x + 1, y + 1), stage(x + w - 1, y + 4), col(p.gold));
    dl->AddRect(stage(x, y), stage(x + w, y + h), col(p.bevel), 0.0f, 0, px(1.5f));
    text(dl, font_bold(), 13, x + 28, y + 24, col(p.gold), st.home_social == 1 ? "SOCIAL / FRIENDS" : "SOCIAL / CLAN");
    text(dl, font_heading(), 34, x + 28, y + 48, col(p.text), st.home_social == 1 ? "Friends" : "Clan");
    dl->AddLine(stage(x + 28, y + 104), stage(x + w - 28, y + 104), col(p.gold, 0.35f), px(1.0f));
    text(dl, font_body(), 18, x + 28, y + 132, col(p.text), eng::str::format("Local dev profile: %s", s.tv.code_name.empty() ? "Recruit" : s.tv.code_name.c_str()).c_str());
    text(dl, font_body(), 17, x + 28, y + 172, col(p.text_dim),
         st.home_social == 1 ? "No friends list is available in the offline dev profile."
                             : "No clan is available in the offline dev profile.");
    text(dl, font_body(), 17, x + 28, y + 204, col(p.text_dim), "Friends, messages and clans need Frontborne accounts and an online service.");
    text(dl, font_body(), 17, x + 28, y + 236, col(p.text_dim), "This build does not invent them and does not call Team Vanilla.");
    text(dl, font_body(), 15, x + 28, y + 300, col(p.text_mute), "The area is ready for Frontborne's own account service later.");
    if (home_chip("##social_friends", x + 28, y + h - 84, 230, 58, "FRIENDS", "Offline", st.home_social == 1)) st.home_social = 1;
    if (home_chip("##social_clan", x + 278, y + h - 84, 230, 58, "CLAN", "Offline", st.home_social == 2)) st.home_social = 2;
    if (home_chip("##social_back", x + w - 258, y + h - 84, 230, 58, "BACK TO PLAY", "Deploy tiles", false)) st.home_social = 0;
}

}  // namespace

void draw_home(App& app) {
    ScreenState& st = app.state();
    Session& s = app.session();
    const Palette& p = pal();

    // Dark military backdrop with a quiet diagonal accent, drawn under everything.
    VanDrawList* bg = VanGui::GetBackgroundDrawList();
    bg->AddRectFilledMultiColor(stage(0, 0), stage(kStageW, kStageH), VAN_COL32(18, 26, 21, 255), VAN_COL32(13, 19, 15, 255), VAN_COL32(7, 10, 8, 255),
                                VAN_COL32(9, 13, 10, 255));
    bg->AddRectFilledMultiColor(stage(0, 0), stage(548, kStageH), VAN_COL32(31, 43, 34, 255), VAN_COL32(18, 26, 21, 255), VAN_COL32(10, 14, 11, 255),
                                VAN_COL32(11, 16, 12, 255));
    bg->AddRectFilled(stage(548, 0), stage(552, kStageH), VAN_COL32(214, 172, 86, 80));
    bg->AddRectFilled(stage(0, 108), stage(kStageW, 110), col(p.gold, 0.30f));

    if (!begin_area("##frontborne_home", 0, 0, kStageW, kStageH)) return;
    VanDrawList* dl = VanGui::GetWindowDrawList();

    // Header.
    text(dl, font_display(), 42, kLeftX, 26, col(p.gold_bright), "FRONTBORNE");
    text(dl, font_bold(), 12, kLeftX + 310, 50, col(p.text_dim), "TACTICAL FPS  /  COMMAND CENTER");
    // Profile chip.
    const float px0 = 1136, py0 = 24, pw = 400, ph = 64;
    dl->AddRectFilled(stage(px0, py0), stage(px0 + pw, py0 + ph), VAN_COL32(10, 14, 12, 220));
    dl->AddRect(stage(px0, py0), stage(px0 + pw, py0 + ph), col(p.bevel), 0.0f, 0, px(1.5f));
    dl->AddRectFilled(stage(px0, py0), stage(px0 + 5, py0 + ph), col(p.gold));
    text(dl, font_bold(), 12, px0 + 22, py0 + 10, col(p.gold), s.dev_profile() ? "OFFLINE DEV PROFILE" : "FRONTBORNE PROFILE");
    text(dl, font_heading(), 24, px0 + 22, py0 + 28, col(p.text), (s.tv.code_name.empty() ? "Recruit" : s.tv.code_name).c_str());
    text(dl, font_body(), 13, px0 + pw - 20, py0 + 32, col(s.dev_profile() ? p.lime : p.text_dim), s.dev_profile() ? "No Team Vanilla account" : "Signed in", Align::Right);

    // Left hero column.
    const float hy = 156;
    text(dl, font_bold(), 13, kLeftX, hy, col(p.lime), "DEPLOYMENT");
    text(dl, font_display(), 56, kLeftX, hy + 26, col(p.text), "Pick your fight.");
    dl->AddLine(stage(kLeftX, hy + 112), stage(kLeftX + 92, hy + 112), col(p.gold), px(3.0f));
    const bool offline = s.dev_profile();
    text(dl, font_body(), 18, kLeftX, hy + 136, col(p.text_dim), offline ? "You are signed in on this PC. No Team Vanilla account." : "Choose a game type to start on This PC.");
    text(dl, font_body(), 18, kLeftX, hy + 166, col(p.text_dim), offline ? "Pick a tile, check the room, and start against bots." : "You can change the mode, map and bots in the room.");

    // Status box.
    const float sy = hy + 232;
    dl->AddRectFilled(stage(kLeftX, sy), stage(kLeftX + 440, sy + 210), VAN_COL32(8, 12, 10, 200));
    dl->AddRect(stage(kLeftX, sy), stage(kLeftX + 440, sy + 210), col(p.bevel, 0.8f), 0.0f, 0, px(1.5f));
    text(dl, font_bold(), 13, kLeftX + 22, sy + 20, col(p.gold), offline ? "LOCAL DEV BYPASS ACTIVE" : "LOCAL SERVER");
    text(dl, font_body(), 16, kLeftX + 22, sy + 52, col(p.text), "This PC server: bots, rooms and matches.");
    text(dl, font_body(), 16, kLeftX + 22, sy + 80, col(p.text), offline ? "Nothing played here counts toward rank." : "Sign in to join other servers.");
    text(dl, font_body(), 16, kLeftX + 22, sy + 108, col(p.text_dim), "No Team Vanilla account or service is used.");
    dl->AddLine(stage(kLeftX + 22, sy + 146), stage(kLeftX + 418, sy + 146), col(p.text_mute, 0.6f), px(1.0f));
    text(dl, font_bold(), 12, kLeftX + 22, sy + 160, col(p.text_dim), "NOT IN THIS BUILD");
    text(dl, font_body(), 15, kLeftX + 22, sy + 180, col(p.text_dim), "Battle Royale and Ranked are not game modes here yet.");

    if (st.home_social != 0) {
        draw_social(app, dl);
    } else {
        // Deploy tiles: 2 columns x 3 rows, the game types this build supports + Settings.
        const float x0 = kColX, y0 = 140.0f;
        const float x1 = x0 + kTileW + kGap;
        if (home_tile("##tile_tdm", x0, y0, kTileW, kTileH, "CORE  /  TEAM", "Team Deathmatch", "Team fight. First team to the point goal. Respawns on.",
                      "DEPLOY >", true))
            start_mode(app, Mode::TeamDeathmatch);
        if (home_tile("##tile_sb", x1, y0, kTileW, kTileH, "SOLO  /  FREE FOR ALL", "Single Battle", "Every soldier for themselves. First to the kill goal.",
                      "DEPLOY >", false))
            start_mode(app, Mode::SingleBattle);
        if (home_tile("##tile_tb", x0, y0 + (kTileH + kGap), kTileW, kTileH, "ROUNDS  /  OBJECTIVE", "Team Battle",
                      "Objective rounds on the map: blast, capture, flee or dual.", "DEPLOY >", false))
            start_mode(app, Mode::TeamBattle);
        if (home_tile("##tile_sniper", x1, y0 + (kTileH + kGap), kTileW, kTileH, "MARKSMAN  /  TEAM", "Sniper Mode",
                      "Sniper rifles only. First team to the kill goal.", "DEPLOY >", false))
            start_mode(app, Mode::Sniper);
        if (home_tile("##tile_training", x0, y0 + 2 * (kTileH + kGap), kTileW, kTileH, "PRACTICE  /  BOTS", "Training",
                      "Training room against bots. No wear, no rank progress.", "DEPLOY >", true))
            start_mode(app, Mode::Training);
        if (home_tile("##tile_settings", x1, y0 + 2 * (kTileH + kGap), kTileW, kTileH, "SYSTEM", "Settings",
                      "Display, graphics, sound, controls and controller.", "OPEN >", false))
            open_settings(app, 0, 0);

        // Social / Friends / Clan area.
        const float soc_y = y0 + 3 * (kTileH + kGap) + 8;
        dl->AddRectFilled(stage(kColX, soc_y), stage(kColX + 2 * kTileW + kGap, soc_y + 128), VAN_COL32(9, 13, 11, 185));
        dl->AddRect(stage(kColX, soc_y), stage(kColX + 2 * kTileW + kGap, soc_y + 128), col(p.bevel, 0.8f), 0.0f, 0, px(1.5f));
        text(dl, font_bold(), 13, kColX + 22, soc_y + 18, col(p.gold), "SOCIAL");
        text(dl, font_heading(), 24, kColX + 22, soc_y + 40, col(p.text), "Friends & Clan");
        text(dl, font_body(), 14, kColX + 22, soc_y + 80, col(p.text_dim), offline ? "Offline in the dev profile. Opens a local panel; no network calls." : "Friends, messages and clan.");
        if (home_chip("##social_open_friends", kColX + 372, soc_y + 34, 174, 60, "FRIENDS", "Open", false)) st.home_social = 1;
        if (home_chip("##social_open_clan", kColX + 558, soc_y + 34, 174, 60, "CLAN", "Open", false)) st.home_social = 2;
        if (home_chip("##social_open_hub", kColX + 744, soc_y + 34, 170, 60, "SOCIAL", "Open", false)) st.home_social = 1;
    }
    end_area();

    // Footer actions, outside the area.
    if (button_at("##home_servers", "Browse servers (old list)", kLeftX, 700, 320, 48, Style::Normal)) {
        if (app.session().state() != Session::State::Offline) app.session().disconnect("left");
        app.go(Screen::Servers);
    }
    if (button_at("##home_exit", "Exit Frontborne", kLeftX, 760, 320, 48, Style::Danger)) st.confirm_quit = true;
    text(bg, font_body(), 13, kLeftX, 846, col(p.text_mute), "Frontborne first build  /  Soldier Front Legacy data  /  offline dev profile");

    // Settings, Leave and other shared dialogs are drawn by App after the screen.
    handle_nav(app, Nav::None);
}

}  // namespace lsf
