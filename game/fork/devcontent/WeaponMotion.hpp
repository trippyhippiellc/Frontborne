// First-person weapon handling feel (patches 0820-0859): procedural view-model motion.
//
// Code-driven, allocation-free animation for the gun in your hands: slow breathing plus view-lag
// (the weapon trails the mouse a little and settles), walk/run bob, a sprint pose, a landing dip,
// strafe tilt, an eased ADS pose with a slight side tilt and a small overshoot on the way back,
// reload / equip / bolt-cycle motion that follows the game's own timers (so the server's reload
// time stays exact), a scope drop in and out, and a per-shot kick that scales with the weapon's
// recoil stat. Attachments come in through the weapon's recoil stat and its firing sound (a
// heavy barrel settles slower).
//
// Everything here is visual: the result is a small offset and a few degrees of rotation applied
// to the drawn view model in camera axes. It never touches the eye, the aim ray, the recoil
// spread, the crosshair or any hit test. No heap work, no threads: a few floats and arithmetic.
#pragma once

#include "Engine/Core/Math.hpp"

#include <algorithm>
#include <cmath>

namespace lsf::wmot {

inline constexpr float kRunPace = 385.0f;   // cm/s, the game's running pace (Movement.hpp)

// What the game tells the motion this frame. All timers are the game's own, in seconds.
struct Input {
    float dt = 0.0f;
    float ads = 0.0f;            // 0 hip .. 1 aiming down a sight (the game's eased ADS blend)
    bool scoped = false;         // scope held (a sniper rifle)
    bool alive = true;
    float look_yaw = 0.0f;       // this frame's look change in degrees (right positive)
    float look_pitch = 0.0f;     // ... (up positive)
    float speed = 0.0f;          // flat speed, cm/s
    float forward_speed = 0.0f;  // speed along the aim's level forward, cm/s
    float strafe_speed = 0.0f;   // speed along the aim's right, cm/s
    bool on_ground = true;
    bool walking = false;        // the Walk key held
    bool ducked = false;
    float landing_speed = 0.0f;  // downward speed on the frame of a landing (cm/s); 0 otherwise
    float reload_left = 0.0f, reload_total = 0.0f;
    float draw_left = 0.0f, draw_total = 0.0f;
    float bolt_left = 0.0f, bolt_total = 0.0f;   // bolt / pump cycle left after a shot
    bool bolt_gun = false;       // bolt-action rifle
    bool pump_gun = false;       // pump shotgun
    bool heavy = false;          // heavy barrel fitted: the kick settles slower
    bool tac_sprint = false;     // Round 17: tactical sprint, gun brought forward (not lowered)
};

// The result in camera axes (x right, y up, z forward), centimetres and degrees.
// pitch > 0 tilts the muzzle up, yaw > 0 turns it left, roll > 0 tilts the top to the left.
struct Pose {
    eng::Vec3 offset{};
    float pitch = 0.0f, yaw = 0.0f, roll = 0.0f;
};

// Spring state and the motion's own clock.
struct State {
    float time = 0.0f;
    float bob_phase = 0.0f;
    float ads_vis = 0.0f, ads_vel = 0.0f;        // visual ADS pose: eases to the aim, small overshoot
    float sway_x = 0.0f, sway_y = 0.0f;          // view-lag offset (cm)
    float kick_x = 0.0f, kick_x_v = 0.0f;        // per-shot kick springs
    float kick_back = 0.0f, kick_back_v = 0.0f;
    float kick_pitch = 0.0f, kick_pitch_v = 0.0f;
    float kick_yaw = 0.0f, kick_yaw_v = 0.0f;
    float kick_roll = 0.0f, kick_roll_v = 0.0f;
    float dip = 0.0f, dip_v = 0.0f;              // landing dip spring (cm)
    float sprint = 0.0f;                         // eased 0..1
    float tac = 0.0f;                            // eased 0..1 tactical-sprint forward pose
    float strafe = 0.0f;                         // eased -1..1
    float scope = 0.0f;                          // eased 0..1 scope drop
    Pose last{};                                 // the pose computed last update

    // A shot: scales with the weapon's recoil stat (degrees up per shot, sideways step) and the
    // aim (45 % less while down a sight, as the game's own kick does). `side` is +1 right / -1 left.
    void kick(float recoil_up, float recoil_side, int side, float ads, bool heavy_barrel) {
        const float steady = 1.0f - 0.45f * std::clamp(ads, 0.0f, 1.0f);
        const float up = std::max(0.0f, recoil_up) / 0.38f;
        const float sd = std::max(0.0f, recoil_side) / 0.22f * steady;
        const float sg = side < 0 ? -1.0f : 1.0f;
        const float settle = heavy_barrel ? 0.65f : 1.0f;   // a heavy barrel answers softer and settles slower
        kick_back_v = std::clamp(kick_back_v + 24.0f * up * steady * settle, -90.0f, 90.0f);
        kick_pitch_v = std::clamp(kick_pitch_v + 68.0f * up * steady * settle, -260.0f, 260.0f);
        kick_x_v = std::clamp(kick_x_v + 15.0f * sd * sg, -90.0f, 90.0f);
        kick_yaw_v = std::clamp(kick_yaw_v - 26.0f * sd * sg * settle, -160.0f, 160.0f);
        kick_roll_v = std::clamp(kick_roll_v - 24.0f * sd * sg * settle, -160.0f, 160.0f);
        last = {};
    }

    // A landing at `speed` cm/s downward.
    void landing(float speed) {
        const float s = std::clamp(speed, 0.0f, 900.0f) / 900.0f;
        dip_v = std::clamp(dip_v - 46.0f * s, -140.0f, 0.0f);
    }

    void reset() { *this = State{}; }

    void update(const Input& in) {
        const float d = std::isfinite(in.dt) ? std::clamp(in.dt, 0.0f, 0.1f) : 0.0f;
        if (d > 0.0f) time += d;
        if (!std::isfinite(time) || time > 1.0e6f) time = 0.0f;

        // Visual ADS blend: a slightly under-damped spring follows the game's ADS blend. It
        // settles on 1 (the sight) and dips a little past 0 on the way back (the overshoot).
        const float ads_target = in.alive ? std::clamp(in.ads, 0.0f, 1.0f) : 0.0f;
        step_spring(ads_vis, ads_vel, ads_target, 23.0f, 0.62f, d);
        if (std::fabs(ads_vis - ads_target) < 1e-4f && std::fabs(ads_vel) < 1e-3f) ads_vis = ads_target, ads_vel = 0.0f;

        // View-lag: the weapon trails a fast turn by a little and eases back to rest. Driven by
        // the look rate (degrees a second), so it feels the same at any frame rate.
        float yaw_rate = 0.0f, pitch_rate = 0.0f;
        if (d > 1e-4f && in.alive) {
            yaw_rate = std::clamp(std::isfinite(in.look_yaw) ? in.look_yaw / d : 0.0f, -720.0f, 720.0f);
            pitch_rate = std::clamp(std::isfinite(in.look_pitch) ? in.look_pitch / d : 0.0f, -720.0f, 720.0f);
        }
        const float sway_tx = std::clamp(-yaw_rate * 0.0075f, -2.2f, 2.2f);
        const float sway_ty = std::clamp(pitch_rate * 0.0055f, -1.6f, 1.6f);
        if (d > 0.0f) {
            const float k = 1.0f - std::exp(-d / 0.055f);
            sway_x += (sway_tx - sway_x) * k;
            sway_y += (sway_ty - sway_y) * k;
        }

        // Per-shot kick springs (all pulled back to rest).
        const float kw = in.heavy ? 19.0f : 25.0f;
        step_spring(kick_back, kick_back_v, 0.0f, kw, 0.74f, d);
        step_spring(kick_pitch, kick_pitch_v, 0.0f, kw, 0.74f, d);
        step_spring(kick_x, kick_x_v, 0.0f, kw, 0.74f, d);
        step_spring(kick_yaw, kick_yaw_v, 0.0f, kw, 0.74f, d);
        step_spring(kick_roll, kick_roll_v, 0.0f, kw, 0.74f, d);
        step_spring(dip, dip_v, 0.0f, 17.0f, 0.60f, d);

        // Landing: an impulse on the frame of contact.
        if (in.alive && in.on_ground && std::isfinite(in.landing_speed) && in.landing_speed > 0.0f) landing(in.landing_speed);

        // Walk bob: phase turns with speed while the feet are on the ground; the amplitude follows
        // the speed (walking is gentler), and the gun rests when you stop.
        const float speed = std::isfinite(in.speed) ? std::max(0.0f, in.speed) : 0.0f;
        float bob_amp = 0.0f;
        if (in.on_ground && speed > 10.0f) {
            bob_phase += speed * 0.032f * d;
            if (bob_phase > eng::kTwoPi * 256.0f) bob_phase = std::fmod(bob_phase, eng::kTwoPi);
            bob_amp = std::clamp(speed / kRunPace, 0.0f, 1.35f) * (in.walking ? 0.40f : 1.0f);
        }
        if (in.alive == false) bob_amp = 0.0f;

        // Sprint pose: running forward on the ground, gun still up, trigger hand low.
        const float fwd = std::isfinite(in.forward_speed) ? in.forward_speed : 0.0f;
        const float str = std::isfinite(in.strafe_speed) ? std::clamp(in.strafe_speed / kRunPace, -1.0f, 1.0f) : 0.0f;
        const bool run_goal = in.alive && in.on_ground && !in.walking && !in.ducked && !in.scoped && in.ads < 0.25f &&
                              fwd > 0.55f * kRunPace && fwd > 0.5f * speed;
        const float sprint_goal = run_goal ? 1.0f : 0.0f;
        const float tac_goal = in.alive && in.tac_sprint ? 1.0f : 0.0f;
        if (d > 0.0f) {
            sprint += (sprint_goal - sprint) * (1.0f - std::exp(-d / 0.09f));
            if (sprint_goal == 0.0f && sprint < 0.002f) sprint = 0.0f;
            tac += (tac_goal - tac) * (1.0f - std::exp(-d / 0.07f));
            if (tac_goal == 0.0f && tac < 0.002f) tac = 0.0f;
            strafe += ((in.alive ? str : 0.0f) - strafe) * (1.0f - std::exp(-d / 0.08f));
            if (str == 0.0f && std::fabs(strafe) < 0.002f) strafe = 0.0f;
        }

        // Scope drop: the gun goes down as the scope comes up and rises again as it lowers.
        const float scope_goal = in.scoped ? 1.0f : 0.0f;
        if (d > 0.0f) {
            scope += (scope_goal - scope) * (1.0f - std::exp(-d / 0.065f));
            if (scope_goal == 0.0f && scope < 0.002f) scope = 0.0f;
        }

        // Compose the pose.
        Pose p;
        const float t = time;
        // Idle sway: a slow breathing drift (a few millimetres and a fraction of a degree).
        float bx = 0.14f * std::sin(t * 1.05f) + 0.05f * std::sin(t * 0.47f + 1.1f);
        float by = 0.20f * std::sin(t * 0.82f + 0.6f) + 0.04f * std::sin(t * 1.70f + 0.3f);
        float b_pitch = 0.28f * std::sin(t * 0.68f + 0.9f) + 0.06f * std::sin(t * 1.30f);
        float b_yaw = 0.22f * std::sin(t * 0.55f + 0.2f);
        float b_roll = 0.30f * std::sin(t * 0.73f + 1.7f);

        const float a = std::clamp(ads_vis, 0.0f, 1.0f);
        const float steady = 1.0f - 0.92f * a;      // sway, bob and idle drift all but vanish in the sight
        const float kick_keep = 1.0f - 0.50f * a;   // the kick stays readable while aiming
        const float dip_keep = 1.0f - 0.60f * a;

        // View-lag offsets and rotations.
        p.offset.x += (sway_x - bx) * steady;
        p.offset.y += (sway_y - by) * steady;
        p.pitch += (-0.55f * sway_y - b_pitch) * steady;
        p.yaw += (0.60f * sway_x - b_yaw) * steady;
        p.roll += (0.55f * sway_x - b_roll) * steady;

        // Walk bob (figure-eight: sideways at stride rate, up/down at twice that).
        if (bob_amp > 0.0f) {
            const float s = std::sin(bob_phase), c2 = 1.0f - std::cos(bob_phase * 2.0f);
            p.offset.x += s * 0.42f * bob_amp * steady;
            p.offset.y += -0.28f * c2 * bob_amp * steady;
            p.roll += s * 0.60f * bob_amp * steady;
            p.pitch += std::sin(bob_phase * 2.0f) * 0.35f * bob_amp * steady;
        }

        // Sprint pose: gun angled down and in toward the body. Tactical sprint fades that out and
        // brings the gun forward and up toward the centre of the view (the forward gun pose).
        const float tac_p = tac * steady;
        const float sp = sprint * steady * (1.0f - tac_p);
        if (sp > 0.0f) {
            p.offset.x -= 2.6f * sp;
            p.offset.y -= 4.2f * sp;
            p.offset.z -= 2.4f * sp;
            p.pitch -= 14.0f * sp;
            p.yaw += 10.0f * sp;
            p.roll += 6.0f * sp;
        }
        if (tac_p > 0.0f) {
            p.offset.x -= 1.4f * tac_p;
            p.offset.y += 1.2f * tac_p;
            p.offset.z += 4.2f * tac_p;
            p.pitch += 5.0f * tac_p;
            p.yaw -= 3.0f * tac_p;
            p.roll -= 3.5f * tac_p;
        }

        // Strafe tilt: the gun leans a little into the sidestep.
        p.roll -= 2.8f * strafe * steady;
        p.offset.x += 0.35f * strafe * steady;

        // Landing dip: the gun sinks with the knees and springs back.
        if (dip != 0.0f) {
            p.offset.y += dip * dip_keep;
            p.pitch += dip * 0.80f * dip_keep;
            p.roll += dip * 0.14f * dip_keep;
        }

        // ADS pose: a slight side tilt and dip through the raise, zero at hip and zero in the sight
        // (the game's own ADS alignment puts the sight on the centre). With the spring overshoot the
        // cross term turns briefly the other way as it settles, which is the settle-back overshoot.
        const float mid = 4.0f * ads_vis * (1.0f - ads_vis);
        p.roll += 3.5f * mid;
        p.yaw += 1.2f * mid;
        p.pitch -= 0.8f * mid;
        p.offset.y -= 0.35f * mid;
        p.offset.z -= 0.25f * mid;

        // Reload: follows the reload timer only (the server's reload time), never changes it.
        // 0.00-0.16 tilt down and left, 0.16-0.60 magazine out and back in, 0.60-0.84 bolt / slide /
        // pump cycle, 0.84-1.00 back up to ready with a small settle.
        if (in.reload_left > 0.0f && in.reload_total > 1e-3f) {
            const float u = std::clamp(1.0f - in.reload_left / in.reload_total, 0.0f, 1.0f);
            const float tilt = smooth(0.0f, 0.16f, u) * (1.0f - smooth(0.84f, 1.0f, u));
            p.offset.y -= 5.4f * tilt;
            p.offset.x -= 2.4f * tilt;
            p.offset.z -= 2.0f * tilt;
            p.pitch += 10.0f * tilt;    // muzzle up, toward the sight line
            p.yaw -= 6.0f * tilt;       // turns inward (left)
            p.roll += 8.0f * tilt;      // top to the left
            // Magazine drops and returns: two quick dips inside the hold.
            const float mag_out = pulse(0.17f, 0.27f, u);
            const float mag_in = pulse(0.43f, 0.58f, u);
            p.offset.y -= 1.8f * mag_out + 1.0f * mag_in;
            p.offset.z -= 1.2f * mag_out;
            p.pitch -= 4.5f * mag_out + 4.0f * mag_in;
            p.roll += 3.0f * mag_out - 1.5f * mag_in;
            // The action at the end of the reload, chosen by the gun's own fire mode.
            const float act = pulse(0.63f, 0.84f, u);
            if (act > 0.0f) {
                if (in.bolt_gun) {
                    p.roll -= 21.0f * act;
                    p.yaw += 9.0f * act;
                    p.offset.z -= 3.0f * act;
                    p.offset.y -= 1.0f * act;
                    p.pitch -= 3.0f * act;
                } else if (in.pump_gun) {
                    const float back = pulse(0.63f, 0.735f, u), fwd2 = pulse(0.735f, 0.84f, u);
                    p.offset.z -= 3.6f * back;
                    p.offset.z += 3.2f * fwd2;
                    p.pitch += 2.6f * back - 1.8f * fwd2;
                    p.roll += 3.5f * back;
                } else {
                    p.offset.z -= 2.0f * act;
                    p.pitch += 1.6f * act;
                    p.offset.y -= 0.5f * act;
                }
            }
            // Settle back to ready.
            const float up = pulse(0.84f, 1.0f, u);
            p.offset.y += 0.45f * up;
            p.pitch += 1.2f * up;
        }

        // Equip: a quick raise from low when a gun comes out (follows the draw timer).
        if (in.draw_left > 0.0f && in.draw_total > 1e-3f) {
            const float q = std::clamp(1.0f - in.draw_left / in.draw_total, 0.0f, 1.0f);
            const float low = (1.0f - q) * (1.0f - q) * (1.0f - q);
            p.offset.y -= 9.0f * low;
            p.offset.z -= 4.5f * low;
            p.offset.x -= 1.8f * low;
            p.pitch -= 26.0f * low;
            p.roll += 9.0f * low;
            p.yaw += 10.0f * low;
        }

        // Bolt / pump cycle after a shot: plays over the gun's own cycle time.
        if (in.bolt_left > 0.0f && in.bolt_total > 1e-3f) {
            const float bp = std::clamp(1.0f - in.bolt_left / in.bolt_total, 0.0f, 1.0f);
            if (in.bolt_gun) {
                const float env = std::sin(eng::kPi * bp);
                p.roll -= 15.0f * env;
                p.yaw += 11.0f * env;
                p.offset.z -= 4.0f * env;
                p.offset.y -= 1.4f * env;
                p.pitch -= 4.0f * env;
            } else if (in.pump_gun) {
                const float back = pulse(0.05f, 0.50f, bp), fwd2 = pulse(0.50f, 0.95f, bp);
                p.offset.z -= 3.8f * back;
                p.offset.z += 3.4f * fwd2;
                p.pitch += 3.2f * back - 2.2f * fwd2;
                p.roll += 4.0f * back;
            }
        }

        // Scope drop in and out.
        if (scope > 0.0f) {
            p.offset.y -= 16.0f * scope;
            p.offset.z -= 7.0f * scope;
            p.pitch -= 22.0f * scope;
            p.roll += 5.0f * scope;
        }

        // Per-shot kick (back, up, sideways step).
        p.offset.z -= kick_back * kick_keep;
        p.offset.x += kick_x * kick_keep;
        p.offset.y += kick_pitch * 0.035f * kick_keep;
        p.pitch += kick_pitch * kick_keep;
        p.yaw += kick_yaw * kick_keep;
        p.roll += kick_roll * kick_keep;

        // Keep every value finite and inside a sane range.
        p.offset.x = clampf_finite(p.offset.x, -9.0f, 9.0f);
        p.offset.y = clampf_finite(p.offset.y, -26.0f, 14.0f);
        p.offset.z = clampf_finite(p.offset.z, -13.0f, 9.0f);
        p.pitch = clampf_finite(p.pitch, -46.0f, 28.0f);
        p.yaw = clampf_finite(p.yaw, -32.0f, 32.0f);
        p.roll = clampf_finite(p.roll, -26.0f, 26.0f);
        last = p;
    }

    const Pose& pose() const { return last; }

private:
    static float clampf_finite(float v, float lo, float hi) {
        if (!std::isfinite(v)) return 0.0f;
        return std::clamp(v, lo, hi);
    }

    static float smooth(float e0, float e1, float x) {
        const float t = std::clamp((x - e0) / std::max(1e-5f, e1 - e0), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    // A smooth bump: 0 outside [a, b], 1 at the middle.
    static float pulse(float a, float b, float x) {
        if (x <= a || x >= b) return 0.0f;
        const float t = (x - a) / (b - a);
        return std::sin(eng::kPi * t);
    }

    // Semi-implicit damped spring, substepped so a slow frame stays stable. dt 0 leaves it still.
    static void step_spring(float& x, float& v, float target, float omega, float zeta, float dt) {
        if (!(dt > 0.0f)) {
            if (!std::isfinite(x)) x = target;
            if (!std::isfinite(v)) v = 0.0f;
            return;
        }
        const int n = std::clamp(int(std::ceil(dt / 0.004f)), 1, 25);
        const float h = dt / float(n);
        const float k = omega * omega;
        const float c = 2.0f * zeta * omega;
        for (int i = 0; i < n; ++i) {
            v += (-k * (x - target) - c * v) * h;
            x += v * h;
        }
        if (!std::isfinite(x) || !std::isfinite(v)) {
            x = target;
            v = 0.0f;
        }
    }
};

}  // namespace lsf::wmot
