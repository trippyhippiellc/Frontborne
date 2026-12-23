// Frontborne Phase 0 foundation self-test (cloud-runnable).
// Proves the shared design numbers: gun timings, Gunsmith trades/14 slots, movement speeds,
// bot hit rates for the three levels, spawn rules and the regular-mode list.
//
// Build from a prepared source tree (game root) with:
//   g++ -std=c++23 -O1 -IShared -IClient/Source -Ivendor/SFSDK/include fork/phase0_selftest.cpp \
//       Shared/Game/Rules.cpp Shared/Game/DevContent.cpp Shared/Game/Registry.cpp \
//       Shared/Game/Shop.cpp Shared/Game/Items.cpp Shared/Game/Wear.cpp \
//       Shared/Game/Movement.cpp Shared/Engine/Physics/CollisionMesh.cpp \
//       Client/Source/Game/Settings.cpp Client/Source/Engine/Platform/Input.cpp \
//       Client/Source/Engine/Platform/Gamepad.cpp \
//       Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Time,Xml}.cpp -o phase0_selftest
#include "Game/Attachments.hpp"
#include "Game/Combat.hpp"
#include "Game/Movement.hpp"
#include "Game/Rules.hpp"
#include "Game/Smoothness.hpp"
#include "Game/Wear.hpp"
#include "Game/Modes.hpp"
#include "Game/SearchDestroy.hpp"
#include "Game/CaptureFlag.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace lsf;

static int g_checks = 0, g_failed = 0;

static void check(bool ok, const std::string& what) {
    ++g_checks;
    if (!ok) ++g_failed;
    std::printf("[%s] %s\n", ok ? "PASS" : "FAIL", what.c_str());
}

static std::string fmt(const char* f, double a = 0, double b = 0, double c = 0, double d = 0) {
    char buf[256];
    std::snprintf(buf, sizeof buf, f, a, b, c, d);
    return buf;
}

int main() {
    // ── Guns: timings (design: ADS 240 ms, reload 2.6 s M4A1, TTK 0.65-0.75 s, max reload 3.5 s) ──
    const WeaponDef* m4 = nullptr;
    float max_reload = 0;
    int worst_reload = -1;
    for (const WeaponDef& w : weapons()) {
        if (w.model == "m4a1") m4 = &w;
        if (w.reload_time > max_reload) max_reload = w.reload_time, worst_reload = w.id;
    }
    check(m4 != nullptr, "M4A1 is in the weapon list");
    if (m4) {
        const float ads_ms = combat::ads_time(m4->ads_speed) * 1000.0f;
        const float ttk = combat::ttk_seconds(*m4, 1500.0f, proto::HitZone::Chest);
        std::printf("  M4A1: dmg %.0f rpm %.0f mag %d reload %.2f s ADS %.0f ms TTK %.3f s\n", m4->damage, m4->rpm,
                    m4->magazine, m4->reload_time, ads_ms, ttk);
        check(std::fabs(ads_ms - 240.0f) <= 1.0f, fmt("M4A1 ADS %.1f ms is 240 ms", ads_ms));
        check(std::fabs(m4->reload_time - 2.6f) <= 0.001f, fmt("M4A1 reload %.2f s is 2.6 s", m4->reload_time));
        check(ttk >= 0.65f && ttk <= 0.75f, fmt("M4A1 TTK %.3f s is 0.65-0.75 s", ttk));
    }
    check(max_reload <= 3.5f + 1e-4f, fmt("slowest gun reload %.2f s (weapon %d) is <= 3.5 s", max_reload, worst_reload));
    // No gun wear: a bought primary no longer wears.
    bool any_wear = false;
    for (const WeaponDef& w : weapons()) any_wear = any_wear || wears(w);
    check(!any_wear, "no gun wears (wears() false for every weapon)");

    // ── Gunsmith: 14 slots, every part is a trade ──
    check(gunsmith_data::kSlotCount == 14, fmt("Gunsmith has 14 slots (got %.0f)", gunsmith_data::kSlotCount));
    int slot_parts[14] = {0};
    int zero_change = 0, non_trade = 0, cosmetic_slots = 0;
    for (size_t s = 0; s < kAttachSlots; ++s)
        if (attach_slot_cosmetic(AttachSlot(s))) ++cosmetic_slots;
    for (const AttachDef& a : attach_table()) {
        const size_t si = size_t(a.slot);
        if (si < 14) ++slot_parts[si];
        const GunStatDelta& c = a.changes;
        const float vals[8] = {c.damage, c.accuracy, c.recoil_control, c.mobility, c.handling, c.ads_time, c.reload_time, c.magazine_capacity};
        bool pos = false, neg = false;
        for (float v : vals) pos = pos || v > 1e-9f, neg = neg || v < -1e-9f;
        if (!pos && !neg) ++zero_change;
        if (!(pos && neg)) ++non_trade;
    }
    std::printf("  Gunsmith slot part counts:");
    for (int i = 0; i < 14; ++i) std::printf(" %s=%d", gunsmith_data::kSlots[i].id, slot_parts[i]);
    std::printf("\n  cosmetic slots: %d, zero-change parts: %d, non-trade parts: %d\n", cosmetic_slots, zero_change, non_trade);
    bool all_slots = true;
    for (int i = 0; i < 14; ++i) all_slots = all_slots && slot_parts[i] > 0;
    check(all_slots, "every one of the 14 Gunsmith slots has parts");
    check(cosmetic_slots == 0, "no cosmetic-only slot: all 14 slots change stats");
    check(zero_change == 0, "no zero-change Gunsmith part");
    check(non_trade == 0, "every Gunsmith part is a trade (helps one stat, costs another)");

    // ── Movement speeds on the 6.2 m/s AR sprint reference ──
    const MovementDef def;
    const float ar = def.run_speed * 0.95f;
    const float sprint = ar / 100.0f;
    const float walk = ar * def.walk_multiplier / 100.0f;
    const float crouch = ar * def.crouch_multiplier / 100.0f;
    const float ads_move = ar * combat::move_speed_scale(1.0f) / 100.0f;
    const float tac = ar * kTacSprintSpeedScale / 100.0f;
    const float slide = ar * kSlideStartBoost / 100.0f;
    std::printf("  movement: sprint %.2f walk %.2f crouch %.2f ADS %.2f tac %.2f slide %.2f m/s; slide %.2f s; mantle %.2f m in %.2f s; safe fall %.2f m; tac %.1f s\n",
                sprint, walk, crouch, ads_move, tac, slide, double(kSlideSeconds), kMantleMaxHeight / 100.0, double(kMantleSeconds),
                double(kFallSafe) / 100.0, double(kTacSprintSeconds));
    check(std::fabs(sprint - 6.2f) <= 0.02f, fmt("sprint %.2f m/s is 6.2", sprint));
    check(std::fabs(walk - 4.6f) <= 0.03f, fmt("walk %.2f m/s is 4.6", walk));
    check(std::fabs(crouch - 2.1f) <= 0.03f, fmt("crouch %.2f m/s is 2.1", crouch));
    check(std::fabs(ads_move - 2.6f) <= 0.03f, fmt("ADS move %.2f m/s is 2.6", ads_move));
    check(std::fabs(tac - 7.2f) <= 0.04f, fmt("tactical sprint %.2f m/s is 7.2", tac));
    check(std::fabs(kTacSprintSeconds - 4.0f) <= 0.01f, fmt("tactical sprint stamina %.2f s is ~4", double(kTacSprintSeconds)));
    check(std::fabs(slide - 7.0f) <= 0.08f, fmt("slide %.2f m/s is ~7", slide));
    check(std::fabs(kSlideSeconds - 0.70f) <= 0.01f, fmt("slide %.2f s is ~0.7", double(kSlideSeconds)));
    check(std::fabs(kMantleMaxHeight - 160.0f) <= 0.5f, fmt("mantle max %.1f cm is 1.6 m", double(kMantleMaxHeight)));
    check(std::fabs(kMantleSeconds - 0.45f) <= 0.01f, fmt("mantle time %.2f s is ~0.45", double(kMantleSeconds)));
    check(std::fabs(kFallSafe - 400.0f) <= 0.5f, fmt("fall safe %.1f cm is 4 m", double(kFallSafe)));
    check(def.jump_speed > 0.0f && def.gravity > 0.0f, "jump and gravity are defined");

    // ── Bots: three fixed levels, hit rates from the shared duel model ──
    const struct { BotSkill skill; const char* name; float lo, hi, rlo, rhi; } levels[] = {
        {BotSkill::Easy, "Novice", 0.55f, 0.80f, 0.15f, 0.20f},
        {BotSkill::Normal, "Decent", 0.35f, 0.50f, 0.30f, 0.40f},
        {BotSkill::Hard, "Godly", 0.20f, 0.30f, 0.55f, 0.65f},
    };
    for (const auto& lv : levels) {
        long shots = 0, hits = 0;
        for (int seed = 1; seed <= 120; ++seed) {
            const combat::BotDuelResult r = combat::simulate_bot_duel(*m4, lv.skill, combat::BotRole::Rusher, 1500.0f,
                                                                      proto::HitZone::Chest, u64(seed), 12.0f, 24.0f, 100000.0f);
            shots += r.shots, hits += r.hits;
        }
        const double rate = shots ? double(hits) / double(shots) : 0.0;
        const combat::BotSkillParams k = combat::bot_skill_params(lv.skill);
        std::printf("  bot %-6s: reaction %.2f s error %.1f deg shots %ld hits %ld rate %.1f%%\n", bot_skill_name(lv.skill),
                    double(k.reaction), double(k.error), shots, hits, rate * 100.0);
        check(std::string(bot_skill_name(lv.skill)) == lv.name, std::string("bot level name is ") + lv.name);
        check(k.reaction >= lv.lo && k.reaction <= lv.hi, fmt("  reaction %.2f s in target band", double(k.reaction)));
        check(rate >= lv.rlo && rate <= lv.rhi, fmt("  hit rate %.1f%% in target band (never 100%%)", rate * 100.0));
        check(rate < 0.90, "  bot never reaches 100% accuracy");
    }

    // ── Spawn rules helper ──
    {
        std::vector<float> enemy = {500, 3000, 1800, 2500};
        std::vector<char> blocked = {0, 1, 0, 0};
        std::vector<float> other = {100, 200, 300, 400};
        int i = pick_spawn_by_rules(enemy, blocked, other, kSpawnMinEnemyDistance, 2, 0.5f);
        check(i == 3, fmt("spawn: skips enemy LOS (1), too close (0) and last point (2) -> index %.0f", i));
        enemy = {800, 900, 2500, 2000};
        blocked = {0, 0, 0, 0};
        i = pick_spawn_by_rules(enemy, blocked, other, kSpawnMinEnemyDistance, -1, 0.0f);
        check(i == 2, fmt("spawn: picks the furthest valid enemy distance -> index %.0f", i));
        enemy = {1900, 2100, 1800, 2200};
        i = pick_spawn_by_rules(enemy, blocked, other, kSpawnTeamSeparation, -1, 0.0f);
        check(i == 3, fmt("spawn: team separation 20 m picks point >= 2000 cm -> index %.0f", i));
        enemy = {300, 400, 500, 600};
        i = pick_spawn_by_rules(enemy, blocked, other, kSpawnMinEnemyDistance, 0, 0.0f);
        check(i != 0, fmt("spawn: never the same point twice in a row (fallback index %.0f != 0)", i));
        // Sequence: no consecutive repeat across 40 spawns on 4 points.
        int last = -1, repeats = 0;
        for (int n = 0; n < 40; ++n) {
            std::vector<float> e2 = {1500, 1600, 1700, 1800};
            const int pick = pick_spawn_by_rules(e2, {0, 0, 0, 0}, other, kSpawnMinEnemyDistance, last, float(n % 7) / 7.0f);
            if (pick == last) ++repeats;
            last = pick;
        }
        check(repeats == 0, fmt("spawn: 40-step sequence has no repeat (repeats %.0f)", repeats));
        check(kSpawnMinEnemyDistance == 1200.0f && kSpawnTeamSeparation == 2000.0f, "spawn: 12 m enemy / 20 m team distances are set");
    }

    // ── Regular modes ──
    std::vector<std::string> names;
    for (u8 m = 0; m < u8(Mode::Count); ++m) names.push_back(mode_info(Mode(m)).name);
    bool hitlist = false;
    for (const std::string& n : names) hitlist = hitlist || n.find("Hitlist") != std::string::npos;
    check(!hitlist, "no Hitlist mode in the regular mode list");
    struct Req { const char* label; std::vector<const char*> names; };
    const Req required[] = {
        {"Single Battle", {"Single Battle"}},
        {"Team Elimination", {"Team Elimination", "Team Battle", "Team Deathmatch"}},
        {"Search and Destroy", {"Search and Destroy"}},
        {"Capture the Flag", {"Capture the Flag"}},
        {"Domination", {"Domination"}},
        {"Kill Confirmed", {"Kill Confirmed"}},
        {"Gun Game", {"Gun Game"}},
    };
    std::string missing;
    for (const Req& r : required) {
        bool ok = false;
        for (const char* want : r.names)
            for (const std::string& n : names) ok = ok || n == want;
        std::printf("  mode %-20s %s\n", r.label, ok ? "present" : "MISSING");
        if (!ok) missing += std::string(missing.empty() ? "" : ", ") + r.label;
    }
    check(missing.empty(), "all seven regular modes exist" + (missing.empty() ? std::string() : " (missing: " + missing + ")"));
    check(names.size() >= 7, fmt("mode table has %.0f entries", double(names.size())));

    // Phase 0 modes: Search and Destroy and Capture the Flag rules.
    {
        const ModeInfo& sd = mode_info(Mode::SearchDestroy);
        check(std::string(sd.name) == "Search and Destroy" && sd.teams && sd.rounds && !sd.respawn && sd.goal == GoalKind::RoundsToWin,
              "Search and Destroy: teams, rounds, no respawn in the round");
        check(sd.goal_default == 4 && sd.goal_min >= 1 && sd.goal_max >= 7 && sd.goal_step == 1, "Search and Destroy: round win at 4 (4 of 7)");
        check(sd::kRoundsToWin == 4 && sd::kMaxRounds == 7 && sd::is_attacker(Team::Red) && !sd::is_attacker(Team::Blue), "S&D attackers are Red, defenders Blue");
        check(kPlantSeconds <= 5.0f && kFuseSeconds <= 35.0f && sd::kDefuseSeconds <= 3.5f, "S&D plant/fuse/defuse numbers in design range");
        const ModeInfo& ctf = mode_info(Mode::CaptureTheFlag);
        check(std::string(ctf.name) == "Capture the Flag" && ctf.teams && !ctf.rounds && ctf.respawn && ctf.goal == GoalKind::TeamPoints,
              "Capture the Flag: teams, timed match, respawn, flag score limit");
        check(ctf.goal_default >= 1 && ctf.goal_max >= 5 && ctf.minutes_default >= 5, "Capture the Flag: score limit and match clock set");
        check(ctf::kFlagCount == 2 && ctf::in_radius({0, 0, 0}, {100, 0, 0}, ctf::kPickupRadius) && !ctf::in_radius({0, 0, 0}, {500, 0, 0}, ctf::kPickupRadius),
              "CTF: two flags, pickup radius works");
        check(ctf::bot_target(2, Team::Red, 0, 0, false) == 1 && ctf::bot_target(3, Team::Red, 0, 0, false) == 0 && ctf::bot_target(1, Team::Blue, 2, 0, false) == 1,
              "CTF bots: attackers go for the enemy flag, defenders hold own, all return a dropped flag");
        check(ctf::cap_reached(5, 2, 5) && ctf::winner(5, 2) == Team::Red && ctf::winner(3, 3) == Team::None, "CTF: score cap and winner rule");
        const ModeInfo& tb = mode_info(Mode::TeamBattle);
        RoomSettings rr;
        rr.title = "Phase0"; rr.map = "kabul"; rr.bots = 4; rr.ranked = true; rr.mode = Mode::SearchDestroy;
        sanitize(rr);
        check(tb.goal_default == 5 && tb.minutes_default == 3 && rr.bots == 0 && rr.mode == Mode::TeamDeathmatch,
              "existing Team Battle unchanged; ranked still forces Team Deathmatch with 0 bots");
    }
    // Phase 0 moves: values and state are present in the same movement system.
    {
        check(std::fabs(kProneSpeed - 100.0f) < 0.01f && std::fabs(kProneEye - 45.0f) < 0.01f, "movement: prone is 1.0 m/s with its own eye height");
        check(proto::kButtonProne != 0 && proto::kFlagProne != 0 && prone_by_flags(proto::kFlagProne), "movement: prone button and flag bits exist");
        check(kWallJumpUp > 0 && kWallJumpPush > 0 && kWallJumpReach > 0, "movement: wall jump is defined");
        check(kHurdleMaxHeight >= 100.0f && kHurdleMaxHeight <= kMantleMaxHeight && kHurdleSeconds < kMantleSeconds, "movement: sprint hurdle is faster than a mantle and clears low cover");
    }

    std::printf("phase0_selftest: %d checks, %d failed\n", g_checks, g_failed);
    return g_failed == 0 ? 0 : 1;
}
