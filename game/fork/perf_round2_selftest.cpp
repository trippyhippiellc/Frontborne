// Frontborne perf round 2 self-test (patches 2060-2099): headless, no engine, no GPU.
//   g++ -stdc=c++23 -O2 -IShared fork/perf_round2_selftest.cpp -o perf_round2_selftest && ./perf_round2_selftest
// 104 seeded soldiers (positions, walls, teams, observers, downed/not loaded, recent shots,
// captains, Recon flag), 3 ticks: old pair loop vs vision::scan sees maps match; per-viewer
// snapshot bytes (old copy + inline mask vs reused copy + vision::mask_unseen + encode_into)
// are identical; scoreboard and damage text caches rebuild no text on steady frames.
#include "perf_round2_scenario.hpp"
#include "Game/PerfBudget.hpp"
#include <array>
#include <cstdio>
using namespace lsf;
static int g_checks = 0, g_failed = 0;
static void check(bool ok, const char* what) { ++g_checks; if (!ok) { ++g_failed; std::printf("FAIL: %s\n", what); } }
int main() {
    R2World w;
    auto& sol = w.sol;
    auto enemy = [&](const R2Soldier& a, const R2Soldier& b) { return R2World::enemy(a, b); };
    auto source_ok = [](const R2Soldier& v) { return R2World::source_ok(v); };
    auto target_ok = [](const R2Soldier& t) { return R2World::target_ok(t); };
    auto sight = [&](const R2Soldier& a, const R2Soldier& b) { return w.sight(a, b); };
    auto tells = [&](const R2Soldier& a, const R2Soldier& b, double at) { return w.tells(a, b, at); };
    lsf::proto::Snapshot reused;
    eng::ByteWriter writer;
    std::vector<u8> shared_bytes, new_bytes, old_bytes;
    int bytes_equal = 0, sees_equal = 0, viewer_bytes = 0;
    for (int tick = 0; tick < 3; ++tick) {
        const double now = 10.0 + tick * 0.05;
        if (tick)
            for (size_t i = 0; i < sol.size(); ++i) {
                sol[i].position.x += w.uni(-90, 90); sol[i].position.z += w.uni(-90, 90);
                if (i % 4 == 0) sol[i].fired_at = now - 0.2;
                sol[i].alive = i % 17 != 0 || tick == 1;
            }
        for (R2Soldier& s : sol) s.sees.clear();
        for (size_t vi = 0; vi < sol.size(); ++vi) {
            const R2Soldier& v = sol[vi];
            if (!source_ok(v)) continue;
            for (const R2Soldier& t : sol) {
                if (t.id == v.id || !target_ok(t) || !enemy(v, t)) continue;
                const float dx = t.position.x - v.position.x, dy = t.position.y - v.position.y, dz = t.position.z - v.position.z;
                const float dist = std::sqrt(dx * dx + dy * dy + dz * dz);
                if (dist < 600.0f || (now - t.fired_at < 1.5 && dist < 3000.0f) || sight(v, t)) sol[vi].sees[t.id] = now + 1.0;
            }
        }
        std::vector<std::map<u32, double>> old_sees;
        for (const R2Soldier& s : sol) old_sees.push_back(s.sees);
        for (R2Soldier& s : sol) s.sees.clear();
        std::vector<R2Soldier*> ptrs; ptrs.reserve(sol.size());
        for (R2Soldier& s : sol) ptrs.push_back(&s);
        lsf::vision::scan(ptrs, now, source_ok, target_ok, enemy, sight, [now](R2Soldier& v, const R2Soldier& t) { v.sees[t.id] = now + 1.0; });
        bool same = true;
        for (size_t i = 0; i < sol.size(); ++i) if (sol[i].sees != old_sees[i]) { same = false; break; }
        check(same, "vision scan: 104-soldier sees matches the old pair loop");
        if (same) ++sees_equal;
        lsf::proto::Snapshot snap; snap.tick = u32(100 + tick); snap.round_time = 40.0f;
        std::vector<const R2Soldier*> sources;
        for (const R2Soldier& s : sol) {
            if (s.left || !s.loaded) continue;
            lsf::proto::PlayerSnap ps; ps.id = s.id; ps.position = s.position; ps.velocity = {1, 0, -2}; ps.yaw = 45; ps.pitch = -5;
            ps.flags = u16((tick & 1) ? lsf::proto::kFlagAlive : 0); ps.health = 100; ps.weapon = 7;
            snap.players.push_back(ps); sources.push_back(&s);
        }
        eng::ByteWriter sw;
        lsf::proto::encode_into(snap, sw, shared_bytes);
        const std::vector<u8> snap_bytes = lsf::proto::encode(snap);
        check(shared_bytes == snap_bytes, "encode_into produces the same snapshot bytes as encode");
        if (shared_bytes == snap_bytes) ++bytes_equal;
        for (const R2Soldier& v : sol) {
            if (v.left || v.bot) continue;
            lsf::proto::Snapshot mine = snap;
            for (lsf::proto::PlayerSnap& ps : mine.players) {
                const R2Soldier& t = sol[size_t(ps.id - 1)];
                if (!enemy(v, t) || v.team == Team::Observer) continue;
                ps.health = u16(t.alive ? 100 : 0);
                if (tells(v, t, now)) continue;
                ps.flags = u16(lsf::proto::kFlagHidden | (t.alive ? lsf::proto::kFlagAlive : 0));
                ps.velocity = {}; ps.yaw = ps.pitch = 0; ps.weapon = lsf::kNoWeapon;
                if (now < v.recon_until && t.alive) ps.flags |= lsf::proto::kFlagRadar; else ps.position = {};
            }
            old_bytes = lsf::proto::encode(mine);
            reused.tick = snap.tick; reused.round_time = snap.round_time;
            reused.players.assign(snap.players.begin(), snap.players.end());
            for (size_t i = 0; i < reused.players.size(); ++i)
                lsf::vision::mask_unseen(reused.players[i], v, *sources[i], now, enemy, [&](const R2Soldier& a, const R2Soldier& b, double at) { return tells(a, b, at); });
            lsf::proto::encode_into(reused, writer, new_bytes);
            ++viewer_bytes;
            if (new_bytes == old_bytes) ++bytes_equal; else check(false, "masked snapshot bytes match the old per-viewer copy");
        }
    }
    check(sees_equal == 3, "vision scan equivalent on all 3 seeded ticks");
    check(viewer_bytes > 200 && bytes_equal == viewer_bytes + 3, "all viewer snapshots byte-identical (old copy vs reused mask)");
    std::printf("  vision_selftest: %d ticks x 104 soldiers, %d viewer snapshots, bytes_equal=%d\n", sees_equal, viewer_bytes, bytes_equal);
    {
        std::array<perf::IntText, 9> cells[104];
        int builds = 0;
        for (int frame = 0; frame < 3; ++frame) {
            int before = 0; for (auto& r : cells) for (auto& c : r) before += c.builds();
            for (int row = 0; row < 104; ++row) for (int col = 0; col < 5; ++col) (void)cells[row][size_t(col)].get(row * 3 + col);
            int after = 0; for (auto& r : cells) for (auto& c : r) after += c.builds();
            if (frame) builds += after - before;
        }
        check(builds == 0, "scoreboard cell cache: steady frames rebuild no text");
        const int b = cells[3][1].builds();
        check(cells[3][1].get(9999) == "9999" && cells[3][1].builds() == b + 1, "scoreboard cell cache: one change, one rebuild");
        check(cells[3][1].get(9999) == "9999" && cells[3][1].builds() == b + 1, "scoreboard cell cache: same value stays cached");
        perf::IntText total; std::array<perf::IntText, 6> hits;
        for (int frame = 0; frame < 5; ++frame) { (void)total.get(37); for (int i = 0; i < 6; ++i) (void)hits[size_t(i)].get(i * 7); }
        check(total.builds() == 1 && hits[5].builds() == 1, "damage number cache: 5 steady frames rebuild once");
    }
    std::printf("perf_round2_selftest: %d checks, %d failed\n", g_checks, g_failed);
    return g_failed == 0 ? 0 : 1;
}
