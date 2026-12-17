// Frontborne — shared gameplay rules: movement, weapon constants, hit detection.
// The server simulates with these functions; the client predicts with the same ones.
#pragma once

#include "map.hpp"
#include "math.hpp"
#include "protocol.hpp"

#include <cstdint>
#include <vector>

namespace fb {

inline constexpr float kTickRate = 60.0f;
inline constexpr float kTickDt = 1.0f / kTickRate;

inline constexpr float kRunSpeed = 5.6f;     // m/s
inline constexpr float kWalkSpeed = 2.8f;    // m/s
inline constexpr float kJumpSpeed = 6.6f;    // m/s -> apex ~1.09 m
inline constexpr float kGravity = 20.0f;     // m/s^2
inline constexpr float kGroundAccel = 60.0f;
inline constexpr float kAirAccel = 12.0f;
inline constexpr float kFriction = 8.0f;

inline constexpr float kPlayerHalfWidth = 0.35f;
inline constexpr float kStandHeight = 1.8f;
inline constexpr float kEyeHeight = 1.62f;
inline constexpr float kHeadZoneHeight = 0.35f;  // top part of the body box
inline constexpr float kStepHeight = 0.35f;

inline constexpr int kMaxHealth = 100;
inline constexpr int kMaxPlayers = 8;

// Weapon "VK-7" (original fictional carbine): 600 rpm, 30-round magazine.
inline constexpr float kFireInterval = 0.1f;  // seconds between shots
inline constexpr int kMagazine = 30;
inline constexpr int kReserveMax = 90;
inline constexpr float kReloadTime = 2.0f;
inline constexpr int kBodyDamage = 25;
inline constexpr int kHeadDamage = 50;
inline constexpr float kRespawnTime = 3.0f;
inline constexpr float kShotRange = 120.0f;

struct MoveInput {
    uint16_t buttons = 0;
    float yaw = 0;
    float pitch = 0;
    int8_t forward = 0;
    int8_t side = 0;
};

struct MoveState {
    Vec3 pos;              // feet position
    Vec3 vel;
    bool on_ground = false;
    float yaw = 0;
    float pitch = 0;
};

Aabb player_aabb(const Vec3& feet);
Vec3 eye_pos(const Vec3& feet);
bool player_overlaps_map(const MapDef& map, const Vec3& feet);

// Deterministic one-tick movement step. dt is normally kTickDt.
void simulate_move(MoveState& state, const MoveInput& input, const MapDef& map, float dt);

// Ray vs standing player box. Returns the entry distance and zone (0 = body, 1 = head).
bool ray_player(const Vec3& origin, const Vec3& dir, const Vec3& feet, float max_dist, float& t_out, uint8_t& zone_out);

struct ShotResult {
    bool hit_player = false;
    uint32_t victim = 0;
    uint8_t zone = 0;
    int damage = 0;
    float dist = 0;
    Vec3 point;
};

}  // namespace fb
