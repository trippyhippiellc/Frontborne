// Frontborne — the original blockout map "Relay" and static AABB collision.
#pragma once

#include "math.hpp"

#include <cstdint>
#include <string>
#include <vector>

namespace fb {

struct Aabb {
    Vec3 min, max;
};

struct MapBox {
    Aabb box;
    uint32_t color;   // 0xRRGGBB, used by the client renderer
};

struct MapDef {
    std::string name;
    std::vector<MapBox> boxes;
    std::vector<Vec3> spawns;
};

// The one map of the foundation build. Original layout, no third-party data.
const MapDef& relay_map();

bool aabb_overlap(const Aabb& a, const Aabb& b);

// Ray vs AABB (slab test). Returns true and the entry distance when hit within max_t.
bool ray_aabb(const Vec3& origin, const Vec3& dir, const Aabb& box, float max_t, float& t_out);

// Closest map box hit along a ray within max_t. Returns true when a wall is hit.
bool ray_map(const MapDef& map, const Vec3& origin, const Vec3& dir, float max_t, float& t_out);

}  // namespace fb
