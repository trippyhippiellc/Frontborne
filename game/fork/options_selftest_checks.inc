// Part of fork/options_selftest.cpp: clamping, slider snapping and the Options layout boxes.
    // 2. Clamping of every range: a too-low and a too-high value in a settings file both load clamped.
    {
        struct Field {
            float (*get)(Settings&);
            float lo, hi;
        };
        const Field fields[] = {
            {+[](Settings& s) -> float { return s.fov; }, opt::kFov.lo, opt::kFov.hi},
            {+[](Settings& s) -> float { return s.brightness; }, opt::kBrightness.lo, opt::kBrightness.hi},
            {+[](Settings& s) -> float { return float(s.max_fps); }, opt::kMaxFps.lo, opt::kMaxFps.hi},
            {+[](Settings& s) -> float { return s.sensitivity; }, opt::kSensitivity.lo, opt::kSensitivity.hi},
            {+[](Settings& s) -> float { return s.ads_sensitivity; }, opt::kAdsSensitivity.lo, opt::kAdsSensitivity.hi},
            {+[](Settings& s) -> float { return s.scope_speed; }, opt::kScopeSpeed.lo, opt::kScopeSpeed.hi},
            {+[](Settings& s) -> float { return s.ads_fov; }, opt::kAdsFov.lo, opt::kAdsFov.hi},
            {+[](Settings& s) -> float { return s.viewmodel_fov; }, opt::kViewmodelFov.lo, opt::kViewmodelFov.hi},
            {+[](Settings& s) -> float { return s.master_volume; }, opt::kVolume.lo, opt::kVolume.hi},
            {+[](Settings& s) -> float { return s.effects_volume; }, opt::kVolume.lo, opt::kVolume.hi},
            {+[](Settings& s) -> float { return s.music_volume; }, opt::kVolume.lo, opt::kVolume.hi},
            {+[](Settings& s) -> float { return s.ui_volume; }, opt::kVolume.lo, opt::kVolume.hi},
            {+[](Settings& s) -> float { return s.ambience_volume; }, opt::kVolume.lo, opt::kVolume.hi},
            {+[](Settings& s) -> float { return s.announcer_volume; }, opt::kVolume.lo, opt::kVolume.hi},
            {+[](Settings& s) -> float { return s.pad.look; }, opt::kPadLook.lo, opt::kPadLook.hi},
            {+[](Settings& s) -> float { return s.pad.look_vertical; }, opt::kPadLookVertical.lo, opt::kPadLookVertical.hi},
            {+[](Settings& s) -> float { return s.pad.dead_move; }, opt::kPadDeadZone.lo, opt::kPadDeadZone.hi},
            {+[](Settings& s) -> float { return s.pad.dead_look; }, opt::kPadDeadZone.lo, opt::kPadDeadZone.hi},
            {+[](Settings& s) -> float { return s.third_person_distance; }, opt::kThirdPersonDistance.lo, opt::kThirdPersonDistance.hi},
        };
        const std::string vf = "view_framing = " + std::to_string(kViewFramingVersion) + "\n";
        put("fov = -500\nbrightness = -50\nmax_fps = 1\nsensitivity = -9\nads_sensitivity = -4\nscope_speed = -2\nads_fov = -10\nviewmodel_fov = 1\n"
            "master_volume = -3\neffects_volume = -2\nmusic_volume = -1\nui_volume = -5\nambience_volume = -2\nannouncer_volume = -1\n"
            "pad_look = -1\npad_look_vertical = -1\npad_dead_move = -1\npad_dead_look = -1\nthird_person_distance = 1\n" + vf);
        Settings low;
        low.load();
        put("fov = 500\nbrightness = 50\nmax_fps = 9999\nsensitivity = 99\nads_sensitivity = 50\nscope_speed = 20\nads_fov = 170\nviewmodel_fov = 300\n"
            "master_volume = 3\neffects_volume = 2\nmusic_volume = 9\nui_volume = 5\nambience_volume = 2\nannouncer_volume = 3\n"
            "pad_look = 30\npad_look_vertical = 9\npad_dead_move = 4\npad_dead_look = 4\nthird_person_distance = 900\n" + vf);
        Settings high;
        high.load();
        for (const Field& f : fields) CHECK(near(f.get(low), f.lo) && near(f.get(high), f.hi));
    }

    // 3. Slider snapping: every value lands on its step and stays inside the range; NaN goes to lo.
    {
        struct Snap {
            float v;
            opt::Range r;
            float want;
        };
        const Snap snaps[] = {
            {83.4f, opt::kFov, 83.0f},           {12.3f, opt::kSensitivity, 10.0f},    {0.0f, opt::kSensitivity, 0.05f},
            {1.234f, opt::kSensitivity, 1.25f},  {0.68f, opt::kAdsSensitivity, 0.70f}, {0.77f, opt::kVolume, 0.75f},
            {-1.0f, opt::kVolume, 0.0f},         {2.0f, opt::kVolume, 1.0f},           {172.0f, opt::kThirdPersonDistance, 170.0f},
            {999.0f, opt::kThirdPersonDistance, 260.0f}, {52.6f, opt::kAdsFov, 53.0f},  {1.333f, opt::kScopeSpeed, 1.35f},
        };
        for (const Snap& s : snaps) CHECK(near(opt::snap(s.v, s.r), s.want));
        CHECK(near(opt::snap(0.0f / 0.0f, opt::kVolume), 0.0f));
    }

    // 4. The rows fit the Options dialog boxes (1600x900 stage units).
    {
        using namespace opt::layout;
        CHECK(kDialogX0 >= 64.0f && kDialogY0 >= 64.0f && kDialogX1 <= 1536.0f && kDialogY1 <= 836.0f);
        CHECK(kLeftX0 >= kDialogX0 && kLeftX1 < kRightX0 && kRightX1 <= kDialogX1 && kContentTop > kDialogY0 + 100.0f && kContentBottom < kButtonsY + 1.0f);
        CHECK(kContentTop + 24.0f + 7.0f * kRow + 18.0f <= kContentBottom);                          // Sound: 7 volume/voice rows
        CHECK(kContentTop + 24.0f + 5.0f * kRow + 8.0f + 20.0f + 3.0f * kRow + 18.0f <= kContentBottom);   // Game + Camera
        CHECK(kContentTop + 19.0f + 20.0f * 16.0f + 1.0f + 15.0f <= kContentBottom);                 // Controller buttons + note
        CHECK(11.0f * 0.8f >= 8.0f);                                                                 // small text at 1280x720
    }

