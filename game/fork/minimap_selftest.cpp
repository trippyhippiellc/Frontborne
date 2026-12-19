// Frontborne minimap self-test (patches 1980-1999): pure minimap logic in Game/Minimap.hpp.
// Checks world-to-minimap mapping (north-up and rotating), inverse mapping, circle and rectangle
// clamping, facing arrow, marker policy, marker separation, storm-circle clipping, radar range
// per mode and the cached top-view raster built from a small synthetic map.
// Build and run from a prepared source tree:
//   g++ -std=c++23 -O2 -IShared fork/minimap_selftest.cpp -o minimap_selftest && ./minimap_selftest
#include "Game/Minimap.hpp"

#include <cmath>
#include <cstdio>
#include <vector>

using namespace lsf::minimap;

static int g_checks = 0, g_failures = 0;

static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}
static bool near(float a, float b, float eps = 1e-3f) { return std::fabs(a - b) <= eps; }
static bool near2(V2 a, V2 b, float eps = 1e-3f) { return near(a.x, b.x, eps) && near(a.y, b.y, eps); }

static void test_range() {
    std::printf("Range:\n");
    const float tdm = radar_range_cm(false), br = radar_range_cm(true);
    check(tdm >= 3000.0f && tdm <= 4000.0f, "TDM minimap radius is 30-40 m (36 m)");
    check(near(tdm, 3600.0f), "TDM range is 3600 cm");
    check(br > tdm * 1.5f, "Battle Royale minimap is wider than TDM");
    check(near(br, 8000.0f), "BR minimap range is 8000 cm");
}

static void test_mapping() {
    std::printf("Mapping:\n");
    // North-up: east is right, north is up; the view yaw does not turn the map.
    const V2 east = world_to_map(1000, 0, 37, false, 0.05f);
    const V2 north = world_to_map(0, 1000, 37, false, 0.05f);
    check(near2(east, {50, 0}) && near2(north, {0, -50}), "north-up: east right, north up, yaw ignored");
    // Rotating (existing forward-up radar): at yaw 0 the same; at yaw 90 a point ahead is up.
    check(near2(world_to_map(1000, 0, 0, true, 0.05f), {50, 0}), "forward-up yaw 0: east right");
    const V2 ahead = world_to_map(1000, 0, 90, true, 0.05f);   // facing east, point east is ahead
    check(near2(ahead, {0, -50}), "forward-up yaw 90: point ahead is up");
    const V2 right = world_to_map(0, 1000, 90, true, 0.05f);   // facing east, north is left
    check(near2(right, {-50, 0}), "forward-up yaw 90: north is left");
    // Inverse round trip, both modes.
    for (float yaw : {0.0f, 37.0f, 90.0f, 180.0f, 271.0f}) {
        const V2 w = world_to_map(1234, -567, yaw, true, 0.07f);
        const V2 b = map_to_world(w.x, w.y, yaw, true, 0.07f);
        check(near2(b, {1234, -567}, 0.05f), "rotating map_to_world inverts world_to_map");
        const V2 n = world_to_map(1234, -567, yaw, false, 0.07f);
        const V2 nb = map_to_world(n.x, n.y, yaw, false, 0.07f);
        check(near2(nb, {1234, -567}, 0.05f), "north-up map_to_world inverts world_to_map");
    }
    // Facing arrow: yaw 0 points up, yaw 90 points right, in north-up.
    check(near2(facing_offset(0, 0, false, 10), {0, -10}), "arrow yaw 0 points up");
    check(near2(facing_offset(90, 0, false, 10), {10, 0}), "arrow yaw 90 points right");
    check(near2(facing_offset(180, 0, false, 10), {0, 10}), "arrow yaw 180 points down");
    check(near2(facing_offset(270, 0, false, 10), {-10, 0}), "arrow yaw 270 points left");
    // Forward-up: the player's arrow stays pointing up and the world turns.
    check(near2(facing_offset(90, 90, true, 10), {0, -10}), "forward-up: player arrow stays up");
}

static void test_clamp() {
    std::printf("Clamp:\n");
    const float R = 100.0f, M = 6.0f;
    const Placed in = clamp_circle({30, -40}, R, M);
    check(!in.clamped && near2(in.at, {30, -40}), "inside the dial: unchanged");
    check(near(in.dist, 50.0f), "distance is reported");
    const Placed edge = clamp_circle({0, 93}, R, M);
    check(!edge.clamped && near2(edge.at, {0, 93}), "inside the margin: unchanged");
    const Placed rim = clamp_circle({0, 97}, R, M);
    check(rim.clamped && near2(rim.at, {0, 94}), "inside the rim but inside the margin: clamped to radius - margin");
    const Placed out = clamp_circle({200, 0}, R, M);
    check(out.clamped && near2(out.at, {94, 0}), "outside the rim: clamped to radius - margin");
    const Placed diag = clamp_circle({300, 400}, R, M);
    check(diag.clamped && near(std::sqrt(diag.at.x * diag.at.x + diag.at.y * diag.at.y), 94.0f), "diagonal outside: kept at the clamped radius");
    check(diag.at.x > 0 && diag.at.y > 0, "clamping keeps the direction");
    const Placed zero = clamp_circle({0, 0}, R, M);
    check(!zero.clamped && near2(zero.at, {0, 0}), "centre: unchanged");
    // Rectangle (overlay): clamped to the half extents minus the margin.
    const Placed r1 = clamp_rect({10, -20}, 200, 100, 8);
    check(!r1.clamped && near2(r1.at, {10, -20}), "inside the overlay: unchanged");
    const Placed r2 = clamp_rect({500, -500}, 200, 100, 8);
    check(r2.clamped && near2(r2.at, {192, -92}), "outside the overlay: clamped to the inner box");
}

static void test_markers() {
    std::printf("Markers:\n");
    MarkerIn m;
    m.alive = true;
    m.mate = true;
    check(marker_kind(m) == MarkerKind::Mate, "living teammate: always shown");
    MarkerIn self;
    self.alive = true, self.self = true;
    check(marker_kind(self) == MarkerKind::None, "self: not a dot");
    MarkerIn dead;
    dead.mate = true;
    check(marker_kind(dead) == MarkerKind::None, "dead: not shown");
    MarkerIn enemy;
    enemy.alive = true, enemy.since_fired = 0.5f;
    check(marker_kind(enemy) == MarkerKind::EnemyRecent, "enemy who just fired: recent dot");
    enemy.since_fired = 2.5f;
    check(marker_kind(enemy) == MarkerKind::None, "enemy who fired over 2 s ago: hidden");
    enemy.since_fired = 2.0f;
    check(marker_kind(enemy) == MarkerKind::EnemyRecent, "two seconds is the edge of recent");
    MarkerIn spotted;
    spotted.alive = true, spotted.radar = true, spotted.hidden = true, spotted.since_fired = 9.0f;
    check(marker_kind(spotted) == MarkerKind::EnemyRadar, "spotted (Recon Drone) enemy: shown even when hidden");
    MarkerIn hidden_enemy;
    hidden_enemy.alive = true, hidden_enemy.hidden = true, hidden_enemy.since_fired = 0.1f;
    check(marker_kind(hidden_enemy) == MarkerKind::None, "hidden and unspotted enemy: never shown");
    check(near(recent_enemy_alpha(0.0f), 1.0f) && near(recent_enemy_alpha(1.0f), 1.0f) && near(recent_enemy_alpha(2.0f), 0.0f), "recent enemy fades over two seconds");

    // Separation: two enemies at the same spot are moved apart, both inside the dial.
    V2 placed[kMaxMarkers];
    const V2 centre{200, 200};
    const float R = 90.0f, margin = 6.0f;
    V2 a = place_marker(centre, centre, 10.0f, placed, 0, R, margin);
    placed[0] = a;
    V2 b = place_marker(centre, centre, 10.0f, placed, 1, R, margin);
    placed[1] = b;
    const float d = std::sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y));
    check(d >= 9.999f, "two markers on the same spot are pushed apart (>= min distance)");
    check(near(std::sqrt((a.x - centre.x) * (a.x - centre.x) + (a.y - centre.y) * (a.y - centre.y)), 0.0f), "first marker stays at the wanted spot");
    check(std::sqrt((b.x - centre.x) * (b.x - centre.x) + (b.y - centre.y) * (b.y - centre.y)) <= R - margin + 0.01f, "pushed marker stays inside the dial");
    // A full stack of eight never puts two markers on top of each other.
    int n = 0;
    bool ok = true;
    for (int i = 0; i < 8; ++i) {
        const V2 p = place_marker(centre, centre, 10.0f, placed, n, R, margin);
        for (int j = 0; j < n; ++j) {
            const float dd = std::sqrt((p.x - placed[j].x) * (p.x - placed[j].x) + (p.y - placed[j].y) * (p.y - placed[j].y));
            if (dd < 9.9f) ok = false;
        }
        if (std::sqrt((p.x - centre.x) * (p.x - centre.x) + (p.y - centre.y) * (p.y - centre.y)) > R - margin + 0.01f) ok = false;
        placed[n++] = p;
    }
    check(ok, "eight stacked markers are all separated and inside the dial");
}

static void test_storm_clip() {
    std::printf("Storm clip:\n");
    const CircleView inside = circle_in_view({0, 0}, 40.0f, 100.0f, 100.0f);
    check(inside.intersects && inside.fully_inside, "storm circle inside the view");
    const CircleView partial = circle_in_view({120, 0}, 40.0f, 100.0f, 100.0f);
    check(partial.intersects && !partial.fully_inside, "storm circle crossing the view edge intersects, not fully inside");
    const CircleView edge = circle_in_view({140, 0}, 40.0f, 100.0f, 100.0f);
    check(edge.intersects, "storm circle touching the edge at one point intersects");
    const CircleView outside = circle_in_view({141, 0}, 40.0f, 100.0f, 100.0f);
    check(!outside.intersects && !outside.fully_inside, "storm circle entirely outside the view is culled");
    const CircleView huge = circle_in_view({0, 0}, 500.0f, 100.0f, 100.0f);
    check(huge.intersects && !huge.fully_inside, "huge storm circle covers the whole view (clipped)");
    check(!circle_in_view({0, 0}, 0.0f, 100, 100).intersects, "zero radius: nothing to draw");
}

static void test_topview() {
    std::printf("Cached top view:\n");
    TopView tv;
    check(!build_topview(nullptr, 0, nullptr, 0, 64, tv) && !tv.valid(), "no geometry: no raster");
    // Synthetic map: 10 m x 10 m (1000 x 1000 cm) floor at y = 0 (two triangles) and a vertical
    // wall triangle along x = 500 cm. Ground floor is the lowest floor.
    const TopVertex verts[] = {
        {0, 0, 0}, {1000, 0, 0}, {1000, 0, 1000}, {0, 0, 1000},   // floor corners
        {0, 0, 0}, {1000, 0, 0},                                   // unused, keep indices explicit
        {500, 0, 0}, {500, 300, 0}, {500, 300, 1000}, {500, 0, 1000},   // wall (vertical)
    };
    const std::uint32_t floor_idx[] = {0, 1, 2, 0, 2, 3};
    check(build_topview(verts, 4, floor_idx, 6, 64, tv) && tv.valid(), "floor-only map builds a raster");
    check(tv.w == 64 && tv.h == 64, "64 cells across the longer side");
    check(tv.pixels.size() == 64u * 64u, "one pixel per cell");
    check(near(tv.origin_x, 0.0f) && near(tv.origin_z, 0.0f), "origin is the map minimum corner");
    check(near(tv.span_x, 1000.0f, 25.0f) && near(tv.span_z, 1000.0f, 25.0f), "span covers the map");
    check(near(tv.cell_cm, 1000.0f / 64.0f, 0.01f), "cell size is span / cells");
    bool all_floor = true;
    for (const RGBA& p : tv.pixels)
        if (!(p.a == 205 && p.g == p.r + 2 && p.r == p.b + 8)) all_floor = false;
    check(all_floor, "every floor cell is painted with the olive floor colour");
    const RGBA corner = tv.pixels[0];
    check(corner.a == 205, "corner cell is opaque floor");

    // Two floors: a roof at y = 500 over the whole map must not hide the y = 0 street under it.
    const TopVertex two_floors[] = {
        {0, 0, 0}, {1000, 0, 0}, {1000, 0, 1000}, {0, 0, 1000},       // ground y = 0
        {0, 500, 0}, {1000, 500, 0}, {1000, 500, 1000}, {0, 500, 1000}  // roof y = 500
    };
    const std::uint32_t two_idx[] = {0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7};
    TopView tv2;
    check(build_topview(two_floors, 8, two_idx, 12, 32, tv2) && tv2.w == 32 && tv2.h == 32, "roof map builds at 32 cells");
    bool lowest = true;
    for (const RGBA& p : tv2.pixels)
        if (p.a != 205) lowest = false;
    check(lowest, "the lowest floor wins over the roof above it");
    // The y = 0 floor colour equals the single-floor map's floor colour (not the roof shade).
    check(tv2.pixels[0].r == corner.r, "same height range gives the same floor shade");

    // Wall-only map: vertical triangle paints wall edges, no floor -> dark wall colour.
    const TopVertex wall_only[] = {
        {0, 0, 0}, {0, 500, 0}, {0, 500, 1000}, {0, 0, 1000}
    };
    const std::uint32_t wall_idx[] = {0, 1, 2, 0, 2, 3};
    TopView tv3;
    check(build_topview(wall_only, 4, wall_idx, 6, 32, tv3) && tv3.valid(), "wall-only map builds a raster");
    bool wall_present = false, floor_present = false;
    for (const RGBA& p : tv3.pixels) {
        if (p.a == 235 && p.r == 26 && p.g == 30 && p.b == 24) wall_present = true;
        if (p.a == 205) floor_present = true;
    }
    check(wall_present && !floor_present, "wall edges are painted and no floor is invented");

    // Floor plus wall: wall wins at the wall's cells with the wall tint, floor elsewhere.
    const TopVertex both[] = {
        {0, 0, 0}, {1000, 0, 0}, {1000, 0, 1000}, {0, 0, 1000},
        {500, 0, 0}, {500, 300, 0}, {500, 300, 1000}, {500, 0, 1000}
    };
    const std::uint32_t both_idx[] = {0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7};
    TopView tv4;
    check(build_topview(both, 8, both_idx, 12, 64, tv4) && tv4.valid(), "floor and wall build together");
    bool wall_tint = false;
    for (const RGBA& p : tv4.pixels)
        if (p.a == 245) wall_tint = true;
    check(wall_tint, "a wall over a floor cell has the wall tint and is opaque");
    // Cell cap: a small max_cells gives a small grid, and the cap is clamped to kMaxCells.
    TopView small;
    check(build_topview(verts, 4, floor_idx, 6, 8, small) && small.w == kMinCells && small.h == kMinCells, "cells clamp to the minimum of 16");
    TopView big;
    check(build_topview(verts, 4, floor_idx, 6, 4096, big) && big.w == kMaxCells && big.h == kMaxCells, "cells clamp to the maximum of 512");
}

int main() {
    std::printf("Frontborne minimap self-test\n\n");
    test_range();
    std::printf("\n");
    test_mapping();
    std::printf("\n");
    test_clamp();
    std::printf("\n");
    test_markers();
    std::printf("\n");
    test_storm_clip();
    std::printf("\n");
    test_topview();
    std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
