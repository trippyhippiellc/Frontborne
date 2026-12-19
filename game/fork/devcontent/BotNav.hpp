// Frontborne bot navigation helper (patches 1940-1969): a small waypoint graph per map, built
// once when the map is loaded, that the server bots plan routes on.
//
// The map archive has no waypoint list of its own, so the nodes come from the map data the server
// already has: every spawn point, the objectives (bomb sites) and named places/zones when a map
// has them, the map centre, and a grid over the map bounds. Two nodes get a link when the straight
// segment between them is clear for a soldier's hull on the collision mesh at walk height, with
// floor all the way along it: a level walk, a ramp or a step (stairs). A link down an edge is a
// one-way drop. No link goes up a ladder, so bots route around ladders instead of climbing them.
//
// Everything lives in fixed arrays: building happens once on the map's worker thread, planning
// uses stack scratch and the path is a fixed array inside the bot's brain. No allocation per plan
// or per tick. Planning is A* over at most kMaxNodes nodes, then a greedy string-pull keeps only
// the waypoints that are needed. A target in plain sight gets a straight route of one point.
#pragma once

#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/Movement.hpp"

#include <cmath>

namespace lsf::botnav {

using eng::Vec3;

inline constexpr int kMaxNodes = 4096;
inline constexpr int kMaxLinks = 32768;
inline constexpr int kMaxLinksPerNode = 12;
inline constexpr int kMaxPath = 64;

// Replan at most this often unless the target changes or the bot is stuck.
inline constexpr float kReplanSeconds = 0.75f;
// Stuck: moved less than kStuckMoveCm in kStuckSeconds while walking.
inline constexpr float kStuckMoveCm = 35.0f;
inline constexpr float kStuckSeconds = 1.5f;
inline constexpr float kNudgeSeconds = 0.45f;

// Node kinds (bits).
inline constexpr u8 kNodeSpawn = 1;
inline constexpr u8 kNodeObjective = 2;
inline constexpr u8 kNodeCenter = 4;
inline constexpr u8 kNodeGrid = 8;
inline constexpr u8 kNodePlace = 16;
inline constexpr u8 kNodeSeedMask = kNodeSpawn | kNodeObjective | kNodeCenter | kNodePlace;

enum class Move : u8 { Walk = 0, Ramp = 1, Step = 2, Drop = 3 };

struct Node {
    Vec3 pos{};
    u16 first = 0;
    u16 count = 0;
    u8 kind = 0;
};

struct Link {
    u16 to = 0;
    u8 move = 0;
    u8 pad = 0;
};

struct Route {
    Vec3 pts[kMaxPath]{};
    u8 kind[kMaxPath]{};   // Move into the waypoint: Walk/Ramp/Step, or Drop (a fall)
    int count = 0;
    int at = 0;
    bool straight = false;
    Vec3 goal{};
    bool has_goal = false;
    void clear() { count = 0, at = 0, straight = false, has_goal = false; }
    bool active() const { return at < count; }
};

// The corridor a soldier's hull sweeps from one floor point to another: from a step above the
// floor up to a crouching soldier's head. A fence, a wall, a crate or a door too narrow for the
// hull blocks it; a step of 45 cm or less does not.
inline bool corridor_clear(const eng::CollisionMesh& world, const MovementDef& def, const Vec3& a, const Vec3& b) {
    const float low = def.step_height + 1.0f;
    const float high = 108.0f;
    const float half = (high - low) * 0.5f;
    const Vec3 up{0.0f, low + half, 0.0f};
    const Vec3 box{def.hull_half_width + 1.0f, half, def.hull_half_width + 1.0f};
    return !world.trace_box(a + up, b + up, box).hit();
}

// Something to stand on all along the line: a sample every ~40 cm (at most 48 samples), the floor
// within a step of the straight line between the two heights, and walkable (not steep, not
// water/void). This is what keeps a link off the open side of a ramp or the edge of a deck.
inline bool floor_along(const eng::CollisionMesh& world, const MovementDef& def, const Vec3& a, const Vec3& b) {
    const Vec3 d = b - a;
    const float dist = std::sqrt(d.x * d.x + d.z * d.z);
    if (dist < 1.0f && std::fabs(d.y) < 1.0f) return false;
    int samples = int(std::ceil(dist / 40.0f));
    samples = samples < 1 ? 1 : (samples > 48 ? 48 : samples);
    const float slack = def.step_height + 2.0f;
    for (int i = 0; i <= samples; ++i) {
        const Vec3 p = a + d * (float(i) / float(samples));
        const eng::TraceResult t = world.trace_ray(p + Vec3{0.0f, def.step_height + 4.0f, 0.0f}, p - Vec3{0.0f, def.step_height + 16.0f, 0.0f});
        if (t.fraction >= 1.0f) return false;
        if (t.normal.y < def.max_slope_normal_y) return false;
        if (std::fabs(t.end.y - p.y) > slack) return false;
    }
    return true;
}

// Can a soldier walk from a to b along the ground? The line is followed in short steps (2.5 m
// at most): at each one the floor near the line is found (terrain rolls, ramps climb), the rise
// from the last floor point is a step or less, and the hull corridor between the two points is
// clear with floor under all of it. A wall, a fence, a crate, a gap or the open side of a ramp or
// deck refuses the link; uneven ground and a staircase pass.
inline bool walk_line(const eng::CollisionMesh& world, const MovementDef& def, const Vec3& a, const Vec3& b) {
    const Vec3 d = b - a;
    const float dist = std::sqrt(d.x * d.x + d.z * d.z);
    if (dist < 1.0f && std::fabs(d.y) < 1.0f) return false;
    if (std::fabs(d.y) > 320.0f) return false;   // a ramp climb, never a cliff
    int n = int(std::ceil(dist / 250.0f));
    n = n < 1 ? 1 : (n > 48 ? 48 : n);
    const float top = std::max(a.y, b.y) + 150.0f, bot = std::min(a.y, b.y) - 150.0f;
    Vec3 prev = a;
    for (int i = 1; i <= n; ++i) {
        const float t = float(i) / float(n);
        const float px = a.x + d.x * t, pz = a.z + d.z * t, line_y = a.y + d.y * t;
        const eng::TraceResult tr = world.trace_ray({px, top, pz}, {px, bot, pz});
        if (tr.fraction >= 1.0f || tr.normal.y < def.max_slope_normal_y) return false;
        if (std::fabs(tr.end.y - line_y) > 150.0f) return false;
        const Vec3 q{px, tr.end.y, pz};
        if (i == n && std::fabs(q.y - b.y) > 70.0f) return false;
        if (std::fabs(q.y - prev.y) > def.step_height + 2.0f) return false;
        if (!corridor_clear(world, def, prev, q)) return false;
        if (!floor_along(world, def, prev, q)) return false;
        prev = q;
    }
    return true;
}

inline bool straight_walkable(const eng::CollisionMesh& world, const MovementDef& def, const Vec3& a, const Vec3& b) {
    return walk_line(world, def, a, b);
}

// Every walkable floor in one column, top first (at most `max_out`): a roof, a deck or a ramp
// above the street, the street itself -- each where a standing soldier's hull fits.
inline int probe_floors(const eng::CollisionMesh& world, const MovementDef& def, const eng::Aabb& bounds, float x, float z, Vec3* out, int max_out) {
    const float top = bounds.max.y + 50.0f, bottom = bounds.min.y - 50.0f;
    float from = top;
    const Vec3 half = hull_half_extents(def, false);
    int count = 0;
    for (int k = 0; k < 6 && from > bottom && count < max_out; ++k) {
        const eng::TraceResult t = world.trace_ray({x, from, z}, {x, bottom, z});
        if (t.fraction >= 1.0f) break;
        from = t.end.y - 1.0f;
        if (t.normal.y < def.max_slope_normal_y) continue;
        const Vec3 feet{x, t.end.y, z};
        const float ny = t.normal.y > 0.2f ? t.normal.y : 0.2f;
        const float rise = def.hull_half_width * 1.42f * std::sqrt(ny < 1.0f ? 1.0f - ny * ny : 0.0f) / ny;
        if (world.box_overlaps(hull_center(def, feet + Vec3{0.0f, 2.0f + rise, 0.0f}, false), half)) continue;
        out[count++] = feet;
    }
    return count;
}

class Graph {
public:
    Graph() { clear(); }

    void clear() {
        n_nodes_ = 0, n_links_ = 0, cell_ = 600.0f, built_ = false;
        bounds_ = eng::Aabb{};
        stats_ = Stats{};
    }
    bool empty() const { return n_nodes_ == 0; }
    bool built() const { return built_; }
    int size() const { return int(n_nodes_); }
    int links() const { return int(n_links_); }
    float cell() const { return cell_; }
    const Node& node(int i) const { return nodes_[i < 0 ? 0 : (i >= int(n_nodes_) ? int(n_nodes_) - 1 : i)]; }
    const Link& link(int i) const { return links_[i]; }
    const eng::Aabb& bounds() const { return bounds_; }
    u8 kind(int i) const { return i >= 0 && i < int(n_nodes_) ? nodes_[i].kind : u8(0); }

    struct Stats {
        int nodes = 0;
        int links = 0;
        int seeds = 0;
        double build_ms = 0.0;
    };
    const Stats& stats() const { return stats_; }

    bool inside_bounds(const Vec3& p, float inset = 0.0f) const {
        return p.x >= bounds_.min.x + inset && p.x <= bounds_.max.x - inset && p.z >= bounds_.min.z + inset && p.z <= bounds_.max.z - inset;
    }

    // Build the graph from map data. `seeds` are spawn points, objectives and places; `seed_kind`
    // is their node kind (kNodeSpawn, kNodeObjective, kNodePlace); a map centre row is added here.
    // `samples` is the total the caller passes (at most 256; only the first are used).
    void build(const eng::CollisionMesh& world, const MovementDef& def, const eng::Aabb& bounds, const Vec3* seeds, const u8* seed_kind, int samples) {
        clear();
        bounds_ = bounds;
        if (world.empty() || !bounds.valid()) return;
        const Vec3 size = bounds.max - bounds.min;
        if (size.x < 100.0f || size.z < 100.0f) return;
        const float area = size.x * size.z;

        // Ground level of the map: the mean spawn height (a hint for the centre node, so the
        // centre sits on the street and not on a roof above it).
        float ground_y = 0.0f;
        {
            float sum = 0.0f;
            int n = 0;
            const int ns = samples < 0 ? 0 : (samples > 256 ? 256 : samples);
            for (int i = 0; i < ns; ++i)
                if (seed_kind && seed_kind[i] == kNodeSpawn) sum += seeds[i].y, ++n;
            if (n > 0) ground_y = sum / float(n);
        }

        // ── Nodes: seeds first, then a grid over the bounds ────────────────────────────────
        const int max_seed_nodes = 128;
        auto add_node = [&](const Vec3& at, u8 kind, float dedup) -> int {
            if (n_nodes_ >= u16(kMaxNodes)) return -1;
            for (int i = 0; i < int(n_nodes_); ++i) {
                const Vec3 d = nodes_[i].pos - at;
                if (d.x * d.x + d.z * d.z <= dedup * dedup && std::fabs(d.y - at.y) <= 180.0f) return -1;
            }
            // Grid nodes below the map's ground level (a canal bed, a pit) are left out: a bot
            // routes across the bridges, not down into the water.
            Node n;
            n.pos = at;
            n.kind = kind;
            nodes_[u16(n_nodes_)] = n;
            return int(n_nodes_++);
        };
        // A seed (spawn, objective, place): the floor in its column nearest the height it names.
        auto try_add = [&](const Vec3& hint, u8 kind, float dedup, bool pick_nearest) -> int {
            if (n_nodes_ >= u16(kMaxNodes) || !inside_bounds(hint, 60.0f)) return -1;
            Vec3 floors[4];
            const int nf = probe_floors(world, def, bounds_, hint.x, hint.z, floors, 4);
            if (nf == 0) return -1;
            int at = 0;
            if (pick_nearest) {
                float best = 1e30f;
                at = -1;
                if (kind & kNodeCenter) {
                    // Centre of the map: the lowest floor that is not in a pit or canal below
                    // the map's ground level.
                    for (int k = 0; k < nf; ++k)
                        if (floors[k].y >= ground_y - 150.0f && floors[k].y < best) best = floors[k].y, at = k;
                } else {
                    for (int k = 0; k < nf; ++k) {
                        const float d = std::fabs(floors[k].y - hint.y);
                        if (d <= best + 1.0f) best = d, at = k;   // lowest floor wins a near tie
                    }
                }
                if (at < 0) return -1;
            }
            if (!inside_bounds(floors[at], 60.0f)) return -1;
            if ((kind & (kNodeSpawn | kNodeObjective | kNodePlace)) && std::fabs(floors[at].y - hint.y) > 300.0f) return -1;
            return add_node(floors[at], kind, dedup);
        };
        // Map centre on the ground level, and a few points a step around it when the exact spot
        // is a wall or a prop.
        const Vec3 mid{(bounds.min.x + bounds.max.x) * 0.5f, ground_y, (bounds.min.z + bounds.max.z) * 0.5f};
        const float centre_probe = std::min(size.x, size.z) * 0.06f;
        for (int dz = -1; dz <= 1; ++dz)
            for (int dx = -1; dx <= 1; ++dx) {
                const Vec3 h{mid.x + float(dx) * centre_probe * 0.6f, ground_y, mid.z + float(dz) * centre_probe * 0.6f};
                if (dx == 0 && dz == 0) (void)try_add(mid, kNodeCenter, 1.0f, true);
                else (void)try_add(h, kNodeCenter, 1.0f, true);
            }
        int seed_added = 0;
        const int n_seeds = samples < 0 ? 0 : (samples > 256 ? 256 : samples);
        for (int s = 0; s < n_seeds && seed_added < max_seed_nodes; ++s) {
            // Spawn hints carry their own floor height on real maps; the probe uses it to pick the
            // right storey. Seeds from a script are often a little above the ground.
            const Vec3 hint{seeds[s].x, seeds[s].y, seeds[s].z};
            u8 kind = seed_kind ? seed_kind[s] : u8(kNodeSpawn);
            if (try_add(hint, kind, 300.0f, true) >= 0) ++seed_added;
        }
        // Grid: every walkable floor in a column (street, deck, ramp, roof), enough cells to fill
        // the remaining budget. Two nodes in a column cost two, so the grid is a little coarser.
        const int want_grid = kMaxNodes - int(n_nodes_) - 30;
        const int budget = want_grid > 24 ? want_grid : 24;
        cell_ = std::sqrt(area / float(budget) * 1.35f);
        if (cell_ < 500.0f) cell_ = 500.0f;
        const int cols = int(std::ceil(size.x / cell_)), rows = int(std::ceil(size.z / cell_));
        for (int r = 0; r < rows; ++r)
            for (int c = 0; c < cols && n_nodes_ < u16(kMaxNodes); ++c) {
                const Vec3 hint{bounds.min.x + (float(c) + 0.5f) * cell_, 0.0f, bounds.min.z + (float(r) + 0.5f) * cell_};
                if (!inside_bounds(hint, 60.0f)) continue;
                Vec3 floors[4];
                const int nf = probe_floors(world, def, bounds_, hint.x, hint.z, floors, 4);
                for (int k = 0; k < nf && n_nodes_ < u16(kMaxNodes); ++k)
                    if (inside_bounds(floors[k], 60.0f)) (void)add_node(floors[k], kNodeGrid, cell_ * 0.45f);
            }

        // ── Links: straight segments clear at walk height (walk, ramp, step), plus drops ────
        const float reach = cell_ * 1.55f;
        const float reach_sq = reach * reach;
        u16 degree[kMaxNodes]{};
        for (int i = 0; i < int(n_nodes_); ++i)
            for (int j = i + 1; j < int(n_nodes_); ++j) {
                if (n_links_ + 2 > u16(kMaxLinks)) break;
                const Vec3& a = nodes_[i].pos;
                const Vec3& b = nodes_[j].pos;
                const float dx = b.x - a.x, dz = b.z - a.z;
                const float dsq = dx * dx + dz * dz;
                if (dsq > reach_sq || dsq < 1.0f) continue;
                const float dy = b.y - a.y, ady = std::fabs(dy);
                if (ady > 400.0f) continue;
                bool ok = false;
                u8 move = u8(Move::Walk);
                if (ady <= 320.0f && straight_walkable(world, def, a, b)) {
                    ok = true;
                    move = u8(ady <= def.step_height ? Move::Step : Move::Ramp);
                    if (ady <= 8.0f) move = u8(Move::Walk);
                } else if (ady > def.step_height && ady <= 400.0f && (dy < 0.0f)) {
                    // One-way drop: over the edge from the higher point, landing on the lower one.
                    const Vec3 over{b.x, a.y, b.z};
                    if (corridor_clear(world, def, a, over)) {
                        const eng::TraceResult fall = world.trace_ray(over + Vec3{0.0f, 10.0f, 0.0f}, b - Vec3{0.0f, 10.0f, 0.0f});
                        if (fall.fraction < 1.0f && std::fabs(fall.end.y - b.y) <= 14.0f) {
                            ok = true;
                            move = u8(Move::Drop);
                        }
                    }
                } else if (ady > def.step_height && ady <= 70.0f && dy > 0.0f) {
                    // A low ledge up: walkable with a jump (the graph keeps wall links out because
                    // the corridor above the ledge is open and there is floor on the lip).
                    if (straight_walkable(world, def, a, b)) {
                        ok = true;
                        move = u8(Move::Step);
                    }
                }
                if (!ok) continue;
                if (degree[i] >= kMaxLinksPerNode || degree[j] >= kMaxLinksPerNode) continue;
                owner_[n_links_] = u16(i);
                links_[n_links_++] = Link{u16(j), move, 0};
                ++degree[i];
                if (move != u8(Move::Drop)) {
                    // A drop is one way: a soldier can step off a deck, not climb back onto it.
                    owner_[n_links_] = u16(j);
                    links_[n_links_++] = Link{u16(i), move, 0};
                    ++degree[j];
                }
            }
        reorder_links();
        stats_.nodes = int(n_nodes_);
        stats_.links = int(n_links_);
        stats_.seeds = seed_added + 1;
        built_ = true;
    }

    bool straight_route(const eng::CollisionMesh& world, const MovementDef& def, const Vec3& a, const Vec3& b) const {
        return straight_walkable(world, def, a, b);
    }

    // Nearest node to a point, with a height window: the cell under the feet, not the storey above
    // or below. -1 when nothing is within `radius` and `max_dy`.
    int nearest(const Vec3& at, float radius = 1.0e9f, float max_dy = 260.0f) const {
        int best = -1;
        float best_score = 1e30f;
        const float r2 = radius * radius;
        for (int i = 0; i < int(n_nodes_); ++i) {
            const Vec3& p = nodes_[i].pos;
            if (std::fabs(at.y - p.y) > max_dy) continue;
            const float dx = p.x - at.x, dz = p.z - at.z;
            const float d2 = dx * dx + dz * dz;
            if (d2 > r2) continue;
            const float dy = at.y - p.y;
            const float score = d2 + dy * dy * 4.0f;
            if (score < best_score) best_score = score, best = i;
        }
        return best;
    }

    // Nearest node a soldier can walk to in a straight line from `at` (a node on the far side of
    // a wall is not the node underfoot); falls back to the nearest when every line is blocked.
    int nearest_walkable(const eng::CollisionMesh& world, const MovementDef& def, const Vec3& at, float radius, float max_dy) const {
        int best_any = -1;
        float best_any_d = 1e30f;
        int best = -1;
        float best_d = 1e30f;
        const float r2 = radius * radius;
        for (int i = 0; i < int(n_nodes_); ++i) {
            const Vec3& p = nodes_[i].pos;
            if (std::fabs(at.y - p.y) > max_dy) continue;
            const float dx = p.x - at.x, dz = p.z - at.z;
            const float d2 = dx * dx + dz * dz;
            if (d2 < best_any_d) best_any_d = d2, best_any = i;
            if (d2 < 60.0f * 60.0f && std::fabs(at.y - p.y) <= 80.0f) return i;   // standing on it
            if (d2 > r2 || d2 >= best_d) continue;
            if (!walk_line(world, def, at, p)) continue;
            best_d = d2, best = i;
        }
        return best >= 0 ? best : best_any;
    }

    // Plan a route from `from` feet to `to` feet. Straight when the hull can walk the line (a bot
    // with line of sight to its target steers straight, no waypoint detours); else A* over the
    // graph and a greedy string-pull. No allocation: stack scratch only.
    bool plan(const eng::CollisionMesh& world, const MovementDef& def, const Vec3& from, const Vec3& to, Route& out) const {
        out.clear();
        if (n_nodes_ == 0) return false;
        const float start_radius = cell_ > 1500.0f ? cell_ * 1.2f : 1500.0f;
        const float goal_radius = cell_ > 1500.0f ? cell_ * 1.3f : 1500.0f;
        if (straight_walkable(world, def, from, to)) {
            out.pts[0] = to;
            out.count = 1;
            out.at = 0;
            out.straight = true;
            out.goal = to;
            out.has_goal = true;
            return true;
        }
        const int a = nearest_walkable(world, def, from, start_radius, 280.0f);
        const int b = nearest_walkable(world, def, to, goal_radius, 320.0f);
        if (a < 0 || b < 0) return false;
        if (a == b) {
            // Same node: the straight line was blocked above (a wall between), so there is no clear
            // route from here to there; let the caller fall back or pick another goal.
            return false;
        }
        int idx[kMaxNodes];
        int path_len = 0;
        if (!astar(a, b, idx, path_len)) return false;

        // Greedy string-pull: keep only waypoints where the straight line is no longer clear.
        // The pull starts from where the bot stands: the furthest path node it can walk to in a
        // straight line is the first waypoint, so it never turns back to fetch a node behind it.
        int anchor = 0;
        int emitted = 0;
        for (int j = path_len - 1; j >= 1; --j)
            if (walk_line(world, def, from, nodes_[idx[j]].pos)) {
                anchor = j;
                break;
            }
        if (anchor > 0) {
            out.kind[emitted] = u8(Move::Walk);
            out.pts[emitted++] = nodes_[idx[anchor]].pos;
        } else {
            const Vec3& p0 = nodes_[idx[0]].pos;
            const float dx = p0.x - from.x, dz = p0.z - from.z;
            if (dx * dx + dz * dz > 40.0f * 40.0f && emitted < kMaxPath - 2) out.kind[emitted] = u8(Move::Walk), out.pts[emitted++] = p0;
        }
        while (anchor < path_len - 1 && emitted < kMaxPath - 2) {
            int next = path_len - 1;
            while (next > anchor + 1) {
                const Vec3& pa = nodes_[idx[anchor]].pos;
                const Vec3& pb = nodes_[idx[next]].pos;
                if (walk_line(world, def, pa, pb)) break;
                --next;
            }
            // The link into `next` is a drop only when it is taken as it is (a string-pull over
            // several links is a walk, checked by walk_line above).
            out.kind[emitted] = (next == anchor + 1) ? u8(link_move(idx[anchor], idx[next])) : u8(Move::Walk);
            out.pts[emitted++] = nodes_[idx[next]].pos;
            anchor = next;
        }
        if (emitted == 0) {
            out.kind[emitted] = u8(link_move(idx[path_len - 2], idx[path_len - 1]));
            out.pts[emitted++] = nodes_[idx[path_len - 1]].pos;
        }
        // Final approach: the last node to the target itself, when they are close on the same floor.
        const Vec3 lastp = out.pts[emitted - 1];
        const float fx = to.x - lastp.x, fz = to.z - lastp.z;
        if (std::fabs(to.y - lastp.y) <= 120.0f && fx * fx + fz * fz > 10.0f * 10.0f) {
            Vec3 final_to = to;
            if (!inside_bounds(final_to, 60.0f)) final_to = lastp;
            if (emitted < kMaxPath) out.kind[emitted] = u8(Move::Walk), out.pts[emitted++] = final_to;
        }
        out.count = emitted;
        out.at = 0;
        out.goal = to;
        out.has_goal = true;
        return out.count > 0;
    }

    // Local steering along a route: fills `forward` and `side` (relative to the view yaw) and
    // returns the heading in degrees. Advances the route when the feet are on a waypoint. A hull
    // that is blocked ahead (a corner, a crate edge, a player's cover) slides sideways to the
    // first free bearing, and a bot outside the map border is turned back in.
    Vec3 steer(Route& route, const eng::CollisionMesh& world, const MovementDef& def, const MoveState& me, bool& arrived) const {
        arrived = false;
        if (!route.active()) {
            arrived = true;
            return Vec3{0.0f, 0.0f, 0.0f};
        }
        Route& r = route;
        const Vec3 feet = me.origin;
        // Arrived at the current waypoint? (XZ within 90 cm, height within a storey-ish window.)
        for (int guard = 0; guard < 3 && r.at < r.count; ++guard) {
            const Vec3& w = r.pts[r.at];
            const float dx = w.x - feet.x, dz = w.z - feet.z;
            const float within = r.at == r.count - 1 ? 45.0f : 90.0f;
            if (dx * dx + dz * dz <= within * within && std::fabs(w.y - feet.y) <= 160.0f) {
                // Do not cut the corner to the next waypoint: a doorway jamb is right beside a turn.
                // Advance early only when the straight line to the next waypoint is already clear.
                if (r.at + 1 < r.count && dx * dx + dz * dz > 30.0f * 30.0f &&
                    !walk_line(world, def, feet, r.pts[r.at + 1])) {
                    break;
                }
                ++r.at;
            } else {
                break;
            }
        }
        if (!r.active()) {
            arrived = true;
            return Vec3{0.0f, 0.0f, 0.0f};
        }
        const Vec3& w = r.pts[r.at];
        Vec3 to{w.x - feet.x, 0.0f, w.z - feet.z};
        const float dist = std::sqrt(to.x * to.x + to.z * to.z);
        if (dist < 1.0f) {
            ++r.at;
            return Vec3{0.0f, 0.0f, 0.0f};
        }
        to = to * (1.0f / dist);
        // Map border: turn the heading back inside before it walks off the edge.
        if (!inside_bounds(feet, 120.0f) && inside_bounds(feet, 0.0f)) {
            const Vec3 c{(bounds_.min.x + bounds_.max.x) * 0.5f - feet.x, 0.0f, (bounds_.min.z + bounds_.max.z) * 0.5f - feet.z};
            const float cl = std::sqrt(c.x * c.x + c.z * c.z);
            if (cl > 1.0f) to = to + Vec3{c.x / cl, 0.0f, c.z / cl};
            const float tl = std::sqrt(to.x * to.x + to.z * to.z);
            if (tl > 1.0f) to = to * (1.0f / tl);
        }
        // Obstacle avoidance: probe the hull ahead; if blocked, pick the first clear bearing
        // (left first, then right) so a bot scrapes round a corner instead of pressing into it.
        const float probe = dist < 160.0f ? dist : 160.0f;
        const float low = def.step_height + 1.0f, high = 108.0f;
        const Vec3 box{def.hull_half_width + 1.0f, (high - low) * 0.5f, def.hull_half_width + 1.0f};
        const Vec3 up{0.0f, low + (high - low) * 0.5f, 0.0f};
        Vec3 dir = to;
        auto blocked_along = [&](const Vec3& d, float len) {
            const eng::TraceResult tr = world.trace_box(feet + up, feet + d * len + up, box);
            if (!tr.hit()) return false;
            // A walkable slope (a hill, a ramp) is not an obstacle: the box kept level clips into
            // rising ground, and turning the bot sideways for that would stop it on every hill.
            return tr.normal.y < def.max_slope_normal_y;
        };
        if (probe > 20.0f && blocked_along(dir, probe)) {
            const float base = eng::forward_to_yaw(dir);
            bool found = false;
            for (int step = 1; step <= 3 && !found; ++step) {
                for (int sgn = 1; sgn >= -1 && !found; sgn -= 2) {
                    const float yaw = base + sgn * (step * 35.0f);
                    const Vec3 d = eng::angles_to_forward(yaw, 0.0f);
                    if (!blocked_along(d, probe)) {
                        dir = d;
                        found = true;
                    }
                }
            }
            if (!found) dir = Vec3{-to.x, 0.0f, -to.z};   // boxed in: back away and let the replan run
        }
        return dir;
    }

private:
    u8 link_move(int from, int to) const {
        const Node& n = nodes_[from];
        for (u32 l = n.first; l < u32(n.first) + n.count; ++l)
            if (int(links_[l].to) == to) return links_[l].move;
        return u8(Move::Walk);
    }

    bool astar(int a, int b, int* out, int& out_len) const {
        float g[kMaxNodes];
        int came[kMaxNodes];
        int heap[kMaxNodes];
        int heap_pos[kMaxNodes];
        u8 closed[kMaxNodes];
        for (int i = 0; i < int(n_nodes_); ++i) {
            g[i] = 1.0e30f;
            came[i] = -1;
            heap_pos[i] = -1;
            closed[i] = 0;
        }
        const Vec3 goal = nodes_[b].pos;
        int heap_n = 0;
        auto less = [&](int x, int y) {
            const Vec3& px = nodes_[x].pos;
            const Vec3& py = nodes_[y].pos;
            const float fx = g[x] + eng::length(goal - px);
            const float fy = g[y] + eng::length(goal - py);
            return fx < fy;
        };
        auto swap_pos = [&](int i, int j) {
            const int t = heap[i];
            heap[i] = heap[j];
            heap[j] = t;
            heap_pos[heap[i]] = i;
            heap_pos[heap[j]] = j;
        };
        auto up = [&](int i) {
            while (i > 0) {
                const int p = (i - 1) / 2;
                if (!less(heap[i], heap[p])) break;
                swap_pos(i, p);
                i = p;
            }
        };
        auto down = [&](int i) {
            for (;;) {
                const int l = i * 2 + 1, r = l + 1;
                int m = i;
                if (l < heap_n && less(heap[l], heap[m])) m = l;
                if (r < heap_n && less(heap[r], heap[m])) m = r;
                if (m == i) break;
                swap_pos(i, m);
                i = m;
            }
        };
        g[a] = 0.0f;
        heap[heap_n] = a;
        heap_pos[a] = heap_n;
        ++heap_n;
        while (heap_n > 0) {
            const int i = heap[0];
            --heap_n;
            if (heap_n > 0) {
                heap[0] = heap[heap_n];
                heap_pos[heap[0]] = 0;
                down(0);
            }
            heap_pos[i] = -1;
            if (i == b) break;
            if (closed[i]) continue;
            closed[i] = 1;
            const Node& n = nodes_[i];
            for (u32 l = n.first; l < u32(n.first) + n.count; ++l) {
                const Link& lk = links_[l];
                const int j = int(lk.to);
                if (closed[j]) continue;
                const Node& m = nodes_[j];
                float step = eng::length(m.pos - n.pos);
                if (lk.move == u8(Move::Drop)) step += 80.0f;
                if (lk.move == u8(Move::Step) && std::fabs(m.pos.y - n.pos.y) > 60.0f) step += 100.0f;
                if (!inside_bounds(Vec3{m.pos.x, m.pos.y, m.pos.z}, 40.0f)) step += 400.0f;
                const float c = g[i] + step;
                if (c < g[j]) {
                    g[j] = c;
                    came[j] = i;
                    if (heap_pos[j] < 0) {
                        heap[heap_n] = j;
                        heap_pos[j] = heap_n;
                        ++heap_n;
                        up(heap_n - 1);
                    } else {
                        up(heap_pos[j]);
                    }
                }
            }
        }
        if (came[b] < 0 && b != a) return false;
        out_len = 0;
        for (int i = b; i >= 0 && out_len < kMaxNodes; i = came[i]) {
            out[out_len++] = i;
            if (i == a) break;
        }
        if (out_len == 0 || out[out_len - 1] != a) return false;
        for (int i = 0; i < out_len / 2; ++i) {
            const int t = out[i];
            out[i] = out[out_len - 1 - i];
            out[out_len - 1 - i] = t;
        }
        return true;
    }

    // Links were appended interleaved (i->j then j->i); gather each node's own links together so
    // nodes_[i].first/.count index one contiguous range.
    void reorder_links() {
        Link sorted[kMaxLinks];
        u16 first[kMaxNodes];
        u16 count[kMaxNodes]{};
        for (int l = 0; l < int(n_links_); ++l) ++count[owner_[l]];
        u16 at = 0;
        for (int i = 0; i < int(n_nodes_); ++i) {
            first[i] = at;
            at = u16(at + count[i]);
            count[i] = 0;
        }
        for (int l = 0; l < int(n_links_); ++l) {
            const u16 o = owner_[l];
            const u16 pos = u16(first[o] + count[o]++);
            sorted[pos] = links_[l];
        }
        for (int l = 0; l < int(n_links_); ++l) links_[l] = sorted[l];
        for (int i = 0; i < int(n_nodes_); ++i) {
            nodes_[i].first = first[i];
            nodes_[i].count = count[i];
        }
    }

    Node nodes_[kMaxNodes]{};
    Link links_[kMaxLinks]{};
    u16 owner_[kMaxLinks]{};
    u16 n_nodes_ = 0;
    u16 n_links_ = 0;
    float cell_ = 600.0f;
    bool built_ = false;
    eng::Aabb bounds_{};
    Stats stats_{};
};

}  // namespace lsf::botnav
