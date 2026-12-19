// Part of fork/options_selftest.cpp: the per-page Default button (reset_section / section_of).
// 7. Per-page Default button: reset_section restores only the page in front, and section_of maps
// every System / Controls / Macro page to its section.
{
    CHECK(opt::section_of(0, 0, 0) == opt::Section::Display && opt::section_of(0, 1, 0) == opt::Section::Graphics &&
          opt::section_of(0, 2, 0) == opt::Section::Sound && opt::section_of(0, 3, 0) == opt::Section::Game &&
          opt::section_of(0, 4, 0) == opt::Section::Crosshair && opt::section_of(0, 5, 0) == opt::Section::Fidelity);
    CHECK(opt::section_of(1, 0, 0) == opt::Section::Keys && opt::section_of(1, 0, 1) == opt::Section::Controller &&
          opt::section_of(1, 0, 2) == opt::Section::Radio && opt::section_of(1, 0, 3) == opt::Section::MatchKeys &&
          opt::section_of(1, 0, 4) == opt::Section::Touch && opt::section_of(2, 0, 0) == opt::Section::Macro);
    const Settings d;
    {
        Settings e;
        disturb(e);
        opt::reset_section(e, opt::Section::Display);
        CHECK(near(e.fov, d.fov) && near(e.brightness, d.brightness) && e.max_fps == d.max_fps && e.vsync == d.vsync);
        CHECK(near(e.master_volume, 0.5f) && near(e.sensitivity, 2.5f));
    }
    {
        Settings e;
        disturb(e);
        opt::reset_section(e, opt::Section::Sound);
        CHECK(near(e.master_volume, d.master_volume) && near(e.effects_volume, d.effects_volume) && near(e.music_volume, d.music_volume) &&
              near(e.ui_volume, d.ui_volume) && near(e.ambience_volume, d.ambience_volume) && near(e.announcer_volume, d.announcer_volume) &&
              e.lobby_music == d.lobby_music && e.radio_voice == d.radio_voice);
        CHECK(near(e.fov, 95.0f) && near(e.sensitivity, 2.5f));
    }
    {
        Settings e;
        disturb(e);
        opt::reset_section(e, opt::Section::Game);
        CHECK(e.always_run == d.always_run && e.hide_weapon == d.hide_weapon && e.auto_switch == d.auto_switch && e.scope_hold == d.scope_hold &&
              near(e.viewmodel_fov, d.viewmodel_fov) && e.third_person == d.third_person && e.third_person_right == d.third_person_right &&
              near(e.third_person_distance, d.third_person_distance) && e.show_fps == d.show_fps && e.show_netgraph == d.show_netgraph &&
              e.damage_numbers == d.damage_numbers && e.remember == d.remember && e.sharp_ui == d.sharp_ui);
        CHECK(near(e.ambience_volume, 0.25f) && near(e.sensitivity, 2.5f));
    }
    {
        Settings e;
        disturb(e);
        opt::reset_section(e, opt::Section::Keys);
        CHECK(near(e.sensitivity, d.sensitivity) && near(e.ads_sensitivity, d.ads_sensitivity) && near(e.scope_speed, d.scope_speed) &&
              near(e.ads_fov, d.ads_fov) && e.invert_mouse == d.invert_mouse && e.binds == d.binds);
        CHECK(!e.pad.enabled && near(e.pad.look, 1.8f));
    }
    {
        Settings e;
        disturb(e);
        opt::reset_section(e, opt::Section::Controller);
        CHECK(e.pad.enabled == d.pad.enabled && near(e.pad.look, d.pad.look) && e.pad.binds == d.pad.binds && e.binds[size_t(Action::Knee)] == 'C');
    }
    {
        Settings e;
        disturb(e);
        opt::reset_section(e, opt::Section::MatchKeys);
        CHECK(e.binds[size_t(Action::HideHud)] == d.binds[size_t(Action::HideHud)] && e.binds[size_t(Action::Knee)] == 'C');
    }
    {
        Settings e;
        disturb(e);
        opt::reset_section(e, opt::Section::Crosshair);
        CHECK(e.crosshair == d.crosshair && e.show_fps == false && near(e.fov, 95.0f));
        opt::reset_section(e, opt::Section::Graphics);
        CHECK(e.antialiasing == d.antialiasing && e.texture_filter == d.texture_filter && e.shadows == d.shadows && e.blood == d.blood &&
              e.bullet_marks == d.bullet_marks && e.hide_weapon == true);
        opt::reset_section(e, opt::Section::Touch);
        CHECK(e.touch.enabled == d.touch.enabled && e.show_fps == false);
        opt::reset_section(e, opt::Section::Radio);
        CHECK(near(e.fov, 95.0f) && near(e.master_volume, 0.5f));
        opt::reset_section(e, opt::Section::Macro);
        CHECK(e.macros == d.macros && e.global_chat == d.global_chat && near(e.fov, 95.0f));
    }
}
