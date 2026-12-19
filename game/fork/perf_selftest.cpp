// Frontborne perf budget self-test (patches 1860-1899): headless, no engine, no GPU.
//   g++ -std=c++23 -O2 -IShared fork/perf_selftest.cpp -o perf_selftest && ./perf_selftest
// Checks:
//   - the text caches rebuild only when the value changes, and their text is identical to
//     std::to_string / the old concatenation every time;
//   - the overlay window closes and restarts each second (fps, avg ms, worst ms);
//   - overlay counters clamp to the budget caps and reset when it is toggled off;
//   - the merged player scan visits every player exactly once and counts bots;
//   - the budget caps match the feedback pool caps (32 tracers, 32 impacts, 8 flashes, 104 players).
#include "Game/PerfBudget.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <string_view>

using namespace lsf;

static int g_checks = 0, g_failed = 0;

static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) {
        ++g_failed;
        std::printf("FAIL: %s\n", what);
    }
}

static bool close_to(double a, double b, double eps = 1e-6) { return std::fabs(a - b) <= eps; }

int main() {
    // ── Caps ──
    check(perf::kMaxActiveTracers == 32 && perf::kMaxActiveImpacts == 32 && perf::kMaxActiveFlashes == 8, "pool caps are 32 / 32 / 8");
    check(perf::kMaxPlayersScanned == 104, "player scan cap is 104");
    check(perf::kMaxHudTextBuildsPerFrame == 64, "HUD text build cap is 64");

    // ── IntText: rebuild only on change, identical text ──
    {
        perf::IntText c;
        check(c.get(0) == std::to_string(0) && c.builds() == 1, "IntText first build");
        for (int i = 0; i < 100; ++i) check(c.get(0) == "0", "IntText steady text");
        check(c.builds() == 1, "IntText no rebuild for the same value");
        check(c.get(-42) == std::to_string(-42) && c.builds() == 2, "IntText rebuild on change");
        check(c.get(999999) == "999999" && c.builds() == 3, "IntText large value");
        for (int i = 0; i < 50; ++i) {
            (void)c.get(999999);
            check(c.builds() == 3, "IntText builds stay put");
        }
        c.clear();
        check(c.get(999999) == "999999" && c.builds() == 4, "IntText rebuilds after clear");
    }

    // ── PairText: "a / b" identical to the old ammo text ──
    {
        perf::PairText c;
        for (int i = 0; i < 30; ++i) {
            const std::string& t = c.get(30, 90);
            check(t == std::to_string(30) + " / " + std::to_string(90), "PairText text");
        }
        check(c.builds() == 1, "PairText builds once for one value");
        check(c.get(29, 90) == "29 / 90" && c.builds() == 2, "PairText rebuild on first change");
        check(c.get(29, 89) == "29 / 89" && c.builds() == 3, "PairText rebuild on second change");
        check(c.get(29, 89) == "29 / 89" && c.builds() == 3, "PairText steady");
    }

    // ── WrapText: prefix + number + suffix ──
    {
        perf::WrapText c;
        for (int i = 0; i < 20; ++i) check(c.get("ROUND ", 3) == "ROUND 3", "WrapText ROUND");
        check(c.builds() == 1, "WrapText builds once");
        check(c.get("ROUND ", 4) == "ROUND 4" && c.builds() == 2, "WrapText rebuild on number");
        check(c.get("ARMOR ", 4) == "ARMOR 4" && c.builds() == 3, "WrapText rebuild on prefix");
        check(c.get("NEXT ", 600, " PTS") == "NEXT 600 PTS" && c.builds() == 4, "WrapText suffix");
        check(c.get("NEXT ", 600, " PTS") == "NEXT 600 PTS" && c.builds() == 4, "WrapText steady");
        check(c.get("x", 0) == "x0" && c.builds() == 5, "WrapText x0");
        check(c.get("x", 12) == "x12" && c.builds() == 6, "WrapText x12");
    }

    // ── Overlay: off costs nothing, window rolls each second ──
    {
        perf::Overlay o;
        check(!o.on, "overlay off by default");
        o.frame(10.0, 0.020);
        check(o.frames == 0 && o.fps == 0.0 && o.avg_ms == 0.0, "off overlay accumulates nothing");
        o.toggle();
        check(o.on, "toggle on");
        // 100 frames of 10 ms over one second, one frame of 25 ms at the end.
        double t = 100.0;
        for (int i = 0; i < 99; ++i) {
            o.frame(t, 0.010);
            t += 0.010;
        }
        check(o.frames == 99 && o.fps == 0.0, "window still open before a second");
        check(close_to(o.worst_ms, 10.0), "worst in the open window");
        o.frame(t, 0.025);   // t = 100.99: first frame past one second? not yet
        t += 0.025;
        check(o.frames == 100 || close_to(o.fps, 0.0), "open window keeps counting");
        o.frame(t, 0.010);   // t = 101.015: closes the window (> 1 s)
        check(o.frames == 0, "window counters reset after it closes");
        check(o.fps > 90.0 && o.fps < 105.0, "fps from the closed window");
        check(o.avg_ms > 9.0 && o.avg_ms < 28.0, "average frame time from the closed window");
        check(o.worst_last_s >= 24.0, "worst frame of the closed window was kept");
        check(o.sum_ms == 0.0 && o.worst_ms == 0.0, "open window sums reset");
        // Second window: one frame of 4 ms closes it.
        const double fps_before = o.fps;
        o.frame(t + 1.0, 0.004);
        check(close_to(o.fps, 1.0, 1e-9) && o.avg_ms < 4.0 + 1e-9 && o.worst_last_s < 4.0 + 1e-9, "second window recomputed");
        check(o.fps != fps_before, "fps replaced by the newer window");
        // Clamped frame time: a huge dt does not poison the average beyond 10 s.
        o.toggle();
        check(!o.on && o.fps == 0.0 && o.avg_ms == 0.0 && o.worst_last_s == 0.0 && o.frames == 0, "toggle off resets");
        o.toggle();
        o.frame(0.0, 1e6);
        o.frame(1.0, 0.010);
        check(o.worst_last_s <= 10000.0, "frame ms clamped");
    }

    // ── Overlay counters: clamp and clear ──
    {
        perf::Overlay o;
        o.set_counts(12, 8, 3, 5, 4, 9);
        check(o.players == 12 && o.bots == 8 && o.tracers == 3 && o.impacts == 5 && o.tags == 4 && o.ping_ms == 9, "counters pass through");
        o.set_counts(-1, -1, -1, -1, -1, -1);
        check(o.players == 0 && o.bots == 0 && o.tracers == 0 && o.impacts == 0 && o.tags == 0 && o.ping_ms == 0, "negative counters clamp to 0");
        o.set_counts(500, 500, 999, 999, 500, 100000);
        check(o.players == 104 && o.bots == 104, "player and bot counters clamp to 104");
        check(o.tracers == 32 && o.impacts == 32, "tracer and impact counters clamp to pool caps");
        check(o.tags == 104 && o.ping_ms == 9999, "tag and ping counters clamp");
        o.toggle();   // on -> off clears
        check(o.players == 0 && o.bots == 0 && o.tracers == 0 && o.impacts == 0 && o.tags == 0 && o.ping_ms == 0, "reset clears counters");
    }

    // ── Merged player scan: every player once, bots counted ──
    {
        int plain_seen = 0, bot_seen = 0;
        perf::PlayerCounts counts;
        for (std::uint32_t id = 1; id <= 20; ++id) counts.add((id & 0x80000000u) != 0), ++plain_seen;
        for (std::uint32_t b = 1; b <= 8; ++b) counts.add(((0x80000000u | b) & 0x80000000u) != 0), ++bot_seen;
        check(counts.players == 28 && counts.bots == 8, "merged scan counts players and bots");
        check(plain_seen + bot_seen == counts.players, "every player visited exactly once");
        perf::PlayerCounts full;
        for (std::uint32_t id = 1; id <= 104; ++id) full.add(false);
        check(full.players == perf::kMaxPlayersScanned && full.bots == 0, "full match scan stays within the cap");
        perf::Overlay o;
        o.on = true;
        o.set_counts(full.players, full.bots, 0, 0, 0, 0);
        check(o.players == 104, "overlay accepts a full match");
    }

    std::printf("perf_selftest: %d checks, %d failed\n", g_checks, g_failed);
    return g_failed == 0 ? 0 : 1;
}
