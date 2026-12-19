// Headless self-test of the shared non-BR match rules (Shared/Game/MatchRules.hpp): S&D round
// flow, scorestreak thresholds and slots, the air strike's area math, medals. Not part of the
// game build. Build and run on any machine with a C++23 compiler:
//   g++ -std=c++23 -I game/Shared game/fork/matchrules_selftest.cpp -o matchrules_selftest
#include "Game/MatchRules.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>

using namespace lsf;

static int g_failed = 0;
static int g_checks = 0;
#define CHECK(cond)                                                          \
    do {                                                                     \
        ++g_checks;                                                          \
        if (!(cond)) {                                                       \
            ++g_failed;                                                      \
            std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);      \
        }                                                                    \
    } while (0)
#define NEAR(a, b, eps) CHECK(std::fabs(float(a) - float(b)) <= float(eps))

int main() {
    // ── Streak thresholds: earned by score, one per crossed threshold, order kept ──
    CHECK(streak_def(Streak::Recon).score == 10);
    CHECK(streak_def(Streak::Supply).score == 18);
    CHECK(streak_def(Streak::AirStrike).score == 28);
    CHECK(streak_def(Streak::Sentry).score == 40);
    CHECK(streak_on_score(0, 9) == Streak::None);
    CHECK(streak_on_score(0, 10) == Streak::Recon);
    CHECK(streak_on_score(9, 11) == Streak::Recon);
    CHECK(streak_on_score(10, 17) == Streak::None);       // already earned Recon
    CHECK(streak_on_score(16, 20) == Streak::Supply);
    CHECK(streak_on_score(27, 28) == Streak::AirStrike);
    CHECK(streak_on_score(39, 45) == Streak::Sentry);
    CHECK(streak_on_score(40, 60) == Streak::None);       // all earned
    CHECK(streak_score(Streak::None) == 0);
    CHECK(next_streak_score(0) == 10);
    CHECK(next_streak_score(10) == 18);
    CHECK(next_streak_score(40) == 0);

    // ── Streak slots: first free, cycling skips empty, full slots hold three ──
    std::array<u8, kStreakSlots> slots{};
    CHECK(free_streak_slot(slots) == 0);
    slots[0] = u8(Streak::Recon);
    CHECK(free_streak_slot(slots) == 1);
    slots[1] = u8(Streak::Supply);
    slots[2] = u8(Streak::AirStrike);
    CHECK(free_streak_slot(slots) == -1);
    CHECK(cycle_streak_slot(slots, 0) == 1);
    CHECK(cycle_streak_slot(slots, 1) == 2);
    CHECK(cycle_streak_slot(slots, 2) == 0);
    slots[1] = u8(Streak::None);
    CHECK(cycle_streak_slot(slots, 0) == 2);   // skips the empty slot
    CHECK(cycle_streak_slot(slots, 2) == 0);
    std::array<u8, kStreakSlots> none{};
    CHECK(cycle_streak_slot(none, 0) == 0);    // nothing to cycle to

    // ── Air strike math: target clamped to 3..35 m across the floor, on the caller's level ──
    {
        const eng::Vec3 o{100.0f, 50.0f, 200.0f};
        const eng::Vec3 near = strike_target(o, eng::Vec3{120.0f, 50.0f, 200.0f});   // 0.2 m ahead
        NEAR(near.y, 50.0f, 1e-4f);
        NEAR(std::hypot(near.x - o.x, near.z - o.z), kStrikeMinRange, 0.5f);
        NEAR(near.x, o.x + kStrikeMinRange, 0.5f);
        const eng::Vec3 far = strike_target(o, eng::Vec3{o.x, 50.0f, o.z + 9000.0f});  // 90 m ahead
        NEAR(std::hypot(far.x - o.x, far.z - o.z), kStrikeMaxRange, 0.5f);
        NEAR(far.z, o.z + kStrikeMaxRange, 0.5f);
        const eng::Vec3 mid = strike_target(o, eng::Vec3{o.x + 1000.0f, 999.0f, o.z});
        NEAR(mid.x, o.x + 1000.0f, 0.5f);
        NEAR(mid.y, o.y, 1e-4f);   // stays on the caller's level even if the aim was above
        const eng::Vec3 same = strike_target(o, o);   // aim on the caller: out in front, minimum reach
        NEAR(std::hypot(same.x - o.x, same.z - o.z), kStrikeMinRange, 0.5f);
    }
    // Damage: full at the middle, minimum at the rim, none past it, always falling with distance.
    CHECK(strike_damage_at(0.0f) == kStrikeDamageMax);
    CHECK(strike_damage_at(kStrikeRadius) == kStrikeDamageMin);
    CHECK(strike_damage_at(kStrikeRadius + 1.0f) == 0);
    CHECK(strike_damage_at(-5.0f) == 0);
    CHECK(strike_damage_at(450.0f) == int(std::lround((kStrikeDamageMax + kStrikeDamageMin) * 0.5f)));
    CHECK(strike_damage_at(100.0f) > strike_damage_at(400.0f));
    CHECK(strike_damage_at(400.0f) > strike_damage_at(800.0f));
    CHECK(strike_damage_at(800.0f) >= kStrikeDamageMin);

    // ── Medals ──
    CHECK(multi_kill_step(0) == 0);
    CHECK(multi_kill_step(1) == 0);
    CHECK(multi_kill_step(2) == 2);   // Double
    CHECK(multi_kill_step(3) == 3);   // Multi (triple)
    CHECK(multi_kill_step(4) == 4);   // Special Force
    CHECK(multi_kill_step(9) == 4);
    CHECK(!comeback_kill(0));
    CHECK(!comeback_kill(1));
    CHECK(comeback_kill(2));
    CHECK(comeback_kill(5));

    // ── Search & Destroy round flow: side swap at goal - 1, first to goal, draw cap ──
    CHECK(sd_half_round(5) == 4);    // first to 5: sides swap after round 4
    CHECK(sd_half_round(2) == 1);
    CHECK(sd_half_round(1) == 0);    // a one-round game never swaps
    CHECK(!sd_match_decided(4, 3, 5, 7));
    CHECK(sd_match_decided(5, 3, 5, 8));
    CHECK(sd_match_decided(3, 5, 5, 8));
    CHECK(!sd_match_decided(4, 4, 5, 8));
    CHECK(sd_match_decided(5, 4, 5, 9));      // the cap: 2 * goal + 1 rounds played
    CHECK(sd_match_decided(3, 2, 5, 11));
    CHECK(sd_match_winner(5, 3, 5, 8) == 1);
    CHECK(sd_match_winner(3, 5, 5, 8) == -1);
    CHECK(sd_match_winner(4, 4, 5, 8) == 0);  // not decided yet
    CHECK(sd_match_winner(5, 5, 5, 11) == 0); // tie at the cap is a draw
    CHECK(sd_match_winner(6, 5, 5, 11) == 1);

    // ── Streaks are only for Team Deathmatch and Team Battle (not BR, not Training) ──
    constexpr u8 kTdm = 1, kTb = 0, kBr = 12, kTrn = 7;
    CHECK(streaks_mode(kTdm, kTb, kTdm));
    CHECK(streaks_mode(kTdm, kTb, kTb));
    CHECK(!streaks_mode(kTdm, kTb, kBr));
    CHECK(!streaks_mode(kTdm, kTb, kTrn));

    std::printf("%d checks, %d failed\n", g_checks, g_failed);
    return g_failed == 0 ? 0 : 1;
}
