// Headless checks for the perf telemetry window in Shared/Game/PerfBudget.hpp (patches 2600-2602).
// Build and run from game/:
//   g++ -std=c++23 -O2 -IShared tools/perf/telemetry_selftest.cpp -o telemetry_selftest && ./telemetry_selftest
#include "Game/PerfBudget.hpp"

#include <cmath>
#include <cstdio>
#include <string>

namespace {

int g_checks = 0, g_failed = 0;

void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) {
        ++g_failed;
        std::printf("FAIL: %s\n", what);
    }
}

bool near(double a, double b, double eps = 1e-6) { return std::fabs(a - b) <= eps; }

}  // namespace

int main() {
    using namespace lsf::perf;

    // Empty window: zeros, no divide by zero.
    {
        Telemetry t;
        const Summary s = t.summary();
        check(s.samples == 0 && s.fps == 0 && s.avg_ms == 0 && s.low1_fps == 0, "empty summary is zero");
        check(t.samples() == 0 && t.loads() == 0 && t.last_loading_ms() == 0, "empty counters are zero");
    }

    // Fixed frame times: 100 frames at 10 ms and 100 at 20 ms.
    {
        Telemetry t;
        for (int i = 0; i < 100; ++i) t.frame(10.0, 4.0, 1.0, 0.5);
        for (int i = 0; i < 100; ++i) t.frame(20.0, 8.0, 3.0, 1.5);
        const Summary s = t.summary();
        check(s.samples == 200, "sample count 200");
        check(near(s.span_ms, 3000.0), "span 3000 ms");
        check(near(s.avg_ms, 15.0), "avg 15 ms");
        check(near(s.fps, 200.0 * 1000.0 / 3000.0, 1e-6), "fps = 66.67");
        check(near(s.p50_ms, 10.0, 10.0), "p50 is 10 or 20 ms (nearest rank)");
        check(near(s.p95_ms, 20.0) && near(s.p99_ms, 20.0), "p95/p99 are 20 ms");
        // Worst 1% = 2 samples (200 / 100): both 20 ms -> 50 fps.
        check(near(s.low1_fps, 50.0), "1% low is 50 fps");
        check(near(s.cpu_ms, 6.0), "cpu mean 6 ms");
        check(near(s.sim_ms, 2.0), "sim mean 2 ms");
        check(near(s.net_ms, 1.0), "net mean 1 ms");
    }

    // Ring wraps: keep the latest kSamples frames.
    {
        Telemetry t;
        for (int i = 0; i < Telemetry::kSamples + 500; ++i) t.frame(20.0, 5.0, 2.0, 1.0);
        t.clear();
        for (int i = 0; i < 3000; ++i) t.frame(20.0, 5.0, 2.0, 1.0);
        const Summary s = t.summary();
        check(t.samples() == Telemetry::kSamples, "ring capped at kSamples");
        check(near(s.avg_ms, 20.0) && near(s.fps, 50.0) && near(s.cpu_ms, 5.0), "ring keeps steady values");
        check(near(s.low1_fps, 50.0), "ring 1% low steady");
    }

    // One long hitch in a short window must show up in p99 and the 1% low (51 frames: 50 at
    // 10 ms and one at 200 ms, so the outlier lands on the p99 index).
    {
        Telemetry t;
        for (int i = 0; i < 50; ++i) t.frame(10.0, 4.0, 1.0, 0.2);
        t.frame(200.0, 60.0, 30.0, 2.0);
        const Summary s = t.summary();
        check(near(s.p50_ms, 10.0, 1.0), "hitch: p50 stays ~10 ms");
        check(near(s.p99_ms, 200.0) && near(s.p95_ms, 10.0), "hitch: p99 sees the 200 ms frame, p95 does not");
        // Worst 1% = at least 1 frame (51 / 100 -> 1) -> 200 ms -> 5 fps.
        check(near(s.low1_fps, 5.0), "hitch: 1% low reflects the hitch");
    }

    // Clamps: negative and huge inputs.
    {
        Telemetry t;
        t.frame(-5.0, -1.0, -2.0, -3.0);
        t.frame(1e9, 1e9, 1e9, 1e9);
        const Summary s = t.summary();
        check(near(s.avg_ms, 30000.0), "clamp to 0 and 60000 ms");
    }

    // Loading accounting.
    {
        Telemetry t;
        t.loading(1234.5);
        t.loading(765.5);
        check(t.loads() == 2, "two loads");
        check(near(t.last_loading_ms(), 765.5), "last load");
        check(near(t.total_loading_ms(), 2000.0), "total load");
        t.clear();
        check(t.loads() == 0 && t.last_loading_ms() == 0 && t.samples() == 0, "clear resets all");
    }

    // Singleton and memory reader.
    {
        Telemetry& a = telemetry();
        Telemetry& b = telemetry();
        check(&a == &b, "telemetry() is one shared window");
        a.clear();
        check(Telemetry::working_set_mb() >= 0.0, "working set is non-negative");
        check(kTelemetrySamples == 2048, "ring size is 2048 samples");
    }

    std::printf("telemetry_selftest: %d checks, %d failed\n", g_checks, g_failed);
    return g_failed == 0 ? 0 : 1;
}
