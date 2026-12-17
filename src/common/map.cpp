#include "map.hpp"

#include <limits>

namespace fb {

namespace {

MapBox box(float x0, float y0, float z0, float x1, float y1, float z1, uint32_t color) {
    return MapBox{Aabb{{x0, y0, z0}, {x1, y1, z1}}, color};
}

MapDef build_relay() {
    MapDef m;
    m.name = "Relay";

    // Arena: 40 m x 40 m interior, 4 m walls, floor top at y = 0.
    const uint32_t kFloor = 0x3a4048;
    const uint32_t kWall = 0x5a6470;
    const uint32_t kCrate = 0xb07a3c;
    const uint32_t kPillar = 0x6f7f8f;
    const uint32_t kPlatform = 0x4f6f7a;
    const uint32_t kStep = 0x627f8a;

    m.boxes.push_back(box(-21, -1, -21, 21, 0, 21, kFloor));
    // Outer walls (outside the 40 x 40 play area).
    m.boxes.push_back(box(-21, 0, 20, 21, 4, 21, kWall));
    m.boxes.push_back(box(-21, 0, -21, 21, 4, -20, kWall));
    m.boxes.push_back(box(-21, 0, -21, -20, 4, 21, kWall));
    m.boxes.push_back(box(20, 0, -21, 21, 4, 21, kWall));

    // Central stack.
    m.boxes.push_back(box(-1.5f, 0, -1.5f, 1.5f, 2.0f, 1.5f, kCrate));
    // Four pillars.
    m.boxes.push_back(box(-9, 0, -9, -7, 3.0f, -7, kPillar));
    m.boxes.push_back(box(7, 0, -9, 9, 3.0f, -7, kPillar));
    m.boxes.push_back(box(-9, 0, 7, -7, 3.0f, 9, kPillar));
    m.boxes.push_back(box(7, 0, 7, 9, 3.0f, 9, kPillar));
    // Low walls east and west.
    m.boxes.push_back(box(-13, 0, -0.5f, -6, 1.2f, 0.5f, kWall));
    m.boxes.push_back(box(6, 0, -0.5f, 13, 1.2f, 0.5f, kWall));
    // Corner crates.
    m.boxes.push_back(box(-15, 0, 6, -13, 1.5f, 8, kCrate));
    m.boxes.push_back(box(13, 0, 6, 15, 1.5f, 8, kCrate));
    m.boxes.push_back(box(-15, 0, -8, -13, 1.5f, -6, kCrate));
    m.boxes.push_back(box(13, 0, -8, 15, 1.5f, -6, kCrate));
    // Raised platform in the north-east with three steps up to it.
    m.boxes.push_back(box(4, 0, -18, 12, 1.2f, -12, kPlatform));
    m.boxes.push_back(box(4, 0, -12, 8, 0.9f, -11.4f, kStep));
    m.boxes.push_back(box(4, 0, -11.4f, 8, 0.6f, -10.8f, kStep));
    m.boxes.push_back(box(4, 0, -10.8f, 8, 0.3f, -10.2f, kStep));

    m.spawns = {
        {0, 0, 16}, {0, 0, -16}, {16, 0, 0}, {-16, 0, 0},
        {11, 0, 11}, {-11, 0, 11}, {11, 0, -11}, {-11, 0, -11},
    };
    return m;
}

}  // namespace

const MapDef& relay_map() {
    static const MapDef map = build_relay();
    return map;
}

bool aabb_overlap(const Aabb& a, const Aabb& b) {
    return a.min.x < b.max.x && a.max.x > b.min.x &&
           a.min.y < b.max.y && a.max.y > b.min.y &&
           a.min.z < b.max.z && a.max.z > b.min.z;
}

bool ray_aabb(const Vec3& origin, const Vec3& dir, const Aabb& box, float max_t, float& t_out) {
    float tmin = 0.0f, tmax = max_t;
    for (int i = 0; i < 3; ++i) {
        const float o = i == 0 ? origin.x : (i == 1 ? origin.y : origin.z);
        const float d = i == 0 ? dir.x : (i == 1 ? dir.y : dir.z);
        const float lo = i == 0 ? box.min.x : (i == 1 ? box.min.y : box.min.z);
        const float hi = i == 0 ? box.max.x : (i == 1 ? box.max.y : box.max.z);
        if (std::fabs(d) < 1e-8f) {
            if (o < lo || o > hi) return false;
            continue;
        }
        float t1 = (lo - o) / d;
        float t2 = (hi - o) / d;
        if (t1 > t2) std::swap(t1, t2);
        if (t1 > tmin) tmin = t1;
        if (t2 < tmax) tmax = t2;
        if (tmin > tmax) return false;
    }
    t_out = tmin;
    return true;
}

bool ray_map(const MapDef& map, const Vec3& origin, const Vec3& dir, float max_t, float& t_out) {
    float best = max_t;
    bool hit = false;
    for (const MapBox& b : map.boxes) {
        float t = 0;
        if (ray_aabb(origin, dir, b.box, best, t)) {
            best = t;
            hit = true;
        }
    }
    if (hit) t_out = best;
    return hit;
}

}  // namespace fb
