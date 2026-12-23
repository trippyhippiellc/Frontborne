#include "Game/SoldierHit.hpp"

#include "Engine/Core/Strings.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace lsf {

using eng::u16;
using eng::u32;
using eng::u8;

namespace {

float flat_speed(const Vec3& v) { return std::sqrt(v.x * v.x + v.z * v.z); }

float approach(float v, float target, float step) { return v < target ? std::min(target, v + step) : std::max(target, v - step); }

Vec3 origin_of(const Mat4& m) { return {m.m[3][0], m.m[3][1], m.m[3][2]}; }

std::string lower_str(std::string s) {
    for (char& c : s) c = char(std::tolower((unsigned char)c));
    return s;
}

// ── The arms' clips by weapon grip (the game's table, moved here so the server uses it too) ──────
// A gun's grip (weapon.kst girp_type) picks the arms' clips: 1 pistols u_02, 2 rifles and sniper
// rifles u_05, 3 machine guns u_06, 4 compact rifles u_09, 5 P90 and MP7 u_10, 6 Uzi and MAC-10
// u_12, 7 pump and bolt guns u_04, 8 two pistols u_13, 9 knives u_01, 10 grenades u_08,
// 11 the Gatling gun u_11.
struct BladeArms {
    const char* model;
    const char* hold;
    const char* swing;
};
const BladeArms kBladeArms[] = {
    {"ax_hatchet", "ax_hatchet", "ax_hatchet"},         {"shovel", "ax_hatchet", "ax_hatchet"},
    {"flintlock_sword_m", "ax_hatchet", "ax_hatchet"},  {"flintlock_sword_p", "ax_hatchet", "ax_hatchet"},
    {"dragon_claw", "claw", "claw"},                    {"large_scissors", "scissors", "scissors"},
    {"shark_m10", "shark_m10", "shark_m10"},            {"7th_knife_2004", "shark_m10", "shark_m10"},
    {"7th_knife_2006", "shark_m10", "shark_m10"},       {"jungle_machete", "shark_m10", "jungle_machete"},
    {"machete", "shark_m10", "jungle_machete"},
};
const BladeArms* blade_arms(const WeaponDef* w) {
    if (!w || w->klass != WeaponClass::Knife) return nullptr;
    for (const BladeArms& b : kBladeArms)
        if (art_model(*w) == b.model) return &b;
    return nullptr;
}
// How long the M9's swings take in the hand (its view model's shoot and shoot_01): the soldier's
// own clips of them (u_01_shoot00, u_01_shoot01) run two and nearly three times as long, and are
// played at the hand's pace.
constexpr float kPlainSwing[2] = {1.0f, 0.59f};

const char* upper_type(u8 grip) {
    switch (grip) {
        case 1: return "02";
        case 3: return "06";
        case 4: return "09";
        case 5: return "10";
        case 6: return "12";
        case 7: return "04";
        case 8: return "13";
        case 9: return "01";
        case 10: return "08";
        case 11: return "11";
        default: return "05";
    }
}

// The pace each locomotion clip was authored at, in cm/s (the planted foot's speed in it): played
// at the soldier's real speed over this, his feet keep their grip on the floor.
constexpr float kRunPace = 385, kBackPace = 285, kWalkPace = 115, kCrouchPace = 80;

// Turns `bone` about the model's up axis (yaw, degrees) and then about the axis across a body that
// faces +X (pitch, degrees, up positive: +X lifts toward +Y), about the bone's own origin, by
// changing its local transform. The bones' model-space matrices are brought up to date first.
void turn_bone(const sf::Model& m, std::vector<Mat4>& local, std::vector<Mat4>& ms, int bone, float yaw_deg, float pitch_deg) {
    if (bone < 0 || size_t(bone) >= local.size()) return;
    sf::pose_to_model(m, local, ms);
    const Mat4& cur = ms[size_t(bone)];
    const Vec3 o = origin_of(cur);
    const Mat4 rot = Mat4::yaw(yaw_deg) * Mat4::rotation_z(pitch_deg * eng::kDegToRad);
    const Mat4 want = cur * Mat4::translation(-o) * rot * Mat4::translation(o);
    const int parent = m.bones[size_t(bone)].parent;
    local[size_t(bone)] = parent >= 0 ? want * ms[size_t(parent)].inverse() : want;
}

// ── Ray and triangle helpers ────────────────────────────────────────────────────────────────────

bool ray_triangle(const Vec3& from, const Vec3& dir, const Vec3& a, const Vec3& b, const Vec3& c, float& t) {
    const Vec3 e1 = b - a, e2 = c - a;
    const Vec3 p = eng::cross(dir, e2);
    const float det = eng::dot(e1, p);
    if (std::fabs(det) < 1e-9f) return false;
    const float inv = 1.0f / det;
    const Vec3 tv = from - a;
    const float u = eng::dot(tv, p) * inv;
    if (u < -1e-5f || u > 1.0f + 1e-5f) return false;
    const Vec3 q = eng::cross(tv, e1);
    const float v = eng::dot(dir, q) * inv;
    if (v < -1e-5f || u + v > 1.0f + 1e-5f) return false;
    const float at = eng::dot(e2, q) * inv;
    if (at < -1e-4f) return false;
    t = std::max(0.0f, at);
    return true;
}

// The point of triangle abc nearest to p (Ericson, Real-Time Collision Detection 5.1.5).
Vec3 closest_on_triangle(const Vec3& p, const Vec3& a, const Vec3& b, const Vec3& c) {
    const Vec3 ab = b - a, ac = c - a, ap = p - a;
    const float d1 = eng::dot(ab, ap), d2 = eng::dot(ac, ap);
    if (d1 <= 0 && d2 <= 0) return a;
    const Vec3 bp = p - b;
    const float d3 = eng::dot(ab, bp), d4 = eng::dot(ac, bp);
    if (d3 >= 0 && d4 <= d3) return b;
    const float vc = d1 * d4 - d3 * d2;
    if (vc <= 0 && d1 >= 0 && d3 <= 0) return a + ab * (d1 / (d1 - d3));
    const Vec3 cp = p - c;
    const float d5 = eng::dot(ab, cp), d6 = eng::dot(ac, cp);
    if (d6 >= 0 && d5 <= d6) return c;
    const float vb = d5 * d2 - d1 * d6;
    if (vb <= 0 && d2 >= 0 && d6 <= 0) return a + ac * (d2 / (d2 - d6));
    const float va = d3 * d6 - d5 * d4;
    if (va <= 0 && (d4 - d3) >= 0 && (d5 - d6) >= 0) return b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)));
    const float denom = 1.0f / (va + vb + vc);
    const float v = vb * denom, w = vc * denom;
    return a + ab * v + ac * w;
}

// Combined bone matrices for a soldier standing at `position` turned to `yaw` as drawn.
void soldier_matrices(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Vec3& position, float yaw, std::vector<Mat4>& comb) {
    const Mat4 world = Mat4::yaw(yaw - kSoldierBodyFacing) * Mat4::translation(position);
    comb.resize(mesh.bones.size());
    // Row-vector matrices: a vertex is skinned in model space, then placed in the world
    // (v * skin * world), so the bone's combined matrix is skin * world.
    for (size_t b = 0; b < mesh.bones.size(); ++b)
        comb[b] = b < skin.size() ? skin[b] * world : world;
}

Vec3 skin_vertex(const SoldierHitMesh::Vertex& v, const std::vector<Mat4>& comb) {
    Vec3 out{0, 0, 0};
    for (int i = 0; i < 4; ++i) {
        if (v.weights[i] <= 0.0f || v.bones[i] >= comb.size()) continue;
        out = out + comb[v.bones[i]].transform_point(v.position) * v.weights[i];
    }
    return out;
}

thread_local std::vector<Vec3> g_posed;
thread_local std::vector<Mat4> g_comb;

}  // namespace

// ── Body parts ──────────────────────────────────────────────────────────────────────────────────

proto::HitZone hit_zone_of(BodyPart part) {
    switch (part) {
        case BodyPart::Head:
        case BodyPart::Neck: return proto::HitZone::Head;
        case BodyPart::Chest: return proto::HitZone::Chest;
        case BodyPart::Stomach:
        case BodyPart::Pelvis: return proto::HitZone::Stomach;
        case BodyPart::UpperArmL:
        case BodyPart::UpperArmR:
        case BodyPart::ForearmL:
        case BodyPart::ForearmR:
        case BodyPart::HandL:
        case BodyPart::HandR: return proto::HitZone::Arms;
        case BodyPart::ThighL:
        case BodyPart::ThighR:
        case BodyPart::CalfL:
        case BodyPart::CalfR:
        case BodyPart::FootL:
        case BodyPart::FootR: return proto::HitZone::Legs;
        default: return proto::HitZone::Chest;
    }
}

const char* body_part_name(BodyPart part) {
    switch (part) {
        case BodyPart::Head: return "head";
        case BodyPart::Neck: return "neck";
        case BodyPart::Chest: return "chest";
        case BodyPart::Stomach: return "stomach";
        case BodyPart::Pelvis: return "pelvis";
        case BodyPart::UpperArmL: return "upperarm_l";
        case BodyPart::UpperArmR: return "upperarm_r";
        case BodyPart::ForearmL: return "forearm_l";
        case BodyPart::ForearmR: return "forearm_r";
        case BodyPart::HandL: return "hand_l";
        case BodyPart::HandR: return "hand_r";
        case BodyPart::ThighL: return "thigh_l";
        case BodyPart::ThighR: return "thigh_r";
        case BodyPart::CalfL: return "calf_l";
        case BodyPart::CalfR: return "calf_r";
        case BodyPart::FootL: return "foot_l";
        case BodyPart::FootR: return "foot_r";
        default: return "none";
    }
}

BodyPart body_part_of_bone(std::string_view name_view) {
    const std::string n = lower_str(std::string(name_view));
    const bool left = n.find(" l ") != std::string::npos || n.ends_with(" l") || n.find("_l") != std::string::npos || n.find("left") != std::string::npos;
    const bool right = n.find(" r ") != std::string::npos || n.ends_with(" r") || n.find("_r") != std::string::npos || n.find("right") != std::string::npos;
    if (n.find("head") != std::string::npos) return BodyPart::Head;
    if (n.find("neck") != std::string::npos) return BodyPart::Neck;
    if (n.find("clavicle") != std::string::npos || n.find("spine2") != std::string::npos || n.find("spine1") != std::string::npos) return BodyPart::Chest;
    if (n.find("spine") != std::string::npos) return BodyPart::Stomach;
    if (n.find("pelvis") != std::string::npos || n == "bip01") return BodyPart::Pelvis;
    if (n.find("upperarm") != std::string::npos || n.find("upper_arm") != std::string::npos || n.find("upper arm") != std::string::npos)
        return (left && !right) ? BodyPart::UpperArmL : right && !left ? BodyPart::UpperArmR : BodyPart::UpperArmR;
    if (n.find("forearm") != std::string::npos || n.find("fore_arm") != std::string::npos || n.find("lowerarm") != std::string::npos)
        return (left && !right) ? BodyPart::ForearmL : right && !left ? BodyPart::ForearmR : BodyPart::ForearmR;
    if (n.find("hand") != std::string::npos || n.find("finger") != std::string::npos || n.find("thumb") != std::string::npos)
        return (left && !right) ? BodyPart::HandL : right && !left ? BodyPart::HandR : BodyPart::HandR;
    if (n.find("thigh") != std::string::npos || n.find("upleg") != std::string::npos)
        return (left && !right) ? BodyPart::ThighL : right && !left ? BodyPart::ThighR : BodyPart::ThighR;
    if (n.find("calf") != std::string::npos || n.find("shin") != std::string::npos || n.find("lowleg") != std::string::npos)
        return (left && !right) ? BodyPart::CalfL : right && !left ? BodyPart::CalfR : BodyPart::CalfR;
    if (n.find("foot") != std::string::npos || n.find("toe") != std::string::npos || n.find("ankle") != std::string::npos)
        return (left && !right) ? BodyPart::FootL : right && !left ? BodyPart::FootR : BodyPart::FootR;
    return BodyPart::None;
}

// ── The hit mesh ────────────────────────────────────────────────────────────────────────────────

SoldierHitMesh build_hit_mesh(const sf::Model& model) {
    SoldierHitMesh out;
    if (model.bones.empty()) return out;
    out.bones.resize(model.bones.size());
    for (size_t b = 0; b < model.bones.size(); ++b) {
        out.bones[b].name = model.bones[b].name;
        out.bones[b].parent = model.bones[b].parent;
        out.bones[b].inverse_bind = model.bones[b].inverse_bind;
    }
    // Each bone's body part; a bone with no name of its own in the table takes its nearest mapped
    // ancestor's (an accessory, a helper bone of a piece).
    std::vector<BodyPart> bone_part(out.bones.size(), BodyPart::None);
    for (size_t b = 0; b < out.bones.size(); ++b) bone_part[b] = body_part_of_bone(out.bones[b].name);
    for (size_t b = 0; b < out.bones.size(); ++b) {
        if (bone_part[b] != BodyPart::None) continue;
        int p = out.bones[b].parent, hops = 0;
        while (p >= 0 && size_t(p) < out.bones.size() && hops++ < 64) {
            if (bone_part[size_t(p)] != BodyPart::None) {
                bone_part[b] = bone_part[size_t(p)];
                break;
            }
            p = out.bones[size_t(p)].parent;
        }
    }
    std::vector<int> chunk_of_bone(out.bones.size(), -1);
    for (const sf::ModelMesh& mesh : model.meshes) {
        if (mesh.indices.size() < 3) continue;
        const u32 base = u32(out.vertices.size());
        for (const sf::ModelVertex& mv : mesh.vertices) {
            SoldierHitMesh::Vertex v;
            v.position = {mv.position[0], mv.position[1], mv.position[2]};
            float sum = 0;
            for (int i = 0; i < 4; ++i) {
                v.bones[i] = mv.bones[i];
                v.weights[i] = float(mv.weights[i]) / 255.0f;
                sum += v.weights[i];
            }
            if (sum <= 0) {
                v.bones[0] = 0;
                v.weights[0] = 1;
                sum = 1;
            }
            for (int i = 0; i < 4; ++i) v.weights[i] /= sum;
            out.vertices.push_back(v);
        }
        for (size_t i = 0; i + 2 < mesh.indices.size(); i += 3) {
            const u32 ia = base + mesh.indices[i], ib = base + mesh.indices[i + 1], ic = base + mesh.indices[i + 2];
            if (ia >= out.vertices.size() || ib >= out.vertices.size() || ic >= out.vertices.size()) continue;
            // The part of the triangle: the part of its vertices' bones, by summed weight.
            float score[size_t(BodyPart::FootR) + 1] = {};
            int best_bone = -1;
            float best_bone_w = 0;
            for (u32 vi : {ia, ib, ic}) {
                const SoldierHitMesh::Vertex& v = out.vertices[vi];
                for (int k = 0; k < 4; ++k) {
                    if (v.weights[k] <= 0 || v.bones[k] >= bone_part.size()) continue;
                    const BodyPart bp = bone_part[v.bones[k]];
                    if (bp != BodyPart::None) score[size_t(bp)] += v.weights[k];
                }
            }
            BodyPart part = BodyPart::None;
            float best = 0;
            for (size_t p = 1; p <= size_t(BodyPart::FootR); ++p)
                if (score[p] > best) best = score[p], part = BodyPart(p);
            if (part == BodyPart::None) continue;
            // Its chunk: the dominant bone among the vertices' weights that maps to that part.
            for (u32 vi : {ia, ib, ic}) {
                const SoldierHitMesh::Vertex& v = out.vertices[vi];
                for (int k = 0; k < 4; ++k)
                    if (v.bones[k] < bone_part.size() && bone_part[v.bones[k]] == part && v.weights[k] > best_bone_w)
                        best_bone_w = v.weights[k], best_bone = v.bones[k];
            }
            if (best_bone < 0) continue;
            int& chunk = chunk_of_bone[size_t(best_bone)];
            if (chunk < 0) {
                chunk = int(out.chunks.size());
                SoldierHitMesh::Chunk c;
                c.bone = best_bone;
                c.part = part;
                out.chunks.push_back(std::move(c));
            }
            const u32 tri_index = u32(out.tris.size());
            SoldierHitMesh::Tri tri{ia, ib, ic, part, u32(chunk)};
            out.tris.push_back(tri);
            out.chunks[size_t(chunk)].tris.push_back(tri_index);
        }
    }
    for (auto& c : out.chunks) {
        c.verts.reserve(c.tris.size());
        for (u32 ti : c.tris) {
            const SoldierHitMesh::Tri& t = out.tris[ti];
            for (u32 vi : {t.a, t.b, t.c})
                if (std::find(c.verts.begin(), c.verts.end(), vi) == c.verts.end()) c.verts.push_back(vi);
        }
    }
    return out;
}

// ── Tracing ─────────────────────────────────────────────────────────────────────────────────────

bool ray_soldier_mesh(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Vec3& position, float yaw,
                      const Vec3& from, const Vec3& dir, float max_dist, float& t, proto::HitZone& zone, BodyPart* part_out) {
    if (mesh.tris.empty() || skin.size() < mesh.bones.size()) return false;
    std::vector<Mat4>& comb = g_comb;
    soldier_matrices(mesh, skin, position, yaw, comb);
    std::vector<Vec3>& posed = g_posed;
    posed.resize(mesh.vertices.size());
    const Vec3 inv{dir.x != 0 ? 1.0f / dir.x : 1e30f, dir.y != 0 ? 1.0f / dir.y : 1e30f, dir.z != 0 ? 1.0f / dir.z : 1e30f};
    float best = max_dist;
    bool hit = false;
    BodyPart best_part = BodyPart::None;
    for (const SoldierHitMesh::Chunk& c : mesh.chunks) {
        eng::Aabb box;
        for (u32 vi : c.verts) {
            const Vec3 p = skin_vertex(mesh.vertices[vi], comb);
            posed[vi] = p;
            box.add(p);
        }
        if (!box.valid()) continue;
        const float enter = eng::ray_aabb(from, inv, box, best);
        if (enter < 0 || enter >= best) continue;
        for (u32 ti : c.tris) {
            const SoldierHitMesh::Tri& tr = mesh.tris[ti];
            float at = 0;
            if (ray_triangle(from, dir, posed[tr.a], posed[tr.b], posed[tr.c], at) && at < best) {
                best = at;
                best_part = tr.part;
                hit = true;
            }
        }
    }
    if (!hit) return false;
    t = best;
    zone = hit_zone_of(best_part);
    if (part_out) *part_out = best_part;
    return true;
}

bool knife_soldier_mesh(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Vec3& position, float yaw,
                        const Vec3& eye, const Vec3& dir_in, float reach, float& t, proto::HitZone& zone, BodyPart* part_out,
                        Vec3* point_out) {
    if (mesh.tris.empty() || skin.size() < mesh.bones.size() || reach <= 0) return false;
    const float dir_len = std::sqrt(eng::dot(dir_in, dir_in));
    if (dir_len < 1e-6f) return false;
    const Vec3 dir = dir_in * (1.0f / dir_len);
    const float min_dot = std::cos(kKnifeArcDeg * eng::kDegToRad);
    std::vector<Mat4>& comb = g_comb;
    soldier_matrices(mesh, skin, position, yaw, comb);
    std::vector<Vec3>& posed = g_posed;
    posed.resize(mesh.vertices.size());
    float best = reach;
    bool hit = false;
    BodyPart best_part = BodyPart::None;
    Vec3 best_point{};
    for (const SoldierHitMesh::Chunk& c : mesh.chunks) {
        eng::Aabb box;
        for (u32 vi : c.verts) {
            const Vec3 p = skin_vertex(mesh.vertices[vi], comb);
            posed[vi] = p;
            box.add(p);
        }
        if (!box.valid()) continue;
        // The nearest point of the chunk's box to the eye, for an early out.
        const Vec3 closest{std::clamp(eye.x, box.min.x, box.max.x), std::clamp(eye.y, box.min.y, box.max.y), std::clamp(eye.z, box.min.z, box.max.z)};
        if (eng::length(closest - eye) > reach) continue;
        for (u32 ti : c.tris) {
            const SoldierHitMesh::Tri& tr = mesh.tris[ti];
            const Vec3 cp = closest_on_triangle(eye, posed[tr.a], posed[tr.b], posed[tr.c]);
            const Vec3 d = cp - eye;
            const float len = std::sqrt(eng::dot(d, d));
            if (len > best) continue;
            if (len > 1e-3f && eng::dot(d, dir) < min_dot * len) continue;   // outside the swing's cone (or behind)
            best = len;
            best_part = tr.part;
            best_point = cp;
            hit = true;
        }
    }
    if (!hit) return false;
    t = best;
    zone = hit_zone_of(best_part);
    if (part_out) *part_out = best_part;
    if (point_out) *point_out = best_point;
    return true;
}

bool body_point_test(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Vec3& position, float yaw,
                     const Vec3& point, float tolerance, proto::HitZone& zone, BodyPart* part_out) {
    if (mesh.tris.empty() || skin.size() < mesh.bones.size()) return false;
    std::vector<Mat4>& comb = g_comb;
    soldier_matrices(mesh, skin, position, yaw, comb);
    std::vector<Vec3>& posed = g_posed;
    posed.resize(mesh.vertices.size());
    for (size_t i = 0; i < mesh.vertices.size(); ++i) posed[i] = skin_vertex(mesh.vertices[i], comb);
    float best = tolerance;
    bool hit = false;
    BodyPart best_part = BodyPart::None;
    for (const SoldierHitMesh::Tri& tr : mesh.tris) {
        const Vec3 cp = closest_on_triangle(point, posed[tr.a], posed[tr.b], posed[tr.c]);
        const float d = eng::length(cp - point);
        if (d <= best) best = d, best_part = tr.part, hit = true;
    }
    if (!hit) return false;
    zone = hit_zone_of(best_part);
    if (part_out) *part_out = best_part;
    return true;
}

// ── The representative soldier (tests, and a server without character data) ─────────────────────

sf::Model representative_soldier_model() {
    sf::Model m;
    struct B {
        const char* name;
        const char* parent;
        Vec3 at;
    };
    const B bones[] = {
        {"Bip01", "", {0, 0, 0}},
        {"Bip01 Pelvis", "Bip01", {0, 92, 0}},
        {"Bip01 Spine", "Bip01 Pelvis", {0, 100, 0}},
        {"Bip01 Spine1", "Bip01 Spine", {0, 116, 0}},
        {"Bip01 Spine2", "Bip01 Spine1", {0, 132, 0}},
        {"Bip01 Neck", "Bip01 Spine2", {0, 148, 0}},
        {"Bip01 Head", "Bip01 Neck", {0, 155, 0}},
        {"Bip01 L Clavicle", "Bip01 Spine2", {0, 144, 8}},
        {"Bip01 L UpperArm", "Bip01 L Clavicle", {0, 142, 23}},
        {"Bip01 L Forearm", "Bip01 L UpperArm", {0, 116, 23}},
        {"Bip01 L Hand", "Bip01 L Forearm", {0, 92, 23}},
        {"Bip01 R Clavicle", "Bip01 Spine2", {0, 144, -8}},
        {"Bip01 R UpperArm", "Bip01 R Clavicle", {0, 142, -23}},
        {"Bip01 R Forearm", "Bip01 R UpperArm", {0, 116, -23}},
        {"Bip01 R Hand", "Bip01 R Forearm", {0, 92, -23}},
        {"Bip01 L Thigh", "Bip01 Pelvis", {0, 90, 8}},
        {"Bip01 L Calf", "Bip01 L Thigh", {0, 48, 8}},
        {"Bip01 L Foot", "Bip01 L Calf", {0, 6, 8}},
        {"Bip01 R Thigh", "Bip01 Pelvis", {0, 90, -8}},
        {"Bip01 R Calf", "Bip01 R Thigh", {0, 48, -8}},
        {"Bip01 R Foot", "Bip01 R Calf", {0, 6, -8}},
    };
    std::vector<Vec3> world;
    for (const B& b : bones) {
        sf::ModelBone mb;
        mb.name = b.name;
        mb.parent = -1;
        Vec3 parent_at{0, 0, 0};
        for (size_t i = 0; i < m.bones.size(); ++i)
            if (m.bones[i].name == b.parent) mb.parent = int(i), parent_at = world[i];
        mb.bind_local = Mat4::translation(b.at - parent_at);
        mb.inverse_bind = Mat4::translation(-b.at);
        world.push_back(b.at);
        m.bones.push_back(std::move(mb));
    }
    auto add_box = [&](const char* name, const char* bone_name, Vec3 lo, Vec3 hi) {
        int bone = -1;
        for (size_t i = 0; i < m.bones.size(); ++i)
            if (m.bones[i].name == bone_name) bone = int(i);
        if (bone < 0) return;
        sf::ModelMesh mesh;
        mesh.name = name;
        const float xs[2] = {lo.x, hi.x}, ys[2] = {lo.y, hi.y}, zs[2] = {lo.z, hi.z};
        for (int x = 0; x < 2; ++x)
            for (int y = 0; y < 2; ++y)
                for (int z = 0; z < 2; ++z) {
                    sf::ModelVertex v{};
                    v.position[0] = xs[x], v.position[1] = ys[y], v.position[2] = zs[z];
                    v.normal[0] = 0, v.normal[1] = 1, v.normal[2] = 0;
                    v.bones[0] = u8(bone);
                    v.weights[0] = 255;
                    mesh.vertices.push_back(v);
                    mesh.bounds.add(Vec3{xs[x], ys[y], zs[z]});
                }
        // 8 corners: bit 0 = x, bit 1 = y, bit 2 = z; 12 triangles, both windings taken by the ray test.
        const u32 faces[6][4] = {{0, 2, 3, 1}, {4, 5, 7, 6}, {0, 1, 5, 4}, {2, 6, 7, 3}, {0, 4, 6, 2}, {1, 3, 7, 5}};
        for (const auto& f : faces) {
            mesh.indices.insert(mesh.indices.end(), {f[0], f[1], f[2], f[0], f[2], f[3]});
        }
        m.meshes.push_back(std::move(mesh));
    };
    add_box("head", "Bip01 Head", {-9, 155, -8}, {10, 178, 8});
    add_box("neck", "Bip01 Neck", {-5, 148, -5}, {5, 155, 5});
    add_box("chest", "Bip01 Spine2", {-10, 116, -16}, {11, 148, 16});
    add_box("stomach", "Bip01 Spine", {-9, 100, -14}, {10, 116, 14});
    add_box("pelvis", "Bip01 Pelvis", {-9, 86, -15}, {10, 100, 15});
    add_box("upperarm_l", "Bip01 L UpperArm", {-4.5f, 118, 19}, {4.5f, 142, 27});
    add_box("forearm_l", "Bip01 L Forearm", {-4, 94, 20}, {4, 118, 26});
    add_box("hand_l", "Bip01 L Hand", {-4, 82, 20}, {4, 94, 26});
    add_box("upperarm_r", "Bip01 R UpperArm", {-4.5f, 118, -27}, {4.5f, 142, -19});
    add_box("forearm_r", "Bip01 R Forearm", {-4, 94, -26}, {4, 118, -20});
    add_box("hand_r", "Bip01 R Hand", {-4, 82, -26}, {4, 94, -20});
    add_box("thigh_l", "Bip01 L Thigh", {-7, 50, 3}, {8, 90, 13});
    add_box("calf_l", "Bip01 L Calf", {-6, 8, 4}, {7, 50, 12});
    add_box("foot_l", "Bip01 L Foot", {-6, 0, 4}, {15, 8, 12});
    add_box("thigh_r", "Bip01 R Thigh", {-7, 50, -13}, {8, 90, -3});
    add_box("calf_r", "Bip01 R Calf", {-6, 8, -12}, {7, 50, -4});
    add_box("foot_r", "Bip01 R Foot", {-6, 0, -12}, {15, 8, -4});
    return m;
}

const SoldierHitMesh& representative_hit_mesh() {
    static const SoldierHitMesh mesh = [] {
        const sf::Model model = representative_soldier_model();
        return build_hit_mesh(model);
    }();
    return mesh;
}

// ── The pose state machine (moved out of GameWorld::pose_body) ──────────────────────────────────

void pose_soldier(const sf::Model& m, SoldierPose& st, const SoldierPoseIn& in, std::vector<Mat4>& local,
                  std::vector<Mat4>& ms, std::vector<Mat4>& skin, const SoldierMotionFn& motion) {
    if (m.bones.empty()) return;
    const double now = in.now;
    const float dt = in.dt;
    const float speed = flat_speed(in.velocity);
    const bool crouch = in.flags & proto::kFlagCrouched;
    const bool ladder = in.flags & proto::kFlagOnLadder;
    const bool grounded = (in.flags & proto::kFlagOnGround) || ladder;
    if (crouch != st.was_crouched) st.was_crouched = crouch, st.crouch_changed_at = now;
    if (!grounded && st.was_grounded && in.velocity.y > 100.0f) st.jumped_at = now;
    st.was_grounded = grounded;
    if (in.weapon != st.shown_weapon) {
        if (st.shown_weapon != kNoWeapon && in.weapon != kNoWeapon) st.drew_at = now;
        st.shown_weapon = in.weapon;
    }

    local.resize(m.bones.size());
    for (size_t i = 0; i < m.bones.size(); ++i) local[i] = m.bones[i].bind_local;

    if (!in.alive) {
        if (st.death_clip.empty()) {
            const u32 pick = (in.id * 2654435761u) ^ u32(in.deaths * 40503u) ^ u32(now * 7.0);
            st.death_clip = crouch ? eng::str::format("a_dd_%02u", pick % 3) : eng::str::format("a_ud_%02u", pick % 7);
            if (!motion(st.death_clip)) st.death_clip = "a_ud_00";
            st.died_at = now;
        }
        if (const sf::ModelAnimation* a = motion(st.death_clip)) sf::sample_animation(m, *a, float(now - st.died_at), false, local);
        sf::pose_to_model(m, local, ms);
        sf::skin_matrices(m, ms, skin);
        return;
    }
    st.death_clip.clear();

    // Which way the legs go: toward where he runs (backing away they face the aim and run back),
    // never more than 70 degrees off it; the spine takes the turn back out.
    bool backward = false;
    float leg_target = 0;
    if (speed > 20.0f && grounded && !ladder) {
        float rel = eng::wrap_degrees(eng::forward_to_yaw(in.velocity) - in.yaw);
        if (std::fabs(rel) > 100.0f) {
            backward = true;
            rel = eng::wrap_degrees(rel - 180.0f);
        }
        leg_target = std::clamp(rel, -70.0f, 70.0f);
    }
    st.leg_yaw = approach(st.leg_yaw, leg_target, 540.0f * dt);

    // ── The legs ──
    std::string lower = "l_us";
    float rate = 1;
    bool loop = true, from_clock = false;
    float clock = 0;
    const sf::ModelAnimation* ud = motion("l_ud");
    const float since_crouch = float(now - st.crouch_changed_at);
    if (ladder) {
        if (std::fabs(in.velocity.y) > 20.0f) lower = "l_uwf_01", rate = std::fabs(in.velocity.y) / kWalkPace * (in.velocity.y < 0 ? -1.0f : 1.0f);
    } else if (!grounded) {
        const sf::ModelAnimation* off = motion("l_uj_00");
        const float since_jump = float(now - st.jumped_at);
        from_clock = true, loop = false;
        if (off && since_jump < off->duration) lower = "l_uj_00", clock = since_jump;
        else lower = "l_uj_01", clock = since_jump - (off ? off->duration : 0.0f);
    } else if (speed > 20.0f) {
        const bool walk = (in.flags & proto::kFlagWalking) || speed < 0.5f * (kWalkPace + kRunPace);
        if (crouch) lower = "l_dwf_01", rate = speed / kCrouchPace * (backward ? -1.0f : 1.0f);
        else if (backward && !walk) lower = "l_urb_01", rate = speed / kBackPace;
        else if (walk) lower = "l_uwf_01", rate = speed / kWalkPace * (backward ? -1.0f : 1.0f);
        else lower = "l_urf_01", rate = speed / kRunPace;
    } else if (ud && since_crouch < ud->duration) {
        lower = "l_ud", from_clock = true, loop = false;
        clock = crouch ? since_crouch : ud->duration - since_crouch;
    } else if (crouch) {
        lower = "l_ds";
    }
    if (lower != st.lower_clip) {
        st.lower_clip = lower;
        const sf::ModelAnimation* a = motion(lower);
        st.lower_time = rate < 0 && a ? a->duration : 0.0f;
    }
    st.lower_time += dt * rate;
    if (from_clock) st.lower_time = std::max(0.0f, clock);

    // ── The arms ──
    const WeaponDef* w = weapon(in.weapon);
    const std::string t = std::string("u_") + upper_type(w && w->klass == WeaponClass::Knife ? u8(9) : w ? w->grip : u8(2)) + "_";
    auto pick = [&](std::initializer_list<const char*> names) -> std::string {
        for (const char* n : names)
            if (motion(t + n)) return t + n;
        return {};
    };
    std::string upper;
    float urate = 1;
    bool uloop = true;
    const float draw_time = w ? std::max(0.2f, w->draw_time) : 0.5f;
    const double since_fire = now - st.fired_at;
    const sf::ModelAnimation* stop = nullptr;
    const bool melee = w && w->klass == WeaponClass::Knife;
    const BladeArms* blade = blade_arms(w);
    auto named = [&](const std::string& act) { return motion(t + act) ? t + act : std::string(); };
    std::string swing;
    float swing_rate = 1;
    if (melee) {
        if (blade) swing = named(std::string("shoot_") + blade->swing);
        if (swing.empty()) {
            const int turn = int((st.swings + 1) & 1);
            swing = pick({turn ? "shoot01" : "shoot00"});
            if (swing.empty()) swing = pick({"shoot00", "shoot", "shoot01"});
            if (const sf::ModelAnimation* a = motion(swing); a && !in.undead && (swing.ends_with("shoot00") || swing.ends_with("shoot01")))
                swing_rate = std::max(1.0f, a->duration / kPlainSwing[swing.ends_with("shoot01") ? 1 : 0]);
        }
    }
    const sf::ModelAnimation* swung = swing.empty() ? nullptr : motion(swing);
    if (in.flags & proto::kFlagReloading) {
        upper = pick({"reload00", "reload"});
        uloop = false;
        if (const sf::ModelAnimation* a = motion(upper); a && w && w->reload_time > 0.1f) urate = a->duration / w->reload_time;
    } else if (now - st.drew_at < draw_time) {
        if (blade) upper = named(std::string("take_") + blade->hold);
        if (upper.empty()) upper = pick({"take"});
        uloop = false;
        if (const sf::ModelAnimation* a = motion(upper)) urate = a->duration / draw_time;
    } else if (swung && since_fire < double(swung->duration / swing_rate)) {
        upper = swing, uloop = false, urate = swing_rate;
    } else if (melee) {
        // At rest again: nothing of a gun's "stop" to play.
    } else if ((in.flags & proto::kFlagFiring) || since_fire < 0.2) {
        upper = pick({"shoot00", "shoot", "shoot01", "shoot_r"});
        uloop = w && w->automatic;
    } else {
        const std::string stop_name = pick({"shoot00_stop", "shoot_stop", "shoot01_stop"});
        stop = stop_name.empty() ? nullptr : motion(stop_name);
        if (stop && since_fire < 0.2 + stop->duration) upper = stop_name, uloop = false;
    }
    if (upper.empty() && blade) upper = named(std::string("wait_") + blade->hold);
    if (upper.empty()) upper = pick({"wait"});
    if (upper.empty()) upper = "u_04_wait";
    if (upper != st.upper_clip || (!uloop && upper.find("shoot") != std::string::npos && upper.find("stop") == std::string::npos &&
                                  st.burst_from >= now)) {
        st.upper_clip = upper;
        st.upper_time = 0;
    }
    st.upper_time += dt * urate;

    static thread_local std::vector<bool> upper_mask, lower_mask;
    upper_mask = sf::upper_body_mask(m);
    lower_mask.assign(upper_mask.size(), false);
    for (size_t i = 0; i < upper_mask.size(); ++i) lower_mask[i] = !upper_mask[i];
    if (const sf::ModelAnimation* a = motion(st.lower_clip)) sf::sample_animation(m, *a, st.lower_time, loop, local, &lower_mask);
    if (const sf::ModelAnimation* a = motion(st.upper_clip)) sf::sample_animation(m, *a, st.upper_time, uloop, local, &upper_mask);

    // The legs turned to where he runs, the spine turned back to his aim and leaning to his pitch.
    const float lean = std::clamp(in.pitch, -60.0f, 60.0f);
    if (std::fabs(st.leg_yaw) > 0.01f) turn_bone(m, local, ms, m.find_bone("Bip01"), st.leg_yaw, 0);
    const struct {
        const char* bone;
        float yaw, pitch;
    } spine[] = {{"Bip01 Spine", 0.4f, 0.3f}, {"Bip01 Spine1", 0.3f, 0.3f}, {"Bip01 Spine2", 0.3f, 0.4f}};
    for (const auto& s : spine)
        if (std::fabs(st.leg_yaw) > 0.01f || std::fabs(lean) > 0.01f) turn_bone(m, local, ms, m.find_bone(s.bone), -st.leg_yaw * s.yaw, lean * s.pitch);
    if (in.big_head)
        if (const int head = m.find_bone("Bip01 Head"); head >= 0 && size_t(head) < local.size())
            local[size_t(head)] = Mat4::scale(Vec3{1.8f, 1.8f, 1.8f}) * local[size_t(head)];
    sf::pose_to_model(m, local, ms);
    sf::skin_matrices(m, ms, skin);
}

const std::vector<std::string>& soldier_pose_clips() {
    static const std::vector<std::string> clips = [] {
        std::vector<std::string> out = {"l_us", "l_ud", "l_ds", "l_uwf_01", "l_urf_01", "l_urb_01", "l_dwf_01", "l_uj_00", "l_uj_01"};
        for (int i = 0; i <= 6; ++i) out.push_back(eng::str::format("a_ud_%02d", i));
        for (int i = 0; i <= 2; ++i) out.push_back(eng::str::format("a_dd_%02d", i));
        for (const char* t : {"01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13"})
            for (const char* a : {"wait", "take", "shoot00", "shoot00_stop", "shoot", "shoot_stop", "shoot01", "shoot01_stop", "shoot_r", "reload00", "reload"})
                out.push_back(std::string("u_") + t + "_" + a);
        for (const BladeArms& b : kBladeArms)
            for (const std::string& c : {std::string("wait_") + b.hold, std::string("take_") + b.hold, std::string("shoot_") + b.swing})
                if (std::find(out.begin(), out.end(), "u_01_" + c) == out.end()) out.push_back("u_01_" + c);
        return out;
    }();
    return clips;
}

std::string undead_pose_clip(const std::string& c) {
    if (c.starts_with("l_")) {
        std::string u = c;
        for (const char* s : {"uwf", "urf", "urb", "dwf"})
            if (u == std::string("l_") + s + "_01") return std::string("l_") + s + "01";
        return u;
    }
    if (c.starts_with("a_")) return c;
    if (c.starts_with("u_") && c.size() > 5) {
        const std::string act = c.substr(5);
        if (act == "wait" || act == "take") return "u_01_wait";
        if (act == "shoot00" || act == "shoot" || act == "shoot_r") return "u_01_shoot";
        if (act == "shoot01") return "u_01_shoot01";
    }
    return {};
}

}  // namespace lsf
