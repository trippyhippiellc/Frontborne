// Round 14: the reconnecting state after a dropped connection mid-match. It tries the same
// server again until the window closes; a room or the match coming back takes over the screen,
// and a match that is gone returns cleanly to Home.
void draw_reconnect(App& app) {
    Session& s = app.session();
    App::Reconnect* rc = app.reconnect_state();
    const Palette& p = pal();
    const float scale = stage_w() / kStageW;
    VanDrawList* bg = VanGui::GetBackgroundDrawList();
    bg->AddRectFilled({0, 0}, {stage_w(), stage_h()}, VAN_COL32(8, 12, 18, 255));
    bg->AddRectFilledMultiColor({0, 0}, {stage_w(), 460 * scale}, VAN_COL32(34, 48, 64, 130), VAN_COL32(20, 30, 42, 60), 0, 0);
    bg->AddRectFilled({0, 0}, {stage_w(), 4 * scale}, col(p.gold));
    emblem(bg, 800 * scale, 250 * scale, 42 * scale);
    text(bg, font_display(), 46, 800, 320, col(p.text), "RECONNECTING", Align::Center);
    if (!rc) return;
    text(bg, font_heading(), 24, 800, 392, col(p.gold_bright), rc->row.name.c_str(), Align::Center);
    const double left = std::max(0.0, rc->deadline - app.now());
    std::string status;
    if (s.signed_in() && rc->welcomed_at >= 0) status = "Back on the server: finding your room and seat...";
    else if (rc->connecting) status = "Trying to reach the match again...";
    else status = eng::str::format("Trying again in %.0f s ...", std::max(0.0, rc->next_try - app.now()));
    text(bg, font_body(), 17, 800, 432, col(p.text_dim), status.c_str(), Align::Center);
    text(bg, font_body(), 14, 800, 464, col(p.text_dim), eng::str::format("Your seat, side and stats are kept for %.0f more seconds.", std::ceil(left)).c_str(), Align::Center);
    if (!rc->note.empty()) text(bg, font_body(), 13, 800, 496, col(p.bad), rc->note.c_str(), Align::Center);
    if (begin_area("##frontborne_reconnect", 0, 0, kStageW, kStageH)) {
        VanGui::SetCursorScreenPos(stage(800 - 260, 580));
        if (ui::button("REJOIN NOW", 250, 46, Style::Primary, !rc->connecting && !s.signed_in())) app.reconnect_now();
        VanGui::SameLine();
        if (ui::button("LEAVE TO HOME", 250, 46, Style::Ghost)) app.cancel_reconnect();
        end_area();
    }
}

void draw_servers(App& app) {
    ScreenState& st = app.state();
    Session& s = app.session();
    const Palette& p = pal();

    // The service list: asked for on arriving and again every half a minute. LAN discovery runs in
    // Session::poll all the time (UDP broadcast every 2 s), so same-network servers add themselves.
    if (!s.servers_loading && app.now() - s.servers_at > 15.0) s.request_servers(app.now());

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
        if (chosen->slots && chosen->players >= chosen->slots)
            ui::toast(ui::Toast::Warning, "That match is full (%u/%u): you can enter the lobby and wait for a seat.", unsigned(chosen->players), unsigned(chosen->slots));
        else if (chosen->state == "playing")
            ui::toast(ui::Toast::Info, "That match is in progress: joining mid-game depends on the host's Free Join setting.");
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
            std::string state = r.local ? ((app.hosting() || app.hosting_online()) ? "Open" : "Ready") : r.lan ? "LAN" : live && r.slots ? condition(fill) : "-";
            VanU32 state_col = col(r.local || r.lan ? p.good : ping_colour);
            if (!r.local && r.slots && r.players >= r.slots) {
                state = "FULL";
                state_col = col(p.bad);
            } else if (!r.local && (r.state == "playing" || r.state == "waiting")) {
                state = upper(r.state);
                state_col = col(r.state == "playing" ? p.gold : p.good);
            }
            text(dl, font_bold(), 13, c_state, y + 13, state_col, state.c_str());
            std::string name = r.name;
            if (r.official) name += "  [Official]";
            else if (r.tier == u8(proto::Tier::Verified)) name += "  [Verified]";
            if (r.locked) name += "  [Locked]";
            if (r.lan) name += "  [LAN]";
            if (!r.join_code.empty()) name += "  [CODE " + r.join_code + "]";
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
            const float x0 = rx + 32, cw = rw - 64, half = (cw - 10) * 0.5f;
            const ModeInfo& hmi = mode_info(hmode);
            float y = kTop + 96;
            text(dl, font_bold(), 11, x0, y, col(p.text_mute), "GAME TYPE");
            VanGui::SetCursorScreenPos(stage(x0, y + 15));
            if (ui::stepper("##hostmode", upper(mode_name(hmode)).c_str(), mode_idx, int(modes.size()), cw, 32)) {
                st.host_mode = modes[size_t(std::clamp(mode_idx, 0, int(modes.size()) - 1))];
                st.host_map = host_maps(app, st.host_mode).front();
                st.host_goal = 0, st.host_minutes = 0;
                st.host_ranked = false;
                click_sound();
            }
            y += 50;
            text(dl, font_bold(), 11, x0, y, col(p.text_mute), "MAP");
            VanGui::SetCursorScreenPos(stage(x0, y + 15));
            if (ui::stepper("##hostmap", upper(app.map_title(maps[size_t(map_idx)])).c_str(), map_idx, int(maps.size()), cw, 32)) {
                st.host_map = maps[size_t(std::clamp(map_idx, 0, int(maps.size()) - 1))];
                click_sound();
            }
            y += 50;
            // Team size (or max players for a free-for-all) and bot fill.
            if (hmi.teams) {
                text(dl, font_bold(), 11, x0, y, col(p.text_mute), "TEAM SIZE");
                int team_idx = std::clamp(st.host_team_size, 2, 8) - 2;
                VanGui::SetCursorScreenPos(stage(x0, y + 15));
                if (ui::stepper("##hostteam", eng::str::format("%u v %u", unsigned(team_idx + 2), unsigned(team_idx + 2)).c_str(), team_idx, 7, half, 32)) {
                    st.host_team_size = std::clamp(team_idx + 2, 2, 8);
                    if (st.host_bots >= st.host_team_size * 2) st.host_bots = u8(st.host_team_size * 2 - 1);
                    click_sound();
                }
            } else {
                static const u8 slot_choices[] = {2, 4, 6, 8, 12, 16};
                int slot_idx = 3;
                for (int i = 0; i < 6; ++i)
                    if (slot_choices[i] == st.host_slots) slot_idx = i;
                text(dl, font_bold(), 11, x0, y, col(p.text_mute), "MAX PLAYERS");
                VanGui::SetCursorScreenPos(stage(x0, y + 15));
                if (ui::stepper("##hostslots", eng::str::format("%u PLAYERS", unsigned(slot_choices[slot_idx])).c_str(), slot_idx, 6, half, 32)) {
                    st.host_slots = slot_choices[size_t(std::clamp(slot_idx, 0, 5))];
                    if (st.host_bots >= st.host_slots) st.host_bots = u8(st.host_slots - 1);
                    click_sound();
                }
            }
            {
                const int max_players = hmi.teams ? st.host_team_size * 2 : int(st.host_slots);
                const int bot_max = std::max(1, max_players - 1);
                const bool bots_off = st.host_ranked || hmode == Mode::BattleRoyale;
                int bot_idx = bots_off ? 0 : std::clamp<int>(st.host_bots, 0, bot_max);
                text(dl, font_bold(), 11, x0 + half + 10, y, col(p.text_mute), "BOT FILL");
                VanGui::SetCursorScreenPos(stage(x0 + half + 10, y + 15));
                if (!bots_off && ui::stepper("##hostbots", eng::str::format("%d BOTS", bot_idx).c_str(), bot_idx, bot_max + 1, half, 32)) {
                    st.host_bots = u8(std::clamp(bot_idx, 0, bot_max));
                    click_sound();