// Frontborne performance budget guard (patches 1860-1899, telemetry 2600-2602).
//
// One header with the fixed caps the client already respects (pool sizes from Game/Feedback.hpp,
// the match player count from Game/Rules.hpp), a tiny text cache (a string is rebuilt only when
// its value changes), the state of the F7 perf overlay and the frame telemetry window used by
// the overlay and the benchmark CSV log. Plain values and std::string only, no engine include,
// so the headless self-tests build on any machine:
//   g++ -std=c++23 -O2 -IShared fork/perf_selftest.cpp -o perf_selftest && ./perf_selftest
//   g++ -std=c++23 -O2 -IShared tools/perf/telemetry_selftest.cpp -o telemetry_selftest && ./telemetry_selftest
#pragma once

#include "Game/Feedback.hpp"

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <psapi.h>
#endif

#include <algorithm>
#include <array>
#include <cstdint>
#include <string>
#include <string_view>

namespace lsf::perf {

// ── Budget caps ────────────────────────────────────────────────────────────────
// The pools in Game/Feedback.hpp are the hard cap on live shot effects; PerfBudget only names
// them so one header shows the whole per-frame budget. The static_asserts keep them in step.
inline constexpr int kMaxActiveTracers = int(fb::kMaxTracers);   // 32
inline constexpr int kMaxActiveImpacts = int(fb::kMaxImpacts);   // 32
inline constexpr int kMaxActiveFlashes = int(fb::kMaxFlashes);   // 8
inline constexpr int kMaxPlayersScanned = 104;                   // Game/Rules.hpp kMaxMatchPlayers
inline constexpr int kMaxHudTextBuildsPerFrame = 64;             // HUD text values rebuilt in one frame
inline constexpr int kMaxCounterDisplay = 9999;                  // overlay readout clamp

static_assert(kMaxActiveTracers == 32, "tracer pool cap moved: update PerfBudget");
static_assert(kMaxActiveImpacts == 32, "impact pool cap moved: update PerfBudget");
static_assert(kMaxActiveFlashes == 8, "flash pool cap moved: update PerfBudget");
static_assert(kMaxPlayersScanned == 104, "match player cap moved: update PerfBudget");

// ── Text caches: rebuild only when the value changes ───────────────────────────
// Each returns a const std::string& that stays valid until the next get() on the same cache.
// builds() counts how many times the string was rebuilt (the self-test checks it).
class IntText {
public:
    const std::string& get(int v) {
        if (!have_ || v != last_) {
            have_ = true;
            last_ = v;
            text_ = std::to_string(v);
            ++builds_;
        }
        return text_;
    }
    int last() const { return last_; }
    int builds() const { return builds_; }
    void clear() { have_ = false; text_.clear(); }

private:
    int last_ = 0;
    bool have_ = false;
    std::string text_;
    int builds_ = 0;
};

// "a / b"
class PairText {
public:
    const std::string& get(int a, int b) {
        if (!have_ || a != a_ || b != b_) {
            have_ = true;
            a_ = a;
            b_ = b;
            text_ = std::to_string(a) + " / " + std::to_string(b);
            ++builds_;
        }
        return text_;
    }
    int builds() const { return builds_; }
    void clear() { have_ = false; text_.clear(); }

private:
    int a_ = 0, b_ = 0;
    bool have_ = false;
    std::string text_;
    int builds_ = 0;
};

// prefix + number + suffix, e.g. "ROUND 3", "ARMOR 50", "NEXT 600 PTS", "x2".
class WrapText {
public:
    const std::string& get(std::string_view prefix, int v, std::string_view suffix = {}) {
        if (!have_ || v != last_ || prefix != prefix_ || suffix != suffix_) {
            have_ = true;
            last_ = v;
            prefix_.assign(prefix);
            suffix_.assign(suffix);
            text_.assign(prefix);
            text_ += std::to_string(v);
            text_.append(suffix);
            ++builds_;
        }
        return text_;
    }
    int builds() const { return builds_; }
    void clear() { have_ = false; text_.clear(); }

private:
    int last_ = 0;
    bool have_ = false;
    std::string prefix_, suffix_, text_;
    int builds_ = 0;
};

// One pass over the match's players: total and bots. draw_perf_overlay feeds it once per player,
// so the overlay never walks the player map twice.
struct PlayerCounts {
    int players = 0, bots = 0;
    void add(bool is_bot) {
        ++players;
        bots += is_bot ? 1 : 0;
    }
};

// ── F7 perf overlay state ──────────────────────────────────────────────────────
// frame() is called once per client frame; with `on` false it returns at once (one branch).
// The counters setters clamp to the caps above. The frame window (frames, average ms, worst
// ms) closes and restarts every second of app time.
struct Overlay {
    bool on = false;                 // F7 toggles it; off by default
    double window_start = -1;        // app time the open window began
    int frames = 0;                  // frames in the open window
    double sum_ms = 0;               // sum of frame times in the open window
    double worst_ms = 0;             // worst frame time in the open window
    double fps = 0;                  // last completed window: frames per second
    double avg_ms = 0;               // last completed window: average frame time
    double worst_last_s = 0;         // last completed window: worst frame time
    int ping_ms = 0, players = 0, bots = 0, tracers = 0, impacts = 0, tags = 0;

    void reset() {
        window_start = -1;
        frames = 0;
        sum_ms = worst_ms = 0;
        fps = avg_ms = worst_last_s = 0;
        ping_ms = players = bots = tracers = impacts = tags = 0;
    }

    void toggle() {
        on = !on;
        reset();
    }

    // One frame. dt_s: the frame's time in seconds. now_s: app time in seconds.
    void frame(double now_s, double dt_s) {
        if (!on) return;
        if (window_start < 0) window_start = now_s;
        const double ms = std::clamp(dt_s * 1000.0, 0.0, 10000.0);
        ++frames;
        sum_ms += ms;
        if (ms > worst_ms) worst_ms = ms;
        const double span = now_s - window_start;
        if (span >= 1.0) {
            fps = double(frames) / span;
            avg_ms = sum_ms / double(frames);
            worst_last_s = worst_ms;
            window_start = now_s;
            frames = 0;
            sum_ms = worst_ms = 0;
        }
    }

    static int clamp_count(int v, int hi) { return v < 0 ? 0 : v > hi ? hi : v; }

    // The per-frame counters shown on the overlay, clamped to their budget caps.
    void set_counts(int players_now, int bots_now, int tracers_now, int impacts_now, int tags_now, int ping_now) {
        players = clamp_count(players_now, kMaxPlayersScanned);
        bots = clamp_count(bots_now, kMaxPlayersScanned);
        tracers = clamp_count(tracers_now, kMaxActiveTracers);
        impacts = clamp_count(impacts_now, kMaxActiveImpacts);
        tags = clamp_count(tags_now, kMaxPlayersScanned);
        ping_ms = clamp_count(ping_now, kMaxCounterDisplay);
    }
};

// ── Frame telemetry (patches 2600-2602) ────────────────────────────────────────
// A fixed-size ring of the last kTelemetrySamples frames. No allocation: arrays only. App::frame
// calls frame() once per frame with the frame time, CPU work time (before the frame-limit sleep),
// simulation time (world update) and network processing time (poll and flush). summary() sorts
// one copy of the ring to give average FPS, 1% low FPS, p50/p95/p99 frame time and the section
// means. It is meant to run once per second (overlay, benchmark CSV), not per frame.
inline constexpr int kTelemetrySamples = 2048;

struct Summary {
    int samples = 0;
    double span_ms = 0;     // sum of frame times in the ring
    double fps = 0;         // sample count / span
    double avg_ms = 0;      // mean frame time
    double p50_ms = 0, p95_ms = 0, p99_ms = 0;
    double low1_fps = 0;    // 1% low: 1000 / mean of the worst 1% frame times
    double cpu_ms = 0;      // mean CPU frame work (before pacing sleep)
    double sim_ms = 0;      // mean simulation update time
    double net_ms = 0;      // mean network poll/flush time
    double mem_mb = 0;      // process working set in MB (Windows; 0 where not available)
};

class Telemetry {
public:
    static constexpr int kSamples = kTelemetrySamples;

    void clear() {
        count_ = next_ = 0;
        load_last_ms_ = load_total_ms_ = 0;
        loads_ = 0;
    }

    // One client frame. Times are milliseconds; values are clamped to 0..60000.
    void frame(double dt_ms, double cpu_ms, double sim_ms, double net_ms) {
        dt_[next_] = float(clamp_ms(dt_ms));
        cpu_[next_] = float(clamp_ms(cpu_ms));
        sim_[next_] = float(clamp_ms(sim_ms));
        net_[next_] = float(clamp_ms(net_ms));
        next_ = (next_ + 1) % kSamples;
        if (count_ < kSamples) ++count_;
    }

    // One completed map load (start of loading screen to world ready).
    void loading(double ms) {
        const double v = clamp_ms(ms);
        load_last_ms_ = v;
        load_total_ms_ += v;
        ++loads_;
    }

    int samples() const { return count_; }
    double last_loading_ms() const { return load_last_ms_; }
    double total_loading_ms() const { return load_total_ms_; }
    int loads() const { return loads_; }

    Summary summary() const {
        Summary s;
        s.samples = count_;
        if (count_ <= 0) return s;
        std::array<float, kSamples> sorted{};
        double sum_dt = 0, sum_cpu = 0, sum_sim = 0, sum_net = 0;
        for (int i = 0; i < count_; ++i) {
            sorted[i] = dt_[i];
            sum_dt += dt_[i];
            sum_cpu += cpu_[i];
            sum_sim += sim_[i];
            sum_net += net_[i];
        }
        s.span_ms = sum_dt;
        s.fps = sum_dt > 0 ? double(count_) * 1000.0 / sum_dt : 0;
        s.avg_ms = sum_dt / double(count_);
        s.cpu_ms = sum_cpu / double(count_);
        s.sim_ms = sum_sim / double(count_);
        s.net_ms = sum_net / double(count_);
        std::sort(sorted.begin(), sorted.begin() + count_);
        s.p50_ms = percentile(sorted, count_, 0.50);
        s.p95_ms = percentile(sorted, count_, 0.95);
        s.p99_ms = percentile(sorted, count_, 0.99);
        int worst = count_ / 100;
        if (worst < 1) worst = 1;
        double worst_sum = 0;
        for (int i = count_ - worst; i < count_; ++i) worst_sum += sorted[i];
        s.low1_fps = worst_sum > 0 ? 1000.0 * double(worst) / worst_sum : 0;
        s.mem_mb = working_set_mb();
        return s;
    }

    static double working_set_mb() {
#if defined(_WIN32)
        PROCESS_MEMORY_COUNTERS pmc{};
        if (K32GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof pmc) && pmc.WorkingSetSize > 0)
            return double(pmc.WorkingSetSize) / (1024.0 * 1024.0);
#endif
        return 0.0;
    }

private:
    static double clamp_ms(double v) { return v < 0 ? 0 : v > 60000 ? 60000 : v; }
    // Nearest-rank percentile on an ascending array.
    static double percentile(const std::array<float, kSamples>& a, int n, double p) {
        int idx = int(p * double(n - 1) + 0.5);
        if (idx < 0) idx = 0;
        if (idx >= n) idx = n - 1;
        return double(a[idx]);
    }

    std::array<float, kSamples> dt_{}, cpu_{}, sim_{}, net_{};
    int count_ = 0, next_ = 0;
    double load_last_ms_ = 0, load_total_ms_ = 0;
    int loads_ = 0;
};

// The client's one telemetry window (header-only, no engine dependency).
inline Telemetry& telemetry() {
    static Telemetry t;
    return t;
}

}  // namespace lsf::perf
