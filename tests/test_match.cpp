// Frontborne — end-to-end match test over real UDP sockets on localhost.
// Starts the authoritative server in a thread, connects two clients, moves, shoots,
// kills, reloads and respawns.
#include "client/net_client.hpp"
#include "common/game.hpp"
#include "server/server.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <string>
#include <thread>
#include <vector>

using namespace fb;

namespace {

int g_pass = 0, g_fail = 0;

void check(bool ok, const std::string& what) {
    std::printf("[%s] %s\n", ok ? "PASS" : "FAIL", what.c_str());
    if (ok) ++g_pass;
    else ++g_fail;
}

double now_s() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

struct Runner {
    NetClient a, b;
    uint32_t seq_a = 1, seq_b = 1;
    MoveInput in_a, in_b;  // last input, re-sent each tick
    std::vector<Event> ea, eb;

    void step(double now) {
        a.update(now);
        b.update(now);
        for (auto& e : a.events) ea.push_back(e);
        for (auto& e : b.events) eb.push_back(e);
        a.events.clear();
        b.events.clear();
        InputMsg ma;
        ma.seq = seq_a++;
        ma.buttons = in_a.buttons;
        ma.yaw = in_a.yaw;
        ma.pitch = in_a.pitch;
        ma.forward = in_a.forward;
        ma.side = in_a.side;
        a.send_input(ma, now);
        InputMsg mb;
        mb.seq = seq_b++;
        mb.buttons = in_b.buttons;
        mb.yaw = in_b.yaw;
        mb.pitch = in_b.pitch;
        mb.forward = in_b.forward;
        mb.side = in_b.side;
        b.send_input(mb, now);
    }

    // Pumps both clients at 60 Hz for `seconds`. If pred is set, stops early when true.
    bool run(double seconds, const std::function<bool()>& pred = nullptr) {
        const double end = now_s() + seconds;
        double next = now_s();
        for (;;) {
            const double now = now_s();
            step(now);
            if (pred && pred()) return true;
            if (now >= end) return false;
            next += kTickDt;
            using namespace std::chrono;
            std::this_thread::sleep_until(steady_clock::time_point(duration_cast<steady_clock::duration>(duration<double>(next))));
        }
    }
};

}  // namespace

int main() {
    const uint16_t port = 39555;
    Server server;
    ServerConfig cfg;
    cfg.port = port;
    cfg.quiet = true;
    std::string err;
    if (!server.start(cfg, &err)) {
        std::printf("server start failed: %s\n", err.c_str());
        return 1;
    }
    std::thread th([&] { server.run(); });

    Runner r;
    ClientConfig ca;
    ca.host = "127.0.0.1";
    ca.port = port;
    ca.name = "Alpha";
    ClientConfig cb = ca;
    cb.name = "Bravo";
    if (!r.a.open(ca, &err) || !r.b.open(cb, &err)) {
        std::printf("client open failed: %s\n", err.c_str());
        server.stop();
        th.join();
        return 1;
    }

    const bool connected = r.run(4.0, [&] {
        return r.a.connected() && r.b.connected() && r.a.has_snapshot && r.b.has_snapshot &&
               r.a.snapshot.players.size() == 1 && r.b.snapshot.players.size() == 1;
    });
    check(connected, "both clients connect and see one other player");
    if (!connected) {
        server.stop();
        th.join();
        return 1;
    }
    const uint32_t id_a = r.a.self_id(), id_b = r.b.self_id();
    std::printf("  ids: Alpha=%u Bravo=%u, server players=%d\n", id_a, id_b, server.player_count());
    check(id_a != id_b && id_a != 0 && id_b != 0, "server assigns different player ids");
    check(server.player_count() == 2, "server reports 2 players");
    check(r.a.snapshot.players[0].name == "Bravo" && r.b.snapshot.players[0].name == "Alpha", "names are exchanged");
    check((r.a.snapshot.self_flags & kFlagAlive) && (r.b.snapshot.self_flags & kFlagAlive) &&
              r.a.snapshot.health == 100 && r.b.snapshot.health == 100 && r.a.snapshot.ammo == kMagazine &&
              r.b.snapshot.ammo == kMagazine,
          "both players spawn alive with full health and a full magazine");
    bool joined_a = false, joined_b = false;
    for (const Event& e : r.ea) if (e.kind == Ev_Joined && e.a == id_b) joined_a = true;
    for (const Event& e : r.eb) if (e.kind == Ev_Joined && e.a == id_b) joined_b = true;
    check(joined_a && joined_b, "Joined events are delivered reliably (A sees B join, B sees its own join)");
    r.ea.clear();
    r.eb.clear();

    // --- Movement -----------------------------------------------------------
    const Vec3 start_a = r.a.snapshot.self_pos;
    r.in_a.yaw = 180.0f;
    r.in_a.pitch = 0;
    r.in_a.forward = 1;
    r.in_a.side = 0;
    r.run(1.0);
    r.in_a.forward = 0;
    r.in_a.side = -1;  // strafe toward +X when facing -Z
    r.run(2.0);
    r.in_a.side = 0;
    r.run(0.15);
    const Vec3 moved_a = r.a.snapshot.self_pos;
    const Vec3 pos_b = r.b.snapshot.self_pos;
    std::printf("  Alpha: (%.2f, %.2f, %.2f) -> (%.2f, %.2f, %.2f); Bravo: (%.2f, %.2f, %.2f)\n", start_a.x, start_a.y,
                start_a.z, moved_a.x, moved_a.y, moved_a.z, pos_b.x, pos_b.y, pos_b.z);
    check(moved_a.z < 11.0f && moved_a.x > 7.0f && std::fabs(moved_a.y) < 0.01f, "server moved Alpha forward then to the right");
    check(std::fabs(pos_b.x) < 0.01f && std::fabs(pos_b.z + 16.0f) < 0.01f, "Bravo stays at the spawn");
    check(r.b.snapshot.players[0].pos.x > 7.0f, "Bravo sees Alpha's movement in snapshots");

    // --- LMB / firing and reload --------------------------------------------
    r.in_a.yaw = 180.0f;
    r.in_a.pitch = 0;
    r.run(0.15);
    r.a.send_fire(now_s(), r.in_a.yaw, r.in_a.pitch);
    r.run(0.3);
    check(server.shots_fired() == 1 && r.a.snapshot.ammo == kMagazine - 1, "server accepts one shot and removes one round");
    r.a.send_reload(now_s());
    r.run(0.3);
    check((r.a.snapshot.self_flags & kFlagReloading) != 0 && r.a.snapshot.ammo == kMagazine - 1, "reload starts and blocks firing");
    r.run(2.1);
    check((r.a.snapshot.self_flags & kFlagReloading) == 0 && r.a.snapshot.ammo == kMagazine && r.a.snapshot.reserve == kReserveMax - 1,
          "reload finishes: magazine full, one round taken from reserve");

    // --- Aim at Bravo and hit -----------------------------------------------
    const Vec3 eye = {r.a.snapshot.self_pos.x, r.a.snapshot.self_pos.y + kEyeHeight, r.a.snapshot.self_pos.z};
    const Vec3 target = {r.b.snapshot.self_pos.x, r.b.snapshot.self_pos.y + 1.0f, r.b.snapshot.self_pos.z};
    const Vec3 delta = target - eye;
    const float flat = std::sqrt(delta.x * delta.x + delta.z * delta.z);
    r.in_a.yaw = std::atan2(delta.x, delta.z) * kRadToDeg;
    r.in_a.pitch = std::atan2(delta.y, flat) * kRadToDeg;
    float wall_t = 0;
    const bool blocked = ray_map(relay_map(), eye, forward_from_angles(r.in_a.yaw, r.in_a.pitch), flat, wall_t);
    std::printf("  aim: yaw=%.2f pitch=%.2f dist=%.2f wall_blocked=%d\n", r.in_a.yaw, r.in_a.pitch, flat, int(blocked));
    check(!blocked, "line of fire from Alpha to Bravo is clear");
    r.run(0.2);

    r.a.send_fire(now_s(), r.in_a.yaw, r.in_a.pitch);
    r.run(0.4);
    bool hit_a = false, hit_b = false;
    for (const Event& e : r.ea) if (e.kind == Ev_Hit && e.a == id_a && e.b == id_b && e.x == kBodyDamage && e.z == 75) hit_a = true;
    for (const Event& e : r.eb) if (e.kind == Ev_Hit && e.a == id_a && e.b == id_b && e.x == kBodyDamage && e.z == 75) hit_b = true;
    check(hit_a && hit_b, "Hit event (25 damage, 75 health left) reaches both clients");
    check(r.b.snapshot.health == 75 && r.a.snapshot.players[0].health == 75, "Bravo's health is 75 on both views");

    // Three more body shots kill Bravo (25 * 4 = 100).
    r.run(0.15);
    r.a.send_fire(now_s(), r.in_a.yaw, r.in_a.pitch);
    r.run(0.15);
    r.a.send_fire(now_s(), r.in_a.yaw, r.in_a.pitch);
    r.run(0.15);
    r.a.send_fire(now_s(), r.in_a.yaw, r.in_a.pitch);
    r.run(0.4);
    bool kill_a = false, kill_b = false;
    for (const Event& e : r.ea) if (e.kind == Ev_Kill && e.a == id_a && e.b == id_b) kill_a = true;
    for (const Event& e : r.eb) if (e.kind == Ev_Kill && e.a == id_a && e.b == id_b) kill_b = true;
    std::printf("  after 4 body hits: Bravo health=%u alive=%d, Alpha score=%u, shots=%d hits=%d kills=%d\n",
                unsigned(r.b.snapshot.health), int((r.b.snapshot.self_flags & kFlagAlive) != 0), unsigned(r.a.snapshot.score),
                server.shots_fired(), server.hits(), server.kills());
    check(kill_a && kill_b, "Kill event reaches both clients");
    check((r.b.snapshot.self_flags & kFlagAlive) == 0 && r.b.snapshot.health == 0, "Bravo is dead");
    check(r.a.snapshot.score == 1 && r.b.snapshot.players[0].score == 1, "Alpha's score is 1");
    check(server.hits() == 4 && server.kills() == 1 && r.a.snapshot.ammo == kMagazine - 4, "server counted 4 hits, 1 kill, 4 rounds used");

    // --- Respawn ------------------------------------------------------------
    r.ea.clear();
    r.eb.clear();
    const bool respawned = r.run(4.0, [&] {
        return (r.b.snapshot.self_flags & kFlagAlive) != 0 && r.b.snapshot.health == 100;
    });
    r.run(0.2);
    bool respawn_ev = false;
    for (const Event& e : r.ea) if (e.kind == Ev_Respawn && e.a == id_b) respawn_ev = true;
    const Vec3 rb = r.b.snapshot.self_pos;
    std::printf("  Bravo respawned at (%.2f, %.2f, %.2f), ammo=%u, reserve=%u, event=%d\n", rb.x, rb.y, rb.z,
                unsigned(r.b.snapshot.ammo), unsigned(r.b.snapshot.reserve), int(respawn_ev));
    check(respawned && respawn_ev, "Bravo respawns after 3 seconds and clients get the Respawn event");
    check(r.b.snapshot.ammo == kMagazine && r.b.snapshot.reserve == kReserveMax, "respawn refills the magazine and reserve");
    bool at_spawn = false;
    for (const Vec3& sp : relay_map().spawns) {
        if (std::fabs(sp.x - rb.x) < 0.01f && std::fabs(sp.z - rb.z) < 0.01f) at_spawn = true;
    }
    check(at_spawn, "Bravo respawns on a spawn point");

    server.stop();
    th.join();
    std::printf("\nSUMMARY: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
