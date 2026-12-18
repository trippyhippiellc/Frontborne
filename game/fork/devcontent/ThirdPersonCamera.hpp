// Third-person camera for the match (Round 14: in-match player experience).
//
// The camera hangs over the soldier's shoulder and looks at the point his aim ray meets, so the
// crosshair at the centre of the screen is on the aim point. Bullets leave from the soldier's eye
// along the aim ray, not from the camera: the crosshair, the shot and the drawn gun's muzzle all
// agree. First person is blend 0: camera at the eye, looking along the aim ray, exactly as it
// was. Nothing here allocates and there are no loops over the world: a dozen vector operations a
// frame.
#pragma once

#include "Engine/Core/Math.hpp"

#include <algorithm>
#include <cmath>

namespace lsf::tp {

struct Tuning {
    float distance = 170.0f;        // cm behind the eye at the hip
    float ads_distance = 120.0f;    // cm at full ADS (the sight comes up to the eye)
    float height = 26.0f;           // cm the camera sits above the eye
    float ads_height = 10.0f;       // ... at full ADS
    float shoulder = 44.0f;         // cm to the side of the shoulder at the hip
    float ads_shoulder = 10.0f;     // ... at full ADS (the sight lines up with the aim)
    float orbit_distance = 230.0f;  // tests: swung round the soldier
    float orbit_height = 30.0f;
    float min_converge = 70.0f;     // closest aim point the camera will turn to focus on
    float far_aim = 6000.0f;        // no hit: look at a point this far along the aim ray
    float wall_margin = 8.0f;       // cm kept between the camera and a wall
};

struct Input {
    eng::Vec3 eye;              // the soldier's eye (world)
    float yaw = 0, pitch = 0;   // aim direction (deg); kick already applied
    float ads = 0.0f;           // 0 hip .. 1 aiming down sights
    float blend = 0.0f;         // 0 first person .. 1 third person (eased by the caller)
    float shoulder = 1.0f;      // -1 left shoulder .. +1 right shoulder (eased by the caller)
    float aim_distance = 0.0f;  // distance along the aim ray to the first hit (0: nothing hit)
    float orbit = 0.0f;         // tests: swing the camera round by this many degrees
    float orbit_pitch = -12.0f;
};

struct Result {
    eng::Vec3 anchor;     // where the camera arm starts (the shoulder pivot)
    eng::Vec3 position;   // where the camera wants to sit, in the open
    eng::Vec3 look_at;    // the point the camera looks at (the aim point)
    float distance = 0.0f;   // behind the eye along the aim, cm
    bool orbit = false;
};

// The point on the aim ray the crosshair is on: the first thing the ray hits, or far along it.
// A hit nearer than `min_converge` is looked at on the ray at that distance instead, so a wall at
// the soldier's nose does not swing the camera round.
inline eng::Vec3 aim_point(const eng::Vec3& eye, const eng::Vec3& dir, float hit_distance, float min_converge, float far_aim) {
    const float d = hit_distance > 0.0f ? std::clamp(hit_distance, min_converge, far_aim) : far_aim;
    return eye + dir * d;
}

// The third-person camera before the wall check.
inline Result want(const Input& in, const Tuning& t = {}) {
    const eng::Vec3 f = eng::angles_to_forward(in.yaw, in.pitch);
    Result r;
    if (in.orbit != 0.0f) {
        // Tests (screenshots): the old chase camera swung round the soldier.
        const eng::Vec3 fo = eng::angles_to_forward(in.yaw + in.orbit, in.orbit_pitch);
        r.anchor = in.eye;
        r.position = in.eye - fo * t.orbit_distance + eng::Vec3{0, t.orbit_height, 0};
        r.look_at = in.eye + fo * 1000.0f;
        r.distance = t.orbit_distance;
        r.orbit = true;
        return r;
    }
    const float ads = std::clamp(in.ads, 0.0f, 1.0f);
    const float sh = std::clamp(in.shoulder, -1.0f, 1.0f);
    auto mix = [](float a, float b, float k) { return a + (b - a) * k; };
    const float side = mix(t.shoulder, t.ads_shoulder, ads) * sh;
    const float up = mix(t.height, t.ads_height, ads);
    const float back = mix(t.distance, t.ads_distance, ads);
    const eng::Vec3 right = eng::yaw_to_right(in.yaw);
    r.anchor = in.eye + right * (side * 0.6f) + eng::Vec3{0, up * 0.7f, 0};
    r.position = in.eye - f * back + right * side + eng::Vec3{0, up, 0};
    r.distance = back;
    r.look_at = aim_point(in.eye, f, in.aim_distance, t.min_converge, t.far_aim);
    return r;
}

// The camera arm pulled in to a wall: `hit_fraction` is how far along `from -> to` the wall is
// (1: clear). The camera stops `margin` cm short of it.
inline eng::Vec3 clamp_to_wall(const eng::Vec3& from, const eng::Vec3& to, float hit_fraction, float margin) {
    if (hit_fraction >= 1.0f) return to;
    const float arm = eng::length(to - from);
    if (arm < 1e-3f) return from;
    const float allow = std::max(0.0f, std::min(1.0f, hit_fraction) * arm - margin);
    return from + (to - from) * (allow / arm);
}

struct Pose {
    eng::Vec3 eye;
    eng::Vec3 look_at;
    float yaw = 0, pitch = 0;
};

// First person to third person and back: the camera eases from the eye to the shoulder arm, and
// the point it looks at eases from far along the aim ray to the aim point. At blend 0 the result
// is the eye looking along the aim ray, exactly as first person always was.
inline Pose blend(const Input& in, const Result& w, const eng::Vec3& open_position) {
    const eng::Vec3 f = eng::angles_to_forward(in.yaw, in.pitch);
    const float b = std::clamp(in.blend, 0.0f, 1.0f);
    Pose p;
    p.eye = eng::lerp(in.eye, open_position, b);
    p.look_at = eng::lerp(in.eye + f * 1000.0f, w.look_at, b);
    const eng::Vec3 d = p.look_at - p.eye;
    if (eng::length_sq(d) > 1e-6f) {
        const eng::Vec3 n = eng::normalize(d);
        p.yaw = eng::forward_to_yaw(n);
        p.pitch = eng::forward_to_pitch(n);
    } else {
        p.yaw = in.yaw;
        p.pitch = in.pitch;
    }
    return p;
}

// A stick as the game reads it: `dead` more of its travel ignored on top of the pad's own dead
// zone (radial), the rest run from nothing to full, squared when `smooth` (fine near the centre).
inline void shape_stick(float& x, float& y, float dead, bool smooth) {
    const float len = std::sqrt(x * x + y * y);
    if (len < 1e-4f) {
        x = y = 0;
        return;
    }
    float t = std::clamp((std::min(len, 1.0f) - dead) / std::max(0.05f, 1.0f - dead), 0.0f, 1.0f);
    if (smooth) t *= t;
    x = x / len * t;
    y = y / len * t;
}

// Degrees the looking stick turns the view this frame: rate (deg/s at full stick) is already
// times sensitivity, and `vertical` scales up and down against across.
inline float look_delta_deg(float stick, float rate_deg_per_s, float dt, float vertical = 1.0f) {
    return stick * rate_deg_per_s * dt * vertical;
}

}  // namespace lsf::tp
