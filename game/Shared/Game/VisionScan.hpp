// Frontborne server vision scan and per-viewer snapshot mask (patches 2060-2099).
//
// The server's 20 Hz visibility rule and the enemy masking each viewer gets are pure functions
// of the soldier fields, kept here so the server and a headless self-test run the very same code.
// The scan is the old ordered pair loop with a squared-distance reject before any sight ray; the
// results (who sees whom, until when) and the masked snapshot bytes do not change.
#pragma once

#include "Game/Protocol.hpp"

#include <cmath>
#include <cstdint>
#include <vector>

namespace lsf::vision {

inline constexpr float kNear = 600.0f;        // close by: always seen
inline constexpr float kShotRange = 3000.0f;  // heard firing within this range
inline constexpr double kShotWindow = 1.5;    // seconds after a shot
inline constexpr float kNearSq = kNear * kNear;
inline constexpr float kShotSq = kShotRange * kShotRange;
// Guard band around each squared threshold: inside it the square root is taken as before, so a
// distance right on 600 cm or 3000 cm still compares exactly like the old length() test.
inline constexpr float kSqEps = 1e-2f;

// One vision scan over `soldiers` (all players, in the players_ order). `source_ok` is the old
// outer filter, `target_ok` the old inner one; `enemy` is enemies(viewer, target); `sight` is
// line_of_sight; `seen` records the result (sees[target.id] = now + 1.0).
template <typename Soldier, typename SourceOk, typename TargetOk, typename Enemy, typename Sight, typename Seen>
void scan(std::vector<Soldier*>& soldiers, double now, SourceOk source_ok, TargetOk target_ok, Enemy enemy, Sight sight, Seen seen) {
    auto dist_sq = [](const Soldier& a, const Soldier& b) {
        const float dx = a.position.x - b.position.x;
        const float dy = a.position.y - b.position.y;
        const float dz = a.position.z - b.position.z;
        return dx * dx + dy * dy + dz * dz;
    };
    for (Soldier* vp : soldiers) {
        Soldier& v = *vp;
        if (!source_ok(v)) continue;
        for (Soldier* tp : soldiers) {
            Soldier& t = *tp;
            if (tp == vp || !target_ok(t) || !enemy(v, t)) continue;
            const float dsq = dist_sq(v, t);
            bool vis;
            if (dsq < kNearSq - kSqEps) vis = true;
            else if (dsq > kNearSq + kSqEps) vis = false;
            else vis = std::sqrt(dsq) < kNear;
            if (!vis && now - t.fired_at < kShotWindow) {
                if (dsq < kShotSq - kSqEps) vis = true;
                else if (dsq > kShotSq + kSqEps) vis = false;
                else vis = std::sqrt(dsq) < kShotRange;
            }
            if (!vis) vis = sight(v, t);
            if (vis) seen(v, t);
        }
    }
}

// The enemy part of one viewer's snapshot copy: health shown as 100 or 0, and an enemy the
// viewer cannot be told of cut down to the hidden alive flag (position or radar flag for a
// Recon Drone). Same fields and order as Match's old inline loop.
template <typename Viewer, typename Target, typename Enemy, typename Tells>
inline void mask_unseen(proto::PlayerSnap& ps, const Viewer& v, const Target& t, double now, Enemy enemy, Tells tells) {
    if (!enemy(v, t) || v.team == Team::Observer) return;
    ps.health = eng::u16(t.alive ? 100 : 0);
    if (tells(v, t, now)) return;
    ps.flags = eng::u16(proto::kFlagHidden | (t.alive ? proto::kFlagAlive : 0));
    ps.velocity = {};
    ps.yaw = ps.pitch = 0;
    ps.weapon = kNoWeapon;
    // A Recon Drone acting for the viewer: the enemy's place goes to the radar only.
    if (now < v.recon_until && t.alive) ps.flags |= proto::kFlagRadar;
    else ps.position = {};
}

}  // namespace lsf::vision
