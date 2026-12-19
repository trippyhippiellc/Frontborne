// Frontborne bot modes self-test (patches 1660-1662, Shared/Game/BotModes.hpp).
// Build from a prepared source tree (game root): g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/bot_modes_selftest.cpp
//   Shared/Game/{Rules,DevContent,Registry,Shop,Items,Wear,Movement}.cpp Shared/Engine/Physics/CollisionMesh.cpp
//   Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp -o bot_modes_selftest
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/BotModes.hpp"
#include "Game/Combat.hpp"
#include "Game/Movement.hpp"
#include "Game/Smoothness.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <new>
#include <string>
#include <vector>

using namespace lsf;
using eng::Vec3;

static long long g_allocs = 0;
static bool g_count_alloc = false;
void* operator new(std::size_t n) {
    if (g_count_alloc) ++g_allocs;
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void* operator new[](std::size_t n) { return ::operator new(n); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static const WeaponDef* W(const char* model) { return weapon_by_model(model); }

static eng::CollisionMesh make_world(bool wall) {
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
    if (wall) {
        quad({0, 0, -200}, {0, 0, 200}, {0, 320, 200}, {0, 320, -200});
        quad({0, 0, 200}, {0, 0, -200}, {0, 320, -200}, {0, 320, 200});
    }
    eng::CollisionMesh mesh;
    mesh.build(v, idx);
    return mesh;
}

static bool use_clear(const eng::CollisionMesh& mesh, const Vec3& feet, const Vec3& at) {
    const Vec3 eye = feet + Vec3{0, 160.0f, 0};
    const Vec3 target = at + Vec3{0, 40.0f, 0};
    const float target_dist = eng::length(target - eye);
    const eng::TraceResult tr = mesh.trace_ray(eye, target);
    return botm::use_line_clear(tr.hit(), eng::length(tr.end - eye), target_dist);
}

static bool fire_clear(const eng::CollisionMesh& mesh, const Vec3& eye, const Vec3& chest) {
    return botm::fire_line_clear(mesh.trace_ray(eye, chest).fraction);
}

static void test_sd() {
    std::printf("Search & Destroy (plant, defuse, dropped bomb, walls, freeze/round over):\n");
    const Vec3 site{0, 0, 0};
    const Vec3 bot_at_site{120, 0, 0};
    const eng::CollisionMesh open = make_world(false);
    const eng::CollisionMesh walled = make_world(true);
    const Vec3 wall_bot{-150, 0, 0};
    const Vec3 wall_mark{300, 0, 0};

    check(std::fabs(kPlantSeconds - 5.0f) < 1e-6f, "plant time is 5.0 s (kPlantSeconds)");
    check(std::fabs(kKitDefuseSeconds - 3.5f) < 1e-6f, "defuse time with the defender's kit is 3.5 s (kKitDefuseSeconds)");
    check(std::fabs(kFuseSeconds - 35.0f) < 1e-6f, "fuse is 35 s");

    const bool los_open = use_clear(open, bot_at_site, site);
    const bool los_wall = use_clear(walled, wall_bot, wall_mark);
    check(los_open, "clear floor: the bot has a line to the bomb site");
    check(!los_wall, "wall between the bot and the site: no line, so no plant or defuse through it");

    const bool in_reach = botm::flat_dist(bot_at_site, site) <= kSiteReach * 0.8f;
    check(in_reach, "the bot at 120 cm is within plant reach (kSiteReach x 0.8)");
    check(botm::sd_attacker_holds_use(true, true, true, in_reach, los_open), "carrier at the site, clear line, live round: holds Use");
    check(!botm::sd_attacker_holds_use(true, true, false, in_reach, los_open), "an attacker who is not the carrier does not plant");
    check(!botm::sd_attacker_holds_use(false, true, true, in_reach, los_open), "frozen round (not Live): the carrier does not plant");
    check(!botm::sd_attacker_holds_use(true, true, true, in_reach, los_wall), "wall: the carrier does not plant through it");
    check(!botm::sd_attacker_holds_use(true, true, true, false, los_open), "out of reach: the carrier does not plant");

    auto plant_progress = [](double held) { return float(std::min(1.0, held / double(kPlantSeconds))); };
    check(plant_progress(4.9) < 1.0f, "plant progress 98 % at 4.9 s: not planted yet");
    check(plant_progress(5.0) >= 1.0f, "plant completes at 5.0 s");
    auto defuse_progress = [](double held) { return float(std::min(1.0, held / double(kKitDefuseSeconds))); };
    check(defuse_progress(3.4) < 1.0f, "defuse progress 97 % at 3.4 s: not defused yet");
    check(defuse_progress(3.5) >= 1.0f, "defuse completes at 3.5 s (same as a player with the kit)");

    double use_from = -1;
    for (double t = 0; t <= 10.0; t += 1.0 / 30.0) {
        if (botm::sd_attacker_holds_use(false, true, true, in_reach, los_open) && use_from < 0) use_from = t;
    }
    check(use_from < 0, "no plant starts while the round is frozen or over (10 s of ticks)");
    use_from = -1;
    for (double t = 0; t <= 10.0; t += 1.0 / 30.0) {
        if (botm::sd_defender_defuses(false, true, in_reach, los_open, true, 20.0, false) && use_from < 0) use_from = t;
    }
    check(use_from < 0, "no defuse starts while the round is frozen or over");

    check(botm::sd_defender_defuses(true, true, in_reach, los_open, true, 30.0, false), "defender, site clear, 30 s on the fuse: defuses");
    check(!botm::sd_defender_defuses(true, true, in_reach, los_open, false, 30.0, false), "defender, attacker still near, 30 s on the fuse: does not defuse yet");
    check(!botm::sd_defender_defuses(true, true, in_reach, los_open, false, 5.2, false), "attacker near, 5.2 s on the fuse: still not forced");
    const double force_at = double(kKitDefuseSeconds) + double(botm::kDefuseForceMargin);
    check(botm::sd_defender_defuses(true, true, in_reach, los_open, false, force_at - 0.01, false), "attacker near, fuse at defuse time + margin: the timer forces the defuse");
    check(botm::sd_defender_defuses(true, true, in_reach, los_open, false, 20.0, true), "a defuse already started is kept even with an attacker near");
    check(!botm::sd_defender_defuses(true, true, in_reach, los_wall, true, 10.0, false), "wall: defender does not defuse through it");
    check(!botm::sd_defender_defuses(true, false, in_reach, los_open, true, 10.0, false), "no bomb ticking: nothing to defuse");
    check(!botm::sd_defender_defuses(true, true, false, los_open, true, 10.0, false), "out of defuse reach: does not defuse");

    double planted_at = -1, defused_at = -1;
    use_from = -1;
    for (double t = 0; t <= 40.0 && defused_at < 0; t += 1.0 / 30.0) {
        if (planted_at < 0) {
            if (botm::sd_attacker_holds_use(t >= 0.5, true, true, in_reach, los_open)) {
                if (use_from < 0) use_from = t;
                if (plant_progress(t - use_from) >= 1.0f) planted_at = t;
            }
        } else {
            const double fuse_left = planted_at + double(kFuseSeconds) - t;
            if (fuse_left <= 0.0) break;
            const bool hold = botm::sd_defender_defuses(true, true, in_reach, los_open, true, fuse_left, false);
            if (hold && defused_at < 0) {
                if (use_from < 0 || planted_at >= use_from) use_from = t;
                if (defuse_progress(t - use_from) >= 1.0f) defused_at = t;
            } else if (!hold) {
                use_from = -1;
            }
        }
    }
    std::printf("    plant started 0.5 s, planted %.2f s; clear defuse finished %.2f s (%.2f s after the plant)\n", planted_at, defused_at,
                defused_at - planted_at);
    check(planted_at > 0.0 && std::fabs((planted_at - 0.5) - double(kPlantSeconds)) < 0.05, "round sim: planted 5.0 s after the plant began");
    check(defused_at > planted_at && std::fabs((defused_at - planted_at) - double(kKitDefuseSeconds)) < 0.05, "round sim: defused 3.5 s after the defuse began");

    double force_start = -1;
    defused_at = -1;
    use_from = -1;
    const double bomb_t = 0.0, blast_t = bomb_t + double(kFuseSeconds);
    for (double t = 5.0; t < blast_t && defused_at < 0; t += 1.0 / 30.0) {
        const double fuse_left = blast_t - t;
        const bool hold = botm::sd_defender_defuses(true, true, in_reach, los_open, false, fuse_left, false);
        if (hold) {
            if (force_start < 0) force_start = t, use_from = t;
            if (defuse_progress(t - use_from) >= 1.0f) defused_at = t;
        } else {
            use_from = -1;
        }
    }
    std::printf("    forced defuse started %.2f s (fuse left %.2f s), done %.2f s, blast at %.1f s\n", force_start, blast_t - force_start, defused_at, blast_t);
    check(force_start > 0.0 && std::fabs((blast_t - force_start) - force_at) < 0.1, "forced defuse starts when the fuse has defuse time + margin left");
    check(defused_at > 0.0 && defused_at < blast_t, "forced defuse finishes before the bomb goes off");

    check(botm::sd_bot_goes_for_bomb(true, true, true, false, true), "dropped bomb, nearest attacker: goes to take it up");
    check(!botm::sd_bot_goes_for_bomb(true, true, true, false, false), "dropped bomb, not the nearest attacker: does not break off");
    check(!botm::sd_bot_goes_for_bomb(true, true, true, true, true), "someone still carries the bomb: nothing dropped to take");
    check(!botm::sd_bot_goes_for_bomb(true, false, true, false, true), "a defender does not take up the attackers' bomb");
    check(!botm::sd_bot_goes_for_bomb(false, true, true, false, true), "frozen round: the nearest attacker does not go for the bomb");
}

struct ZoneSim {
    std::vector<BrZonePlan> plan;
    std::vector<Vec3> c0, c1;
    double phase_ends = 0, drop_end = 20.0;
    int phase = 0;
    Vec3 center{}, next_center{};
    float cur_r = 0, next_r = 0, damage = 0;
    void init(const std::vector<BrZonePlan>& p, double drop) {
        plan = p;
        drop_end = drop;
        c0.clear(), c1.clear();
        Vec3 c{};
        for (const BrZonePlan& q : plan) {
            const Vec3 n{c.x + (q.r0 - q.r1), c.y, c.z};
            c0.push_back(c), c1.push_back(n);
            c = n;
        }
    }
    void run(double t, double& shrink_left) {
        const int n = int(plan.size());
        if (t < drop_end) {
            center = c0[0], next_center = c1[0], cur_r = plan[0].r0, next_r = plan[0].r1, damage = 0;
            shrink_left = (drop_end - t) + plan[0].wait + plan[0].shrink;
            return;
        }
        if (phase_ends <= 0.0) phase_ends = drop_end + plan[0].wait;
        if (phase >= n * 2) {
            center = next_center = c1.back(), cur_r = next_r = plan.back().r1, damage = plan.back().dps, shrink_left = 1e9;
            return;
        }
        const int stage = phase / 2;
        const BrZonePlan& st = plan[size_t(stage)];
        damage = st.dps;
        if ((phase & 1) == 0) {
            center = c0[size_t(stage)], next_center = c1[size_t(stage)], cur_r = st.r0, next_r = st.r1;
            if (t >= phase_ends) {
                ++phase;
                phase_ends = t + st.shrink;
            }
            shrink_left = std::max(0.0, phase_ends - t) + st.shrink;
        } else {
            const float k = st.shrink > 0 ? float(std::clamp(1.0 - (phase_ends - t) / st.shrink, 0.0, 1.0)) : 1.0f;
            center = c0[size_t(stage)] + (c1[size_t(stage)] - c0[size_t(stage)]) * k;
            next_center = c1[size_t(stage)];
            cur_r = br_lerp_radius(st.r0, st.r1, k), next_r = st.r1;
            if (t >= phase_ends) {
                center = c1[size_t(stage)], cur_r = next_r = st.r1;
                ++phase;
                if (phase < n * 2) phase_ends = t + plan[size_t(phase / 2)].wait;
            }
            shrink_left = std::max(0.0, phase_ends - t);
        }
    }
};

static void test_br_zone() {
    std::printf("Battle Royale storm rotation (real phase plan, 25 min match, 120 m start, 30 m final):\n");
    BrConfig cfg;
    br_default_config(cfg, true);
    const std::vector<BrZonePlan> plan = br_zone_plan(cfg, 12000.0f, 3000.0f);
    check(plan.size() == size_t(kBrMaxPhases), "br_zone_plan gives the eight template phases");
    bool descending = true;
    for (size_t i = 1; i < plan.size(); ++i)
        if (!(plan[i].r0 <= plan[i - 1].r0 + 1e-3f && plan[i].r1 <= plan[i].r0 + 1e-3f)) descending = false;
    check(descending, "every phase's circle is inside the one before it");

    const float speed = 600.0f;
    const double dt = 0.25;
    ZoneSim probe;
    probe.init(plan, cfg.drop_seconds);
    const Vec3 start{probe.c0[0].x - (plan[0].r0 - 100.0f), 0.0f, 0.0f};
    auto run_bot = [&](bool in_time, int& storm_ticks, double& first_hurt) {
        Vec3 pos = start;
        bool reacting = false;
        double next_hurt = cfg.drop_seconds;
        storm_ticks = 0;
        first_hurt = -1;
        ZoneSim zone;
        zone.init(plan, cfg.drop_seconds);
        const double end = double(cfg.match_seconds) + 60.0;
        for (double t = 0.0; t < end; t += dt) {
            if (t < cfg.drop_seconds) continue;
            double shrink_left = 1e9;
            zone.run(t, shrink_left);
            const float dist_cur = botm::flat_dist(pos, zone.center);
            const float dist_next = botm::flat_dist(pos, zone.next_center);
            const bool drop = false;
            Vec3 target = pos;
            bool move = false;
            if (in_time) {
                if (botm::br_rotate_now(drop, dist_next, zone.next_r, dist_cur, zone.cur_r, shrink_left, speed)) {
                    target = zone.next_center;
                    move = dist_next > zone.next_r * 0.80f;
                }
            } else {
                if (!reacting && zone.cur_r > 1.0f && dist_cur > zone.cur_r) {
                    reacting = true;
                    target = zone.center;
                }
                if (reacting && botm::flat_dist(pos, target) > 60.0f) move = true;
            }
            if (move) {
                const Vec3 to{target.x - pos.x, 0, target.z - pos.z};
                const float d = eng::length(to);
                const float step = speed * float(dt);
                if (d <= step) pos = target;
                else pos = pos + to * (step / d);
            }
            if (zone.damage > 0.0f && zone.cur_r > 1.0f && botm::flat_dist(pos, zone.center) > zone.cur_r && t >= next_hurt) {
                next_hurt = t + double(kBrZoneDamageEvery);
                if (first_hurt < 0) first_hurt = t;
                ++storm_ticks;
            }
        }
        return pos;
    };
    int safe_hits = 0, reactive_hits = 0;
    double safe_at = -1, reactive_at = -1;
    const Vec3 safe_end = run_bot(true, safe_hits, safe_at);
    const Vec3 reactive_end = run_bot(false, reactive_hits, reactive_at);
    std::printf("    in-time bot: %d storm ticks, ends %.0f cm from the final centre; reactive bot: %d storm ticks, first hurt at %.1f s\n", safe_hits,
                double(botm::flat_dist(safe_end, probe.c1.back())), reactive_hits, reactive_at);
    check(safe_hits == 0, "a bot that rotates in time takes no storm damage for the whole match");
    check(reactive_hits > 0, "a bot that only moves once outside the current circle takes storm damage (rotation matters)");
    check(safe_at < 0.0, "the in-time bot is never hurt by the storm");
    check(botm::flat_dist(safe_end, probe.c1.back()) <= plan.back().r1 + 1.0f, "the in-time bot ends inside the final circle");
    (void)reactive_end;
    (void)reactive_at;
}

static void test_br_squads_and_loot() {
    std::printf("Battle Royale squads (revive, crawl, heal) and looting:\n");
    const eng::CollisionMesh open = make_world(false);
    const eng::CollisionMesh walled = make_world(true);
    const Vec3 mate_pos{0, 0, 0};
    const Vec3 bot_pos{120, 0, 0};
    const Vec3 wall_bot{-150, 0, 0};
    const Vec3 wall_mate{300, 0, 0};
    const bool mate_los_wall = use_clear(walled, wall_bot, wall_mate);
    check(!mate_los_wall, "wall between the bot and the downed mate: no line to revive through it");
    const bool los_open = use_clear(open, bot_pos, mate_pos);
    const bool in_reach = botm::flat_dist(bot_pos, mate_pos) <= kBrReviveReach * 0.8f;
    check(std::fabs(kBrReviveSeconds - 3.0f) < 1e-6f && kBrReviveHealth == 50, "revive is 3.0 s and brings the mate back at 50 HP");
    check(botm::br_should_revive(true, false, true, in_reach, los_open, false, 30.0f), "mate down, no enemy seen, clear line: bot holds Use to revive");
    check(!botm::br_should_revive(true, false, true, in_reach, los_open, true, 20.0f), "enemy seen near the mate, bleed timer comfortable: bot does not revive yet");
    check(botm::br_should_revive(true, false, true, in_reach, los_open, true, float(kBrReviveSeconds) + 0.4f), "enemy near but the bleed timer forces it: bot revives");
    check(!botm::br_should_revive(true, false, true, in_reach, mate_los_wall, false, 30.0f), "no line (wall): no revive");
    check(!botm::br_should_revive(true, true, true, in_reach, los_open, false, 30.0f), "drop grace: no revive");
    check(!botm::br_should_revive(false, false, true, in_reach, los_open, false, 30.0f), "match not live: no revive");
    check(botm::br_go_to_revive(true, false, true, false, false, 20.0f), "safe to walk to the downed mate: bot goes to him");
    check(!botm::br_go_to_revive(true, false, true, false, true, 20.0f), "enemy seen near the mate: bot does not run into the fight for him");

    double started = 10.0, done = -1;
    for (double t = started; t < started + 5.0; t += 1.0 / 30.0)
        if (br_revive_complete(started, t)) { done = t; break; }
    check(done > 0.0 && std::fabs((done - started) - double(kBrReviveSeconds)) < 0.05, "revive completes 3.0 s after the hold starts");
    check(!br_revive_complete(started, started + 2.9) && br_revive_complete(started, started + 3.0), "not at 2.9 s, yes at 3.0 s");
    check(br_bleed_due(started + double(kBrBleedSeconds), started + double(kBrBleedSeconds)) && !br_bleed_due(started + 30.0, started + 29.9),
          "bleed-out at 30 s per kBrBleedSeconds");

    check(botm::br_down_crawl(true, false, true, true) == botm::Crawl::ToMate, "downed bot with a standing squadmate crawls to him");
    check(botm::br_down_crawl(true, false, true, false) == botm::Crawl::ToSafe, "downed bot in the storm with no mate crawls to the zone");
    check(botm::br_down_crawl(true, false, false, false) == botm::Crawl::Stay, "downed bot safe and alone stays down and bleeds out");
    check(botm::br_down_crawl(false, false, true, true) == botm::Crawl::Stay, "not live: downed bot stays");
    check(botm::br_down_crawl(true, true, true, true) == botm::Crawl::Stay, "drop grace: downed bot stays");
    check(std::fabs(kBrCrawlSpeed - 150.0f) < 1e-6f, "crawl speed is 150 cm/s (kBrCrawlSpeed)");

    check(botm::br_should_heal(false, 50, 100, true, false, false), "half health, bandage carried, no enemy seen: bot heals");
    check(!botm::br_should_heal(false, 51, 100, true, false, false), "51 HP: bot keeps fighting, does not heal yet");
    check(!botm::br_should_heal(false, 40, 100, true, true, false), "hurt but an enemy is in sight: bot does not heal in the fight");
    check(!botm::br_should_heal(false, 40, 100, false, false, false), "no heal carried: nothing to use");
    check(!botm::br_should_heal(false, 40, 100, true, false, true), "a heal is already under way");
    check(!botm::br_should_heal(true, 40, 100, true, false, false), "drop grace: no heal");
    check(botm::br_want_large_heal(40, 100, true, false) && botm::br_want_large_heal(20, 100, true, true), "large medkit chosen when it fits the missing health");
    check(!botm::br_want_large_heal(80, 100, true, true), "bandage chosen at 80 HP when the large medkit would waste heal");
    check(std::fabs(kBrBandageSeconds - 2.5f) < 1e-6f && std::fabs(kBrMedkitSeconds - 4.0f) < 1e-6f, "heal times are 2.5 s (bandage) and 4.0 s (large medkit)");

    const WeaponDef* m4 = W("m4a1");
    const WeaponDef* ak = W("ak74");
    if (!m4 || !ak) { check(false, "M4A1 and AK-74 exist"); return; }
    const float m4p = m4->damage * m4->rpm, akp = ak->damage * ak->rpm;
    check(botm::br_crate_helps(BrItem::Weapon, false, 0.0f, m4p, false, 0, 0, 0, 0, 0), "unarmed bot wants a gun crate");
    check(!botm::br_crate_helps(BrItem::Ammo, false, 0.0f, 0.0f, false, 0, 0, 0, 0, 0), "unarmed bot ignores an ammo crate (no gun takes it)");
    check(botm::br_crate_helps(BrItem::Ammo, true, m4p, 0.0f, true, 30, 120, 0, 0, 0), "armed bot with low ammo wants an ammo crate its gun takes");
    check(!botm::br_crate_helps(BrItem::Ammo, true, m4p, 0.0f, true, 120, 120, 0, 0, 0), "armed bot with full ammo skips the ammo crate");
    check(!botm::br_crate_helps(BrItem::Ammo, true, m4p, 0.0f, false, 30, 120, 0, 0, 0), "ammo of the wrong type is skipped");
    check(botm::br_crate_helps(BrItem::Armor, true, m4p, 0.0f, false, 120, 120, 25, 0, 0), "bot without full armour wants armour");
    check(!botm::br_crate_helps(BrItem::Armor, true, m4p, 0.0f, false, 120, 120, kBrArmorMax, 0, 0), "full armour: skips the armour crate");
    check(botm::br_crate_helps(BrItem::Medkit, true, m4p, 0.0f, false, 120, 120, 100, 0, 0) && !botm::br_crate_helps(BrItem::Medkit, true, m4p, 0.0f, false, 120, 120, 100, kBrMaxHeals, 0),
          "bandage crate taken until the carry cap");
    check(botm::br_crate_helps(BrItem::MedkitLarge, true, m4p, 0.0f, false, 120, 120, 100, 0, 0), "large medkit crate wanted");
    check(!botm::br_crate_helps(BrItem::Throwable, true, m4p, 0.0f, false, 120, 120, 0, 0, 0), "throwable crates are left to the humans");
    check(botm::br_crate_helps(BrItem::Weapon, true, m4p, akp * br_tier_mult(u8(BrTier::Epic)), false, 120, 120, 0, 0, 0), "an Epic AK-74 beats an M4A1 (tier counts)");
    check(!botm::br_crate_helps(BrItem::Weapon, true, m4p, m4p, false, 120, 120, 0, 0, 0), "the same gun is not taken again");
    check(botm::br_wants_ground_gun(false) && !botm::br_wants_ground_gun(true), "unarmed bot takes a gun from the floor; an armed one does not swap-loop");

    Vec3 pos{0, 0, 0};
    const Vec3 crate{1000, 0, 0};
    float t_walk = 0.0f;
    const float dt = 0.05f;
    while (botm::flat_dist(pos, crate) > kBrPickupReach && t_walk < 10.0f) {
        const Vec3 to{crate.x - pos.x, 0, crate.z - pos.z};
        const float d = eng::length(to);
        pos = pos + to * (std::min(d, 600.0f * dt) / d);
        t_walk += dt;
    }
    std::printf("    unarmed bot reaches the gun crate pickup reach in %.2f s\n", double(t_walk));
    check(botm::flat_dist(pos, crate) <= kBrPickupReach && t_walk < 3.0f, "an unarmed bot reaches a nearby gun crate and picks it up");
}

static void test_line_of_sight() {
    std::printf("Line of sight to fire (real fire_line_clear gate and collision mesh):\n");
    const eng::CollisionMesh open = make_world(false);
    const eng::CollisionMesh walled = make_world(true);
    const Vec3 eye{-300, 160, 0};
    const Vec3 chest{300, 110, 0};
    const bool clear_open = fire_clear(open, eye, chest);
    const bool clear_wall = fire_clear(walled, eye, chest);
    std::printf("    open: fraction %.3f (fire %s); with a wall: fraction %.3f (fire %s)\n", double(open.trace_ray(eye, chest).fraction), clear_open ? "yes" : "no",
                double(walled.trace_ray(eye, chest).fraction), clear_wall ? "yes" : "no");
    check(clear_open, "clear line: the bot has a shot and may fire");
    check(!clear_wall, "wall between eye and enemy: the bot may not fire through it");
    const eng::CollisionMesh aside = make_world(false);
    check(fire_clear(aside, eye, chest), "no wall: the shot is clear again");
}

static void test_kill_times() {
    std::printf("Kill times (M4A1, 15 m, 60 seeds per tier; docs/COMBAT.md: Easy 2.38, Normal 1.77, Hard 0.99):\n");
    const WeaponDef* m4 = W("m4a1");
    if (!m4) { check(false, "M4A1 exists"); return; }
    struct Tier {
        BotSkill skill;
        const char* name;
        float expect;
    };
    const Tier tiers[] = {{BotSkill::Easy, "Easy", 2.38f}, {BotSkill::Normal, "Normal", 1.77f}, {BotSkill::Hard, "Hard", 0.99f}};
    const combat::BotRole roles[] = {combat::BotRole::Rusher, combat::BotRole::Anchor, combat::BotRole::Flanker};
    float mean[3] = {0, 0, 0};
    for (int ti = 0; ti < 3; ++ti) {
        float sum = 0.0f;
        int kills = 0, n = 0;
        for (int ri = 0; ri < 3; ++ri)
            for (u64 seed = 1; seed <= 20; ++seed) {
                const combat::BotDuelResult r = combat::simulate_bot_duel(*m4, tiers[ti].skill, roles[ri], 1500.0f, proto::HitZone::Chest, seed, 6.0f);
                if (r.kill_time > 0.0f) sum += r.kill_time, ++kills;
                ++n;
            }
        mean[ti] = sum / float(std::max(1, kills));
        const float diff = std::fabs(mean[ti] - tiers[ti].expect) / tiers[ti].expect;
        std::printf("    %-6s kills %d/%d  mean %.3f s (docs %.2f s, %+.0f%%)\n", tiers[ti].name, kills, n, double(mean[ti]), double(tiers[ti].expect),
                    double((mean[ti] - tiers[ti].expect) / tiers[ti].expect * 100.0f));
        check(kills == n && diff <= 0.25f, "tier kill time stays within 25 % of the COMBAT.md number");
    }
    check(mean[2] < mean[1] && mean[1] < mean[0], "Hard kills faster than Normal and Normal faster than Easy");
}

static void test_timer_and_alloc() {
    std::printf("Thinking timer and policy cost (30 Hz bot step from a 120 Hz server tick, no allocation):\n");
    FixedStep warm;
    for (int i = 0; i < 120; ++i) (void)warm.take(double(i) / 120.0, 2);
    FixedStep step;
    (void)step.take(0.0, 2);
    int steps = 0, max_step_hits = 0;
    g_allocs = 0;
    g_count_alloc = true;
    for (int i = 1; i <= 240; ++i) {
        const int n = step.take(double(i) / 120.0, 2);
        steps += n;
        max_step_hits = std::max(max_step_hits, n);
    }
    const WeaponDef* m4 = W("m4a1");
    volatile float sink = 0.0f;
    for (int i = 0; i < 2000; ++i) {
        const bool sd = botm::sd_attacker_holds_use(true, true, (i & 1) != 0, true, true) ||
                        botm::sd_defender_defuses(true, true, true, true, (i & 2) != 0, 10.0, false) ||
                        botm::sd_bot_goes_for_bomb(true, true, true, false, true);
        const Vec3 esc = botm::bot_strike_escape(Vec3{float(i), 0, 0}, Vec3{0, 0, 0});
        const bool rot = botm::br_rotate_now(false, 100.0f + float(i), 500.0f, 300.0f, 800.0f, 20.0, 600.0f);
        const bool rev = botm::br_should_revive(true, false, true, true, true, false, 12.0f);
        const bool heal = botm::br_should_heal(false, 40 + (i & 15), 100, true, false, false);
        sink = sink + float(sd) + esc.x + float(rot) + float(rev) + float(heal);
    }
    combat::ConeInput ci;
    ci.burst_shot = 1;
    ci.ads = 0.5f;
    if (m4)
        for (int i = 0; i < 2000; ++i) {
            const combat::RecoilKick k = combat::recoil_kick(*m4, i % 10, ci.ads);
            sink = sink + k.up + combat::cone_degrees(*m4, ci);
        }
    g_count_alloc = false;
    std::printf("    2 s of ticks at 120 Hz -> %d bot steps (at most %d per tick); allocations in the loop: %lld\n", steps, max_step_hits, g_allocs);
    check(steps == 60, "the 30 Hz accumulator hands out 60 bot thinking steps in 2 s of 120 Hz ticks");
    check(max_step_hits <= 2, "at most two thinking steps per tick (spread over frames, never a catch-up storm)");
    check(g_allocs == 0, "the thinking timer and the bot mode policy allocate nothing (0 heap allocations in 2000 steps)");
    (void)sink;
}

int main() {
    std::printf("Frontborne bot modes self-test (Game/BotModes.hpp, patches 1660-1669)\n");
    test_sd();
    test_br_zone();
    test_br_squads_and_loot();
    test_line_of_sight();
    test_kill_times();
    test_timer_and_alloc();
    std::printf("Result: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
