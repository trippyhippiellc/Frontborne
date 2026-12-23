// Headless checks for eng::time::FixedStep (patches 2604-2605, Shared/Engine/Core/Time.hpp).
// Needs a prepared tree (Get-Source.ps1), because Time.hpp comes from the pinned upstream base:
//   g++ -std=c++23 -O2 -IShared tools/perf/fixed_step_selftest.cpp -o fixed_step_selftest && ./fixed_step_selftest
#include "Engine/Core/Time.hpp"

#include <cmath>
#include <cstdio>

namespace {
int g_checks = 0, g_failed = 0;
void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) {
        ++g_failed;
        std::printf("FAIL: %s\n", what);
    }
}
}  // namespace

int main() {
    using eng::time::FixedStep;
    // FixedStep types live in eng::time; bring the name into scope with a using declaration
    // only if the namespace is eng::time (Time.hpp declares namespace eng::time).
    {
        eng::time::FixedStep s(1.0 / 120.0);
        s.begin(100.0);
        // A tick that takes 2 ms: wait 6.333 ms, so the period stays 8.333 ms.
        const double w1 = s.next_wait(100.002);
        check(std::fabs(w1 - (1.0 / 120.0 - 0.002)) < 1e-12, "FixedStep subtracts tick work");
        // Next tick starts on time and takes 2 ms again: period still 8.333 ms.
        const double w2 = s.next_wait(100.0 + 1.0 / 120.0 + 0.002);
        check(std::fabs(w2 - (1.0 / 120.0 - 0.002)) < 1e-12, "FixedStep holds the rate");
        // A tick that runs past its deadline: no wait and no burst; deadline resets to now.
        const double w3 = s.next_wait(100.0 + 1.0 / 60.0 + 0.5);
        check(w3 == 0.0 && s.late_steps == 1, "FixedStep drops a late step");
        const double w4 = s.next_wait(100.0 + 1.0 / 60.0 + 0.5 + 0.001);
        check(w4 > 0.0 && w4 <= 1.0 / 120.0, "FixedStep resumes after a late step");
        eng::time::FixedStep bad(0.0);
        check(bad.step == 1.0 / 120.0, "FixedStep ignores a zero step");
    }
    // Simulated 120 Hz loop with 1 ms of work per tick: 1200 ticks over 10 s of virtual time.
    {
        FixedStep s(1.0 / 120.0);
        double now = 0.0;
        s.begin(now);
        int ticks = 0;
        while (now < 10.0) {
            now += 0.001;                 // tick work
            const double wait = s.next_wait(now);
            if (wait > 0) now += wait;    // sleep, exact virtual clock
            ++ticks;
        }
        check(ticks >= 1200 && ticks <= 1201, "120 Hz loop runs 1200 ticks in 10 s with 1 ms work");
        check(s.late_steps == 0, "no late steps in the 120 Hz loop");
    }
    (void)sizeof(FixedStep);
    std::printf("fixed_step_selftest: %d checks, %d failed\n", g_checks, g_failed);
    return g_failed == 0 ? 0 : 1;
}
