// Map load check: runs the game's own map loader (Shared/SF/Level.cpp + vendor/SFSDK) against a
// data folder and prints what it found for each map. Works on Linux with g++ (the loader is
// platform-neutral); on Windows it checks the same code the client runs.
//
// Build (from the repo root, Linux):
//   g++ -std=c++23 -O1 -I Shared -I vendor/SFSDK/include -I vendor -o /tmp/mapload_test \
//       game/tools/mapload_test.cpp Shared/SF/{Data,Level,Image,Lma,Model,SoundTables,Tables}.cpp \
//       Shared/Engine/Core/{Log,Strings}.cpp vendor/SFSDK/src/data/*.cpp
// Run:
//   /tmp/mapload_test <data folder> [map id ...]      (default: all seven generated maps)
#include "SF/Data.hpp"
#include "SF/Level.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using eng::u32;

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
    if (ids.empty())
        ids = {"iron_valley", "frost_harbor", "foundry", "brickyard", "highland_ridge", "old_canal", "power_station"};
    int failed = 0;
    for (const std::string& id : ids) {
        std::string err;
        auto level = sf::load_level(data, id, sf::kLevelAll, &err);
        if (!level) {
            std::printf("[%s] FAIL load: %s\n", id.c_str(), err.c_str());
            ++failed;
            continue;
        }
        const sf::Level& L = *level;
        std::printf("[%s] title=\"%s\" objective=%s key=%s\n", id.c_str(), L.title.c_str(), L.objective.c_str(), L.key.c_str());
        std::printf("  sectors=%zu triangles=%zu batches=%zu materials=%zu vertices=%zu indices=%zu\n", L.stats.sectors,
                    L.stats.triangles, L.batches.size(), L.materials.size(), L.vertices.size(), L.indices.size());
        std::printf("  collision: %zu verts, %zu tris, %zu sources; prop_colliders=%zu\n", L.collision_vertices.size(),
                    L.collision_indices.size() / 3, L.collision_sources.size(), L.stats.prop_colliders);
        std::printf("  props=%zu without_mesh=%zu animated=%zu; cards=%zu flags=%zu glows=%zu lamps=%zu\n", L.stats.props,
                    L.stats.props_without_mesh, L.stats.props_animated, L.cards.size(), L.flags.size(), L.glows.size(), L.lamps.size());
        std::printf("  textures: missing=%zu recovered=%zu; lightmaps=%zu missing=%zu\n", L.stats.missing_textures,
                    L.stats.recovered_textures, L.lightmaps.size(), L.stats.missing_lightmaps);
        std::printf("  spawns=%zu objectives=%zu zones=%zu places=%zu\n", L.spawns.size(), L.objectives.size(), L.zones.size(), L.places.size());
        std::printf("  bounds: x[%.0f..%.0f] y[%.0f..%.0f] z[%.0f..%.0f] cm\n", L.bounds.min.x, L.bounds.max.x, L.bounds.min.y,
                    L.bounds.max.y, L.bounds.min.z, L.bounds.max.z);
        std::printf("  sun dir=(%.2f %.2f %.2f) colour=(%.2f %.2f %.2f) ambient=(%.2f %.2f %.2f) sky=%s|%s|%s|%s|%s|%s\n",
                    L.sun_direction.x, L.sun_direction.y, L.sun_direction.z, L.sun_colour.x, L.sun_colour.y, L.sun_colour.z,
                    L.ambient.x, L.ambient.y, L.ambient.z, L.sky[0].c_str(), L.sky[1].c_str(), L.sky[2].c_str(), L.sky[3].c_str(),
                    L.sky[4].c_str(), L.sky[5].c_str());
        // checks
        bool ok = true;
        auto bad = [&](const char* what) {
            std::printf("  CHECK FAILED: %s\n", what);
            ok = false;
        };
        if (L.batches.empty()) bad("no render batches");
        if (L.indices.empty()) bad("no render indices");
        size_t batch_tris = 0;
        for (const sf::LevelBatch& b : L.batches) {
            if (b.material >= L.materials.size()) bad("batch material out of range");
            if (b.lightmap != -1) bad("batch has a lightmap index");
            if (b.first_index + b.index_count > L.indices.size()) bad("batch index range");
            batch_tris += b.index_count / 3;
        }
        if (batch_tris != L.indices.size() / 3) bad("batch triangle count != indices");
        if (L.stats.triangles == 0) bad("no level triangles");
        if (L.stats.missing_textures != 0) bad("missing textures");
        for (const sf::LevelMaterial& m : L.materials) {
            if (m.texture.empty() && !m.frames.size()) bad("material without a texture");
        }
        if (L.collision_indices.empty()) bad("no collision");
        for (const eng::Vec3& v : L.collision_vertices) {
            if (!std::isfinite(v.x) || !std::isfinite(v.y) || !std::isfinite(v.z)) bad("non-finite collision vertex");
        }
        for (u32 i : L.collision_indices)
            if (i >= L.collision_vertices.size()) {
                bad("collision index out of range");
                break;
            }
        for (const sf::LevelSpawn& s : L.spawns) {
            if (s.position.x < L.bounds.min.x - 1 || s.position.x > L.bounds.max.x + 1 || s.position.z < L.bounds.min.z - 1 ||
                s.position.z > L.bounds.max.z + 1)
                bad("spawn outside bounds");
            if (!std::isfinite(s.position.y)) bad("non-finite spawn");
        }
        for (const std::string& face : L.sky)
            if (face.empty()) bad("sky face missing");
        for (const sf::LevelObjective& o : L.objectives) std::printf("  objective: %s %s at (%.0f %.0f %.0f)\n", o.type.c_str(), o.file.c_str(), o.position.x, o.position.y, o.position.z);
        // spawn heights should sit on the ground/collision: sample nearest collision vertex height sanity (loose)
        size_t ground_spawns = 0;
        float worst = 0.0f;
        for (const sf::LevelSpawn& s : L.spawns) {
            float best = 1e30f;
            for (const eng::Vec3& v : L.collision_vertices) {
                const float dx = v.x - s.position.x, dz = v.z - s.position.z, dy = v.y - s.position.y;
                if (std::fabs(dx) < 900.0f && std::fabs(dz) < 900.0f) best = std::min(best, std::fabs(dy));
            }
            if (best < 500.0f) ++ground_spawns;
            worst = std::max(worst, best);
        }
        std::printf("  spawns standing on collision geometry: %zu/%zu (worst height gap %.0f cm)\n", ground_spawns, L.spawns.size(),
                    worst > 1e29f ? -1.0f : worst);
        if (ground_spawns + 2 < L.spawns.size()) bad("some spawns are far from any geometry");
        std::printf("  -> %s\n", ok ? "OK" : "FAILED");
        if (!ok) ++failed;
    }
    return failed == 0 ? 0 : 1;
}
