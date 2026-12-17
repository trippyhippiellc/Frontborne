// Frontborne research diagnostic harness.
//
// Links against the compiled Shared/ objects of the OpenSF-Server clone (built with
// Tools/build_linux.py + Zig) and exercises the parts that can run without Soldier Front's
// proprietary data: rule tables, protocol serialization, ballistics helpers, the collision
// mesh and the deterministic movement simulation on a synthetic flat floor.
//
// It is a research instrument only. It is not part of any game.
#include "Engine/Physics/CollisionMesh.hpp"
#include "Game/Ballistics.hpp"
#include "Game/Modes.hpp"
#include "Game/Movement.hpp"
#include "Game/Protocol.hpp"
#include "Game/Rules.hpp"

#include <cmath>
#include <cstdio>
#include <map>
#include <set>
#include <string>
#include <vector>

using namespace lsf;

namespace {

int g_fail = 0;
int g_pass = 0;

void check(bool ok, const std::string& what) {
    std::printf("[%s] %s\n", ok ? "PASS" : "FAIL", what.c_str());
    if (ok) ++g_pass; else ++g_fail;
}

void section(const char* name) { std::printf("\n== %s ==\n", name); }

eng::CollisionMesh flat_floor() {
    // 100 m x 100 m floor at y = 0, wound so the normal points up (+y).
    const std::vector<eng::Vec3> v = {{-5000, 0, -5000}, {5000, 0, -5000}, {5000, 0, 5000}, {-5000, 0, 5000}};
    const std::vector<eng::u32> i = {0, 2, 1, 0, 3, 2};
    eng::CollisionMesh m;
    m.build(v, i);
    return m;
}

}  // namespace

int main() {
    section("Build constants");
    std::printf("protocol=%u build=%u default_port=%u max_room_players=%d team_slots=%d\n",
                kProtocolVersion, kBuildNumber, kDefaultPort, kMaxRoomPlayers, kTeamSlots);
    check(kProtocolVersion == 25, "protocol version is 25 (matches README)");
    check(kBuildNumber == 1, "build number is 1 (matches README)");
    check(kDefaultPort == 27240, "default UDP port is 27240 (matches README)");

    section("Weapon roster (Rules.cpp / SfWeapons.inl)");
    {
        const auto ws = weapons();
        std::map<int, int> by_class;
        std::set<eng::u16> ids;
        std::set<std::string> models;
        int bad = 0, issued_count = 0, scoped = 0, auto_count = 0;
        for (const WeaponDef& w : ws) {
            by_class[int(w.klass)]++;
            if (!ids.insert(w.id).second) { ++bad; std::printf("  duplicate id %u (%s)\n", w.id, w.name.c_str()); }
            if (!models.insert(w.model).second) { ++bad; std::printf("  duplicate model %s\n", w.model.c_str()); }
            const bool firearm = w.klass != WeaponClass::Knife && w.klass != WeaponClass::Grenade;
            const bool needs_damage = w.klass != WeaponClass::Grenade;
            if ((firearm && (w.rpm <= 0 || w.magazine == 0)) || (needs_damage && w.damage <= 0) || w.name.empty() || w.model.empty()) {
                ++bad; std::printf("  suspect stats: %s (%s) rpm=%.0f mag=%u dmg=%.1f\n", w.name.c_str(), w.model.c_str(), w.rpm, w.magazine, w.damage);
            }
            if (w.slot != Slot::Throw && w.slot != Slot::Primary && w.slot != Slot::Secondary && w.slot != Slot::Melee) ++bad;
            if (issued(w.id)) ++issued_count;
            if (w.scoped) ++scoped;
            if (w.automatic) ++auto_count;
        }
        std::printf("total=%zu issued=%d scoped=%d automatic=%d\n", ws.size(), issued_count, scoped, auto_count);
        for (auto& [c, n] : by_class) std::printf("  class %-10s %d\n", weapon_class_name(WeaponClass(c)), n);
        check(ws.size() == 82, "base weapon count is 82 (README claim)");
        check(bad == 0, "no duplicate ids/models; every firearm has rpm and magazine > 0; every non-grenade weapon has damage > 0");
        const WeaponDef* m4 = weapon_by_model("m4a1");
        check(m4 != nullptr, "M4A1 exists");
        if (m4) std::printf("  M4A1: id=%u code=%s dmg=%.1f rpm=%.0f mag=%u speed=%.2f\n", m4->id, m4->code.c_str(), m4->damage, m4->rpm, m4->magazine, m4->move_speed);
        const WeaponDef* awp = weapon_by_model("awp");
        check(awp != nullptr && awp->scoped && awp->double_zoom, "AWP exists, is scoped and has double zoom");
    }

    section("Forces, ranks, modes");
    {
        const auto fs = forces();
        std::printf("forces=%zu:", fs.size());
        for (const ForceDef& f : fs) std::printf(" %s", f.name);
        std::printf("\n");
        check(fs.size() == 12, "base force count is 12 (README claim)");
        std::printf("ranks=%d first=%s last=%s\n", rank_count(), rank_name(0), rank_name(rank_count() - 1));
        check(rank_count() == 75, "rank count is 75 (SF_ClassPoint.txt, Rules.hpp comment)");
        check(rank_for_xp(rank_xp(10)) == 10, "rank_for_xp(rank_xp(10)) == 10");
        int modes = 0;
        for (int m = 0; m < int(Mode::Count); ++m) {
            const ModeInfo& mi = mode_info(Mode(m));
            std::printf("  mode %-2d %-20s (%s) teams=%d rounds=%d respawn=%d goal=%s\n", m, mi.name, mi.short_name, mi.teams, mi.rounds, mi.respawn, mi.goal_label);
            ++modes;
        }
        check(modes == 12, "12 game modes are defined");
        RoomSettings r;
        r.max_players = 99; r.goal = 0; r.minutes = 0; r.title = std::string(200, 'x');
        const bool ok = sanitize(r);
        std::printf("sanitize(bad room) -> ok=%d players=%u goal=%u minutes=%u title_len=%zu\n", ok, r.max_players, r.goal, r.minutes, r.title.size());
        check(ok && r.max_players <= kMaxRoomPlayers && r.goal >= 1 && r.minutes >= 1 && r.title.size() <= 32, "sanitize clamps an out-of-range room");
        const Loadout kit = starter_loadout();
        std::printf("starter kit:");
        for (eng::u16 id : kit) { const WeaponDef* w = weapon(id); std::printf(" %s", w ? w->name.c_str() : "-"); }
        std::printf("\n");
    }

    section("Protocol round-trip (proto::encode / decode)");
    {
        proto::Hello h;
        h.version = kProtocolVersion; h.platform = 3; h.build = kBuildNumber; h.caps = proto::kCapPacks;
        auto bytes = proto::encode(h);
        proto::Hello h2;
        const bool ok = proto::decode(bytes, h2);
        check(ok && h2.version == h.version && h2.platform == h.platform && h2.build == h.build && h2.caps == h.caps,
              "Hello encodes and decodes (id byte + fields)");
        std::printf("  Hello bytes=%zu first_byte=%u (Msg::Hello=%u)\n", bytes.size(), unsigned(bytes[0]), unsigned(proto::Msg::Hello));

        proto::ServerInfo si;
        si.server_id = 1234567890123ull; si.name = "Frontborne test"; si.motd = "hello"; si.tier = 1;
        si.min_rank = 3; si.max_rank = 40; si.min_kd = 1.25f; si.manifest = std::string(64, 'a');
        si.pack_bytes = 4096; si.build = 1; si.players = 7; si.slots = 16;
        auto sb = proto::encode(si);
        proto::ServerInfo si2;
        const bool sok = proto::decode(sb, si2);
        check(sok && si2.server_id == si.server_id && si2.name == si.name && si2.motd == si.motd && si2.min_rank == si.min_rank &&
                  si2.min_kd == si.min_kd && si2.manifest == si.manifest && si2.players == si.players && si2.slots == si.slots,
              "ServerInfo encodes and decodes");
        std::printf("  ServerInfo bytes=%zu\n", sb.size());

        proto::ChangeRoom cr;
        RoomSettings& r = cr.settings;
        r.title = "Ranked room"; r.password = "pw"; r.mode = Mode::Occupy; r.map = "silo"; r.max_players = 8; r.goal = 3;
        r.minutes = 5; r.third_person = true; r.observers = false; r.free_join = false; r.team_balance = false;
        r.time_of_day = TimeOfDay::Night; r.bots = 4; r.bot_skill = 2; r.no_snipers = true; r.clan_battle = true;
        r.red_clan = "RED"; r.blue_clan = "BLUE";
        auto rb = proto::encode(cr);
        proto::ChangeRoom cr2;
        const bool rok = proto::decode(rb, cr2);
        const RoomSettings& r2 = cr2.settings;
        check(rok && r2.title == r.title && r2.mode == r.mode && r2.map == r.map && r2.goal == r.goal && r2.minutes == r.minutes &&
                  r2.third_person == r.third_person && r2.time_of_day == r.time_of_day && r2.bots == r.bots &&
                  r2.no_snipers == r.no_snipers && r2.clan_battle == r.clan_battle && r2.red_clan == r.red_clan,
              "ChangeRoom (with RoomSettings) encodes and decodes");
        std::printf("  ChangeRoom bytes=%zu\n", rb.size());

        proto::Snapshot snap;
        snap.tick = 42; snap.round_time = 12.5f;
        proto::PlayerSnap ps;
        ps.id = 7; ps.position = {100, 0, 200}; ps.health = 100;
        snap.players.push_back(ps);
        auto nb = proto::encode(snap);
        proto::Snapshot snap2;
        const bool nok = proto::decode(nb, snap2);
        check(nok && snap2.tick == 42 && snap2.players.size() == 1 && snap2.players[0].id == 7, "Snapshot with one player encodes and decodes");
        std::printf("  Snapshot(1 player) bytes=%zu\n", nb.size());

        // Truncated input must fail cleanly, not crash.
        proto::ServerInfo bad;
        check(!proto::decode(std::span<const eng::u8>(sb.data(), sb.size() / 2), bad), "truncated ServerInfo is rejected");
    }

    section("Ballistics helpers");
    {
        const char* models[] = {"m4a1", "mp5", "awp", "m249", "m1014", "colt45", "knife", "m67"};
        for (const char* m : models) {
            const WeaponDef* w = weapon_by_model(m);
            if (!w) { std::printf("  %-8s (not found)\n", m); continue; }
            std::printf("  %-8s %-12s class=%-10s pen=%.0f cm pellets=%u\n", m, w->name.c_str(), weapon_class_name(w->klass), penetration_cm(*w), w->pellets);
        }
        check(std::fabs(wall_damage_scale(0, 40) - 1.0f) < 1e-4f, "wall_damage_scale(0 cm, 40) == 1.0");
        check(std::fabs(wall_damage_scale(40, 40) - 0.4f) < 1e-4f, "wall_damage_scale(40 cm, 40) == 0.4");
        const MovementDef def;
        const float t = 0.0f; proto::HitZone zone = proto::HitZone::None;
        float rt = 0.0f;
        const bool hit = ray_soldier({0, 150, 300}, {0, 0, -1}, {0, 0, 0}, 0, def, 1000, rt, zone);
        std::printf("  ray_soldier from z=+300 at y=150 -> hit=%d t=%.1f zone=%s\n", hit, rt, zone == proto::HitZone::Chest ? "Chest" : zone == proto::HitZone::Head ? "Head" : "other");
        check(hit && rt > 250.0f && rt <= 300.0f && zone == proto::HitZone::Chest, "ray_soldier hits the chest of a standing soldier 300 cm away");
        const bool headhit = ray_soldier({0, 172, 300}, {0, 0, -1}, {0, 0, 0}, 0, def, 1000, rt, zone);
        std::printf("  ray_soldier from z=+300 at y=172 -> hit=%d t=%.1f zone=%s\n", headhit, rt, zone == proto::HitZone::Head ? "Head" : zone == proto::HitZone::Chest ? "Chest" : "other");
        check(headhit && zone == proto::HitZone::Head, "ray_soldier at y=172 hits the head of a standing soldier");
        const bool miss = ray_soldier({0, 300, 300}, {0, 0, -1}, {0, 0, 0}, 0, def, 1000, rt, zone);
        check(!miss, "ray_soldier at y=300 (above the head) misses");
        (void)t;
        check(fall_damage(600, 0) == 39 || fall_damage(600, 0) == 40, "fall_damage(600 cm, no parts) is 39-40");
        std::printf("  fall_damage(600,0)=%d fall_damage(600,-50)=%d\n", fall_damage(600, 0), fall_damage(600, -50));
    }

    section("Collision mesh (synthetic flat floor)");
    const eng::CollisionMesh floor = flat_floor();
    {
        std::printf("triangles=%zu bounds_y=[%.1f, %.1f]\n", floor.triangle_count(), floor.bounds().min.y, floor.bounds().max.y);
        check(floor.triangle_count() == 2, "floor mesh has 2 triangles");
        const auto r = floor.trace_ray({0, 100, 0}, {0, -100, 0});
        std::printf("ray down from y=100: hit=%d fraction=%.3f y=%.2f\n", r.hit(), r.fraction, 100 + (-200) * r.fraction);
        check(r.hit() && std::fabs(r.fraction - 0.5f) < 1e-3f, "ray from y=100 to y=-100 hits the floor at fraction 0.5");
        const auto b = floor.trace_box({0, 100, 0}, {0, 0, 0}, {18, 89, 18});
        std::printf("box sweep down: hit=%d fraction=%.3f\n", b.hit(), b.fraction);
        check(b.hit(), "box sweep from y=100 to y=0 hits the floor");
    }

    section("Movement simulation (flat floor, 128 Hz)");
    {
        const MovementDef def;
        const float dt = 1.0f / 128.0f;
        // Spawn the way the server does: settle_spawn drops the point onto the floor.
        const eng::Vec3 spawn = settle_spawn(def, floor, {0, 50, 0});
        std::printf("settle_spawn({0,50,0}) -> (%.2f, %.2f, %.2f)\n", spawn.x, spawn.y, spawn.z);
        check(std::fabs(spawn.y - eng::CollisionMesh::kSkin) < 0.05f, "settle_spawn rests the feet one skin (0.25 cm) above the floor");
        // 1) Run forward for 2 s from rest.
        MoveState s;
        s.origin = spawn;
        s.on_ground = true;
        MoveCmd cmd;
        cmd.yaw = 30; cmd.pitch = 0; cmd.forward = 1;   // not along the diagonal seam of the 2-triangle floor
        float top_speed = 0;
        for (int i = 0; i < 256; ++i) {
            simulate_move(s, cmd, dt, def, floor, 1.0f);
            const float sp = std::sqrt(s.velocity.x * s.velocity.x + s.velocity.z * s.velocity.z);
            if (sp > top_speed) top_speed = sp;
        }
        const float dist = std::sqrt(s.origin.x * s.origin.x + s.origin.z * s.origin.z);
        const float cf = std::cos(cmd.yaw * 3.14159265f / 180.0f);
        (void)cf;
        std::printf("run 2 s: distance=%.1f cm top_speed=%.1f cm/s final=(%.1f, %.1f, %.1f) on_ground=%d\n",
                    dist, top_speed, s.origin.x, s.origin.y, s.origin.z, int(s.on_ground));
        check(std::fabs(top_speed - def.run_speed) < 1.0f, "run reaches MovementDef::run_speed (708 cm/s)");
        check(s.on_ground && std::fabs(s.origin.y - spawn.y) < 0.5f, "runner stays on the floor (y ~ spawn height)");

        // 2) Standing jump: apex should be jump_speed^2 / (2*gravity) ~ 118 cm.
        MoveState j;
        j.origin = spawn; j.on_ground = true;
        MoveCmd jc; jc.buttons = proto::kButtonJump;
        float apex = 0;
        bool left_ground = false, landed = false;
        for (int i = 0; i < 256; ++i) {
            const MoveEvents ev = simulate_move(j, jc, dt, def, floor, 1.0f);
            if (i == 3) jc.buttons = 0;
            if (!j.on_ground) left_ground = true;
            if (j.origin.y > apex) apex = j.origin.y;
            if (left_ground && j.on_ground) { landed = true; break; }
        }
        const float expected = def.jump_speed * def.jump_speed / (2.0f * def.gravity);
        std::printf("standing jump: apex=%.1f cm expected=%.1f cm left_ground=%d landed=%d\n", apex, expected, left_ground, landed);
        check(left_ground && landed, "jump leaves the ground and lands");
        check(std::fabs(apex - expected) < 3.0f, "jump apex matches v^2/(2g) within 3 cm");

        // 3) Crouch-jump (tuck): apex should be ~60 cm higher than a standing jump.
        MoveState cj;
        cj.origin = spawn; cj.on_ground = true;
        MoveCmd cc; cc.buttons = proto::kButtonJump | proto::kButtonCrouch;
        float capex = 0;
        for (int i = 0; i < 256; ++i) {
            simulate_move(cj, cc, dt, def, floor, 1.0f);
            if (i == 3) cc.buttons = proto::kButtonCrouch;
            if (cj.origin.y > capex) capex = cj.origin.y;
            if (i > 10 && cj.on_ground) break;
        }
        std::printf("crouch-jump: apex=%.1f cm (standing %.1f, difference %.1f)\n", capex, apex, capex - apex);
        check(capex - apex > 45.0f && capex - apex < 75.0f, "crouch-jump adds about 60 cm (tuck height 118 vs 178)");

        // 4) Walk vs run speed.
        MoveState w;
        w.origin = spawn; w.on_ground = true;
        MoveCmd wc; wc.yaw = 30; wc.forward = 1; wc.buttons = proto::kButtonWalk;
        for (int i = 0; i < 256; ++i) simulate_move(w, wc, dt, def, floor, 1.0f);
        const float wsp = std::sqrt(w.velocity.x * w.velocity.x + w.velocity.z * w.velocity.z);
        std::printf("walk speed=%.1f cm/s (expected run*0.55=%.1f)\n", wsp, def.run_speed * def.walk_multiplier);
        check(std::fabs(wsp - def.run_speed * def.walk_multiplier) < 2.0f, "walk speed is run_speed * walk_multiplier");

        // 5) Weapon speed scale: M4A1 at 0.95.
        MoveState m;
        m.origin = spawn; m.on_ground = true;
        MoveCmd mc; mc.yaw = 30; mc.forward = 1;
        for (int i = 0; i < 256; ++i) simulate_move(m, mc, dt, def, floor, 0.95f);
        const float msp = std::sqrt(m.velocity.x * m.velocity.x + m.velocity.z * m.velocity.z);
        std::printf("run with speed_scale 0.95: %.1f cm/s (expected %.1f)\n", msp, def.run_speed * 0.95f);
        check(std::fabs(msp - def.run_speed * 0.95f) < 2.0f, "speed_scale scales run speed linearly");

        // 6) Observation: running exactly parallel to the shared diagonal edge of the two floor
        //    triangles (yaw = 0 through the origin). Recorded, not asserted.
        MoveState e;
        e.origin = spawn; e.on_ground = true;
        MoveCmd ec; ec.yaw = 0; ec.forward = 1;
        for (int i = 0; i < 256; ++i) simulate_move(e, ec, dt, def, floor, 1.0f);
        std::printf("OBSERVATION: run along the shared diagonal edge (yaw=0): distance=%.1f cm on_ground=%d\n",
                    std::sqrt(e.origin.x * e.origin.x + e.origin.z * e.origin.z), int(e.on_ground));
    }

    std::printf("\nSUMMARY: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
