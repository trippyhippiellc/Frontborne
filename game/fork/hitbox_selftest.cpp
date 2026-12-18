// Frontborne hitbox self-test (Round 11). The game, the server and this test share one hit model
// (Game/SoldierHit.hpp): the soldier's own skinned mesh in his current pose, traced triangle by
// triangle, part by part, with no boxes and no padding. Build and run from a source tree:
//   g++ -std=c++23 -IShared fork/hitbox_selftest.cpp Shared/Game/SoldierHit.cpp \
//       Shared/SF/Model.cpp Shared/SF/Lma.cpp Shared/SF/Data.cpp Shared/Engine/Core/Strings.cpp \
//       Shared/Engine/Core/Log.cpp Shared/Engine/Core/FileSystem.cpp Shared/Engine/Core/Time.cpp \
//       -o hitbox_selftest
//   ./hitbox_selftest            (representative posed soldier)
//   ./hitbox_selftest <data dir> (also the real character mesh, when the game's data is at hand)
#include "Game/SoldierHit.hpp"

#include "SF/Model.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <map>
#include <string>

using namespace lsf;

// The pose reads the weapon in hand through lsf::weapon; this test carries no weapon, and needs
// none of the weapon tables (they pull the data files in), so it answers with an empty hand.
namespace lsf {
const WeaponDef* weapon(u16) { return nullptr; }
}  // namespace lsf

static int g_checks = 0, g_failures = 0;

// The soldier stands at P, turned to YAW: the same world matrix the renderer and the hit test use.
static const Vec3 kAt{1000, 0, 500};
static constexpr float kYaw = 30.0f;
static Mat4 world_of(const Vec3& at, float yaw) { return Mat4::yaw(yaw - kSoldierBodyFacing) * Mat4::translation(at); }
static Vec3 to_world(const Vec3& model_point) { return world_of(kAt, kYaw).transform_point(model_point); }
static Vec3 dir_to_world(const Vec3& model_dir) { return eng::normalize(world_of(kAt, kYaw).transform_vector(model_dir)); }

using Pose = struct Pose {
    std::vector<Mat4> local, model_space, skin;
};

// A posed body from the shared state machine, driven with synthetic clips (no game data needed).
static Pose pose_soldier_at(const sf::Model& model, SoldierPose& st, double t, float dt, u16 flags, const Vec3& velocity,
                            const std::map<std::string, sf::ModelAnimation>& clips) {
    SoldierPoseIn in;
    in.now = t;
    in.dt = dt;
    in.alive = true;
    in.position = kAt;
    in.velocity = velocity;
    in.yaw = kYaw;
    in.pitch = 0;
    in.flags = flags;
    in.weapon = kNoWeapon;
    in.id = 7;
    Pose p;
    pose_soldier(model, st, in, p.local, p.model_space, p.skin, [&](const std::string& c) -> const sf::ModelAnimation* {
        auto it = clips.find(c);
        return it == clips.end() ? nullptr : &it->second;
    });
    return p;
}

static sf::AnimTrack track(const sf::Model& m, const char* bone, Vec3 offset, float rot_z_deg) {
    sf::AnimTrack tr;
    const int i = m.find_bone(bone);
    tr.bone = u32(i < 0 ? 0 : i);
    const sf::ModelBone& b = m.bones[size_t(tr.bone)];
    const Vec3 bind_pos{b.bind_local.m[3][0], b.bind_local.m[3][1], b.bind_local.m[3][2]};
    const Vec3 p = bind_pos + offset;
    const eng::Quat q = Mat4::rotation_z(rot_z_deg * eng::kDegToRad).to_quaternion();
    tr.keys = {p.x, p.y, p.z, q.x, q.y, q.z, q.w};
    return tr;
}

static sf::ModelAnimation clip_one(const char* name, std::vector<sf::AnimTrack> tracks) {
    sf::ModelAnimation a;
    a.name = name;
    a.times = {0.0f};
    a.duration = 1.0f;
    a.tracks = std::move(tracks);
    return a;
}

// A posed vertex of the hit mesh, as the ray test skins it: world * (sum w * skin[bone]) * position.
static Vec3 posed_vertex(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Mat4& world, u32 vi) {
    const SoldierHitMesh::Vertex& v = mesh.vertices[vi];
    Vec3 p{};
    for (int k = 0; k < 4; ++k) {
        if (v.weights[k] <= 0 || v.bones[k] >= skin.size()) continue;
        p = p + skin[v.bones[k]].transform_point(v.position) * v.weights[k];
    }
    return world.transform_point(p);
}

static bool check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::printf("FAIL %s\n", what);
    }
    return ok;
}

static void ray_case(const SoldierHitMesh& mesh, const std::vector<Mat4>& skin, const Mat4& world, const char* what,
                     const Vec3& model_from, const Vec3& model_dir, float max_dist, bool want_hit, proto::HitZone want_zone,
                     BodyPart want_part) {
    const Vec3 from = world.transform_point(model_from);
    const Vec3 dir = eng::normalize(world.transform_vector(model_dir));
    float t = 0;
    proto::HitZone zone = proto::HitZone::None;
    BodyPart part = BodyPart::None;
    const bool hit = ray_soldier_mesh(mesh, skin, kAt, kYaw, from, dir, max_dist, t, zone, &part);
    ++g_checks;
    if (hit != want_hit || (want_hit && (zone != want_zone || part != want_part))) {
        ++g_failures;
        std::printf("FAIL %s: hit=%d part=%s zone=%d (want hit=%d part=%s zone=%d)\n", what, int(hit), body_part_name(part),
                    int(zone), int(want_hit), body_part_name(want_part), int(want_zone));
    } else if (want_hit) {
        std::printf("ok   %-34s -> %-10s zone %d at %.1f cm\n", what, body_part_name(part), int(zone), double(t));
    } else {
        std::printf("ok   %-34s -> miss\n", what);
    }
}

int main(int argc, char** argv) {
    using proto::HitZone;
    const sf::Model model = representative_soldier_model();
    const SoldierHitMesh& mesh = representative_hit_mesh();
    const Mat4 world = world_of(kAt, kYaw);
    {
        std::vector<Mat4> bind(mesh.bones.size(), Mat4::identity());
        // Standing at rest: the shared pose with no clips is the bind pose.
        SoldierPose st;
        const Pose p = pose_soldier_at(model, st, 0.0, 0.016f, proto::kFlagOnGround, {}, {});
        std::printf("body: %zu bones, %zu triangles, %zu chunks\n", mesh.bones.size(), mesh.tris.size(), mesh.chunks.size());
        check(mesh.valid() && mesh.bones.size() == 21, "representative body built");

        std::printf("\n-- standing: rays on the surface hit the part they touch --\n");
        ray_case(mesh, p.skin, world, "head front", {310, 166, 0}, {-1, 0, 0}, 400, true, HitZone::Head, BodyPart::Head);
        ray_case(mesh, p.skin, world, "neck front", {305, 151, 0}, {-1, 0, 0}, 400, true, HitZone::Head, BodyPart::Neck);
        ray_case(mesh, p.skin, world, "chest front", {311, 130, 0}, {-1, 0, 0}, 400, true, HitZone::Chest, BodyPart::Chest);
        ray_case(mesh, p.skin, world, "stomach front", {310, 108, 0}, {-1, 0, 0}, 400, true, HitZone::Stomach, BodyPart::Stomach);
        ray_case(mesh, p.skin, world, "pelvis front", {310, 93, 0}, {-1, 0, 0}, 400, true, HitZone::Stomach, BodyPart::Pelvis);
        ray_case(mesh, p.skin, world, "left upper arm front", {304.5f, 130, 23}, {-1, 0, 0}, 400, true, HitZone::Arms, BodyPart::UpperArmL);
        ray_case(mesh, p.skin, world, "left forearm front", {304, 106, 23}, {-1, 0, 0}, 400, true, HitZone::Arms, BodyPart::ForearmL);
        ray_case(mesh, p.skin, world, "right hand front", {304, 88, -23}, {-1, 0, 0}, 400, true, HitZone::Arms, BodyPart::HandR);
        ray_case(mesh, p.skin, world, "left thigh front", {308, 70, 8}, {-1, 0, 0}, 400, true, HitZone::Legs, BodyPart::ThighL);
        ray_case(mesh, p.skin, world, "right calf front", {307, 30, -8}, {-1, 0, 0}, 400, true, HitZone::Legs, BodyPart::CalfR);
        ray_case(mesh, p.skin, world, "left foot front", {315, 4, 8}, {-1, 0, 0}, 400, true, HitZone::Legs, BodyPart::FootL);
        ray_case(mesh, p.skin, world, "head from behind", {-290, 166, 0}, {1, 0, 0}, 400, true, HitZone::Head, BodyPart::Head);
        ray_case(mesh, p.skin, world, "chest from the left side", {0, 146, 316}, {0, 0, -1}, 400, true, HitZone::Chest, BodyPart::Chest);

        std::printf("\n-- standing: 1 cm outside the body misses --\n");
        ray_case(mesh, p.skin, world, "1 cm beside the head", {310, 166, 9}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, p.skin, world, "1 cm above the head", {310, 179, 0}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, p.skin, world, "1 cm over the shoulder", {310, 143, 17}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, p.skin, world, "between the legs", {310, 70, 0}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, p.skin, world, "between arm and torso", {310, 130, 17.5f}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, p.skin, world, "1 cm beside the arm", {310, 130, 28}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, p.skin, world, "1 cm beside the foot", {310, 4, 13}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, p.skin, world, "1 cm under the foot", {310, -1, 8}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, p.skin, world, "1 cm behind the back", {-11, 130, -316}, {0, 0, 1}, 400, false, HitZone::None, BodyPart::None);

        std::printf("\n-- crouched pose (shared pose, l_ds clip: hips 25 cm down, knees bent) --\n");
        std::map<std::string, sf::ModelAnimation> crouch_clips;
        crouch_clips["l_ds"] = clip_one("l_ds",
            {track(model, "Bip01", {0, -25, 0}, 0), track(model, "Bip01 L Thigh", {}, 75), track(model, "Bip01 R Thigh", {}, 75),
             track(model, "Bip01 L Calf", {}, -150), track(model, "Bip01 R Calf", {}, -150)});
        SoldierPose cs;
        const Pose crouched = pose_soldier_at(model, cs, 0.0, 0.016f, proto::kFlagOnGround | proto::kFlagCrouched, {}, crouch_clips);
        float crouch_top = -1e9f;
        // Posed height (model space, before the world turn): use the world inverse on a posed point.
        {
            const Mat4 inv_world = Mat4::yaw(-(kYaw - kSoldierBodyFacing));
            for (size_t i = 0; i < mesh.vertices.size(); ++i) {
                const Vec3 w = posed_vertex(mesh, crouched.skin, world, u32(i));
                crouch_top = std::max(crouch_top, inv_world.transform_point(w - kAt).y);
            }
        }
        std::printf("     crouched body top: %.1f cm (standing 178.0)\n", double(crouch_top));
        check(crouch_top < 160.0f && crouch_top > 120.0f, "crouched body is lower");
        ray_case(mesh, crouched.skin, world, "standing head height misses", {310, 166, 0}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
        ray_case(mesh, crouched.skin, world, "crouched head hit", {310, 140, 0}, {-1, 0, 0}, 400, true, HitZone::Head, BodyPart::Head);
        ray_case(mesh, crouched.skin, world, "1 cm above the crouched head", {310, crouch_top + 1.0f, 0}, {-1, 0, 0}, 400, false,
                 HitZone::None, BodyPart::None);
        ray_case(mesh, crouched.skin, world, "crouched chest hit", {310, 118, 0}, {-1, 0, 0}, 400, true, HitZone::Chest, BodyPart::Chest);

        std::printf("\n-- mid-stride pose (shared pose, l_urf_01 clip: legs split 35 degrees) --\n");
        std::map<std::string, sf::ModelAnimation> run_clips;
        run_clips["l_urf_01"] = clip_one("l_urf_01",
            {track(model, "Bip01 L Thigh", {}, 35), track(model, "Bip01 R Thigh", {}, -35),
             track(model, "Bip01 L Calf", {}, -25), track(model, "Bip01 R Calf", {}, 25)});
        SoldierPose rs;
        const Pose stride = pose_soldier_at(model, rs, 0.0, 0.016f, proto::kFlagOnGround, dir_to_world({1, 0, 0}) * 385.0f, run_clips);
        check(rs.lower_clip == "l_urf_01", "running plays the run clip");
        {
            const Vec3 fwd = dir_to_world({1, 0, 0});
            auto frontness = [&](const Pose& p, BodyPart want, int& vi_out) {
                float best = -1e9f;
                vi_out = -1;
                for (const SoldierHitMesh::Tri& tr : mesh.tris) {
                    if (tr.part != want) continue;
                    for (u32 vi : {tr.a, tr.b, tr.c}) {
                        const Vec3 w = posed_vertex(mesh, p.skin, world, vi);
                        const float f = eng::dot(w - kAt, fwd);
                        if (f > best) best = f, vi_out = int(vi);
                    }
                }
                return best;
            };
            int stand_foot = -1, stride_foot = -1;
            const float stand_front = frontness(p, BodyPart::FootL, stand_foot);
            const float stride_l = frontness(stride, BodyPart::FootL, stride_foot);
            const float stride_r = frontness(stride, BodyPart::FootR, stride_foot);
            std::printf("     foot front reach: standing %.1f cm, stride %.1f cm\n", double(stand_front), double(stride_l));
            check(stride_l > stand_front + 15.0f || stride_r > stand_front + 15.0f, "stride foot reaches forward");
            const BodyPart lead = stride_l >= stride_r ? BodyPart::FootL : BodyPart::FootR;
            const float lead_front = std::max(stride_l, stride_r);
            // A ray at a leading-foot triangle's centre hits the leg.
            Vec3 tri_centroid{};
            float tri_front = -1e9f;
            for (const SoldierHitMesh::Tri& tr : mesh.tris) {
                if (tr.part != lead) continue;
                const Vec3 c = (posed_vertex(mesh, stride.skin, world, tr.a) + posed_vertex(mesh, stride.skin, world, tr.b) +
                                posed_vertex(mesh, stride.skin, world, tr.c)) * (1.0f / 3.0f);
                const float f = eng::dot(c - kAt, fwd);
                if (f > tri_front) tri_front = f, tri_centroid = c;
            }
            float t = 0;
            HitZone z = HitZone::None;
            BodyPart bp = BodyPart::None;
            const Vec3 from = tri_centroid + fwd * 150.0f;
            const bool hit = ray_soldier_mesh(mesh, stride.skin, kAt, kYaw, from, -fwd, 400, t, z, &bp);
            ++g_checks;
            if (!hit || z != HitZone::Legs || bp != lead) {
                ++g_failures;
                std::printf("FAIL stride: ray on the leading foot: hit=%d part=%s zone=%d t=%.1f dist=%.2f\n", int(hit), body_part_name(bp), int(z),
                            double(t), double(eng::length(from - fwd * t - tri_centroid)));
            } else {
                std::printf("ok   %-34s -> %-10s zone %d at %.1f cm\n", "stride: leading foot surface", body_part_name(bp), int(z), double(t));
            }
            // A ray stopped 1 cm before the leading foot (it reaches only to the foot's front face minus 1 cm) misses.
            {
                const Vec3 short_from = tri_centroid + fwd * 150.0f;
                z = HitZone::None;
                bp = BodyPart::None;
                const bool m = ray_soldier_mesh(mesh, stride.skin, kAt, kYaw, short_from, -fwd, t - 1.0f, t, z, &bp);
                ++g_checks;
                if (m) {
                    ++g_failures;
                    std::printf("FAIL stride: a ray stopping 1 cm short of the leading foot hits %s\n", body_part_name(bp));
                } else {
                    std::printf("ok   %-34s -> miss (foot front reach %.1f cm)\n", "1 cm short of leading foot", double(lead_front));
                }
            }
            // The gap between the legs is still open in the stride: the ray low between the legs misses.
            ray_case(mesh, stride.skin, world, "stride: low between the legs", {310, 45, 0}, {-1, 0, 0}, 400, false, HitZone::None, BodyPart::None);
            ray_case(mesh, stride.skin, world, "stride: head still head", {310, 166, 0}, {-1, 0, 0}, 400, true, HitZone::Head, BodyPart::Head);
        }
        (void)bind;

        std::printf("\n-- knife: the swing arc around the attacker's own eye --\n");
        auto knife_case = [&](const char* what, Vec3 eye_model, Vec3 dir_model, float reach, bool want_hit, HitZone want_zone) {
            const Vec3 eye = world.transform_point(eye_model);
            const Vec3 dir = dir_to_world(dir_model);
            float t = 0, at = 0;
            HitZone z = HitZone::None;
            Vec3 point{};
            const bool hit = knife_soldier_mesh(mesh, p.skin, kAt, kYaw, eye, dir, reach, at, z, nullptr, &point);
            ++g_checks;
            if (hit != want_hit || (want_hit && z != want_zone)) {
                ++g_failures;
                std::printf("FAIL %s: hit=%d zone=%d t=%.1f dist=%.1f (want hit=%d zone=%d)\n", what, int(hit), int(z), double(at),
                            double(eng::length(eye - kAt)), int(want_hit), int(want_zone));
            } else if (hit) {
                std::printf("ok   %-34s -> zone %d, blade %.1f cm from the eye, touch %.1f cm off the chest axis\n", what, int(z), double(at),
                            double(eng::length(point - kAt)));
            } else {
                std::printf("ok   %-34s -> miss\n", what);
            }
        };
        knife_case("knife in front (eye 70 cm out)", {70, 140, 0}, {-1, 0, 0}, 120, true, HitZone::Chest);
        knife_case("knife at reach edge: 130 cm", {130, 140, 0}, {-1, 0, 0}, 120, true, HitZone::Chest);
        knife_case("knife 1 cm past reach: 132 cm", {132, 140, 0}, {-1, 0, 0}, 120, false, HitZone::None);
        knife_case("knife out of reach: 200 cm", {200, 140, 0}, {-1, 0, 0}, 120, false, HitZone::None);
        knife_case("victim behind the attacker", {70, 140, 0}, {1, 0, 0}, 120, false, HitZone::None);
        knife_case("attacker facing away (behind)", {-60, 140, 0}, {-1, 0, 0}, 120, false, HitZone::None);
        knife_case("knife from behind, stabbing forward", {-60, 140, 0}, {1, 0, 0}, 120, true, HitZone::Chest);
        knife_case("knife swung down away (at ground)", {80, 150, 0}, {1, -1, 0}, 120, false, HitZone::None);
        knife_case("knife at the feet, in the arc", {45, 15, 5}, {-1, 0, 0}, 120, true, HitZone::Legs);
        knife_case("knife high over the head", {45, 320, 0}, {-1, 0, 0}, 120, false, HitZone::None);
        knife_case("knife swung at the sky", {70, 160, 0}, {0, 1, 0}, 120, false, HitZone::None);

        std::printf("\n-- cost --\n");
        {
            const Vec3 from = world.transform_point(Vec3{310, 130, 0});
            const Vec3 dir = dir_to_world({-1, 0, 0});
            const int n = 20000;
            float t = 0;
            HitZone z = HitZone::None;
            int hits = 0;
            const auto t0 = std::chrono::steady_clock::now();
            for (int i = 0; i < n; ++i) {
                t = 0, z = HitZone::None;
                if (ray_soldier_mesh(mesh, p.skin, kAt, kYaw, from, dir, 400, t, z)) ++hits;
            }
            const auto t1 = std::chrono::steady_clock::now();
            const double us = std::chrono::duration<double, std::micro>(t1 - t0).count() / n;
            std::printf("     ray against the %zu-triangle representative body: %.2f us per shot (%d/%d hits)\n", mesh.tris.size(), us, hits, n);
            check(us < 100.0, "one ray is well under 0.1 ms");
        }
    }

    // The real character mesh, when the game's data is at hand: same checks on the shipped body.
    if (argc > 1) {
        std::printf("\n-- real character data: %s --\n", argv[1]);
        sf::Data data;
        if (!data.open(argv[1])) {
            std::printf("     skipped: data folder could not be opened\n");
        } else {
            const auto sets = sf::discover_forces(data);
            std::string err;
            std::optional<sf::Model> real;
            for (const sf::ForceSet& fs : sets) {
                real = sf::load_force(data, fs, "", &err);
                if (real) break;
            }
            if (!real) {
                std::printf("     skipped: no force model loaded (%s)\n", err.c_str());
            } else {
                const sf::Model& rm = *real;
                const SoldierHitMesh rmesh = build_hit_mesh(rm);
                std::printf("     body: %zu bones, %zu vertices, %zu triangles, %zu chunks\n", rmesh.bones.size(), rmesh.vertices.size(),
                            rmesh.tris.size(), rmesh.chunks.size());
                check(rmesh.valid(), "real body built");
                // Head bone in model space: its bind position is -inverse_bind's translation.
                int head = -1;
                for (size_t i = 0; i < rmesh.bones.size(); ++i)
                    if (body_part_of_bone(rmesh.bones[i].name) == BodyPart::Head) head = int(i);
                if (head >= 0 && rmesh.valid()) {
                    const Vec3 hp{-rmesh.bones[size_t(head)].inverse_bind.m[3][0], -rmesh.bones[size_t(head)].inverse_bind.m[3][1],
                                  -rmesh.bones[size_t(head)].inverse_bind.m[3][2]};
                    std::vector<Mat4> bind(rmesh.bones.size(), Mat4::identity());
                    float t = 0;
                    HitZone z = HitZone::None;
                    BodyPart bp = BodyPart::None;
                    const Vec3 from = to_world({hp.x + 300.0f, hp.y + 9.0f, hp.z});
                    const bool hit = ray_soldier_mesh(rmesh, bind, kAt, kYaw, from, dir_to_world({-1, 0, 0}), 500, t, z, &bp);
                    ++g_checks;
                    if (!hit || bp != BodyPart::Head) {
                        ++g_failures;
                        std::printf("FAIL real head ray: hit=%d part=%s\n", int(hit), body_part_name(bp));
                    } else {
                        std::printf("ok   real head ray                 -> %s at %.1f cm\n", body_part_name(bp), double(t));
                    }
                    z = HitZone::None;
                    const Vec3 far_from = to_world({hp.x + 300.0f, hp.y + 300.0f, hp.z});
                    const bool miss = ray_soldier_mesh(rmesh, bind, kAt, kYaw, far_from, dir_to_world({-1, 0, 0}), 500, t, z);
                    ++g_checks;
                    if (miss) {
                        ++g_failures;
                        std::printf("FAIL real far-miss ray hits zone %d\n", int(z));
                    } else {
                        std::printf("ok   real ray 3 m over the head    -> miss\n");
                    }
                }
            }
        }
    } else {
        std::printf("\n(real character mesh: skipped, no data folder given)\n");
    }

    std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
