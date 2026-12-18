// Smoothness helpers shared by the game, the server and the timing harness (Round 13).
//
// Small, allocation-free pieces of the frame-pacing and bot-AI work:
//  - hermite_position: smooth remote-soldier interpolation between two snapshots that carries
//    the reported velocity, so a soldier does not turn a sharp corner every snapshot;
//  - FixedStep: a steady fixed-step accumulator (the server ticks faster than the bots think);
//  - pick_spread_index: chooses a spawn point spread away from the soldiers already standing.
#pragma once

#include "Engine/Core/Math.hpp"

#include <algorithm>
#include <cmath>
#include <vector>

namespace lsf {

// Cubic Hermite between two samples (position and velocity in cm and cm/s), t in 0..1 over a
// segment of `dt` seconds. Clamps each axis into the range its endpoints and tangent ends
// cover, so a velocity spike (a teleport, a hard stop) cannot throw the drawn body off.
inline eng::Vec3 hermite_position(const eng::Vec3& p0, const eng::Vec3& v0, const eng::Vec3& p1, const eng::Vec3& v1, float dt, float t) {
    if (dt <= 1e-6f) return p1;
    const float u = std::clamp(t, 0.0f, 1.0f);
    const float u2 = u * u, u3 = u2 * u;
    const float h00 = 2.0f * u3 - 3.0f * u2 + 1.0f;
    const float h10 = u3 - 2.0f * u2 + u;
    const float h01 = -2.0f * u3 + 3.0f * u2;
    const float h11 = u3 - u2;
    eng::Vec3 out{};
    const eng::Vec3 e0 = p0 + v0 * dt, e1 = p1 - v1 * dt;
    for (int i = 0; i < 3; ++i) {
        const float a = p0[i] * h00 + v0[i] * dt * h10 + p1[i] * h01 + v1[i] * dt * h11;
        const float lo = std::min({p0[i], p1[i], e0[i], e1[i]});
        const float hi = std::max({p0[i], p1[i], e0[i], e1[i]});
        out[i] = std::clamp(a, lo, hi);
    }
    return out;
}

// Whole fixed steps of `step` seconds since the last call, at most `max_steps` per call: a
// late or busy tick does not make the simulated bodies lurch, and a long stall starts afresh
// instead of catching up in a burst.
struct FixedStep {
    double step = 1.0 / 30.0;
    double last = -1.0;   // < 0: no call yet (a caller's clock may start at 0)
    int take(double now, int max_steps = 2) {
        if (last < 0.0) {
            last = now;
            return 0;
        }
        int n = 0;
        while (now - last >= step - 1e-6 && n < max_steps) {
            last += step;
            ++n;
        }
        if (now - last > step * 4.0) last = now;
        return n;
    }
};

// Picks a candidate point for a new soldier: the one whose nearest flat (XZ) distance to
// `occupied` is greatest. Candidates within `safe` of every soldier are avoided when any
// candidate is further than that. `tie` (0..1) adds a small deterministic nudge so two bots
// with the same best point do not always take the same one. -1 when there are no candidates.
inline int pick_spread_index(const std::vector<eng::Vec3>& candidates, const std::vector<eng::Vec3>& occupied, float safe, float tie) {
    if (candidates.empty()) return -1;
    int best = 0;
    float best_score = -1e30f;
    for (size_t i = 0; i < candidates.size(); ++i) {
        float nearest = 1e30f;
        for (const eng::Vec3& o : occupied) {
            const float dx = candidates[i].x - o.x, dz = candidates[i].z - o.z;
            nearest = std::min(nearest, std::sqrt(dx * dx + dz * dz));
        }
        const float score = (nearest >= safe ? 0.0f : -1e6f) + nearest + std::clamp(tie, 0.0f, 1.0f) * 40.0f;
        if (score > best_score) best_score = score, best = int(i);
    }
    return best;
}

}  // namespace lsf
