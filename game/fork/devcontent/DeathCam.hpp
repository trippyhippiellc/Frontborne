// What happens when you die (Round 18: death flow feel and fairness). Header-only, shared with
// the self-test (fork/deathcam_selftest.cpp). Client-side only: no server state, no messages.
//
//   - kill cam: a 3 second camera on the killer's view of the moment. Each soldier keeps a tiny
//     fixed ring of the last 64 poses the snapshots gave (about 2-3 seconds); when you are killed
//     the killer's ring is copied once into the latest kill's playback and replayed at 1x, then
//     held on the last frame. No heap work per frame, no history beyond that one copy;
//   - the state machine: Alive -> KillCam (3 s, skippable) -> Spectate (a living teammate, the
//     killer, or a squadmate in Battle Royale) or Orbit (Battle Royale with no squadmate left:
//     a slow orbit round where you fell until the match ends);
//   - respawn (TDM and the other respawn types) calls alive() and everything is gone at once.
#pragma once

#include "Engine/Core/Math.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace lsf::dc {

using eng::Vec3;
using u32 = std::uint32_t;
using u8 = std::uint8_t;

inline constexpr float kKillCamSeconds = 3.0f;     // the kill cam's length
inline constexpr float kNoCamSeconds = 0.7f;       // a death with no killer view waits this long
inline constexpr float kOrbitDegPerSec = 12.0f;    // the Battle Royale death orbit's turn rate
inline constexpr float kOrbitDistance = 340.0f;    // cm from the spot where you fell
inline constexpr float kOrbitHeight = 180.0f;      // cm above it
inline constexpr int kRingCap = 64;                // poses kept per soldier
inline constexpr double kFiringWindow = 0.09;      // seconds a shot's muzzle flash shows in the replay

// One pose of a soldier as the server last gave him (feet position, aim yaw/pitch), when it was
// taken, and when he last fired at or before it.
struct Pose {
    Vec3 position{};
    float yaw = 0, pitch = 0;
    double at = 0;
    double fired_at = -10;
};

inline bool valid_pose(const Pose& p) {
    return eng::finite(p.position) && std::isfinite(p.yaw) && std::isfinite(p.pitch) && std::isfinite(p.at);
}

// Fixed ring, oldest first: at(0) is the oldest kept pose, back() the newest. Rejects NaN poses.
struct Ring {
    Pose p[kRingCap];
    int head = 0, count = 0;

    void clear() { head = 0; count = 0; }
    bool empty() const { return count == 0; }
    int size() const { return count; }
    void push(const Pose& v) {
        if (!valid_pose(v)) return;
        p[head] = v;
        head = (head + 1) % kRingCap;
        if (count < kRingCap) ++count;
    }
    const Pose& at(int i) const {
        const int n = count;
        if (n <= 0) return p[0];
        i = std::clamp(i, 0, n - 1);
        return p[(head - n + i + kRingCap * 2) % kRingCap];
    }
    Pose& back() { return p[(head - 1 + kRingCap) % kRingCap]; }
    const Pose& back() const { return p[(head - 1 + kRingCap) % kRingCap]; }
};

struct Sample {
    bool valid = false;
    Vec3 position{};       // feet
    float yaw = 0, pitch = 0;
    bool firing = false;   // a shot of his is going off at this moment
};

// One kill cam's replay: the killer's ring copied at the moment of the kill (the latest kill
// only). `start` copies only the last `n` valid poses.
struct Playback {
    Ring ring{};
    double started = 0;
    float seconds = kKillCamSeconds;
    bool active = false;

    void stop() {
        active = false;
        ring.clear();
    }
    void start(const Ring& r, int n, double now, float secs = kKillCamSeconds) {
        ring.clear();
        seconds = std::max(0.05f, secs);
        active = false;
        const int take = std::min({n, r.size(), kRingCap});
        if (take <= 0) return;
        for (int i = r.size() - take; i < r.size(); ++i) ring.push(r.at(i));
        if (ring.empty()) return;
        started = now;
        active = true;
    }
    // The stretch of history replayed: its first and last pose times. False when inactive.
    bool window(double& from, double& to) const {
        if (!active || ring.empty()) return false;
        to = ring.back().at;
        from = ring.at(0).at;
        if (to < from) std::swap(from, to);
        return true;
    }
    // The killer's pose `now` seconds into the replay. At 1x from the start of the window, then
    // held on the last frame; never extrapolates, never returns a NaN sample.
    Sample sample(double now) const {
        Sample s;
        double from = 0, to = 0;
        if (!window(from, to)) return s;
        const double span = to - from;
        const double win = std::min(double(seconds), span);
        const double begin = to - win;
        const double elapsed = std::max(0.0, now - started);
        const double t = std::min(to, begin + elapsed);
        const int n = ring.size();
        if (n == 1 || t <= ring.at(0).at) {
            const Pose& a = ring.at(0);
            s.valid = valid_pose(a);
            s.position = a.position, s.yaw = a.yaw, s.pitch = a.pitch;
        } else if (t >= ring.at(n - 1).at) {
            const Pose& b = ring.at(n - 1);
            s.valid = valid_pose(b);
            s.position = b.position, s.yaw = b.yaw, s.pitch = b.pitch;
        } else {
            int i = 0;
            while (i + 2 < n && ring.at(i + 1).at < t) ++i;
            const Pose& a = ring.at(i);
            const Pose& b = ring.at(i + 1);
            const double seg = b.at - a.at;
            const float f = seg > 1e-9 ? float(std::clamp((t - a.at) / seg, 0.0, 1.0)) : 0.0f;
            s.valid = valid_pose(a) && valid_pose(b);
            s.position = eng::lerp(a.position, b.position, f);
            s.yaw = eng::lerp_degrees(a.yaw, b.yaw, f);
            s.pitch = eng::lerpf(a.pitch, b.pitch, f);
        }
        s.firing = flash_at(now);
        if (!s.valid || !eng::finite(s.position) || !std::isfinite(s.yaw) || !std::isfinite(s.pitch)) s.valid = false;
        return s;
    }
    // Whether a recorded shot of the killer's is going off `now` in the replay.
    bool flash_at(double now) const {
        double from = 0, to = 0;
        if (!window(from, to)) return false;
        const double span = to - from;
        const double win = std::min(double(seconds), span);
        const double t = std::min(to, (to - win) + std::max(0.0, now - started));
        for (int i = 0; i < ring.size(); ++i) {
            const Pose& p = ring.at(i);
            if (p.fired_at > -1.0 && t >= p.fired_at && t - p.fired_at < kFiringWindow) return true;
        }
        return false;
    }
};

// The death flow: Alive; on death KillCam (3 s, or kNoCamSeconds when there is no killer view to
// replay); then Spectate (target) or Orbit (Battle Royale, no squadmate left). Respawn -> Alive.
enum class Phase : u8 { Alive = 0, KillCam = 1, Spectate = 2, Orbit = 3 };

struct State {
    Phase phase = Phase::Alive;
    double at = 0;          // when this phase began
    float duration = 0;     // KillCam's length
    bool real_cam = false;  // the KillCam phase has a replay to show
    u32 target = 0;         // the soldier in Spectate (0: none)
    float orbit_yaw = 0;    // the death orbit's angle at `at`

    void alive() {
        phase = Phase::Alive;
        at = 0;
        duration = 0;
        real_cam = false;
        target = 0;
        orbit_yaw = 0;
    }
    void killed(bool cam, double now) {
        phase = Phase::KillCam;
        at = now;
        real_cam = cam;
        duration = cam ? kKillCamSeconds : kNoCamSeconds;
        target = 0;
        orbit_yaw = 0;
    }
    bool kill_cam_phase() const { return phase == Phase::KillCam; }
    // The replay camera is showing now (the KillCam phase, and there is a view to replay).
    bool kill_cam(double now) const { return phase == Phase::KillCam && real_cam && now - at < duration; }
    bool spectating() const { return phase == Phase::Spectate; }
    bool orbiting() const { return phase == Phase::Orbit; }
    // The kill cam's time left (seconds); 0 outside it.
    float remaining(double now) const { return phase == Phase::KillCam ? float(std::max(0.0, duration - (now - at))) : 0.0f; }
    // Advance the clock. True on the frame the KillCam phase ends (the caller then picks the
    // spectate target, or starts the orbit when nobody is left to watch).
    bool advance(double now) {
        if (phase == Phase::KillCam && now - at >= double(duration) - 1e-6) {
            phase = Phase::Spectate;
            at = now;
            real_cam = false;
            return true;
        }
        return false;
    }
    // The player skips the kill cam: it ends at once (advance() returns true next call).
    void skip(double now) {
        if (phase == Phase::KillCam) at = now - double(duration);
    }
    void spectate(u32 id) {
        phase = Phase::Spectate;
        target = id;
    }
    void orbit(double now, float start_yaw) {
        phase = Phase::Orbit;
        at = now;
        orbit_yaw = std::isfinite(start_yaw) ? start_yaw : 0.0f;
        target = 0;
        real_cam = false;
    }
    float orbit_angle(double now) const { return eng::wrap_degrees(orbit_yaw + kOrbitDegPerSec * float(now - at)); }
};

// The next (dir > 0) or previous (dir < 0) id in `ids` after `current`; the first when `current`
// is not in the list. 0 when the list is empty (nobody left to watch).
inline u32 next_target(const std::vector<u32>& ids, u32 current, int dir) {
    if (ids.empty()) return 0;
    auto it = std::find(ids.begin(), ids.end(), current);
    const int at = it == ids.end() ? (dir > 0 ? -1 : 0) : int(it - ids.begin());
    const int n = int(ids.size());
    return ids[size_t((at + (dir < 0 ? -1 : 1) + n * 2) % n)];
}

inline bool has_target(const std::vector<u32>& ids, u32 id) {
    return id != 0 && std::find(ids.begin(), ids.end(), id) != ids.end();
}

// The Battle Royale death orbit: a point slowly circling the spot where you fell, looking down
// at it. Always finite: a bad centre or angle gives the eye straight above the centre.
struct OrbitPose {
    Vec3 eye{}, look_at{};
};
inline OrbitPose orbit_pose(const Vec3& centre, float angle_deg, float distance = kOrbitDistance, float height = kOrbitHeight) {
    OrbitPose o;
    if (!eng::finite(centre)) return o;
    o.look_at = centre + Vec3{0, 80, 0};
    o.eye = centre + Vec3{0, height, 0};
    if (!std::isfinite(angle_deg)) return o;
    const Vec3 dir = eng::angles_to_forward(angle_deg, 0);
    const float d = std::isfinite(distance) && distance > 0 ? distance : kOrbitDistance;
    const float h = std::isfinite(height) ? height : kOrbitHeight;
    o.eye = centre + Vec3{0, h, 0} - dir * d;
    if (!eng::finite(o.eye)) o.eye = centre + Vec3{0, h, 0};
    return o;
}

}  // namespace lsf::dc
