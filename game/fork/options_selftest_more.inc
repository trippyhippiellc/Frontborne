// Part 2 of fork/options_selftest.cpp: save/reload round trip, old settings file, per-page
// Default button. Included inside main().
// 5. Save and reload round trip of every value the Options rows set.
{
    Settings e;
    e.fov = opt::snap(97.4f, opt::kFov), e.brightness = 1.25f, e.max_fps = 165;
    e.sensitivity = opt::snap(2.37f, opt::kSensitivity), e.ads_sensitivity = opt::snap(0.63f, opt::kAdsSensitivity);
    e.scope_speed = 1.45f, e.ads_fov = 57.0f, e.viewmodel_fov = 64.0f, e.invert_mouse = true, e.scope_hold = true;
    e.master_volume = 0.55f, e.effects_volume = 0.40f, e.music_volume = 0.35f, e.ui_volume = 0.60f, e.ambience_volume = 0.25f, e.announcer_volume = 0.90f;
    e.lobby_music = false, e.third_person = false, e.third_person_right = false, e.third_person_distance = 210.0f;
    e.pad.enabled = false, e.pad.look = 1.75f, e.pad.look_vertical = 0.85f, e.pad.invert_y = true, e.pad.dead_move = 0.12f, e.pad.dead_look = 0.08f;
    e.pad.swap_sticks = true, e.pad.vibration = false, e.binds[size_t(Action::Knee)] = 'C', e.pad.binds[size_t(Action::Reload)] = eng::kPadY;
    CHECK(e.save());
    Settings b;
    b.load();
    CHECK(near(b.fov, 97.0f) && near(b.brightness, 1.25f) && b.max_fps == 165);
    CHECK(near(b.sensitivity, 2.35f) && near(b.ads_sensitivity, 0.65f) && near(b.scope_speed, 1.45f) && near(b.ads_fov, 57.0f) && near(b.viewmodel_fov, 64.0f));
    CHECK(b.invert_mouse && b.scope_hold && !b.lobby_music);
    CHECK(near(b.master_volume, 0.55f) && near(b.effects_volume, 0.40f) && near(b.music_volume, 0.35f) && near(b.ui_volume, 0.60f));
    CHECK(near(b.ambience_volume, 0.25f) && near(b.announcer_volume, 0.90f));
    CHECK(!b.third_person && !b.third_person_right && near(b.third_person_distance, 210.0f));
    CHECK(!b.pad.enabled && near(b.pad.look, 1.75f) && near(b.pad.look_vertical, 0.85f) && b.pad.invert_y);
    CHECK(near(b.pad.dead_move, 0.12f) && near(b.pad.dead_look, 0.08f) && b.pad.swap_sticks && !b.pad.vibration);
    CHECK(b.binds[size_t(Action::Knee)] == 'C' && b.bind(Action::Walk) == VK_LSHIFT && b.pad.binds[size_t(Action::Reload)] == eng::kPadY);
    CHECK(b.save());
    Settings again;
    again.load();
    CHECK(near(again.fov, b.fov) && near(again.sensitivity, b.sensitivity) && near(again.ads_sensitivity, b.ads_sensitivity) &&
          near(again.ambience_volume, b.ambience_volume) && near(again.announcer_volume, b.announcer_volume) &&
          near(again.third_person_distance, b.third_person_distance) && again.third_person == b.third_person &&
          again.third_person_right == b.third_person_right && again.pad.look == b.pad.look);
}

// 6. An old settings file still loads: no third_person_right / third_person_distance yet, Shift
// crouching and Ctrl walking (no binds_version). Old values are kept; the new rows take defaults.
{
    put("# Soldier Front Legacy settings (written by the game)\n"
        "fov = 90\nsensitivity = 1.50\nads_sensitivity = 0.80\nads_fov = 70\nscope_speed = 1.20\ninvert_mouse = true\n"
        "master_volume = 0.80\neffects_volume = 0.70\nmusic_volume = 0.50\nui_volume = 0.90\nambience_volume = 0.40\nannouncer_volume = 0.60\n"
        "third_person = false\nalways_run = true\nbind_walk = LCTRL\nbind_knee = LSHIFT\npad = true\npad_look = 1.40\n");
    Settings o;
    o.load();
    CHECK(near(o.fov, 90.0f) && near(o.sensitivity, 1.50f) && near(o.ads_sensitivity, 0.80f) && near(o.ads_fov, 70.0f) && near(o.scope_speed, 1.20f));
    CHECK(o.invert_mouse && near(o.master_volume, 0.80f) && near(o.effects_volume, 0.70f) && near(o.music_volume, 0.50f) && near(o.ui_volume, 0.90f));
    CHECK(near(o.ambience_volume, 0.40f) && near(o.announcer_volume, 0.60f) && !o.third_person);
    CHECK(o.third_person_right && near(o.third_person_distance, 170.0f));
    CHECK(o.binds[size_t(Action::Knee)] == VK_LCONTROL && o.binds[size_t(Action::Walk)] == VK_LSHIFT);
    CHECK(near(o.pad.look, 1.40f) && o.pad.enabled && !o.always_run);
}

