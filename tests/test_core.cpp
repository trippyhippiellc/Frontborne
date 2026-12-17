// Frontborne — headless unit tests for shared rules, protocol and the reliability layer.
#include "common/game.hpp"
#include "common/map.hpp"
#include "common/net.hpp"
#include "common/protocol.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace fb;

namespace {

int g_pass = 0, g_fail = 0;

void check(bool ok, const std::string& what) {
    std::printf("[%s] %s\n", ok ? "PASS" : "FAIL", what.c_str());
    if (ok) ++g_pass;
    else ++g_fail;
}

void section(const char* name) { std::printf("\n== %s ==\n", name); }

float hspeed(const Vec3& v) { return std::sqrt(v.x * v.x + v.z * v.z); }

// Walks forward for a number of 60 Hz ticks from a start point.
MoveState run_from(const MapDef& map, Vec3 start, float yaw, int ticks, uint16_t buttons = 0, int8_t side = 0) {
    MoveState s;
    s.pos = start;
    s.on_ground = true;
    MoveInput in;
    in.yaw = yaw;
    in.forward = 1;
    in.side = side;
    in.buttons = buttons;
    for (int i = 0; i < ticks; ++i) simulate_move(s, in, map, kTickDt);
    return s;
}

int count_frames(const std::vector<uint8_t>& pkt) {
    if (pkt.size() < 14) return 0;
    size_t off = 14;
    int n = 0;
    while (off + 5 <= pkt.size()) {
        const size_t len = size_t(pkt[off + 3]) | (size_t(pkt[off + 4]) << 8);
        off += 5 + len;
        ++n;
    }
    return n;
}

}  // namespace

int main() {
    section("Protocol round-trips");
    {
        Hello h;
        h.nonce = 0xDEADBEEF;
        h.name = "Rook";
        Hello h2;
        auto hb = h.encode();
        check(Hello::decode(hb.data(), hb.size(), h2) && h2.nonce == h.nonce && h2.name == h.name, "Hello round-trips");

        Welcome w;
        w.id = 42;
        w.tick_rate = 60.0f;
        w.map = "Relay";
        Welcome w2;
        auto wb = w.encode();
        check(Welcome::decode(wb.data(), wb.size(), w2) && w2.id == 42 && w2.map == "Relay" && w2.tick_rate == 60.0f,
              "Welcome round-trips");

        InputMsg in;
        in.seq = 777;
        in.buttons = Btn_Jump | Btn_Walk;
        in.yaw = -123.5f;
        in.pitch = 12.25f;
        in.forward = 1;
        in.side = -1;
        InputMsg in2;
        auto ib = in.encode();
        check(InputMsg::decode(ib.data(), ib.size(), in2) && in2.seq == 777 && in2.buttons == in.buttons &&
                  in2.yaw == in.yaw && in2.pitch == in.pitch && in2.forward == 1 && in2.side == -1,
              "InputMsg round-trips");

        Snapshot s;
        s.tick = 1234;
        s.ack_input_seq = 555;
        s.self_id = 7;
        s.self_pos = {1.5f, 0.0f, -3.25f};
        s.self_vel = {0.5f, -1.5f, 2.0f};
        s.self_flags = kFlagOnGround | kFlagAlive;
        s.health = 75;
        s.ammo = 24;
        s.reserve = 90;
        s.score = 3;
        s.respawn_in = 0.0f;
        PlayerSnap p;
        p.id = 7;
        p.pos = {0, 0, 16};
        p.yaw = 180;
        p.pitch = 0;
        p.health = 75;
        p.flags = kFlagAlive;
        p.score = 3;
        p.name = "Rook";
        PlayerSnap q = p;
        q.id = 8;
        q.name = "Vale";
        q.pos = {0, 0, -16};
        s.players = {p, q};
        Snapshot s2;
        auto sb = s.encode();
        const bool sok = Snapshot::decode(sb.data(), sb.size(), s2);
        check(sok && s2.tick == 1234 && s2.self_id == 7 && s2.health == 75 && s2.ammo == 24 && s2.score == 3 &&
                  s2.players.size() == 2 && s2.players[1].name == "Vale" && s2.players[1].pos.z == -16.0f,
              "Snapshot with two players round-trips");

        Event e;
        e.kind = Ev_Hit;
        e.a = 3;
        e.b = 4;
        e.x = 25;
        e.y = 0;
        e.z = 75;
        e.p = {1, 2, 3};
        e.d = {0, 0, -1};
        e.name = "Rook";
        Event e2;
        auto eb = e.encode();
        check(Event::decode(eb.data(), eb.size(), e2) && e2.kind == Ev_Hit && e2.a == 3 && e2.b == 4 && e2.x == 25 &&
                  e2.name == "Rook",
              "Event round-trips");

        check(!Snapshot::decode(sb.data(), sb.size() / 2, s2), "truncated Snapshot is rejected");
        const uint8_t junk[3] = {1, 2, 3};
        check(!InputMsg::decode(junk, sizeof(junk), in2), "short InputMsg is rejected");
    }

    section("PeerLink: reliable delivery, dedupe, resend");
    {
        PeerLink a, b;
        std::vector<std::pair<uint8_t, std::vector<uint8_t>>> got;
        PeerLink::DeliverFn collect = [&](uint8_t t, const uint8_t* d, size_t l) {
            got.emplace_back(t, std::vector<uint8_t>(d, d + l));
        };

        a.send_reliable(1, {1, 2, 3}, 0.0);
        std::vector<uint8_t> pkt;
        const uint8_t unrel[2] = {9, 9};
        check(a.build_packet(2, unrel, 2, 0.0, pkt), "packet with reliable + unreliable frame is built");
        check(count_frames(pkt) == 2, "packet carries both frames");
        check(b.receive(pkt.data(), pkt.size(), 0.0, collect), "packet is accepted");
        check(got.size() == 2 && got[0].first == 1 && got[0].second == std::vector<uint8_t>({1, 2, 3}) &&
                  got[1].first == 2 && got[1].second == std::vector<uint8_t>({9, 9}),
              "both frames are delivered in order");

        // Duplicate packet must not deliver the reliable frame twice.
        got.clear();
        b.receive(pkt.data(), pkt.size(), 0.01, collect);
        check(got.size() == 1 && got[0].first == 2, "duplicate packet: reliable frame is dropped, unreliable delivered again");

        // B acknowledges with a header-only packet; A drops its reliable frame.
        std::vector<uint8_t> ackpkt;
        check(b.build_packet(0, nullptr, 0, 0.02, ackpkt, true), "header-only ack packet is built");
        check(a.pending_reliable() == 1, "A still waits before the ack");
        a.receive(ackpkt.data(), ackpkt.size(), 0.02, collect);
        check(a.pending_reliable() == 0, "A clears the reliable frame after the ack");

        // Lost packet: frame is resent after kResendDelay.
        a.send_reliable(3, {7}, 1.0);
        std::vector<uint8_t> p1, p2, p3;
        const uint8_t u1[1] = {1}, u2[1] = {2}, u3[1] = {3};
        check(a.build_packet(2, u1, 1, 1.0, p1) && count_frames(p1) == 2, "first send carries the reliable frame");
        check(a.build_packet(2, u2, 1, 1.05, p2) && count_frames(p2) == 1, "no resend before kResendDelay");
        check(a.build_packet(2, u3, 1, 1.12, p3) && count_frames(p3) == 2, "resend after kResendDelay");
        got.clear();
        b.receive(p3.data(), p3.size(), 1.12, collect);
        check(got.size() == 2 && got[0].first == 3 && got[0].second == std::vector<uint8_t>({7}), "resent frame arrives once");
        got.clear();
        b.receive(p3.data(), p3.size(), 1.13, collect);
        bool dup = false;
        for (auto& g : got) if (g.first == 3) dup = true;
        check(!dup, "duplicate resend is deduplicated");

        // Corrupt header.
        auto bad = p1;
        bad[0] = 'X';
        check(!b.receive(bad.data(), bad.size(), 1.2, collect), "bad magic is rejected");
    }

    section("Map 'Relay' and ray casts");
    const MapDef& map = relay_map();
    {
        check(map.name == "Relay" && !map.boxes.empty() && map.spawns.size() == 8, "map Relay has boxes and 8 spawns");
        float t = 0;
        check(ray_map(map, {5, 2, 0}, {0, -1, 0}, 100, t) && std::fabs(t - 2.0f) < 1e-3f, "downward ray hits the floor at t=2");
        // Central stack top is at y=2.0, x/z in [-1.5,1.5]. From z=15 towards -Z at height 1.5.
        check(ray_map(map, {0, 1.5f, 15}, {0, 0, -1}, 100, t) && std::fabs(t - 13.5f) < 1e-3f,
              "ray at height 1.5 from z=15 hits the central stack at t=13.5");
        check(ray_map(map, {0, 3.5f, 15}, {0, 0, -1}, 100, t) && std::fabs(t - 35.0f) < 1e-3f,
              "ray at 3.5 m clears the cover and hits the far wall at t=35");
        check(!ray_map(map, {0, 5.0f, 15}, {0, 0, -1}, 100, t), "ray at 5 m passes over the 4 m walls");

        // Player hit boxes: 5 m in front along -Z.
        float pt = 0;
        uint8_t zone = 0;
        const Vec3 feet{0, 0, 0};
        check(ray_player({0, 1.0f, 5}, {0, 0, -1}, feet, 100, pt, zone) && std::fabs(pt - 4.65f) < 1e-3f && zone == 0,
              "chest ray (y=1.0) hits the body box at t=4.65 (zone body)");
        check(ray_player({0, 1.7f, 5}, {0, 0, -1}, feet, 100, pt, zone) && zone == 1, "high ray (y=1.7) hits the head zone");
        check(!ray_player({0, 2.5f, 5}, {0, 0, -1}, feet, 100, pt, zone), "ray above the head misses");
        check(!ray_player({2.0f, 1.0f, 5}, {0, 0, -1}, feet, 100, pt, zone), "ray 2 m to the side misses");

        // Wall between shooter and target: central stack z in [-1.5,1.5], x in [-1.5,1.5].
        float wt = 0, wt2 = 0;
        const bool wall = ray_map(map, {0, 1.62f, 5}, {0, 0, -1}, kShotRange, wt);
        const bool hit = ray_player({0, 1.62f, 5}, {0, 0, -1}, {0, 0, -5}, kShotRange, wt2, zone);
        check(wall && hit && wt < wt2, "wall blocks the shot before the target behind it (wall t < player t)");
    }

    section("Movement (60 Hz)");
    {
        const Vec3 spawn{0, 0, 16};
        const MoveState r = run_from(map, spawn, 180.0f, 120);  // 2 s towards -Z
        std::printf("  run 2 s: pos=(%.2f, %.2f, %.2f) speed=%.2f m/s on_ground=%d\n", r.pos.x, r.pos.y, r.pos.z,
                    hspeed(r.vel), int(r.on_ground));
        check(std::fabs(hspeed(r.vel) - kRunSpeed) < 0.05f, "run speed reaches 5.6 m/s");
        check(std::fabs(r.pos.z - (16.0f - 2.0f * kRunSpeed)) < 0.5f, "run covers about 11.2 m in 2 s");

        const MoveState w = run_from(map, spawn, 180.0f, 120, Btn_Walk);
        std::printf("  walk 2 s: speed=%.2f m/s\n", hspeed(w.vel));
        check(std::fabs(hspeed(w.vel) - kWalkSpeed) < 0.05f, "walk speed is 2.8 m/s");

        // Diagonal input is normalized: straight run speed, not 1.41x.
        const MoveState d = run_from(map, {0, 0, 16}, 180.0f, 120, 0, 1);
        std::printf("  diagonal run: speed=%.2f m/s\n", hspeed(d.vel));
        check(hspeed(d.vel) <= kRunSpeed + 1e-3f, "diagonal movement does not exceed run speed");

        // Jump: apex ~ v^2 / 2g = 6.6^2 / 40 = 1.089 m.
        MoveState j;
        j.pos = spawn;
        j.on_ground = true;
        MoveInput ji;
        ji.yaw = 180;
        ji.buttons = Btn_Jump;
        float apex = 0;
        bool left = false, landed = false;
        for (int i = 0; i < 120; ++i) {
            if (i == 1) ji.buttons = 0;
            simulate_move(j, ji, map, kTickDt);
            if (!j.on_ground) left = true;
            if (j.pos.y > apex) apex = j.pos.y;
            if (left && j.on_ground) { landed = true; break; }
        }
        const float expected = kJumpSpeed * kJumpSpeed / (2.0f * kGravity);
        std::printf("  jump: apex=%.3f m expected=%.3f m left=%d landed=%d\n", apex, expected, int(left), int(landed));
        check(left && landed && std::fabs(apex - expected) < 0.06f, "jump apex matches v^2/(2g) and lands");

        // Run into the south wall (z = 20): stops at 20 - 0.35.
        const MoveState wall = run_from(map, {0, 0, 16}, 0.0f, 120);
        std::printf("  into wall: z=%.3f\n", wall.pos.z);
        check(std::fabs(wall.pos.z - (20.0f - kPlayerHalfWidth)) < 0.02f && wall.on_ground, "player stops at the wall");

        // Steps up to the platform (top y = 1.2) at x = 6, walking -Z from z = -8.
        const MoveState up = run_from(map, {6, 0, -8}, 180.0f, 80);
        std::printf("  steps: pos=(%.2f, %.2f, %.2f) on_ground=%d\n", up.pos.x, up.pos.y, up.pos.z, int(up.on_ground));
        check(std::fabs(up.pos.y - 1.2f) < 0.03f && up.pos.z < -12.0f, "player walks up the steps onto the 1.2 m platform");
        check(up.on_ground, "player is grounded on the platform");

        // Every spawn point is free and on the floor.
        int bad = 0;
        for (const Vec3& sp : map.spawns) {
            Vec3 below = sp;
            below.y -= 0.05f;
            if (player_overlaps_map(map, sp) || !player_overlaps_map(map, below)) ++bad;
        }
        check(bad == 0, "all 8 spawn points are free and stand on the floor");
    }

    std::printf("\nSUMMARY: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
