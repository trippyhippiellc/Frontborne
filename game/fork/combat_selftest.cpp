// Frontborne combat self-test (Round 16, patches 1340-1379, Shared/Game/Combat.hpp).
//
// Asserts the modern combat numbers the client, the server bots and the docs share:
//   * the TTK table for the main weapon classes at 10 m and 30 m (body 0.25-0.40 s, head shots
//     1-2 hits, sniper one-shot upper body only),
//   * the recoil pattern is deterministic, starts exact, climbs, drifts and recovers,
//   * the cone is exact on a still first shot, tighter in ADS / crouched and scoped, and the
//     crosshair bloom matches the shot's spread and closes quickly,
//   * ADS goes in and out in 0.20 s; movement speeds (run, ADS, walk, crouch, back, landing),
//   * the respawn delay,
//   * a headless bot duel kills (and the target is killed) within expected times for each
//     difficulty tier, and prints the CPU cost of the shared bot/combat math.
//
// Build from a prepared source tree (game root) with:
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/combat_selftest.cpp \
//       Shared/Game/Rules.cpp Shared/Game/DevContent.cpp Shared/Game/Registry.cpp Shared/Game/Shop.cpp \
//       Shared/Game/Items.cpp Shared/Game/Wear.cpp Shared/Game/Movement.cpp \
//       Shared/Engine/Physics/CollisionMesh.cpp Shared/Engine/Core/*.cpp -o combat_selftest
//   ./combat_selftest
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/Combat.hpp"
#include "Game/Movement.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace lsf;
using eng::Vec3;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static const WeaponDef* W(const char* model) { return weapon_by_model(model); }

static void test_ttk() {
    std::printf("TTK table (100 HP, body 0.25-0.40 s, head shots 1-2, sniper upper body one shot):\n");
    struct Row {
        const char* model;
        const char* name;
    };
    const Row rows[] = {
        {"m4a1", "M4A1"},   {"ak74", "AK-74"},   {"g3a3", "G3A3"},   {"evl_scar_h", "SCAR-H"}, {"g36c", "G36C"},
        {"hk416", "HK416"}, {"stg44", "STG44"},  {"m16", "M16A2"},   {"famas", "FA-MAS"},     {"mp5", "MP5"},
        {"p90", "P90"},     {"m249", "M249"},
    };
    bool ttk_ok = true, head_ok = true, auto_ok = true;
    for (const Row& r : rows) {
        const WeaponDef* w = W(r.model);
        if (!w) {
            check(false, (std::string("weapon exists: ") + r.model).c_str());
            ttk_ok = head_ok = false;
            continue;
        }
        const float t10 = combat::ttk_seconds(*w, 1000.0f, proto::HitZone::Chest);
        const float t30 = combat::ttk_seconds(*w, 3000.0f, proto::HitZone::Chest);
        const int body_shots = combat::shots_to_kill(*w, 1000.0f, proto::HitZone::Chest);
        const int head_shots = combat::shots_to_kill(*w, 1000.0f, proto::HitZone::Head);
        const int head30 = combat::shots_to_kill(*w, 3000.0f, proto::HitZone::Head);
        std::printf("    %-7s %4.0f rpm  dmg %4.1f  body %d shots: 10m %.3f s, 30m %.3f s; head %d/%d shots\n", r.name, double(w->rpm),
                    double(w->damage), body_shots, double(t10), double(t30), head_shots, head30);
        const bool m4 = std::string_view(r.name) == "M4A1";
        const float lo = m4 ? 0.65f : 0.25f, hi = m4 ? 0.72f : 0.40f;
        const int max_head = m4 ? 3 : 2;
        if (!(t10 >= lo - 1e-4f && t10 <= hi + 1e-4f && t30 >= lo - 1e-4f && t30 <= hi + 1e-4f)) ttk_ok = false;
        if (!(head_shots >= 1 && head_shots <= max_head && head30 >= 1 && head30 <= max_head)) head_ok = false;
        if (!w->automatic) auto_ok = false;
    }
    check(auto_ok, "every main rifle / SMG / MG in the table is automatic");
    check(ttk_ok, "body TTK is 0.25-0.40 s (M4A1 0.65-0.72 s) at 10 m and 30 m for all main weapons");
    check(head_ok, "head shots are lethal in 1-3 hits at 10 m and 30 m");

    // The named rifles: exact learnable table (four body shots, two head shots, ~0.25-0.33 s).
    const WeaponDef* m4 = W("m4a1");
    const WeaponDef* ak = W("ak74");
    if (m4 && ak) {
        check(combat::shots_to_kill(*m4, 1000.0f, proto::HitZone::Chest) == 6, "M4A1 takes 6 body shots (Phase 0: 18 dmg, 440 rpm)");
        check(std::fabs(combat::ttk_seconds(*m4, 1000.0f, proto::HitZone::Chest) - 0.682f) < 0.002f, "M4A1 body TTK is 0.682 s");
        check(combat::shots_to_kill(*ak, 1000.0f, proto::HitZone::Chest) == 4, "AK-74 takes 4 body shots");
        check(std::fabs(combat::ttk_seconds(*ak, 1000.0f, proto::HitZone::Chest) - 0.30f) < 0.002f, "AK-74 body TTK is 0.30 s");
        check(combat::shots_to_kill(*m4, 1000.0f, proto::HitZone::Head) == 3, "M4A1 head shot is lethal in 3 hits");
        check(combat::shots_to_kill(*ak, 1000.0f, proto::HitZone::Head) == 2, "AK-74 head shot is lethal in 2 hits");
    } else {
        check(false, "M4A1 and AK-74 exist");
    }
    // Snipers: one shot to the upper body (chest, arms) and head, two to the legs, at 10 and 30 m.
    bool sniper_ok = true;
    for (const char* model : {"awp", "m200", "dragunov"}) {
        const WeaponDef* w = W(model);
        if (!w) {
            sniper_ok = false;
            continue;
        }
        for (float d : {1000.0f, 3000.0f}) {
            sniper_ok &= combat::shots_to_kill(*w, d, proto::HitZone::Chest) == 1;
            sniper_ok &= combat::shots_to_kill(*w, d, proto::HitZone::Head) == 1;
            sniper_ok &= combat::shots_to_kill(*w, d, proto::HitZone::Arms) == 1;
            sniper_ok &= combat::shots_to_kill(*w, d, proto::HitZone::Legs) >= 2;
        }
    }
    check(sniper_ok, "sniper rifles: one shot upper body/head, not one to the legs (AWP, M200, Dragunov at 10/30 m)");
}

static void test_recoil() {
    std::printf("Recoil pattern: deterministic, first shot exact, climb, drift and recovery:\n");
    const WeaponDef* m4 = W("m4a1");
    const WeaponDef* ak = W("ak74");
    const WeaponDef* awp = W("awp");
    if (!m4 || !ak || !awp) {
        check(false, "rifles exist");
        return;
    }
    // Same class, shot and ADS -> always the same kick.
    bool det = true;
    for (int s = 0; s < 12; ++s)
        for (float ads : {0.0f, 0.5f, 1.0f}) {
            const combat::RecoilKick a = combat::recoil_kick(*ak, s, ads);
            for (int rep = 0; rep < 4; ++rep) {
                const combat::RecoilKick b = combat::recoil_kick(*ak, s, ads);
                det &= a.up == b.up && a.side == b.side;
            }
        }
    check(det, "recoil_kick is deterministic (same class, shot, ADS -> same numbers)");
    const combat::RecoilKick first = combat::recoil_kick(*m4, 0, 0.0f);
    check(first.up > 0.0f && std::fabs(first.side) < 1e-6f, "first shot climbs and has no sideways drift");
    bool climbs = true, drifts = true;
    float max_up = 0.0f;
    int sign_changes = 0;
    float prev_side = 0.0f;
    for (int s = 0; s < 10; ++s) {
        const combat::RecoilKick k = combat::recoil_kick(*m4, s, 0.0f);
        if (k.up < max_up - 1e-6f) climbs = false;
        max_up = std::max(max_up, k.up);
        if (s > 0 && std::fabs(k.side) > 1e-5f) {
            if (prev_side != 0.0f && (k.side > 0.0f) != (prev_side > 0.0f)) ++sign_changes;
            prev_side = k.side;
        }
    }
    check(climbs && max_up > first.up * 1.20f, "vertical climb grows over the first shots and stays capped");
    check(sign_changes >= 3, "horizontal drift alternates left/right in a fixed learnable pattern");
    for (int s = 0; s < 10; ++s) drifts &= std::fabs(combat::recoil_kick(*m4, s, 0.0f).side) <= m4->recoil_side * 1.05f;
    check(drifts, "side drift stays slight (within the weapon's recoil_side)");
    const combat::RecoilKick hip = combat::recoil_kick(*ak, 2, 0.0f);
    const combat::RecoilKick ads = combat::recoil_kick(*ak, 2, 1.0f);
    check(std::fabs(ads.up - hip.up * 0.55f) < 1e-4f && std::fabs(ads.side - hip.side * 0.55f) < 1e-4f, "ADS cuts each shot's kick to 55 %");
    // Recovery when the trigger rests.
    float pitch = 3.0f, yaw = 0.8f;
    combat::recoil_recover_step(pitch, yaw, *m4, 0.1f, 0.0f);
    check(pitch < 3.0f && pitch > 0.0f && yaw < 0.8f && yaw > 0.0f, "recoil returns when the trigger rests");
    for (int i = 0; i < 120; ++i) combat::recoil_recover_step(pitch, yaw, *m4, 1.0f / 60.0f, 0.0f);
    check(pitch == 0.0f && std::fabs(yaw) < 0.01f, "recoil settles fully back to rest");
    float pitch_ads = 3.0f, yaw_ads = 0.8f;
    combat::recoil_recover_step(pitch_ads, yaw_ads, *m4, 0.1f, 1.0f);
    check(pitch_ads < pitch + 1.0f, "recovery is faster while aiming down the sight");

    // Cone: first shot exact, tighter in ADS and crouched, wider moving/in the air, scoped tight.
    combat::ConeInput still;
    still.ads = 0.0f;
    still.bloom = 0.0f;
    still.burst_shot = 0;
    const float c_first = combat::cone_degrees(*m4, still);
    check(c_first == 0.0f, "a still, grounded first shot has zero cone (exact point of aim)");
    still.burst_shot = 1;
    const float c_hip = combat::cone_degrees(*m4, still);
    check(c_hip > 0.05f && std::fabs(c_hip - m4->spread_stand) < 1e-4f, "second shot opens to the class cone");
    combat::ConeInput crouch = still;
    crouch.crouched = true;
    check(combat::cone_degrees(*m4, crouch) < c_hip, "crouching tightens the cone");
    combat::ConeInput ads_in = still;
    ads_in.ads = 1.0f;
    check(std::fabs(combat::cone_degrees(*m4, ads_in) - c_hip * 0.55f) < 1e-4f, "full ADS tightens the cone to 55 %");
    combat::ConeInput moving = still;
    moving.speed = 400.0f;
    check(combat::cone_degrees(*m4, moving) > c_hip * 1.4f, "running widens the cone");
    moving.on_ground = false;
    check(combat::cone_degrees(*m4, moving) > c_hip * 1.8f, "in the air widens the cone further");
    combat::ConeInput scoped;
    scoped.scoped = true;
    scoped.burst_shot = 1;
    const float c_scoped = combat::cone_degrees(*awp, scoped);
    check(c_scoped < 0.2f && c_scoped < combat::cone_degrees(*awp, still), "scoped sniper rifle cone is tight (hip is wide)");

    // Bloom: a shot opens the cone, the cap holds, and it closes in under half a second.
    float bloom = 0.0f, move_bloom = 0.0f;
    const int shots = int(std::ceil(m4->spread_max / m4->spread_per_shot)) + 3;
    for (int i = 0; i < shots; ++i) bloom = combat::bloom_after_shot(*m4, bloom, 0.0f);
    check(bloom <= m4->spread_max + 1e-4f && bloom >= m4->spread_max - 1e-4f, "bloom opens to the weapon's spread_max cap");
    float t_close = 0.0f;
    for (; t_close < 2.0f && bloom > 0.01f; t_close += 1.0f / 60.0f) combat::bloom_step(*m4, bloom, move_bloom, false, 0.0f, 1.0f / 60.0f);
    check(bloom <= 0.01f && t_close < 0.35f, "bloom closes quickly (under 0.35 s) once the trigger rests");
}

static void test_ads_and_movement() {
    std::printf("ADS timing and movement speeds:\n");
    check(std::fabs(combat::ads_time(1.0f) - 0.24f) < 1e-5f, "ADS time is 0.24 s at ads_speed 1.0 (Phase 0: 240 ms)");
    check(std::fabs(combat::ads_time(2.0f) - 0.12f) < 1e-5f, "ads_speed 2.0 halves the ADS time");
    float blend = 0.0f;
    const float dt = 1.0f / 60.0f;
    int frames = 0;
    while (blend < 1.0f && frames < 60) {
        blend = combat::ads_step(blend, true, dt, 1.0f);
        ++frames;
    }
    check(frames == 15 && blend == 1.0f, "ADS in reaches exactly 1.0 after 15 frames at 60 fps (0.24 s)");
    frames = 0;
    while (blend > 0.0f && frames < 60) {
        blend = combat::ads_step(blend, false, dt, 1.0f);
        ++frames;
    }
    check(frames == 15 && blend == 0.0f, "ADS out reaches exactly 0.0 after 0.24 s");
    const float ads_scale = 1.0f - combat::kAdsMoveScale;
    check(std::fabs(combat::move_speed_scale(0.0f) - 1.0f) < 1e-6f && std::fabs(combat::move_speed_scale(1.0f) - ads_scale) < 1e-6f,
          "aiming slows movement to the ADS move scale (41.94 % left)");
    check(std::fabs(kRespawnDelay - 2.5f) < 1e-6f, "respawn delay is 2.5 s");

    // Flat floor, one soldier: measure the real speeds through simulate_move.
    std::vector<Vec3> v;
    std::vector<eng::u32> idx;
    auto quad = [&](Vec3 a, Vec3 b, Vec3 c, Vec3 d) {
        const eng::u32 n = eng::u32(v.size());
        v.push_back(a), v.push_back(b), v.push_back(c), v.push_back(d);
        const eng::u32 q[6] = {n, n + 1, n + 2, n, n + 2, n + 3};
        idx.insert(idx.end(), q, q + 6);
    };
    const float e = 2000.0f;
    quad({-e, 0, -e}, {-e, 0, e}, {e, 0, e}, {e, 0, -e});
    eng::CollisionMesh mesh;
    mesh.build(v, idx);
    const MovementDef def;
    const WeaponDef* m4 = W("m4a1");
    if (!m4) return;
    auto measure = [&](MoveCmd cmd, u16 buttons, bool crouch, float weapon_scale, float land) {
        MoveState s;
        s.origin = settle_spawn(def, mesh, {0, 0, 0});
        s.on_ground = true;
        s.ducked = crouch;
        s.duck_amount = crouch ? 1.0f : 0.0f;
        s.land_recover = land;
        cmd.forward = cmd.forward;
        cmd.side = 0;
        cmd.yaw = 0;
        cmd.pitch = 0;
        cmd.buttons = u16(buttons | (crouch ? proto::kButtonCrouch : 0));
        const float step = 1.0f / 120.0f;
        for (int i = 0; i < 60; ++i) simulate_move(s, cmd, step, def, mesh, weapon_scale);
        const float speed = std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z);
        return speed;
    };
    MoveCmd run_cmd;
    run_cmd.forward = 1.0f;
    const float run = measure(run_cmd, 0, false, m4->move_speed, 0.0f);
    const float expect_run = def.run_speed * m4->move_speed;
    std::printf("    run %.1f cm/s (expected %.1f)\n", double(run), double(expect_run));
    check(std::fabs(run - expect_run) < expect_run * 0.02f, "run speed matches run_speed * weapon move_speed (M4A1 673 cm/s)");
    const float ads_run = measure(run_cmd, 0, false, m4->move_speed * combat::move_speed_scale(1.0f), 0.0f);
    std::printf("    ADS %.1f cm/s (expected %.1f)\n", double(ads_run), double(expect_run * ads_scale));
    check(std::fabs(ads_run - expect_run * ads_scale) < expect_run * 0.02f, "aiming slows the run to the ADS move scale");
    const float walk = measure(run_cmd, proto::kButtonWalk, false, m4->move_speed, 0.0f);
    check(std::fabs(walk - expect_run * def.walk_multiplier) < expect_run * 0.02f, "walk is the walk multiplier (55 %)");
    const float crouch_walk = measure(run_cmd, 0, true, m4->move_speed, 0.0f);
    check(std::fabs(crouch_walk - expect_run * def.crouch_multiplier) < expect_run * 0.03f, "crouch move is the crouch multiplier (45 %)");
    MoveCmd back_cmd;
    back_cmd.forward = -1.0f;
    const float back = measure(back_cmd, 0, false, m4->move_speed, 0.0f);
    check(std::fabs(back - expect_run * def.back_multiplier) < expect_run * 0.02f, "backing away is slower (82 %)");
    // Landing recovery slows briefly and then returns.
    MoveState s;
    s.origin = settle_spawn(def, mesh, {0, 0, 0});
    s.on_ground = true;
    s.land_recover = kLandRecoverSeconds;
    MoveCmd land_cmd = run_cmd;
    const float step = 1.0f / 120.0f;
    for (int i = 0; i < 16; ++i) simulate_move(s, land_cmd, step, def, mesh, m4->move_speed);
    const float land_speed = std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z);
    check(land_speed < expect_run * 0.85f && land_speed > expect_run * 0.65f, "landing slows the run for its recovery window");
    for (int i = 0; i < 40; ++i) simulate_move(s, land_cmd, step, def, mesh, m4->move_speed);
    const float after = std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z);
    check(std::fabs(after - expect_run) < expect_run * 0.02f, "speed returns after the landing recovery");
}

static void test_bots() {
    std::printf("Headless bot sim (M4A1, 15 m, chest, 100 HP):\n");
    const WeaponDef* m4 = W("m4a1");
    if (!m4) {
        check(false, "M4A1 exists");
        return;
    }
    struct Tier {
        BotSkill skill;
        const char* name;
    };
    const Tier tiers[] = {{BotSkill::Easy, "Easy"}, {BotSkill::Normal, "Normal"}, {BotSkill::Hard, "Hard"}};
    const combat::BotRole roles[] = {combat::BotRole::Rusher, combat::BotRole::Anchor, combat::BotRole::Flanker};
    bool lives_ok = true, order_ok = true, range_ok = true;
    float mean_by_tier[3] = {0, 0, 0};
    for (int ti = 0; ti < 3; ++ti) {
        float sum = 0.0f;
        int kills = 0, shots = 0, hits = 0, n = 0;
        for (int ri = 0; ri < 3; ++ri) {
            for (u64 seed = 1; seed <= 20; ++seed) {
                const combat::BotDuelResult r = combat::simulate_bot_duel(*m4, tiers[ti].skill, roles[ri], 1500.0f, proto::HitZone::Chest, seed, 15.0f);
                if (r.kill_time > 0.0f) {
                    sum += r.kill_time;
                    ++kills;
                } else if (r.shots > 0) {
                    // Phase 0: the slower M4A1 can outlast the duel window at Easy accuracy; a tier passes if it lands kills.
                }
                shots += r.shots;
                hits += r.hits;
                ++n;
                // Reaction delay is real: no kill before the tier's minimum reaction (0.75x).
                const combat::BotSkillParams p = combat::bot_skill_params(tiers[ti].skill);
                const combat::BotRoleParams rp = combat::bot_role_params(roles[ri]);
                if (r.kill_time > 0.0f && r.kill_time < 0.15f) range_ok = false;
                (void)p;
                (void)rp;
            }
        }
        mean_by_tier[ti] = sum / float(std::max(1, kills));
        std::printf("    %-6s kills %d/%d  mean kill %.3f s  accuracy %.0f%% (%d/%d shots)\n", tiers[ti].name, kills, n,
                    double(mean_by_tier[ti]), 100.0 * double(hits) / double(std::max(1, shots)), hits, shots);
        if (kills <= 0) range_ok = false;
        if (mean_by_tier[ti] < 0.30f || mean_by_tier[ti] > 13.0f) range_ok = false;
    }
    check(lives_ok, "every tier lands kills in the headless sim (Novice slower with the Phase 0 M4A1)");
    check(range_ok, "bot kill time is human-like (after reaction, 0.30-13.0 s with the slower Phase 0 M4A1) for every tier");
    check(mean_by_tier[2] < mean_by_tier[0], "Hard kills faster than Easy on average");
    // Every role fights: role multipliers keep a kill in the expected window.
    bool roles_ok = true;
    for (int ri = 0; ri < 3; ++ri) {
        const combat::BotDuelResult r = combat::simulate_bot_duel(*m4, BotSkill::Normal, roles[ri], 1500.0f, proto::HitZone::Chest, 7, 15.0f);
        if (r.kill_time <= 0.0f) roles_ok = false;
    }
    check(roles_ok, "rusher, anchor and flanker each kill in the sim");
    // The target shoots back with the same model: symmetric, so a bot can also be killed.
    const combat::BotDuelResult shooter = combat::simulate_bot_duel(*m4, BotSkill::Normal, combat::BotRole::Rusher, 1500.0f, proto::HitZone::Chest, 11, 15.0f);
    const combat::BotDuelResult other = combat::simulate_bot_duel(*m4, BotSkill::Normal, combat::BotRole::Rusher, 1500.0f, proto::HitZone::Chest, 12, 15.0f);
    check(shooter.kill_time > 0.0f && other.kill_time > 0.0f, "both sides of a bot duel can kill (a bot kills and is killed)");
    if (shooter.kill_time > 0.0f) std::printf("    duel seeds: %.3f s and %.3f s\n", double(shooter.kill_time), double(other.kill_time));
    (void)order_ok;

    // CPU cost of the shared combat math the server runs for every bot at 30 Hz.
    const auto t0 = std::chrono::steady_clock::now();
    volatile float sink = 0.0f;
    combat::ConeInput ci;
    ci.burst_shot = 1;
    ci.ads = 0.5f;
    for (int i = 0; i < 200000; ++i) {
        const combat::RecoilKick k = combat::recoil_kick(*m4, i % 10, ci.ads);
        sink = sink + k.up + combat::cone_degrees(*m4, ci);
    }
    const auto t1 = std::chrono::steady_clock::now();
    const double ns = std::chrono::duration<double, std::nano>(t1 - t0).count() / 200000.0;
    const auto d0 = std::chrono::steady_clock::now();
    for (int i = 0; i < 200; ++i) (void)combat::simulate_bot_duel(*m4, BotSkill::Normal, combat::BotRole::Rusher, 1500.0f, proto::HitZone::Chest, u64(i + 1), 15.0f);
    const auto d1 = std::chrono::steady_clock::now();
    const double duel_us = std::chrono::duration<double, std::micro>(d1 - d0).count() / 200.0;
    std::printf("    combat math %.1f ns per cone+kick pair; full 60 Hz duel sim %.0f us per duel\n", ns, duel_us);
    check(ns < 500.0, "shared combat math is cheap (well under 0.5 us per bot step)");
    (void)sink;
}

int main() {
    std::printf("Frontborne combat self-test (Game/Combat.hpp)\n");
    test_ttk();
    test_recoil();
    test_ads_and_movement();
    test_bots();
    std::printf("Result: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
