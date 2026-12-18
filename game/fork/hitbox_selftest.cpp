// Frontborne hitbox self-test (Round 9). Server and client both use lsf::ray_soldier, so this
// checks the shared shapes against the movement heights. Build and run from a source tree:
//   g++ -std=c++23 -IShared fork/hitbox_selftest.cpp Shared/Game/Ballistics.cpp \
//       Shared/Game/Movement.cpp Shared/Engine/Physics/CollisionMesh.cpp -o hitbox_selftest
//   ./hitbox_selftest
#include "Game/Ballistics.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>

using namespace lsf;

static int failures = 0;

static void expect_hit(const char* what, const eng::Vec3& from, const eng::Vec3& dir, const eng::Vec3& feet, u16 flags,
                       float max_dist, proto::HitZone want) {
    float t = 0.0f;
    proto::HitZone zone = proto::HitZone::Chest;
    const bool hit = ray_soldier(from, dir, feet, flags, MovementDef{}, max_dist, t, zone);
    if (!hit || zone != want) {
        std::printf("FAIL %s: hit=%d zone=%d want=%d t=%.1f\n", what, int(hit), int(zone), int(want), t);
        ++failures;
    } else {
        std::printf("ok   %s -> zone %d at %.1f cm\n", what, int(zone), t);
    }
}

static void expect_miss(const char* what, const eng::Vec3& from, const eng::Vec3& dir, const eng::Vec3& feet, u16 flags,
                        float max_dist) {
    float t = 0.0f;
    proto::HitZone zone = proto::HitZone::Chest;
    if (ray_soldier(from, dir, feet, flags, MovementDef{}, max_dist, t, zone)) {
        std::printf("FAIL %s: unexpected hit zone=%d t=%.1f\n", what, int(zone), t);
        ++failures;
    } else {
        std::printf("ok   %s -> miss\n", what);
    }
}

int main() {
    // A standing soldier (178 cm) at 20 m and 50 m.
    const eng::Vec3 eye{0, 164, 0};
    const eng::Vec3 stand{0, 0, 2000};
    expect_hit("rifle center mass 20m", eye, eng::normalize(eng::Vec3{0, 112, 2000} - eye), stand, 0, 4000, proto::HitZone::Chest);
    expect_hit("rifle center mass 50m", {0, 110, 0}, {0, 0, 1}, {0, 0, 5000}, 0, 6000, proto::HitZone::Chest);
    expect_hit("head shot", {0, 165, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Head);
    expect_hit("leg shot", {0, 60, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Legs);
    // Shoulder / arm edge widths that the old +-20 chest box missed.
    expect_hit("right shoulder 24cm", {24, 110, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Chest);
    expect_hit("left shoulder -24cm", {-24, 110, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Chest);
    expect_hit("leg stance 20cm", {20, 50, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Legs);
    expect_hit("head top 177cm", {0, 177, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Head);
    // Seams: the neck (head box 148..178, chest up to 150) and the waist (legs up to 83.7,
    // chest from 80.1): no gap anywhere in the body height.
    expect_hit("neck seam 149.5cm", {0, 149.5f, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Chest);
    expect_hit("waist seam 82cm", {0, 82.0f, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Chest);
    expect_hit("waist seam 84cm", {0, 84.0f, 0}, {0, 0, 1}, stand, 0, 4000, proto::HitZone::Chest);
    // A diagonal shot from the eye (like a player aiming down slightly) at center mass.
    {
        const eng::Vec3 target{0, 112, 2500};
        const eng::Vec3 d = eng::normalize(target - eye);
        expect_hit("aimed center mass 25m", eye, d, stand, 0, 4000, proto::HitZone::Chest);
    }
    // Standing body outside the shapes: wide miss and over the head.
    expect_miss("wide of body 40cm", {40, 110, 0}, {0, 0, 1}, stand, 0, 4000);
    expect_miss("over head 185cm", {0, 185, 0}, {0, 0, 1}, stand, 0, 4000);
    expect_miss("beyond range", eye, {0, 0, 1}, {0, 0, 4000}, 0, 3000);
    // Crouched on the ground (141 cm) and tucked in the air (118 cm, crouched flag without
    // on-ground): zones follow the hull height.
    const u16 crouch = proto::kFlagCrouched | proto::kFlagOnGround;
    const u16 tuck = proto::kFlagCrouched;
    expect_hit("crouch chest 90cm", {0, 90, 0}, {0, 0, 1}, stand, crouch, 4000, proto::HitZone::Chest);
    expect_hit("crouch head 130cm", {0, 130, 0}, {0, 0, 1}, stand, crouch, 4000, proto::HitZone::Head);
    expect_hit("crouch legs 40cm", {0, 40, 0}, {0, 0, 1}, stand, crouch, 4000, proto::HitZone::Legs);
    expect_hit("tuck head 110cm", {0, 110, 0}, {0, 0, 1}, stand, tuck, 4000, proto::HitZone::Head);
    expect_hit("tuck legs 30cm", {0, 30, 0}, {0, 0, 1}, stand, tuck, 4000, proto::HitZone::Legs);
    // From the side (+x direction) the torso is as deep as it is wide.
    expect_hit("side chest", {2000, 112, 2000}, {-1, 0, 0}, stand, 0, 4000, proto::HitZone::Chest);
    std::printf(failures ? "HITBOX TEST FAILED: %d\n" : "HITBOX TEST OK\n", failures);
    return failures ? 1 : 0;
}
