// Frontborne's soldier hit model (Round 11): the hit volume of a soldier IS the drawn soldier.
//
// The old hit shapes were three axis-aligned boxes around the standing hull. They were widened in
// Round 9, which made every near miss count. This file replaces them: the hit volume is the
// character model's own skinned triangles, in the pose the skeleton is in this frame (the same
// clips the game plays: standing, crouched, tucked in the air, mid-stride, holding a weapon), and
// each triangle belongs to a body part (head, neck, chest, stomach, pelvis, arms, hands, thighs,
// calves, feet) taken from the bone its vertices are skinned to. There is no padding, so a ray
// 1 cm outside the visible body misses and a ray on the surface hits the part it touches.
//
// The pose state machine below is the one the game already uses to draw other soldiers
// (Client/Source/Game/World/GameWorld.cpp's pose_body): it was moved here so the client, the
// server (bots, blind wall shots, validating a player's shots) and the self-test all pose and
// trace the very same body with the very same code.
#pragma once

#include "Game/Movement.hpp"
#include "Game/Protocol.hpp"
#include "Game/Rules.hpp"

#include "SF/Model.hpp"

#include <functional>
#include <string>
#include <string_view>
#include <vector>

namespace lsf {

using eng::Mat4;
using eng::Vec3;

// The way a character model faces: the meshes face +X in their own frame, which the (-z, y, x)
// turn gives, so a soldier drawn at his yaw less this faces where he aims.
inline constexpr float kSoldierBodyFacing = 90.0f;

// The parts of a body the hit model names. Each maps to a protocol HitZone for damage.
enum class BodyPart : eng::u8 {
    None = 0,
    Head,
    Neck,
    Chest,
    Stomach,
    Pelvis,
    UpperArmL,
    UpperArmR,
    ForearmL,
    ForearmR,
    HandL,
    HandR,
    ThighL,
    ThighR,
    CalfL,
    CalfR,
    FootL,
    FootR,
};

proto::HitZone hit_zone_of(BodyPart part);
const char* body_part_name(BodyPart part);
// The part a bone drives, read off its 3ds Max biped name ("Bip01 L Forearm" -> ForearmL).
BodyPart body_part_of_bone(std::string_view bone);

// A character model's hit geometry: every skinned triangle, its vertices with their bone weights,
// and the triangles grouped per bone so a ray only has to touch the bones it passes near.
struct SoldierHitMesh {
    struct Bone {
        std::string name;
        int parent = -1;
        Mat4 inverse_bind;
    };
    struct Vertex {
        Vec3 position;          // model space at bind
        eng::u8 bones[4] = {0, 0, 0, 0};
        float weights[4] = {0, 0, 0, 0};   // sum to 1
    };
    struct Tri {
        eng::u32 a = 0, b = 0, c = 0;      // indices into vertices
        BodyPart part = BodyPart::None;
        eng::u32 chunk = 0;
    };
    struct Chunk {
        int bone = -1;
        BodyPart part = BodyPart::None;
        std::vector<eng::u32> verts;       // this chunk's vertices (unique)
        std::vector<eng::u32> tris;        // indices into tris
    };
    std::vector<Bone> bones;
    std::vector<Vertex> vertices;
    std::vector<Tri> tris;
    std::vector<Chunk> chunks;
    bool valid() const { return !tris.empty(); }
};

// Built once from the model the game draws that soldier with (sf::load_force / sf::load_undead).
SoldierHitMesh build_hit_mesh(const sf::Model& model);
// A plain 178 cm soldier for tests and for a server without the character data: the same
// proportions as the drawn soldier (feet at 0, head 155..178, arms at the sides).
sf::Model representative_soldier_model();
const SoldierHitMesh& representative_hit_mesh();

// One ray against a posed soldier. `skin` are the model-space skinning matrices
// (sf::skin_matrices of the current pose); the soldier stands at `position`, turned to `yaw`, as
// drawn (world = yaw(yaw - kSoldierBodyFacing) * translation(position)). `dir` must be a unit
// vector. Returns the nearest hit no further than `max_dist`, with its zone (and part).
bool ray_soldier_mesh(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Vec3& position, float yaw,
                      const Vec3& from, const Vec3& dir, float max_dist, float& t, proto::HitZone& zone, BodyPart* part = nullptr);

// The knife's arm arc: a body part within `reach` of the attacker's eye and inside a cone around
// `dir` (65 degrees off the look; nothing behind the attacker). `dir` need not be unit length.
inline constexpr float kKnifeArcDeg = 65.0f;
bool knife_soldier_mesh(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Vec3& position, float yaw,
                        const Vec3& eye, const Vec3& dir, float reach, float& t, proto::HitZone& zone, BodyPart* part = nullptr,
                        Vec3* point = nullptr);

// Whether `point` is on or within `tolerance` cm of the posed body, and the part it touches. Used
// to validate a reported hit point against the same body the ray test uses.
bool body_point_test(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Vec3& position, float yaw,
                     const Vec3& point, float tolerance, proto::HitZone& zone, BodyPart* part = nullptr);

// ── The soldier's pose (shared by the game, the server and the self-test) ────────────────────────

// What a soldier's animation remembers between frames (the clip each half plays, their clocks,
// the transitions). PlayerView on the game and Player on the server each own one.
struct SoldierPose {
    std::string lower_clip, upper_clip;
    float lower_time = 0, upper_time = 0;
    float leg_yaw = 0;           // the legs turned toward where he runs, degrees off his aim
    bool was_grounded = true, was_crouched = false;
    double jumped_at = -10, crouch_changed_at = -10;
    eng::u16 shown_weapon = kNoWeapon;
    double drew_at = -10;        // a weapon taken out (the take clip)
    double fired_at = -10, burst_from = -10;
    eng::u32 swings = 0;         // shots seen from him: a blade's swings take turns
    std::string death_clip;
    double died_at = -10;
    void reset_clips() { lower_clip.clear(); upper_clip.clear(); }
};

struct SoldierPoseIn {
    double now = 0;
    float dt = 0;
    bool alive = true;
    Vec3 position, velocity;
    float yaw = 0, pitch = 0;
    eng::u16 flags = 0;
    eng::u16 weapon = kNoWeapon;
    eng::u32 id = 0;
    eng::u8 deaths = 0;
    bool big_head = false;
    bool undead = false;   // an undead body (its own clips play their own pace)
};

// The clips the pose asks for, by name ("l_urf_01", "u_09_wait", ...); null when this body has none.
using SoldierMotionFn = std::function<const sf::ModelAnimation*(const std::string& clip)>;

// Advances and samples one soldier's pose: chooses the legs' and arms' clips from movement, flags
// and weapon (as the original moves its soldiers), plays them, turns the legs toward where he
// runs and leans the spine to his aim, then writes the model-space matrices and skinning matrices.
void pose_soldier(const sf::Model& model, SoldierPose& st, const SoldierPoseIn& in, std::vector<Mat4>& local,
                  std::vector<Mat4>& model_space, std::vector<Mat4>& skin, const SoldierMotionFn& motion);

// The clips a character body needs for pose_soldier (lower body, deaths, every weapon grip's arms,
// the blades' own clips), for whoever loads the motions (the game and the server).
const std::vector<std::string>& soldier_pose_clips();
// An undead's clip name for a soldier clip ("l_urf_01" -> "l_urf01", "u_09_wait" -> "u_01_wait"),
// empty when the undead has no such clip.
std::string undead_pose_clip(const std::string& clip);

}  // namespace lsf
