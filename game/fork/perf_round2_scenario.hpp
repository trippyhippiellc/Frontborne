// Seeded 104-soldier scenario for perf_round2_selftest.cpp (patches 2060-2099).
#pragma once
#include "Game/Protocol.hpp"
#include "Game/VisionScan.hpp"
#include <algorithm>
#include <cmath>
#include <map>
#include <random>
#include <vector>
using namespace lsf;
using Vec3 = lsf::proto::Vec3;

struct R2Soldier {
    u32 id = 0; Vec3 position{}; double fired_at = -10;
    bool loaded = true, left = false, alive = true, bot = false, captain = false;
    Team team = Team::Red; double recon_until = 0;
    std::map<u32, double> sees;
};
struct R2Wall { float x0, z0, x1, z1, h; };

struct R2World {
    std::vector<R2Soldier> sol;
    std::vector<R2Wall> walls;
    std::mt19937 rng{0xB02060u};

    float uni(float a, float b) { return std::uniform_real_distribution<float>(a, b)(rng); }
    R2World() {
        for (int i = 0; i < 16; ++i) {
            const float c = uni(-3600, 3600), len = uni(250, 900), h = uni(250, 700);
            if (i % 2 == 0) { const float z = uni(-3500, 3500); walls.push_back({c - len, z, c + len, z + 70, h}); }
            else { const float x = uni(-3500, 3500); walls.push_back({x, c - len, x + 70, c + len, h}); }
        }
        sol.resize(104);
        for (size_t i = 0; i < sol.size(); ++i) {
            R2Soldier& s = sol[i]; s.id = u32(i + 1); s.position = {uni(-4500, 4500), uni(-30, 420), uni(-4500, 4500)};
            s.team = i % 9 == 0 ? Team::Observer : (i % 2 ? Team::Red : Team::Blue);
            s.alive = i % 17 != 0; s.left = i % 29 == 0; s.loaded = i % 23 != 0; s.bot = i % 13 == 0; s.captain = i % 19 == 1;
            s.recon_until = i % 5 == 0 ? 20.0 : 0.0; s.fired_at = i % 4 == 0 ? 10.0 : -5.0;
        }
    }
    bool blocked(const Vec3& a, const Vec3& b) const {
        for (const R2Wall& w : walls) {
            float t0 = 0, t1 = 1, o[2] = {a.x, a.z}, d[2] = {b.x - a.x, b.z - a.z}, mn[2] = {w.x0, w.z0}, mx[2] = {w.x1, w.z1};
            bool miss = false;
            for (int k = 0; k < 2; ++k) {
                if (std::fabs(d[k]) < 1e-6f) { if (o[k] < mn[k] || o[k] > mx[k]) { miss = true; break; } continue; }
                float ta = (mn[k] - o[k]) / d[k], tb = (mx[k] - o[k]) / d[k]; if (ta > tb) std::swap(ta, tb);
                t0 = std::max(t0, ta); t1 = std::min(t1, tb); if (t0 > t1) { miss = true; break; }
            }
            if (!miss && a.y + (b.y - a.y) * ((t0 + t1) * 0.5f) <= w.h) return true;
        }
        return false;
    }
    // Same shape as the old line_of_sight: 3 eyes (with peek) x 5 body points, blocked by walls.
    bool sight(const R2Soldier& from, const R2Soldier& to) const {
        const Vec3 eye = from.position + Vec3{0, 160, 0}, d = to.position - from.position;
        float sx = -d.z, sz = d.x, sl = std::sqrt(sx * sx + sz * sz);
        Vec3 side = sl < 1e-6f ? Vec3{1, 0, 0} : Vec3{sx / sl, 0, sz / sl};
        const Vec3 pt[5] = {to.position + Vec3{0, 163, 0}, to.position + Vec3{0, 113.75f, 0}, to.position + Vec3{0, 20, 0},
                            to.position + Vec3{0, 122.5f, 0} + side * 24.0f, to.position + Vec3{0, 122.5f, 0} - side * 24.0f};
        const Vec3 eyes[3] = {eye, eye + side * 30.0f, eye - side * 30.0f};
        for (int e = 0; e < 3; ++e) {
            if (e && blocked(eye, eyes[e])) continue;
            for (const Vec3& p : pt) if (!blocked(eyes[e], p)) return true;
        }
        return false;
    }
    static bool enemy(const R2Soldier& a, const R2Soldier& b) { return a.team != b.team && a.team != Team::Observer && b.team != Team::Observer; }
    static bool source_ok(const R2Soldier& v) { return !v.left && v.loaded && v.alive && v.team != Team::Observer; }
    static bool target_ok(const R2Soldier& t) { return !t.left && t.alive; }
    static bool has_seen(const R2Soldier& w, u32 id, double now) { auto it = w.sees.find(id); return it != w.sees.end() && it->second > now; }
    bool tells(const R2Soldier& v, const R2Soldier& t, double now) const {
        if (v.id == t.id || v.team == Team::Observer || !t.alive || !enemy(v, t)) return true;
        if (t.captain) return true;
        if (v.alive) return has_seen(v, t.id, now);
        for (const R2Soldier& m : sol) if (!m.left && m.alive && m.team == v.team && has_seen(m, t.id, now)) return true;
        return false;
    }
};
