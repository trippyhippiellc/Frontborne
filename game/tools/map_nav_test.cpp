// Headless map navigation test (patches 1940-1969): loads the real generated maps through the
// game's own loader and drives the server's bot navigation helper (Shared/Game/BotNav.hpp) and
// movement code (Shared/Game/Movement.cpp) on the real collision mesh.
//
// Build from a prepared game tree (Linux, g++ 13.3):
//   g++ -std=c++23 -O1 -I Shared -I vendor/SFSDK/include -I vendor -I vendor/stb -o map_nav_test \
//       tools/map_nav_test.cpp Shared/Game/Movement.cpp Shared/Engine/Physics/CollisionMesh.cpp \
//       Shared/SF/{Data,Level,Image,Lma,Model,SoundTables,Tables}.cpp \
//       Shared/Engine/Core/{Log,Strings,Time}.cpp Shared/Engine/Asset/ImageDecode.cpp \
//       vendor/SFSDK/src/data/*.cpp
// Run:
//   ./map_nav_test <data folder> [map id ...]
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/BotNav.hpp"
#include "Game/Movement.hpp"
#include "SF/Data.hpp"
#include "SF/Level.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

using namespace lsf;
using eng::Vec3;
using botnav::Graph;
using botnav::Route;

namespace {

int g_checks = 0, g_failures = 0;
void check(bool ok, const std::string& where, const std::string& what) {
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::printf("  [FAIL] %s: %s\n", where.c_str(), what.c_str());
    }
}

float flat(const Vec3& a, const Vec3& b) {
    const float dx = a.x - b.x, dz = a.z - b.z;
    return std::sqrt(dx * dx + dz * dz);
}

// Does a route segment pass through a wall at walk height? The segment is sampled along its
// ground: at each sample the floor near the line is found, and two chest/head rays between
// consecutive ground points must be clear. A segment with no floor (a one-way drop) is a fall,
// not a walk, and is not a wall hit.
bool segment_hits_wall(const eng::CollisionMesh& mesh, const MovementDef& def, const Vec3& a, const Vec3& b) {
    const Vec3 d = b - a;
    const float dist = std::sqrt(d.x * d.x + d.z * d.z);
    int n = int(std::ceil(dist / 150.0f));
    n = n < 1 ? 1 : (n > 64 ? 64 : n);
    Vec3 prev = a;
    for (int i = 1; i <= n; ++i) {
        const float t = float(i) / float(n);
        const float px = a.x + d.x * t, pz = a.z + d.z * t;
        // Probe around the chord's own height (walk_line allows 150 cm of ground drift), so a roof
        // or beam far above the path cannot be mistaken for the ground the bot walks on.
        const float chord = a.y + d.y * t;
        const eng::TraceResult tr = mesh.trace_ray({px, chord + 150.0f, pz}, {px, chord - 150.0f, pz});
        if (tr.fraction >= 1.0f || tr.normal.y < def.max_slope_normal_y) return false;   // air: a drop
        const Vec3 q{px, tr.end.y, pz};
        if (std::fabs(q.y - prev.y) > 400.0f) return false;   // a cliff/drop
        for (float h : {60.0f, 100.0f}) {
            const Vec3 s{prev.x, prev.y + h, prev.z}, e{q.x, q.y + h, q.z};
            if (mesh.trace_ray(s, e).hit()) return true;
        }
        prev = q;
    }
    return false;
}

struct BotSim {
    MoveState move;
    Route route;
    float yaw = 0.0f;
    double replan_at = 0.0;
    double last_progress = 0.0;
    Vec3 last_pos{};
    double nudge_until = 0.0;
    float nudge_side = 1.0f;
    int nudges = 0;
    int last_at = -1;
    float best_wp_dist = 1e9f;
    double wp_progress_at = 0.0;
    bool force_replan = false;
    Vec3 goal{};
    bool arrived = false;
};

// The server bot's movement loop in miniature: replan at most every kReplanSeconds (or when the
// route runs out), steer with the helper, move with the game's own simulate_move, and when the
// bot makes no ground for kStuckSeconds nudge sideways and pick a new route.
void run_bot(const Graph& graph, const eng::CollisionMesh& mesh, const MovementDef& def, BotSim& bot, Vec3 start, Vec3 goal,
             double limit, float speed, bool& left_bounds) {
    bot.move = MoveState{};
    bot.move.origin = start;
    bot.yaw = 0.0f;
    bot.route.clear();
    bot.replan_at = 0.0;
    bot.last_progress = 0.0;
    bot.last_pos = start;
    bot.nudge_until = 0.0;
    bot.last_at = -1;
    bot.best_wp_dist = 1e9f;
    bot.wp_progress_at = 0.0;
    bot.force_replan = false;
    bot.goal = goal;
    bot.arrived = false;
    const double dt = 1.0 / 30.0;
    const eng::Aabb bounds = mesh.bounds();
    for (double t = 0.0; t < limit && !bot.arrived; t += dt) {
        // Replan only when the route runs out, the goal moves, or the bot is stuck, and never
        // more often than kReplanSeconds (a moved goal may wait for that gap too): a working
        // route is kept, so the bot never turns back to fetch the node it just left.
        const bool goal_changed = !bot.route.has_goal || flat(bot.route.goal, goal) > 60.0f;
        if ((!bot.route.active() || goal_changed || bot.force_replan) && (t >= bot.replan_at || !bot.route.active())) {
            if (!graph.plan(mesh, def, bot.move.origin, goal, bot.route)) bot.route.clear();
            bot.replan_at = t + double(botnav::kReplanSeconds);
            bot.force_replan = false;
        }
        MoveCmd cmd;
        cmd.pitch = 0.0f;
        if (bot.route.active()) {
            bool done = false;
            const Vec3 dir = graph.steer(bot.route, mesh, def, bot.move, done);
            if (done || (dir.x == 0.0f && dir.z == 0.0f && dir.y == 0.0f)) {
                bot.arrived = true;
                break;
            }
            bot.yaw = eng::forward_to_yaw(dir);
            cmd.yaw = bot.yaw;
            cmd.forward = 1.0f;
            cmd.side = 0.0f;
            if (t < bot.nudge_until) {
                cmd.forward = 0.0f;
                cmd.side = bot.nudge_side;
            }
            // Stuck: less than kStuckMoveCm in kStuckSeconds, or no closer to the current
            // waypoint in kStuckSeconds (circling an unreachable node).
            const Vec3& cur_wp = bot.route.pts[bot.route.at];
            const float wp_dist = flat(bot.move.origin, cur_wp);
            if (bot.route.at != bot.last_at || wp_dist < bot.best_wp_dist - botnav::kStuckMoveCm) {
                bot.last_at = bot.route.at;
                bot.best_wp_dist = wp_dist;
                bot.wp_progress_at = t;
            }
            if (flat(bot.move.origin, bot.last_pos) > botnav::kStuckMoveCm) {
                bot.last_pos = bot.move.origin;
                bot.last_progress = t;
            }
            if (t - bot.last_progress > double(botnav::kStuckSeconds) || t - bot.wp_progress_at > double(botnav::kStuckSeconds)) {
                bot.last_progress = t;
                bot.wp_progress_at = t;
                bot.nudge_until = t + double(botnav::kNudgeSeconds);
                bot.nudge_side = (bot.nudges++ & 1) ? -1.0f : 1.0f;
                bot.force_replan = true;
                if (bot.route.at + 1 < bot.route.count) ++bot.route.at;
            }
        } else {
            // No route: nudge toward the goal until the next replan.
            const Vec3 to{goal.x - bot.move.origin.x, 0.0f, goal.z - bot.move.origin.z};
            bot.yaw = eng::forward_to_yaw(to);
            cmd.yaw = bot.yaw;
            cmd.forward = 1.0f;
            cmd.side = 0.0f;
        }
        const Vec3 before = bot.move.origin;
        simulate_move(bot.move, cmd, float(dt), def, mesh, speed);
        if ((std::getenv("NAVDEBUG") && std::fmod(t, 0.5) < dt && t > limit - 6.0)) {
            const Vec3 wp = bot.route.active() ? bot.route.pts[bot.route.at] : Vec3{};
            std::printf("    t=%.1f pos=(%.0f %.0f %.0f) at=%d/%d wp=(%.0f %.0f %.0f) goal=(%.0f %.0f %.0f) f=%.1f s=%.1f\n", t, bot.move.origin.x,
                        bot.move.origin.y, bot.move.origin.z, bot.route.at, bot.route.count, wp.x, wp.y, wp.z, goal.x, goal.y, goal.z, cmd.forward, cmd.side);
        }
        if (flat(bot.move.origin, goal) <= 120.0f && std::fabs(bot.move.origin.y - goal.y) <= 180.0f) bot.arrived = true;
        if (bot.move.origin.x < bounds.min.x - 2.0f || bot.move.origin.x > bounds.max.x + 2.0f || bot.move.origin.z < bounds.min.z - 2.0f ||
            bot.move.origin.z > bounds.max.z + 2.0f)
            left_bounds = true;
        if (!std::isfinite(bot.move.origin.x) || !std::isfinite(bot.move.origin.y) || !std::isfinite(bot.move.origin.z)) break;
    }
}

struct Poi {
    Vec3 pos{};
    std::string name;
};

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        std::fprintf(stderr, "usage: %s <data folder> [map id ...]\n", argv[0]);
        return 2;
    }
    sf::Data data;
    if (!data.open(argv[1])) {
        std::fprintf(stderr, "FAIL: %s is not a Soldier Front data folder\n", argv[1]);
        return 1;
    }
    std::vector<std::string> ids;
    for (int i = 2; i < argc; ++i) ids.push_back(argv[i]);
    if (ids.empty()) ids = {"iron_valley", "frost_harbor", "foundry", "brickyard", "highland_ridge", "old_canal", "power_station"};
    const MovementDef def{};
    int failed_maps = 0;
    for (const std::string& id : ids) {
        const int failures_before = g_failures;
        std::string err;
        auto level = sf::load_level(data, id, sf::kLevelCollision | sf::kLevelGameplay, &err);
        if (!level) {
            std::printf("[%s] FAIL load: %s\n", id.c_str(), err.c_str());
            ++failed_maps;
            continue;
        }
        const sf::Level& L = *level;
        std::vector<eng::u8> surfaces(L.collision_surfaces.size());
        for (size_t i = 0; i < surfaces.size(); ++i) surfaces[i] = eng::u8(L.collision_surfaces[i]);
        eng::CollisionMesh mesh;
        mesh.build(L.collision_vertices, L.collision_indices, surfaces);
        const eng::Aabb bounds = mesh.bounds();
        std::printf("[%s] collision %zu tris, bounds x[%.0f..%.0f] y[%.0f..%.0f] z[%.0f..%.0f]\n", id.c_str(), L.collision_indices.size() / 3,
                    bounds.min.x, bounds.max.x, bounds.min.y, bounds.max.y, bounds.min.z, bounds.max.z);

        // ── Nodes: spawns, objectives, places, zones, spots, map centre + bounds grid ──────
        std::vector<Vec3> seeds;
        std::vector<eng::u8> kinds;
        auto seed = [&](const Vec3& p, eng::u8 k) {
            if (seeds.size() < 256) seeds.push_back(p), kinds.push_back(k);
        };
        for (const sf::LevelSpawn& s : L.spawns) seed(s.position, botnav::kNodeSpawn);
        for (const sf::LevelObjective& o : L.objectives) seed(o.position, botnav::kNodeObjective);
        for (const sf::LevelPlace& p : L.places) seed(p.position, botnav::kNodePlace);
        for (const sf::LevelZone& z : L.zones) seed(z.position, botnav::kNodePlace);
        for (const Vec3& p : L.npc_spots) seed(p, botnav::kNodePlace);
        for (const Vec3& p : L.ammo_spots) seed(p, botnav::kNodePlace);

        Graph graph;
        const auto t0 = std::chrono::steady_clock::now();
        graph.build(mesh, def, bounds, seeds.data(), kinds.data(), int(seeds.size()));
        const double build_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        int seed_nodes = 0, centre_nodes = 0, obj_nodes = 0;
        for (int i = 0; i < graph.size(); ++i) {
            if (graph.kind(i) & botnav::kNodeSeedMask & ~botnav::kNodeCenter) ++seed_nodes;
            if (graph.kind(i) & botnav::kNodeCenter) ++centre_nodes;
            if (graph.kind(i) & botnav::kNodeObjective) ++obj_nodes;
        }
        std::printf("  graph: %d nodes, %d links, cell %.0f cm, %d seed nodes (%d centre, %d objective), built in %.1f ms\n", graph.size(),
                    graph.links(), double(graph.cell()), seed_nodes, centre_nodes, obj_nodes, build_ms);
        check(!graph.empty() && graph.links() > 0, id, "graph has nodes and links");
        if (std::getenv("NAVDEBUG")) {
            float ymin = 1e9f, ymax = -1e9f;
            for (const sf::LevelSpawn& sp : L.spawns) ymin = std::min(ymin, sp.position.y), ymax = std::max(ymax, sp.position.y);
            std::printf("    spawn y range %.0f .. %.0f\n", double(ymin), double(ymax));
            for (int i = 0; i < graph.size(); ++i)
                if (graph.kind(i) & botnav::kNodeCenter)
                    std::printf("    centre node %d (%.0f %.0f %.0f) links=%d\n", i, graph.node(i).pos.x, graph.node(i).pos.y, graph.node(i).pos.z, int(graph.node(i).count));
        }

        // POIs: objectives and named places; when the archive has none (the 7 generated maps), the
        // team / personal spawn clusters are the points of interest a bot has to cross the map to.
        std::vector<Poi> pois;
        for (const sf::LevelObjective& o : L.objectives) pois.push_back({o.position, "objective " + o.file});
        for (const sf::LevelPlace& p : L.places) pois.push_back({p.position, "place " + p.name});
        for (const sf::LevelZone& z : L.zones) pois.push_back({z.position, "zone"});
        for (const Vec3& p : L.npc_spots) pois.push_back({p, "npc spot"});
        if (pois.empty()) {
            Vec3 sum{};
            int n = 0;
            for (const sf::LevelSpawn& s : L.spawns) sum = sum + s.position, ++n;
            if (n > 0) {
                pois.push_back({sum * (1.0f / float(n)), "spawn cluster centre"});
                // each team's spawn centre and the far corners of the bounds
                Vec3 rsum{}, bsum{};
                int rn = 0, bn = 0;
                for (const sf::LevelSpawn& s : L.spawns) {
                    if (s.team == sf::Team::Red) rsum = rsum + s.position, ++rn;
                    if (s.team == sf::Team::Blue) bsum = bsum + s.position, ++bn;
                }
                if (rn) pois.push_back({rsum * (1.0f / float(rn)), "red spawn centre"});
                if (bn) pois.push_back({bsum * (1.0f / float(bn)), "blue spawn centre"});
                pois.push_back({Vec3{bounds.min.x + (bounds.max.x - bounds.min.x) * 0.25f, 0.0f, bounds.min.z + (bounds.max.z - bounds.min.z) * 0.25f}, "SW quarter"});
                pois.push_back({Vec3{bounds.min.x + (bounds.max.x - bounds.min.x) * 0.75f, 0.0f, bounds.min.z + (bounds.max.z - bounds.min.z) * 0.75f}, "NE quarter"});
                pois.push_back({Vec3{bounds.min.x + (bounds.max.x - bounds.min.x) * 0.25f, 0.0f, bounds.min.z + (bounds.max.z - bounds.min.z) * 0.75f}, "NW quarter"});
                pois.push_back({Vec3{bounds.min.x + (bounds.max.x - bounds.min.x) * 0.75f, 0.0f, bounds.min.z + (bounds.max.z - bounds.min.z) * 0.25f}, "SE quarter"});
            }
        }
        const std::vector<sf::LevelSpawn>& spawns = L.spawns;
        // Middle of the map: the waypoint nearest the bounds centre that the first spawn can
        // actually reach (the graph seeds centre nodes, but the exact centre of a map can be a
        // walled room or a tower whose doors a waypoint link does not line up with).
        const Vec3 middle{(bounds.min.x + bounds.max.x) * 0.5f, 0.0f, (bounds.min.z + bounds.max.z) * 0.5f};
        int middle_node = -1;
        float best_md = 1e30f;
        {
            const Vec3 first_at = spawns.empty() ? Vec3{middle.x, 0.0f, middle.z} : settle_spawn(def, mesh, spawns.front().position);
            const int first_node = graph.nearest(first_at, 1.0e9f, 1.0e9f);
            // reachable set from the first spawn's waypoint
            std::vector<char> seen(size_t(graph.size()), 0);
            std::vector<int> todo;
            if (first_node >= 0) seen[size_t(first_node)] = 1, todo.push_back(first_node);
            while (!todo.empty()) {
                const int i = todo.back();
                todo.pop_back();
                const botnav::Node& n = graph.node(i);
                for (int k = 0; k < n.count; ++k) {
                    const int j = int(graph.link(int(n.first) + k).to);
                    if (!seen[size_t(j)]) seen[size_t(j)] = 1, todo.push_back(j);
                }
            }
            // Surface level: the median spawn height; a waypoint below it by 1.5 m or more is in
            // a canal bed or a pit, not the middle of the map a bot plays on.
            std::vector<float> ys;
            for (const sf::LevelSpawn& sp : spawns) ys.push_back(sp.position.y);
            float surface_y = 0.0f;
            if (!ys.empty()) {
                std::sort(ys.begin(), ys.end());
                surface_y = ys[ys.size() / 2];
            }
            for (int pass = 0; pass < 2 && middle_node < 0; ++pass)
                for (int i = 0; i < graph.size(); ++i) {
                    if (!seen[size_t(i)] || graph.node(i).pos.y < surface_y - 150.0f) continue;
                    if (pass == 0 && !(graph.kind(i) & botnav::kNodeCenter)) continue;
                    const float dd = flat(graph.node(i).pos, middle);
                    if (dd < best_md) best_md = dd, middle_node = i;
                }
        }
        if (middle_node >= 0) std::printf("  middle node: (%.0f %.0f %.0f), %.0f cm from the bounds centre\n", graph.node(middle_node).pos.x,
                                          graph.node(middle_node).pos.y, graph.node(middle_node).pos.z, double(best_md));
        check(middle_node >= 0, id, "a node near the middle of the map");
        int poi_nodes[16];
        int poi_count = 0;
        int obj_node_idx[8];
        int obj_count = 0;
        for (const Poi& p : pois) {
            int n = graph.nearest(Vec3{p.pos.x, p.pos.y, p.pos.z}, 1.0e9f, 600.0f);
            if (n < 0) n = graph.nearest(Vec3{p.pos.x, 0.0f, p.pos.z}, 1.0e9f, 1.0e9f);
            if (n < 0) continue;
            if (poi_count < 16 && (p.name.rfind("objective", 0) == 0 || p.name.rfind("place", 0) == 0 || p.name.rfind("zone", 0) == 0 || p.name.rfind("npc", 0) == 0 ||
                                   p.name.find("centre") != std::string::npos || p.name.find("quarter") != std::string::npos)) {
                bool dup = false;
                for (int k = 0; k < poi_count; ++k) dup |= poi_nodes[k] == n;
                if (!dup) poi_nodes[poi_count++] = n;
            }
            if (p.name.rfind("objective", 0) == 0 && obj_count < 8) obj_node_idx[obj_count++] = n;
        }
        // ── Connectivity: every spawn reaches the middle and at least one POI ────────────
        Route route;
        int spawn_total = 0, spawn_mid_ok = 0, spawn_poi_ok = 0, spawn_obj_ok = 0;
        int wall_segments = 0, route_segments = 0;
        for (const sf::LevelSpawn& s : spawns) {
            ++spawn_total;
            const Vec3 at = settle_spawn(def, mesh, s.position);
            bool mid_ok = middle_node >= 0 && graph.plan(mesh, def, at, graph.node(middle_node).pos, route);
            if (mid_ok) ++spawn_mid_ok;
            if (!mid_ok && std::getenv("NAVDEBUG")) std::printf("    unreachable spawn %d at=(%.0f %.0f %.0f)\n", spawn_total, s.position.x, s.position.y, s.position.z);
            // segment wall check on the route to the middle
            if (mid_ok) {
                Vec3 prev = at;
                for (int k = 0; k < route.count; ++k) {
                    ++route_segments;
                    if (route.kind[k] == eng::u8(botnav::Move::Drop)) { prev = route.pts[k]; continue; }
                    if (segment_hits_wall(mesh, def, prev, route.pts[k])) {
                        ++wall_segments;
                        if (std::getenv("NAVDEBUG")) std::printf("    wall segment (%.0f %.0f %.0f)->(%.0f %.0f %.0f) straight=%d\n", prev.x, prev.y, prev.z, route.pts[k].x, route.pts[k].y, route.pts[k].z, int(graph.straight_route(mesh, def, prev, route.pts[k])));
                    }
                    prev = route.pts[k];
                }
            }
            bool poi_ok = false;
            int reached = 0;
            for (int k = 0; k < poi_count; ++k) {
                if (graph.plan(mesh, def, at, graph.node(poi_nodes[k]).pos, route)) {
                    poi_ok = true;
                    ++reached;
                    Vec3 prev = at;
                    for (int j = 0; j < route.count; ++j) {
                        ++route_segments;
                        if (route.kind[j] == eng::u8(botnav::Move::Drop)) { prev = route.pts[j]; continue; }
                        if (segment_hits_wall(mesh, def, prev, route.pts[j])) {
                            ++wall_segments;
                            if (std::getenv("NAVDEBUG")) std::printf("    wall segment (%.0f %.0f %.0f)->(%.0f %.0f %.0f) straight=%d\n", prev.x, prev.y, prev.z, route.pts[j].x, route.pts[j].y, route.pts[j].z, int(graph.straight_route(mesh, def, prev, route.pts[j])));
                        }
                        prev = route.pts[j];
                    }
                }
            }
            if (poi_ok) ++spawn_poi_ok;
            if (obj_count > 0) {
                bool all_obj = true;
                for (int k = 0; k < obj_count; ++k)
                    if (!graph.plan(mesh, def, at, graph.node(obj_node_idx[k]).pos, route)) all_obj = false;
                if (all_obj) ++spawn_obj_ok;
            }
            (void)reached;
        }
        std::printf("  connectivity: %d spawns, %d reach the middle, %d reach a POI", spawn_total, spawn_mid_ok, spawn_poi_ok);
        if (obj_count > 0) std::printf(", %d reach every bomb site", spawn_obj_ok);
        std::printf("; %d route segments, %d hit a wall at walk height\n", route_segments, wall_segments);
        check(spawn_total > 0 && spawn_mid_ok == spawn_total, id, "every spawn route reaches the middle of the map");
        check(spawn_poi_ok == spawn_total, id, "every spawn route reaches at least one POI");
        if (obj_count > 0) check(spawn_obj_ok == spawn_total, id, "every spawn route reaches the bomb sites");
        check(wall_segments == 0, id, "no planned route segment passes through a wall at walk height");

        // ── Simulated bots: real simulate_move along planned routes ─────────────────────
        const float kRunSpeed = 0.95f;   // the M4A1's move_speed scale: 672.6 cm/s at run_speed 708
        int sims = 0, sim_ok = 0, sim_left_bounds = 0, sim_nudges = 0;
        double worst_time = 0.0;
        auto simulate = [&](const Vec3& start, const Vec3& goal, const char* what) {
            Vec3 s_at = settle_spawn(def, mesh, start);
            s_at.y += 2.0f;   // clear of the floor: a box starting flush on a platform top reads as solid
            const float d = flat(start, goal);
            const float run_cm_s = def.run_speed * kRunSpeed;
            const double limit = std::min(600.0, std::max(25.0, double(d) / double(run_cm_s) * 3.0 + 15.0));
            BotSim bot;
            bool left = false;
            run_bot(graph, mesh, def, bot, settle_spawn(def, mesh, start), goal, limit, kRunSpeed, left);
            ++sims;
            sim_nudges += bot.nudges;
            if (left) ++sim_left_bounds;
            if (bot.arrived && !left) {
                ++sim_ok;
                worst_time = std::max(worst_time, limit);
            } else {
                std::printf("  [FAIL] %s: bot from (%.0f %.0f %.0f) to (%.0f %.0f %.0f) did not arrive in %.0f s (ended %.0f cm short)%s\n", id.c_str(), start.x,
                            start.y, start.z, goal.x, goal.y, goal.z, limit, double(flat(bot.move.origin, goal)), left ? ", left bounds" : "");
            }
            (void)what;
        };
        // One spawn from each side and the personal spawns to the middle and the first POI.
        std::vector<Vec3> starts;
        auto add_side = [&](sf::Team team) {
            for (const sf::LevelSpawn& s : spawns)
                if (s.team == team) {
                    starts.push_back(s.position);
                    break;
                }
        };
        add_side(sf::Team::Red);
        add_side(sf::Team::Blue);
        for (const sf::LevelSpawn& s : spawns) {
            if (s.team != sf::Team::Red && s.team != sf::Team::Blue) {
                starts.push_back(s.position);
                if (starts.size() >= 6) break;
            }
        }
        if (starts.empty()) starts.push_back(spawns.empty() ? Vec3{} : spawns.front().position);
        for (const Vec3& st : starts) {
            if (middle_node >= 0) simulate(st, graph.node(middle_node).pos, "middle");
            if (poi_count > 0) {
                // nearest POI to this start that the graph can actually reach (and that is not
                // the node under the start)
                int pick = -1;
                float best = 1e30f;
                const Vec3 s0 = settle_spawn(def, mesh, st);
                Route probe_route;
                for (int k = 0; k < poi_count; ++k) {
                    const Vec3 p0 = graph.node(poi_nodes[k]).pos;
                    const float d = flat(p0, s0);
                    if (d <= 500.0f || d >= best) continue;
                    if (!graph.plan(mesh, def, s0, p0, probe_route)) continue;
                    best = d, pick = poi_nodes[k];
                }
                if (pick >= 0) simulate(st, graph.node(pick).pos, "poi");
            }
            if (obj_count > 0) simulate(st, graph.node(obj_node_idx[0]).pos, "site");
        }
        std::printf("  simulated bots: %d routes, %d arrived, %d left the map bounds, %d stuck nudges\n", sims, sim_ok, sim_left_bounds, sim_nudges);
        check(sims > 0 && sim_ok == sims, id, "a simulated bot steered along a route reaches the goal in time");
        check(sim_left_bounds == 0, id, "no simulated bot leaves the map bounds");

        // ── Corner recovery: bot dropped 50 cm behind a wall corner recovers within 3 s ───
        // Take a graph node that is next to a wall (a hull sweep sideways hits), start 50 cm
        // out past that wall corner on the route's far side, and check the bot makes ground again
        // within 3 s (it is steered to the same goal and nudges sideways when stuck).
        int corner_ok = 0, corner_total = 0;
        double corner_worst = 0.0;
        for (int i = 0; i < graph.size() && corner_total < 6; ++i) {
            const Vec3 np = graph.node(i).pos;
            if (!(graph.kind(i) & botnav::kNodeSeedMask)) continue;
            // Find a bearing where the hull is blocked at walk height (a wall), then place the bot
            // 50 cm along the perpendicular direction (just behind the corner).
            bool found = false;
            Vec3 behind{};
            for (int a = 0; a < 8 && !found; ++a) {
                const float yaw = float(a) * 45.0f;
                const Vec3 d = eng::angles_to_forward(yaw, 0.0f);
                const Vec3 probe = np + d * 120.0f;
                const Vec3 up{0.0f, 77.0f, 0.0f};
                if (!mesh.trace_box(np + up, probe + up, Vec3{19.0f, 31.0f, 19.0f}).hit()) continue;
                for (int sn = -1; sn <= 1 && !found; sn += 2) {
                    const Vec3 side{-d.z * float(sn), 0.0f, d.x * float(sn)};
                    const Vec3 cand = probe + side * 50.0f;
                    if (!graph.inside_bounds(cand, 100.0f) || std::fabs(cand.y - np.y) >= 300.0f) continue;
                    const Vec3 set = settle_spawn(def, mesh, Vec3{cand.x, np.y, cand.z});
                    if (std::fabs(set.y - np.y) >= 200.0f) continue;
                    // The drop spot has to be free for a standing hull, else it is inside the wall.
                    if (mesh.box_overlaps(hull_center(def, set, false), hull_half_extents(def, false))) continue;
                    behind = set;
                    found = true;
                }
            }
            if (!found) continue;
            ++corner_total;
            // The bot is steered back toward the wall node, with the same steering and stuck code.
            BotSim bot;
            bool left = false;
            const double t0s = 0.0;
            (void)t0s;
            bot.move = MoveState{};
            bot.move.origin = behind;
            bot.last_pos = behind;
            bot.last_progress = 0.0;
            bot.goal = np;
            const double dt = 1.0 / 30.0;
            double moved_at = -1.0;
            const Vec3 startp = behind;
            for (double t = 0.0; t < 3.0; t += dt) {
                if (!bot.route.active() || t >= bot.replan_at) {
                    (void)graph.plan(mesh, def, bot.move.origin, np, bot.route);
                    bot.replan_at = t + double(botnav::kReplanSeconds) * 5.0;
                }
                MoveCmd cmd;
                cmd.pitch = 0.0f;
                bool done = false;
                Vec3 dir = bot.route.active() ? graph.steer(bot.route, mesh, def, bot.move, done) : Vec3{np.x - bot.move.origin.x, 0.0f, np.z - bot.move.origin.z};
                if (dir.x == 0.0f && dir.z == 0.0f && dir.y == 0.0f) dir = Vec3{np.x - bot.move.origin.x, 0.0f, np.z - bot.move.origin.z};
                bot.yaw = eng::forward_to_yaw(dir);
                cmd.yaw = bot.yaw;
                cmd.forward = 1.0f;
                cmd.side = 0.0f;
                if (t < bot.nudge_until) {
                    cmd.forward = 0.0f;
                    cmd.side = bot.nudge_side;
                }
                if (flat(bot.move.origin, bot.last_pos) > botnav::kStuckMoveCm) {
                    bot.last_pos = bot.move.origin;
                    bot.last_progress = t;
                } else if (t - bot.last_progress > double(botnav::kStuckSeconds)) {
                    bot.last_progress = t;
                    bot.nudge_until = t + double(botnav::kNudgeSeconds);
                    bot.nudge_side = (bot.nudges++ & 1) ? -1.0f : 1.0f;
                    bot.replan_at = 0.0;
                }
                simulate_move(bot.move, cmd, float(dt), def, mesh, kRunSpeed);
                if (flat(bot.move.origin, startp) > 60.0f || flat(bot.move.origin, np) < 90.0f) {
                    moved_at = t;
                    break;
                }
                const eng::Aabb bd = mesh.bounds();
                if (bot.move.origin.x < bd.min.x - 2.0f || bot.move.origin.x > bd.max.x + 2.0f || bot.move.origin.z < bd.min.z - 2.0f ||
                    bot.move.origin.z > bd.max.z + 2.0f)
                    left = true;
            }
            if (moved_at >= 0.0 && moved_at <= 3.0 && !left) {
                ++corner_ok;
                corner_worst = std::max(corner_worst, moved_at);
            } else {
                std::printf("  [FAIL] corner test at node %d (%.0f %.0f %.0f): no recovery in 3 s%s\n", i, np.x, np.y, np.z, left ? " (left bounds)" : "");
            }
        }
        std::printf("  corner recovery (50 cm behind a wall corner): %d/%d recovered within 3 s (worst %.2f s)\n", corner_ok, corner_total, corner_worst);
        check(corner_total > 0 ? corner_ok == corner_total : true, id, "a bot dropped 50 cm behind a wall corner recovers within 3 s");

        if (g_failures == failures_before) {
            std::printf("  -> OK\n");
        } else {
            std::printf("  -> FAILED\n");
            ++failed_maps;
        }
    }
    std::printf("Result: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
