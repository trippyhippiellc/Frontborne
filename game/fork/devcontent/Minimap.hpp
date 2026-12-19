// Frontborne minimap logic (patches 1980-1999): pure, header-only math shared by
// Client/Source/Game/World/Radar.cpp and fork/minimap_selftest.cpp. No engine or GUI includes,
// so the self-test builds on any machine:
//   g++ -std=c++23 -O2 -IShared fork/minimap_selftest.cpp -o minimap_selftest && ./minimap_selftest
//
// What is here:
//   - radar range per mode (36 m TDM / objective modes, 80 m Battle Royale minimap);
//   - world offset -> minimap offset, north-up (COD style) or rotating with the player, and its
//     inverse for the cached floorplan's texture coordinates;
//   - clamping an offset to a circle (the dial) or a rectangle (the BR overlay);
//   - the radar marker rule (teammates always, enemies only after firing or when spotted);
//   - marker separation so two dots never sit on each other, and storm-circle view clipping;
//   - the cached top-view raster builder: floors keep the LOWEST floor over each cell, walls are
//     their three edges, floors are shaded by height. Built once per map load, never per frame.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace lsf::minimap {

inline constexpr float kPi = 3.14159265358979f;
inline constexpr float kDeg = 0.017453292519943295f;

// The dial's rim distance from the player, in centimetres.
inline constexpr float kRangeDefaultCm = 3600.0f;   // 36 m: TDM, S&D and the other arenas
inline constexpr float kRangeBrCm = 8000.0f;        // 80 m: Battle Royale minimap
inline constexpr int kMaxCells = 512;               // largest cached raster side
inline constexpr int kMinCells = 16;
inline constexpr int kMaxMarkers = 64;

inline float radar_range_cm(bool battle_royale) { return battle_royale ? kRangeBrCm : kRangeDefaultCm; }

struct V2 {
    float x = 0.0f, y = 0.0f;
};

// World offset from the player (dx east, dz north, cm) -> minimap offset from its centre
// (pixels: +x right, +y down). rotate_with_player=false is north-up; true is forward-up.
inline V2 world_to_map(float dx, float dz, float view_yaw_deg, bool rotate_with_player, float scale) {
    if (!rotate_with_player) return {dx * scale, -dz * scale};
    const float th = view_yaw_deg * kDeg;
    const float cs = std::cos(th), sn = std::sin(th);
    const float rx = dx * cs - dz * sn;   // right of the player
    const float fz = dx * sn + dz * cs;   // ahead of the player
    return {rx * scale, -fz * scale};
}

// The inverse of world_to_map: a minimap offset back to (dx east, dz north) in cm. The
// floorplan's texture coordinates are built with this.
inline V2 map_to_world(float sx, float sy, float view_yaw_deg, bool rotate_with_player, float scale) {
    const float inv = std::fabs(scale) > 1e-9f ? 1.0f / scale : 0.0f;
    const float mx = sx * inv, my = sy * inv;
    if (!rotate_with_player) return {mx, -my};
    const float th = view_yaw_deg * kDeg;
    const float cs = std::cos(th), sn = std::sin(th);
    const float rx = mx, fz = -my;
    return {rx * cs + fz * sn, -rx * sn + fz * cs};
}

// Where the arrow of a soldier facing yaw_deg points from the minimap centre, `len` pixels long.
inline V2 facing_offset(float yaw_deg, float view_yaw_deg, bool rotate_with_player, float len) {
    const float y = yaw_deg * kDeg;
    return world_to_map(std::sin(y), std::cos(y), view_yaw_deg, rotate_with_player, len);
}

struct Placed {
    V2 at;              // clamped offset from the centre
    float dist = 0.0f;  // distance of the unclamped offset
    bool clamped = false;
};

// Clamp an offset to a circle of `radius`, keeping `margin` free from the rim.
inline Placed clamp_circle(V2 offset, float radius, float margin) {
    Placed p;
    p.dist = std::sqrt(offset.x * offset.x + offset.y * offset.y);
    const float lim = std::max(0.0f, radius - margin);
    if (p.dist > lim && p.dist > 1e-6f) {
        const float k = lim / p.dist;
        p.at = {offset.x * k, offset.y * k};
        p.clamped = true;
    } else {
        p.at = offset;
    }
    return p;
}

// Clamp an offset to a rectangle of half extents (half_w, half_h), keeping `margin` free.
inline Placed clamp_rect(V2 offset, float half_w, float half_h, float margin) {
    Placed p;
    const float lx = std::max(0.0f, half_w - margin);
    const float ly = std::max(0.0f, half_h - margin);
    p.at = {std::clamp(offset.x, -lx, lx), std::clamp(offset.y, -ly, ly)};
    p.clamped = p.at.x != offset.x || p.at.y != offset.y;
    p.dist = std::sqrt(offset.x * offset.x + offset.y * offset.y);
    return p;
}

// ── What the radar may show (World/Radar.cpp) ─────────────────────────────────
enum class MarkerKind : std::uint8_t { None, Mate, EnemyRecent, EnemyRadar };

struct MarkerIn {
    bool self = false;       // this is the local player
    bool alive = false;
    bool hidden = false;     // server culled the enemy's position
    bool radar = false;      // server says to show him (Recon Drone / spotted)
    bool mate = false;       // same team (or same squad)
    float since_fired = 1e9f;
};

inline constexpr float kEnemyRadarSeconds = 2.0f;

inline MarkerKind marker_kind(const MarkerIn& m) {
    if (m.self || !m.alive) return MarkerKind::None;
    if (m.hidden && !m.radar) return MarkerKind::None;
    if (m.mate) return MarkerKind::Mate;
    if (m.radar) return MarkerKind::EnemyRadar;
    if (m.since_fired >= 0.0f && m.since_fired <= kEnemyRadarSeconds) return MarkerKind::EnemyRecent;
    return MarkerKind::None;
}

// 0..1 fade of a recently fired enemy's dot (1 right after the shot, 0 at two seconds).
inline float recent_enemy_alpha(float since_fired) {
    return std::clamp(kEnemyRadarSeconds - since_fired, 0.0f, 1.0f);
}

// Keep a marker at least `min_dist` pixels away from every marker already placed, trying a few
// rings around the wanted spot, and never outside the circle (radius - margin). The result is a
// screen position around `center`. No heap.
inline V2 place_marker(V2 center, V2 desired, float min_dist, const V2* placed, int count, float radius, float margin) {
    V2 rel{desired.x - center.x, desired.y - center.y};
    const V2 base = clamp_circle(rel, radius, margin).at;
    const float d2 = min_dist * min_dist;
    auto free_at = [&](const V2& p) {
        for (int i = 0; i < count && i < kMaxMarkers; ++i) {
            const float dx = p.x - placed[i].x, dy = p.y - placed[i].y;
            if (dx * dx + dy * dy < d2) return false;
        }
        return true;
    };
    V2 out{center.x + base.x, center.y + base.y};
    if (free_at(out)) return out;
    for (int ring = 1; ring <= 3; ++ring) {
        const float step = min_dist * float(ring);
        for (int k = 0; k < 8; ++k) {
            const float a = float(k) * (kPi * 0.25f);
            V2 cand{base.x + std::cos(a) * step, base.y + std::sin(a) * step};
            cand = clamp_circle(cand, radius, margin).at;
            const V2 w{center.x + cand.x, center.y + cand.y};
            if (free_at(w)) return w;
        }
    }
    return out;
}

// ── Storm circle clipping ─────────────────────────────────────────────────────
struct CircleView {
    V2 center;                   // offset from the view centre
    float radius = 0.0f;         // pixels
    bool intersects = false;     // any part of the circle touches the view
    bool fully_inside = false;   // the whole circle is inside the view
};

inline CircleView circle_in_view(V2 offset, float radius, float half_w, float half_h) {
    CircleView r;
    r.center = offset;
    r.radius = radius;
    if (!(radius > 0.0f) || !(half_w > 0.0f) || !(half_h > 0.0f)) return r;
    const float nx = std::clamp(offset.x, -half_w, half_w);
    const float ny = std::clamp(offset.y, -half_h, half_h);
    const float dx = offset.x - nx, dy = offset.y - ny;
    r.intersects = dx * dx + dy * dy <= radius * radius;
    r.fully_inside = offset.x - radius >= -half_w && offset.x + radius <= half_w && offset.y - radius >= -half_h && offset.y + radius <= half_h;
    return r;
}

// ── The cached top-view raster ────────────────────────────────────────────────
struct RGBA {
    std::uint8_t r = 0, g = 0, b = 0, a = 0;
};

struct TopVertex {
    float x = 0, y = 0, z = 0;
};

// w x h pixels, one row per z cell from the map's minimum z, one column per x cell from the
// minimum x. Built once on the loader thread; the game uploads pixels as its one radar texture.
struct TopView {
    int w = 0, h = 0;
    float cell_cm = 0.0f;
    float origin_x = 0.0f, origin_z = 0.0f;   // map minimum corner (cm)
    float span_x = 0.0f, span_z = 0.0f;       // centimetres the raster covers
    std::vector<RGBA> pixels;
    bool valid() const { return w > 0 && h > 0 && !pixels.empty(); }
};

namespace detail {

template <typename Plot>
inline void raster_line(float ax, float ay, float bx, float by, int w, int h, Plot plot) {
    const float dx = bx - ax, dy = by - ay;
    const int steps = int(std::ceil(std::max(std::fabs(dx), std::fabs(dy)))) + 1;
    for (int i = 0; i <= steps; ++i) {
        const float t = float(i) / float(steps);
        const int x = int(ax + dx * t), y = int(ay + dy * t);
        if (x >= 0 && y >= 0 && x < w && y < h) plot(x, y);
    }
}

template <typename Plot>
inline void raster_triangle(float ax, float ay, float bx, float by, float cx, float cy, int w, int h, Plot plot) {
    const int x0 = std::max(0, int(std::floor(std::min({ax, bx, cx}))));
    const int x1 = std::min(w - 1, int(std::ceil(std::max({ax, bx, cx}))));
    const int y0 = std::max(0, int(std::floor(std::min({ay, by, cy}))));
    const int y1 = std::min(h - 1, int(std::ceil(std::max({ay, by, cy}))));
    if (x1 < x0 || y1 < y0) return;
    const float area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
    if (std::fabs(area) < 1e-6f) return;
    const float inv = 1.0f / area;
    for (int y = y0; y <= y1; ++y)
        for (int x = x0; x <= x1; ++x) {
            const float px = float(x) + 0.5f, py = float(y) + 0.5f;
            const float w0 = ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) * inv;
            const float w1 = ((cx - bx) * (py - by) - (cy - by) * (px - bx)) * inv;
            const float w2 = ((ax - cx) * (py - cy) - (ay - cy) * (px - cx)) * inv;
            if (w0 < 0 || w1 < 0 || w2 < 0) continue;
            plot(x, y);
        }
}

}  // namespace detail

inline constexpr float kFloorNormalY = 0.5f;
inline constexpr float kWallNormalY = 0.35f;

// Build the top view from collision triangles. Returns false (and leaves `out` empty) when
// there is no geometry or nothing was painted.
inline bool build_topview(const TopVertex* verts, std::size_t vcount, const std::uint32_t* idx, std::size_t icount, int max_cells, TopView& out) {
    out = TopView{};
    if (!verts || vcount < 3 || !idx || icount < 3) return false;
    const int cap = std::clamp(max_cells, kMinCells, kMaxCells);
    float lo_x = verts[0].x, lo_y = verts[0].y, lo_z = verts[0].z;
    float hi_x = lo_x, hi_y = lo_y, hi_z = lo_z;
    for (std::size_t i = 0; i < vcount; ++i) {
        const TopVertex& v = verts[i];
        lo_x = std::min(lo_x, v.x), hi_x = std::max(hi_x, v.x);
        lo_y = std::min(lo_y, v.y), hi_y = std::max(hi_y, v.y);
        lo_z = std::min(lo_z, v.z), hi_z = std::max(hi_z, v.z);
    }
    (void)hi_y;
    const float span_x = std::max(1.0f, hi_x - lo_x), span_z = std::max(1.0f, hi_z - lo_z);
    const float cm = std::max(span_x, span_z) / float(cap);
    const int w = std::clamp(int(std::ceil(span_x / cm)), kMinCells, cap);
    const int h = std::clamp(int(std::ceil(span_z / cm)), kMinCells, cap);
    std::vector<float> height(std::size_t(w) * std::size_t(h), 1e30f);
    std::vector<std::uint8_t> wall(std::size_t(w) * std::size_t(h), 0);
    for (std::size_t t = 0; t + 2 < icount; t += 3) {
        if (idx[t] >= vcount || idx[t + 1] >= vcount || idx[t + 2] >= vcount) continue;
        const TopVertex& a = verts[idx[t]];
        const TopVertex& b = verts[idx[t + 1]];
        const TopVertex& c = verts[idx[t + 2]];
        const float abx = b.x - a.x, aby = b.y - a.y, abz = b.z - a.z;
        const float acx = c.x - a.x, acy = c.y - a.y, acz = c.z - a.z;
        float nx = aby * acz - abz * acy, ny = abz * acx - abx * acz, nz = abx * acy - aby * acx;
        const float len = std::sqrt(nx * nx + ny * ny + nz * nz);
        if (!(len > 1e-12f)) continue;
        ny /= len;
        const float ax = (a.x - lo_x) / cm, az = (a.z - lo_z) / cm;
        const float bx = (b.x - lo_x) / cm, bz = (b.z - lo_z) / cm;
        const float cx = (c.x - lo_x) / cm, cz = (c.z - lo_z) / cm;
        if (std::fabs(ny) > kFloorNormalY) {
            const float y = (a.y + b.y + c.y) / 3.0f;
            detail::raster_triangle(ax, az, bx, bz, cx, cz, w, h, [&](int x, int z) {
                float& cell = height[std::size_t(z) * std::size_t(w) + std::size_t(x)];
                if (y < cell) cell = y;
            });
        } else if (std::fabs(ny) < kWallNormalY) {
            auto paint = [&](int x, int z) { wall[std::size_t(z) * std::size_t(w) + std::size_t(x)] = 1; };
            detail::raster_line(ax, az, bx, bz, w, h, paint);
            detail::raster_line(bx, bz, cx, cz, w, h, paint);
            detail::raster_line(cx, cz, ax, az, w, h, paint);
        }
    }
    float low = 1e30f, high = -1e30f;
    for (float y : height)
        if (y < 1e29f) low = std::min(low, y), high = std::max(high, y);
    const float shade_span = std::max(1.0f, high - low);
    std::vector<RGBA> pixels(std::size_t(w) * std::size_t(h));
    std::size_t painted = 0;
    for (std::size_t i = 0; i < height.size(); ++i) {
        const bool floor = height[i] < 1e29f;
        if (!floor && !wall[i]) continue;
        ++painted;
        RGBA& p = pixels[i];
        if (wall[i] && !floor) {
            p = {26, 30, 24, 235};
            continue;
        }
        const float t = high - low > 50.0f ? std::clamp((height[i] - low) / shade_span, 0.0f, 1.0f) : 0.5f;
        const std::uint8_t g = std::uint8_t(76.0f + 104.0f * t);
        if (wall[i]) {
            p = {std::uint8_t(g / 3 + 6), std::uint8_t(g / 3 + 8), std::uint8_t(g / 3), 245};
        } else {
            p = {std::uint8_t(g + 8), std::uint8_t(g + 10), g, 205};
        }
    }
    if (!painted) return false;
    out.w = w;
    out.h = h;
    out.cell_cm = cm;
    out.origin_x = lo_x;
    out.origin_z = lo_z;
    out.span_x = float(w) * cm;
    out.span_z = float(h) * cm;
    out.pixels = std::move(pixels);
    return true;
}

}  // namespace lsf::minimap
