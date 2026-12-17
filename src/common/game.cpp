#include "game.hpp"

namespace fb {

Aabb player_aabb(const Vec3& feet) {
    return Aabb{{feet.x - kPlayerHalfWidth, feet.y, feet.z - kPlayerHalfWidth},
                {feet.x + kPlayerHalfWidth, feet.y + kStandHeight, feet.z + kPlayerHalfWidth}};
}

Vec3 eye_pos(const Vec3& feet) {
    return {feet.x, feet.y + kEyeHeight, feet.z};
}

bool player_overlaps_map(const MapDef& map, const Vec3& feet) {
    const Aabb p = player_aabb(feet);
    for (const MapBox& b : map.boxes) {
        if (aabb_overlap(p, b.box)) return true;
    }
    return false;
}

namespace {

// Tries to move along one horizontal axis. On block, tries a step-up when grounded.
void move_axis(MoveState& s, const MapDef& map, float delta, bool along_x) {
    if (delta == 0.0f) return;
    Vec3 np = s.pos;
    (along_x ? np.x : np.z) += delta;
    if (!player_overlaps_map(map, np)) {
        s.pos = np;
        return;
    }

    // Step up: lift, move, then settle down onto whatever is below.
    if (s.on_ground) {
        Vec3 lifted = s.pos;
        lifted.y += kStepHeight;
        Vec3 moved = lifted;
        (along_x ? moved.x : moved.z) += delta;
        if (!player_overlaps_map(map, lifted) && !player_overlaps_map(map, moved)) {
            Vec3 p = moved;
            const float max_drop = kStepHeight + 0.05f;
            float dropped = 0.0f;
            bool landed = false;
            while (dropped < max_drop) {
                const float step = std::min(0.005f, max_drop - dropped);
                Vec3 down = p;
                down.y -= step;
                if (player_overlaps_map(map, down)) {
                    landed = true;
                    break;
                }
                p = down;
                dropped += step;
            }
            if (landed) {
                s.pos = p;
                return;
            }
            // No floor found under the raised position: fall through to normal blocking.
            s.pos = moved;
            s.on_ground = false;
            return;
        }
    }

    // Blocked: clamp against the overlapping box faces on this axis.
    Vec3 fixed = s.pos;
    (along_x ? fixed.x : fixed.z) += delta;
    for (const MapBox& b : map.boxes) {
        if (!aabb_overlap(player_aabb(fixed), b.box)) continue;
        if (along_x) {
            fixed.x = delta > 0 ? std::min(fixed.x, b.box.min.x - kPlayerHalfWidth)
                                : std::max(fixed.x, b.box.max.x + kPlayerHalfWidth);
        } else {
            fixed.z = delta > 0 ? std::min(fixed.z, b.box.min.z - kPlayerHalfWidth)
                                : std::max(fixed.z, b.box.max.z + kPlayerHalfWidth);
        }
    }
    if (!player_overlaps_map(map, fixed)) s.pos = fixed;
    if (along_x) s.vel.x = 0;
    else s.vel.z = 0;
}

void move_vertical(MoveState& s, const MapDef& map, float delta) {
    if (delta == 0.0f) return;
    Vec3 np = s.pos;
    np.y += delta;
    if (!player_overlaps_map(map, np)) {
        s.pos = np;
        return;
    }
    if (delta <= 0.0f) {
        // Land on the highest box top we came from above.
        float top = -1e9f;
        const Aabb pa = player_aabb(np);
        for (const MapBox& b : map.boxes) {
            if (!aabb_overlap(pa, b.box)) continue;
            if (b.box.max.y <= s.pos.y + 0.01f) top = std::max(top, b.box.max.y);
        }
        if (top > -1e8f) {
            Vec3 landed = s.pos;
            landed.y = top;
            if (!player_overlaps_map(map, landed)) {
                s.pos = landed;
                s.on_ground = true;
                s.vel.y = 0;
                return;
            }
        }
        s.vel.y = 0;
    } else {
        // Hit a ceiling.
        float bottom = 1e9f;
        const Aabb pa = player_aabb(np);
        for (const MapBox& b : map.boxes) {
            if (aabb_overlap(pa, b.box)) bottom = std::min(bottom, b.box.min.y);
        }
        if (bottom < 1e8f) {
            Vec3 fixed = s.pos;
            fixed.y = bottom - kStandHeight;
            if (!player_overlaps_map(map, fixed)) s.pos = fixed;
        }
        s.vel.y = 0;
    }
}

}  // namespace

void simulate_move(MoveState& s, const MoveInput& in, const MapDef& map, float dt) {
    s.yaw = in.yaw;
    s.pitch = clampf(in.pitch, -89.0f, 89.0f);

    Vec3 wish = forward_from_angles(in.yaw, 0.0f) * float(in.forward) +
                right_from_yaw(in.yaw) * float(in.side);
    wish.y = 0.0f;
    const float wl = length(wish);
    if (wl > 1.0f) wish = wish / wl;

    const float max_speed = (in.buttons & Btn_Walk) ? kWalkSpeed : kRunSpeed;
    Vec3 hv{s.vel.x, 0.0f, s.vel.z};

    if (s.on_ground) {
        const float sp = length(hv);
        if (sp > 0.0f) {
            const float drop = std::max(sp, 2.0f) * kFriction * dt;
            const float new_sp = std::max(0.0f, sp - drop);
            hv = hv * (new_sp / sp);
        }
        const float cur = dot(hv, wish);
        const float add = max_speed - cur;
        if (add > 0.0f) hv += wish * std::min(kGroundAccel * dt, add);
        const float after = length(hv);
        if (after > max_speed) hv = hv * (max_speed / after);

        if (in.buttons & Btn_Jump) {
            s.vel.y = kJumpSpeed;
            s.on_ground = false;
        } else if (s.vel.y < 0.0f) {
            s.vel.y = 0.0f;
        }
    } else {
        const float cur = dot(hv, wish);
        const float add = max_speed - cur;
        if (add > 0.0f) hv += wish * std::min(kAirAccel * dt, add);
        const float after = length(hv);
        if (after > max_speed) hv = hv * (max_speed / after);
    }

    s.vel.x = hv.x;
    s.vel.z = hv.z;
    if (!s.on_ground) s.vel.y -= kGravity * dt;

    move_axis(s, map, s.vel.x * dt, true);
    move_axis(s, map, s.vel.z * dt, false);
    move_vertical(s, map, s.vel.y * dt);

    // Support check: stay grounded only while something is under the feet.
    if (s.on_ground) {
        Vec3 below = s.pos;
        below.y -= 0.05f;
        if (!player_overlaps_map(map, below)) s.on_ground = false;
    }
}

bool ray_player(const Vec3& origin, const Vec3& dir, const Vec3& feet, float max_dist, float& t_out, uint8_t& zone_out) {
    const Aabb box = player_aabb(feet);
    float t = 0;
    if (!ray_aabb(origin, dir, box, max_dist, t)) return false;
    t_out = t;
    const Vec3 hit = origin + dir * t;
    zone_out = (hit.y >= feet.y + kStandHeight - kHeadZoneHeight) ? 1 : 0;
    return true;
}

}  // namespace fb
