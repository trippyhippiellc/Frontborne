                } else if (bots_off) {
                    chip("##hostbots_off", x0 + half + 10, y + 15, half, 32, hmode == Mode::BattleRoyale ? "BOTS = TARGET" : "BOTS OFF", true, false);
                }
            }
            y += 50;
            // Target score (where the rules have one) and the clock.
            if (hmi.goal_max > 0) {
                const int goal_max = std::max<int>(hmi.goal_min, hmi.goal_max);
                const int goal_step = std::max(1, int(hmi.goal_step));
                const int goal_val = st.host_goal ? std::clamp<int>(st.host_goal, hmi.goal_min, goal_max) : int(hmi.goal_default);
                text(dl, font_bold(), 11, x0, y, col(p.text_mute), hmi.rounds ? "ROUNDS TO WIN" : upper(hmi.goal_label).c_str());
                int goal_idx = std::clamp((goal_val - hmi.goal_min) / goal_step, 0, (goal_max - hmi.goal_min) / goal_step);
                const int goal_count = (goal_max - hmi.goal_min) / goal_step + 1;
                VanGui::SetCursorScreenPos(stage(x0, y + 15));
                if (ui::stepper("##hostgoal", eng::str::format("%d", hmi.goal_min + goal_idx * goal_step).c_str(), goal_idx, goal_count, half, 32)) {
                    st.host_goal = u8(std::clamp(hmi.goal_min + goal_idx * goal_step, int(hmi.goal_min), goal_max));
                    click_sound();
                }
            } else {
                text(dl, font_bold(), 11, x0, y, col(p.text_mute), "TARGET SCORE");
                chip("##hostgoal_off", x0, y + 15, half, 32, "FIXED BY MODE", true, false);
            }
            {
                const int min_val = st.host_minutes ? std::clamp<int>(st.host_minutes, 1, 30) : int(hmi.minutes_default);
                int min_idx = min_val - 1;
                text(dl, font_bold(), 11, x0 + half + 10, y, col(p.text_mute), hmi.rounds ? "ROUND TIME" : "TIME (MIN)");
                VanGui::SetCursorScreenPos(stage(x0 + half + 10, y + 15));
                if (ui::stepper("##hostmins", eng::str::format("%u MIN", unsigned(min_val)).c_str(), min_idx, 30, half, 32)) {
                    st.host_minutes = u8(std::clamp(min_idx + 1, 1, 30));
                    click_sound();
                }
            }
            y += 50;
            // Public or friends-only, and ranked rules.
            text(dl, font_bold(), 11, x0, y, col(p.text_mute), "VISIBILITY");
            {
                int pub_idx = st.host_public ? 0 : 1;
                VanGui::SetCursorScreenPos(stage(x0, y + 15));
                if (ui::stepper("##hostvis", st.host_public ? "PUBLIC (LISTED)" : "FRIENDS ONLY CODE", pub_idx, 2, half, 32)) {
                    st.host_public = pub_idx == 0;
                    click_sound();
                }
            }
            text(dl, font_bold(), 11, x0 + half + 10, y, col(p.text_mute), "RANKED");
            {
                int rank_idx = st.host_ranked ? 1 : 0;
                VanGui::SetCursorScreenPos(stage(x0 + half + 10, y + 15));
                if (ui::stepper("##hostranked", st.host_ranked ? "RANKED: ON" : "RANKED: OFF", rank_idx, 2, half, 32)) {
                    st.host_ranked = rank_idx == 1;
                    if (st.host_ranked) {
                        st.host_mode = Mode::TeamDeathmatch;
                        st.host_map = host_maps(app, st.host_mode).front();
                        st.host_goal = 0, st.host_minutes = 0;
                        st.host_bots = 0;
                    }
                    click_sound();
                }
            }
            y += 50;
            text(dl, font_bold(), 11, x0, y, col(p.text_mute), "MATCH NAME");
            VanGui::SetCursorScreenPos(stage(x0, y + 15));
            ui::input("##hostname", "your match name", st.host_name, cw - 20);
            y += 56;

            VanGui::SetCursorScreenPos(stage(x0, y));
            if (ui::button(s.tv.signed_in ? "HOST MATCH  (1 CLICK)" : "SIGN IN TO HOST", cw, 46, Style::Primary, !st.joining && !s.tv.busy)) {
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
                    r.slots = hmi.teams ? u8(std::clamp(st.host_team_size, 2, 8) * 2) : st.host_slots;
                    r.listed = st.host_public;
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
                        // Join our own hosted server; the lobby opens the room with these settings.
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
            y += 54;
            if (!st.host_error.empty()) {
                dl->PushClipRect(stage(x0, y), stage(x0 + cw, y + 62), true);
                VanGui::SetCursorScreenPos(stage(x0, y));
                VanGui::PushTextWrapPos(stage(x0 + cw, 0).x);
                VanGui::TextColored(p.bad, "%s", st.host_error.c_str());
                VanGui::PopTextWrapPos();
                dl->PopClipRect();
                y += 64;
            }
            dl->PushClipRect(stage(x0, y), stage(x0 + cw, kBottom - 150), true);
            VanGui::SetCursorScreenPos(stage(x0, y + 6));
            VanGui::PushTextWrapPos(stage(x0 + cw, 0).x);
            VanGui::TextColored(p.text_dim,
                                "One click starts FrontborneServer.exe on UDP %u and gives the match a short JOIN CODE. Friends type the code on JOIN WITH CODE. PUBLIC lists the match for everyone on the same service; FRIENDS ONLY hides it from the list and keeps the code working.",
                                unsigned(kDefaultPort));
            VanGui::PopTextWrapPos();
            dl->PopClipRect();
        } else {
            // Hosting: join code, address, service, firewall note, stop.
            const float x0 = rx + 32, cw = rw - 64;
            float y = kTop + 98;
            text(dl, font_heading(), 20, x0, y, col(p.text), info->name.c_str());
            const std::string line = app.map_title(info->map) + "  /  " + (info->mode.empty() ? std::string("TDM") : info->mode) + eng::str::format("  /  %u SLOTS", unsigned(info->slots)) +
                                     (info->listed ? "" : "  /  FRIENDS ONLY");
            text(dl, font_bold(), 11, x0, y + 26, col(p.text_dim), upper(line).c_str());
            y += 50;
            dl->AddRectFilled(stage(x0, y), stage(x0 + cw, y + 62), VAN_COL32(20, 17, 11, 235));
            dl->AddRect(stage(x0, y), stage(x0 + cw, y + 62), col(p.gold, 0.9f), 0.0f, 0, px(1.4f));
            text(dl, font_bold(), 11, x0 + 14, y + 6, col(p.text_mute), "JOIN CODE  (friends type this on JOIN WITH CODE)");
            text(dl, font_heading(), 32, x0 + 14, y + 22, col(p.gold_bright), info->join_code.empty() ? "-" : info->join_code.c_str());
            if (chip("##copycode", x0 + cw - 132, y + 16, 120, 30, "COPY CODE")) {
                VanGui::SetClipboardText(info->join_code.c_str());
                ui::toast(ui::Toast::Good, "Copied join code %s", info->join_code.c_str());
            }
            y += 72;
            dl->AddRectFilled(stage(x0, y), stage(x0 + cw, y + 52), VAN_COL32(15, 21, 29, 235));
            dl->AddRect(stage(x0, y), stage(x0 + cw, y + 52), col(p.bevel, 0.8f), 0.0f, 0, px(1.0f));
            text(dl, font_bold(), 11, x0 + 14, y + 6, col(p.text_mute), "YOUR IP AND PORT");
            const std::string ipport = info->ip + ":" + std::to_string(unsigned(info->port));
            text(dl, font_heading(), 20, x0 + 14, y + 22, col(p.text), ipport.c_str());
            if (chip("##copyipport", x0 + cw - 132, y + 12, 120, 28, "COPY IP:PORT")) {
                VanGui::SetClipboardText(ipport.c_str());
                ui::toast(ui::Toast::Good, "Copied %s", ipport.c_str());
            }
            y += 60;
            dl->AddRectFilled(stage(x0, y), stage(x0 + cw, y + 46), VAN_COL32(15, 21, 29, 235));
            dl->AddRect(stage(x0, y), stage(x0 + cw, y + 46), col(p.bevel, 0.8f), 0.0f, 0, px(1.0f));
            text(dl, font_bold(), 11, x0 + 14, y + 5, col(p.text_mute), "SERVICE ADDRESS");
            text(dl, font_heading(), 16, x0 + 14, y + 21, col(p.text), info->service.c_str());
            y += 54;
            text(dl, font_bold(), 11, x0, y, col(p.good), info->local_service ? "LOCAL SERVICE STARTED BY THE GAME  /  MATCH READY" : "MATCH READY");
            y += 18;
            dl->PushClipRect(stage(x0, y), stage(x0 + cw, y + 64), true);
            VanGui::SetCursorScreenPos(stage(x0, y));
            VanGui::PushTextWrapPos(stage(x0 + cw, 0).x);
            VanGui::TextColored(p.text_dim,
                                "Same Wi-Fi: the match also shows on other PCs' Servers screen by itself. Different networks: open UDP %u and UDP 27241 on the host's router and Windows Firewall to this PC (see HOSTING.md). Friends can use the join code either way.",
                                unsigned(info->port));
            VanGui::PopTextWrapPos();
            dl->PopClipRect();
            y += 68;
#ifdef _WIN32
            if (chip("##fwbtn", x0, y, 252, 32, "ALLOW IN WINDOWS FIREWALL")) {
                std::string why;
                if (app.hosting_handle().allow_firewall(&why)) ui::toast(ui::Toast::Good, "The firewall now lets the server in.");
                else ui::toast(ui::Toast::Bad, "%s", why.c_str());
            }
            y += 40;
#endif
            if (chip("##stophost", x0, y, 252, 34, "STOP HOSTING")) {
                if (s.state() != Session::State::Offline) s.disconnect("left");
                app.stop_hosting();
                st.host_auto_room = false;
                st.joining = false;
                ui::toast(ui::Toast::Info, "Hosting stopped.");
            }
            text(dl, font_body(), 12, x0 + 266, y + 10, col(p.text_dim), "Server id " + std::to_string((unsigned long long)info->server_id));
        }

        // Join with code / join by IP (always available).
        {
            const float by = kBottom - 136, half = (rw - 74) * 0.5f;
            if (chip("##joincodebtn", rx + 32, by, half, 40, "JOIN WITH CODE")) {
                st.join_code_open = true;
                st.join_code_error.clear();
                ui::open_modal("Join with code");
            }
            if (chip("##joinipbtn", rx + 32 + half + 10, by, half, 40, "JOIN BY IP / PORT")) {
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

    const bool modal_up = st.login_open || st.joining || st.server_password_open || st.change_password_open || st.join_ip_open || st.join_code_open || s.switch_request;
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
    if (st.join_code_open) join_code_modal(app);
}

}  // namespace lsf
