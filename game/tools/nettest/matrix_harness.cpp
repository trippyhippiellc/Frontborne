// Frontborne network test matrix harness: real protocol clients against a real server
// (FrontborneServer --offline), normally through tools/nettest/proxy.py to add latency, jitter,
// loss, duplication, reordering and temporary disconnects.
//
// Modes:
//   flow       handshake, room, match, movement, kill, respawn, leave + measured behaviour
//   authority  server-side checks: stale/duplicate Input ticks, teleport clamp, dead position
//              injection, unowned weapon shot, chat flood, room-command flood, malformed message
//   reconnect  client connection cut, timeout, same dev profile rejoins, seat restored mid-match
//
// Usage: matrix_harness <mode> <a_port> <b_port> [b_control_port] [b_control_ip]
// Output: PASS/FAIL lines and one METRICS {json} line. Exit 0 only when every check passed.
#include "Game/Protocol.hpp"
#include "Engine/Net/NetHost.hpp"
#include "Engine/Core/Time.hpp"
#include "Engine/Core/Log.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <thread>
#include <vector>

using namespace lsf;
using namespace lsf::proto;
using eng::net::NetClient;
using eng::net::NetEvent;
using eng::net::Address;
using eng::Vec3;

static int g_checks = 0, g_fail = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_fail;
    std::printf("[%s] %s\n", ok ? "PASS" : "FAIL", what);
    std::fflush(stdout);
}

static double now_s() { return eng::time::now(); }

struct Client {
    NetClient net;
    const char* tag = "";
    bool connected = false, disconnected = false;
    bool server_info = false, welcomed = false, channels_got = false, channel_joined = false;
    bool room_state_got = false, match_load_got = false, begun = false, round_started = false, left = false;
    bool match_over_got = false;
    int welcome_count = 0, spawn_count = 0, damage_to_me = 0, kill_count = 0, room_state_count = 0;
    u16 my_id = 0;
    u32 tick = 0;
    ServerInfo info;
    ChannelList channels;
    RoomState room;
    MatchLoad load;
    std::map<u32, PlayerSnap> snaps;
    std::set<u32> last_snap_ids;   // ids carried by the newest Snapshot only
    std::map<u32, Spawn> spawns;
    std::vector<u32> snap_ticks;
    std::vector<double> snap_times;
    std::vector<float> snap_round_times;
    std::vector<Vec3> own_track;   // own position as snapshots reported it (after spawn)
    std::map<u32, double> last_spawn_time;
    std::vector<std::string> notices;
    std::vector<u32> damage_events;
    std::string refused, disconnect_reason;
    int malformed_ok = 0;
    int shot_fx = 0, grenade_fx = 0;
    u16 last_shot_fx = kNoWeapon, last_grenade_fx = kNoWeapon;

    void setup(const char* t, u32 ip) { tag = t; net.set_local_ip(ip); }
    void send(std::vector<u8> msg, bool reliable = true) { net.send(std::move(msg), reliable); }

    void reset_observ() {
        room_state_got = false; match_load_got = false; begun = false; round_started = false; left = false;
        snap_ticks.clear(); snap_times.clear(); snap_round_times.clear(); own_track.clear();
        room_state_count = 0; welcome_count = 0; spawn_count = 0; kill_count = 0; damage_to_me = 0;
        shot_fx = 0; grenade_fx = 0; last_shot_fx = kNoWeapon; last_grenade_fx = kNoWeapon;
    }

    void pump(double now) {
        std::vector<NetEvent> evs;
        net.poll(now, evs);
        for (auto& e : evs) {
            if (e.type == NetEvent::Type::Connected) connected = true;
            else if (e.type == NetEvent::Type::Disconnected) { disconnected = true; disconnect_reason = e.reason; }
            else if (e.type == NetEvent::Type::Message) on_message(e.data, now);
        }
        net.flush(now);
    }

    void on_message(const std::vector<u8>& data, double now) {
        switch (peek_id(data)) {
            case Msg::ServerInfo: { ServerInfo m; if (decode(data, m)) { info = m; server_info = true; } break; }
            case Msg::ManifestPart: { Ready r; r.manifest = info.manifest; send(encode(r)); break; }
            case Msg::Welcome: { Welcome m; if (decode(data, m)) { ++welcome_count; welcomed = true; my_id = m.session; } break; }
            case Msg::Refused: { Refused m; if (decode(data, m)) refused = m.reason; break; }
            case Msg::Notice: { Notice m; if (decode(data, m)) notices.push_back(m.text); break; }
            case Msg::ChannelList: { ChannelList m; if (decode(data, m)) { channels = m; channels_got = true; } break; }
            case Msg::ChannelJoined: { channel_joined = true; break; }
            case Msg::RoomState: { RoomState m; if (decode(data, m)) { room = m; room_state_got = true; ++room_state_count; } break; }
            case Msg::RoomLeft: { left = true; break; }
            case Msg::MatchLoad: {
                MatchLoad m; if (decode(data, m)) { load = m; match_load_got = true; LoadDone d; send(encode(d)); }
                break;
            }
            case Msg::MatchBegin: { begun = true; break; }
            case Msg::RoundStart: { round_started = true; break; }
            case Msg::Spawn: {
                Spawn m; if (decode(data, m)) {
                    ++spawn_count; spawns[m.player] = m; last_spawn_time[m.player] = now;
                    if (m.player == my_id) own_track.clear();
                }
                break;
            }
            case Msg::Snapshot: {
                Snapshot m; if (!decode(data, m)) break;
                snap_ticks.push_back(m.tick);
                snap_times.push_back(now);
                snap_round_times.push_back(m.round_time);
                last_snap_ids.clear();
                for (auto& p : m.players) {
                    last_snap_ids.insert(p.id);
                    snaps[p.id] = p;
                    if (p.id == my_id && (p.flags & kFlagAlive)) {
                        // A new life restarts the monotonic trail.
                        if (!own_track.empty() && last_spawn_time[my_id] >= now - 0.06) own_track.clear();
                        own_track.push_back(p.position);
                    }
                }
                break;
            }
            case Msg::Damage: {
                Damage m; if (decode(data, m)) { damage_events.push_back(m.victim); if (m.victim == my_id) ++damage_to_me; }
                break;
            }
            case Msg::Kill: { Kill m; if (decode(data, m)) ++kill_count; break; }
            case Msg::ShotFx: { ShotFx m; if (decode(data, m)) { ++shot_fx; last_shot_fx = m.weapon; } break; }
            case Msg::GrenadeFx: { GrenadeFx m; if (decode(data, m)) { ++grenade_fx; last_grenade_fx = m.weapon; } break; }
            default: break;
        }
    }
};

static void pump_both(Client* a, Client* b = nullptr, Client* c = nullptr, int ms = 2) {
    const double t = now_s();
    if (a) a->pump(t);
    if (b) b->pump(t);
    if (c) c->pump(t);
    if (ms > 0) std::this_thread::sleep_for(std::chrono::milliseconds(ms));
}

static bool wait_for(int timeout_ms, const std::function<bool()>& cond, Client* a, Client* b = nullptr) {
    const double start = now_s();
    while ((now_s() - start) * 1000.0 < timeout_ms) {
        pump_both(a, b);
        if (cond()) return true;
    }
    return cond();
}

static bool join_server(Client& c, Client* other, u16 port, const char* profile) {
    auto addr = Address::resolve("127.0.0.1:" + std::to_string(port), port);
    if (!addr) return false;
    c.net.connect(*addr, kProtocolVersion, now_s());
    if (!wait_for(5000, [&] { return c.connected || c.disconnected; }, &c, other)) return false;
    if (!c.connected) return false;
    Hello h; h.version = kProtocolVersion; h.platform = u8(Platform::Linux); h.build = kBuildNumber; h.caps = 0;
    c.send(encode(h));
    if (!wait_for(5000, [&] { return c.server_info || c.disconnected; }, &c, other)) return false;
    Join j; j.ticket = std::string("frontborne-dev:") + profile;
    c.send(encode(j));
    if (!wait_for(12000, [&] { return c.welcomed || c.disconnected; }, &c, other)) return false;
    wait_for(3000, [&] { return c.channels_got || c.disconnected; }, &c, other);
    return c.welcomed && c.channels_got;
}

static u8 pick_channel(Client& c) {
    for (auto& ch : c.channels.channels) if (ch.allowed && ch.name.find("Free Channel") != std::string::npos) return ch.id;
    for (auto& ch : c.channels.channels) if (ch.allowed) return ch.id;
    return 0;
}

static bool enter_room_and_start(Client& a, Client& b) {
    const u8 ch = pick_channel(a);
    if (!ch) return false;
    JoinChannel jc; jc.id = ch;
    a.send(encode(jc));
    wait_for(4000, [&] { return a.channel_joined; }, &a, &b);
    b.send(encode(jc));
    wait_for(4000, [&] { return b.channel_joined; }, &a, &b);
    if (!a.channel_joined || !b.channel_joined) return false;
    CreateRoom cr;
    cr.settings.title = "Nettest";
    cr.settings.mode = Mode::SingleBattle;
    cr.settings.map = "brickyard";
    cr.settings.max_players = 4;
    cr.settings.goal = 20;
    cr.settings.minutes = 10;
    cr.settings.view_mode = ViewMode::FirstPerson;
    cr.settings.observers = true;
    cr.settings.free_join = true;
    cr.settings.team_balance = true;
    cr.settings.time_of_day = TimeOfDay::Day;
    cr.settings.bots = 0;
    cr.settings.bot_skill = 1;
    a.send(encode(cr));
    if (!wait_for(6000, [&] { return a.room_state_got && a.room.id != 0; }, &a, &b)) return false;
    JoinRoom jr; jr.id = a.room.id;
    b.send(encode(jr));
    if (!wait_for(6000, [&] { return b.room_state_got && b.room.id == a.room.id; }, &a, &b)) return false;
    wait_for(3000, [&] { return a.room.members.size() == 2; }, &a, &b);
    SetReady sr; sr.ready = true;
    b.send(encode(sr));
    wait_for(3000, [&] {
        for (auto& m : a.room.members) if (m.id == b.my_id && m.state == u8(SlotState::Ready)) return true;
        return false;
    }, &a, &b);
    a.send(encode(StartMatch{}));
    if (!wait_for(8000, [&] { return a.match_load_got && b.match_load_got; }, &a, &b)) return false;
    if (!wait_for(10000, [&] { return a.begun && b.begun && a.round_started && b.round_started; }, &a, &b)) return false;
    if (!wait_for(6000, [&] {
            return a.spawns.count(a.my_id) && a.spawns.count(b.my_id) && b.spawns.count(a.my_id) && b.spawns.count(b.my_id) &&
                   a.snaps.count(a.my_id) && a.snaps.count(b.my_id) && b.snaps.count(a.my_id) && b.snaps.count(b.my_id);
        }, &a, &b)) return false;
    return true;
}

static Input make_input(Client& c, Vec3 pos, float yaw, float pitch, u16 flags, u16 buttons, u8 weapon_slot = 0) {
    Input in;
    in.tick = ++c.tick;
    in.position = pos; in.velocity = {};
    in.yaw = yaw; in.pitch = pitch;
    in.flags = flags; in.weapon_slot = weapon_slot; in.buttons = buttons;
    return in;
}

// Move Alpha back to `target` in small steps (after the measurement walk), so the combat check
// starts from the spawn area where the approach has a clear line of sight.
static void walk_a_to(Client& a, Client& b, Vec3 target, double timeout_s) {
    const double start = now_s();
    double last = 0, pt = start;
    Vec3 apos = a.snaps[a.my_id].position;
    while (now_s() - start < timeout_s) {
        Vec3 d{target.x - apos.x, 0, target.z - apos.z};
        const float dist = length(d);
        if (dist <= 15.0f) break;
        const double t = now_s(); const float dt = float(t - pt); pt = t;
        Vec3 dir = normalize(d);
        const float mv = std::min(730.0f * dt, dist);
        apos = apos + Vec3{dir.x * mv, 0, dir.z * mv};
        if (t - last >= 0.033) {
            last = t;
            a.send(encode(make_input(a, apos, forward_to_yaw(dir), 0, kFlagAlive | kFlagOnGround, 0)), false);
        }
        pump_both(&a, &b);
    }
    for (int i = 0; i < 20; ++i) pump_both(&a, &b);
    const Vec3 ap = a.snaps[a.my_id].position;
    if (length(Vec3{target.x - ap.x, 0, target.z - ap.z}) > 40.0f)
        std::printf("  walk_a_to short: target=(%.0f,%.0f,%.0f) snapshot_end=(%.0f,%.0f,%.0f)\n",
                    target.x, target.y, target.z, ap.x, ap.y, ap.z);
}

// Move Alpha to within `want` cm of Bravo and shoot him until a kill message arrives.
static bool kill_bravo(Client& a, Client& b, double timeout_s, u16& primary, u16& aid, u16& bid) {
    const MatchPlayer* aP = nullptr;
    for (auto& p : a.load.players) if (p.id == a.my_id) aP = &p;
    primary = aP ? aP->loadout[0] : 0;
    aid = a.my_id; bid = b.my_id;
    const WeaponDef* wd = weapon(primary);
    Vec3 apos = a.snaps[aid].position, bpos = a.snaps[bid].position;
    double last = 0;
    auto send_in = [&](Vec3 ap, Vec3 bp, float yaw, float pitch, u16 buttons) {
        const double t = now_s();
        if (t - last < 0.033) return;
        last = t;
        a.send(encode(make_input(a, ap, yaw, pitch, kFlagAlive | kFlagOnGround, buttons)), false);
        b.send(encode(make_input(b, bp, 0, 0, kFlagAlive | kFlagOnGround, 0)), false);
    };
    // Approach Bravo in small steps. Spawn points on a map can be far apart (spawns are picked
    // at random per match), so allow for the longest walk and move just under kMaxSpeed.
    double t0 = now_s(), pt = t0;
    while (now_s() - t0 < 16.0) {
        bpos = b.snaps[bid].position;
        Vec3 d{bpos.x - apos.x, 0, bpos.z - apos.z};
        const float dist = length(d);
        if (dist <= 190.0f) break;
        const double t = now_s(); float dt = float(t - pt); pt = t;
        Vec3 dir = normalize(d);
        const float mv = std::min(730.0f * dt, dist - 180.0f);
        apos = apos + Vec3{dir.x * mv, 0, dir.z * mv};
        send_in(apos, bpos, forward_to_yaw(dir), 0, 0);
        pump_both(&a, &b);
    }
    int kills0 = b.kill_count;
    const double gap = 60.0 / std::max(1.0f, wd ? wd->rpm : 600.0f) * 1.08;
    double shot_last = now_s() - 1.0;
    const double ts = now_s();
    int shots = 0;
    const size_t dmg0 = b.damage_events.size();
    while (now_s() - ts < timeout_s && b.kill_count == kills0) {
        bpos = b.snaps[bid].position;
        apos = a.snaps[aid].position;
        Vec3 target = bpos + Vec3{0, 120.0f, 0};
        Vec3 origin = apos + Vec3{0, 164.0f, 0};
        Vec3 dir = normalize(target - origin);
        const float yaw = forward_to_yaw(dir), pitch = forward_to_pitch(dir);
        send_in(apos, bpos, yaw, pitch, 0);
        if (now_s() - shot_last >= gap) {
            shot_last = now_s();
            Shoot s; s.tick = a.tick; s.weapon = primary; s.origin = origin; s.direction = dir; s.end = target;
            ShotHit h; h.victim = bid; h.zone = u8(HitZone::Chest); h.point = target; h.wall = 0;
            s.hits.push_back(h);
            a.send(encode(s), true);
            ++shots;
        }
        pump_both(&a, &b);
    }
    if (b.kill_count == kills0) {
        std::printf("  kill timeout: shots=%d damage_to_B=%zu A=(%.0f,%.0f,%.0f) B=(%.0f,%.0f,%.0f) dist=%.0f A_alive=%d B_alive=%d\n",
                    shots, b.damage_events.size() - dmg0, apos.x, apos.y, apos.z, bpos.x, bpos.y, bpos.z,
                    double(length(bpos - apos)), (a.snaps[aid].flags & kFlagAlive) != 0, (b.snaps[bid].flags & kFlagAlive) != 0);
    }
    return b.kill_count > kills0;
}

static void print_metrics(const std::string& json) {
    std::printf("METRICS %s\n", json.c_str());
    std::fflush(stdout);
}

// ── flow ────────────────────────────────────────────────────────────────────────
static int run_flow(u16 pa, u16 pb) {
    std::printf("== flow ==\n");
    eng::net::startup();
    Client a, b;
    a.setup("Alpha", 0x7F000002u);
    b.setup("Bravo", 0x7F000003u);
    check(join_server(a, &b, pa, "Alpha"), "A connects, hello, dev-ticket join, channel list");
    check(join_server(b, &a, pb, "Bravo"), "B connects, hello, dev-ticket join, channel list");
    check(enter_room_and_start(a, b), "room create/join/ready/start, MatchLoad, MatchBegin, RoundStart, both spawn");

    // Measurement window: walk +X at 200 cm/s for 2.6 s, sending inputs at 33 Hz.
    std::printf("== measuring ==\n");
    for (auto* c : {&a, &b}) { c->snap_ticks.clear(); c->snap_times.clear(); c->snap_round_times.clear(); c->own_track.clear(); }
    Vec3 apos = a.snaps[a.my_id].position;
    const Vec3 a_start = apos;
    const double t_start = now_s();
    double prev_t = t_start, last_in = 0;
    while (now_s() - t_start < 2.6) {
        const double t = now_s();
        const float dt = float(t - prev_t); prev_t = t;
        apos = apos + Vec3{200.0f * dt, 0, 0};
        if (t - last_in >= 0.033) {
            last_in = t;
            a.send(encode(make_input(a, apos, 0, 0, kFlagAlive | kFlagOnGround, 0)), false);
        }
        pump_both(&a, &b);
    }
    const Vec3 a_sent = apos;
    // Let the last inputs land.
    for (int i = 0; i < 30; ++i) pump_both(&a, &b);

    // Snapshot cadence and round-time drift (Alpha's view).
    double interval_sum = 0, interval_max = 0;
    int interval_n = 0;
    for (size_t i = 1; i < a.snap_times.size(); ++i) {
        const double d = a.snap_times[i] - a.snap_times[i - 1];
        if (d > 0.2) continue;   // skip a stall gap between phases
        interval_sum += d; ++interval_n; interval_max = std::max(interval_max, d);
    }
    const double rate = interval_n > 0 ? double(interval_n) / std::max(0.001, interval_sum) : 0.0;
    double tick_rate = 0;
    if (a.snap_ticks.size() >= 2) {
        const double elapsed = a.snap_times.back() - a.snap_times.front();
        const u32 dtick = a.snap_ticks.back() - a.snap_ticks.front();
        if (elapsed > 0.1 && dtick < 100000) tick_rate = double(dtick) / elapsed;
    }
    double drift_max = 0;
    if (!a.snap_round_times.empty()) {
        const float rt0 = a.snap_round_times.front();
        const double t0 = a.snap_times.front();
        for (size_t i = 1; i < a.snap_round_times.size(); ++i) {
            const double expected = double(rt0) - (a.snap_times[i] - t0);
            drift_max = std::max(drift_max, std::fabs(double(a.snap_round_times[i]) - expected));
        }
    }
    // Backsteps: the server's own position moving backwards along the walk (a reordered or stale
    // input applied after a newer one, or a rubber-band correction).
    int backsteps = 0; float backstep_max = 0;
    for (size_t i = 1; i < a.own_track.size(); ++i) {
        const float dx = a.own_track[i].x - a.own_track[i - 1].x;
        if (dx < -1.0f) { ++backsteps; backstep_max = std::max(backstep_max, -dx); }
    }
    const float server_x = a.snaps[a.my_id].position.x;
    const float sent_dx = a_sent.x - a_start.x;
    const float server_dx = server_x - a_start.x;
    const float lag_cm = std::fabs(a_sent.x - server_x);
    double rtt = a.net.stats() ? double(a.net.stats()->rtt) : 0.0;
    double loss = a.net.stats() ? double(a.net.stats()->loss) : 0.0;
    std::printf("  snapshots=%zu rate=%.1f/s avg_interval=%.1fms max_interval=%.1fms tick_rate=%.1fHz rtt=%.0fms loss=%.2f\n",
                a.snap_times.size(), rate, interval_n ? 1000.0 * interval_sum / interval_n : 0.0, interval_max * 1000.0, tick_rate, rtt * 1000.0, loss * 100.0);
    std::printf("  walk sent=%.1fcm server=%.1fcm lag=%.1fcm backsteps=%d max_backstep=%.1fcm drift_max=%.2fs\n",
                sent_dx, server_dx, lag_cm, backsteps, backstep_max, drift_max);
    check(!a.disconnected && !b.disconnected, "both clients stay connected through the measurement window");
    check(a.snap_times.size() >= 10, "snapshots keep arriving");
    check(rate > 10.0 && rate < 30.0, "snapshot rate is about 20 Hz");
    check(server_dx > 100.0f && server_dx < sent_dx * 1.25f + 80.0f, "server accepted the walk within its speed clamp");
    check(backsteps == 0, "server position never moves backwards while walking forward");
    check(drift_max < 0.75, "round clock stays within 0.75 s of the local countdown");

    // Combat: kill, respawn. Go back to the spawn point first so the approach has clear sight.
    walk_a_to(a, b, a_start, 4.0);
    u16 primary = 0, aid = 0, bid = 0;
    check(kill_bravo(a, b, 14.0, primary, aid, bid), "shots are accepted and a kill is reported");
    const int spawns_before = b.spawn_count;
    const bool respawned = wait_for(9000, [&] { return b.spawn_count > spawns_before && b.snaps[bid].health == 100 && (b.snaps[bid].flags & kFlagAlive); }, &a, &b);
    check(respawned, "victim respawns with 100 HP and is alive in snapshots");

    // Leave cleanly.
    a.send(encode(LeaveRoom{}));
    check(wait_for(4000, [&] { return a.left; }, &a, &b), "client leaves the room cleanly");

    char buf[1400];
    std::snprintf(buf, sizeof buf,
                  "{\"mode\":\"flow\",\"snapshots\":%zu,\"snap_rate_hz\":%.2f,\"snap_interval_avg_ms\":%.2f,\"snap_interval_max_ms\":%.2f,"
                  "\"server_tick_rate_hz\":%.2f,\"rtt_ms\":%.1f,\"reported_loss\":%.4f,\"sent_cm\":%.1f,\"server_cm\":%.1f,"
                  "\"lag_cm\":%.1f,\"backsteps\":%d,\"backstep_max_cm\":%.2f,\"clock_drift_max_s\":%.3f,\"checks\":%d,\"failed\":%d}",
                  a.snap_times.size(), rate, interval_n ? 1000.0 * interval_sum / interval_n : 0.0, interval_max * 1000.0, tick_rate,
                  rtt * 1000.0, loss, sent_dx, server_dx, lag_cm, backsteps, backstep_max, drift_max, g_checks, g_fail);
    print_metrics(buf);
    a.net.disconnect("done"); b.net.disconnect("done");
    for (int i = 0; i < 10; ++i) pump_both(&a, &b, nullptr, 5);
    return g_fail == 0 ? 0 : 1;
}

// ── authority ───────────────────────────────────────────────────────────────────
static int run_authority(u16 pa, u16 pb) {
    std::printf("== authority ==\n");
    eng::net::startup();
    Client a, b;
    a.setup("Alpha", 0x7F000002u);
    b.setup("Bravo", 0x7F000003u);
    check(join_server(a, &b, pa, "Alpha"), "A joins");
    check(join_server(b, &a, pb, "Bravo"), "B joins");
    check(enter_room_and_start(a, b), "room and match start");
    const u32 aid = a.my_id, bid = b.my_id;

    auto send_a = [&](Vec3 pos, u16 flags, u16 buttons, u32 tick_override, bool use_override) {
        Input in = make_input(a, pos, 0, 0, flags, buttons);
        if (use_override) in.tick = tick_override;
        a.send(encode(in), false);
    };
    // 1. Stale and duplicate Input ticks are dropped; a newer tick is applied and clamped.
    auto next_snap = [&](size_t& before, double ms = 0.7) {
        before = a.snap_times.size();
        wait_for(int(ms * 1000), [&] { return a.snap_times.size() >= before + 2; }, &a, &b);
    };
    size_t sn = 0;
    for (int i = 0; i < 20; ++i) pump_both(&a, &b);
    Vec3 p0 = a.snaps[aid].position;
    next_snap(sn);
    send_a(p0 + Vec3{20, 0, 0}, kFlagAlive | kFlagOnGround, 0, 0, false);   // tick T
    const u32 tick_T = a.tick;
    next_snap(sn);
    const Vec3 s_after_T = a.snaps[aid].position;
    check(length(s_after_T - p0) > 5.0f && length(s_after_T - p0) < 400.0f, "a newer tick is accepted within the allowance");
    // Duplicate the same tick with a 2000 cm jump: must be ignored.
    next_snap(sn);
    const Vec3 s_before_dup = a.snaps[aid].position;
    send_a(s_before_dup + Vec3{2000, 0, 0}, kFlagAlive | kFlagOnGround, 0, tick_T, true);
    wait_for(300, [&] { return false; }, &a, &b);
    const Vec3 s_after_dup = a.snaps[aid].position;
    const float dup_move = length(s_after_dup - s_before_dup);
    // Older tick (T-1) with another jump: must be ignored too.
    next_snap(sn);
    const Vec3 s_before_stale = a.snaps[aid].position;
    send_a(s_before_stale + Vec3{-2000, 0, 0}, kFlagAlive | kFlagOnGround, 0, tick_T - 1, true);
    wait_for(300, [&] { return false; }, &a, &b);
    const Vec3 s_after_stale = a.snaps[aid].position;
    check(length(s_after_stale - s_before_stale) < 60.0f, "older Input tick is ignored (out-of-order delivery)");
    // Newer tick with a huge teleport: clamped, never 5000 cm.
    next_snap(sn);
    const Vec3 s_before_tele = a.snaps[aid].position;
    send_a(s_before_tele + Vec3{5000, 0, 0}, kFlagAlive | kFlagOnGround, 0, 0, false);
    wait_for(300, [&] { return false; }, &a, &b);
    const Vec3 s_after_tele = a.snaps[aid].position;
    const float tele_move = length(s_after_tele - s_before_tele);
    std::printf("  teleport request 5000cm -> server moved %.1fcm\n", tele_move);
    check(tele_move < 1500.0f, "teleport is clamped to the speed allowance");

    // 2. Dead soldier cannot move his body by input; respawn ignores the injected place.
    u16 primary = 0, aid2 = 0, bid2 = 0;
    check(kill_bravo(a, b, 14.0, primary, aid2, bid2), "Bravo is killed for the dead-input check");
    for (int i = 0; i < 6; ++i) {
        b.send(encode(make_input(b, Vec3{9999, 0, 9999}, 0, 0, kFlagAlive | kFlagOnGround, 0)), false);
        pump_both(&a, &b, nullptr, 30);
    }
    const int sp0 = b.spawn_count;
    const bool resp = wait_for(9000, [&] { return b.spawn_count > sp0 && (b.snaps[bid].flags & kFlagAlive); }, &a, &b);
    const Vec3 respawn_pos = b.snaps[bid].position;
    check(resp, "Bravo respawns");
    check(length(respawn_pos - Vec3{9999, 0, 9999}) > 1000.0f && length(respawn_pos - Vec3{9999, 0, 9999}) < 20000.0f,
          "dead soldier's injected position is not used (server spawn applies)");

    // 3. Shot with a weapon the shooter does not carry: rejected (no damage on Bravo).
    b.snaps.clear();
    for (int i = 0; i < 10; ++i) pump_both(&a, &b);
    const Vec3 bpos = b.snaps[bid].position, apos = a.snaps[aid].position;
    const size_t dmg0 = b.damage_events.size();
    {
        Shoot s; s.tick = a.tick; s.weapon = 9999; s.origin = apos + Vec3{0, 164.0f, 0};
        Vec3 target = bpos + Vec3{0, 120.0f, 0};
        s.direction = normalize(target - s.origin); s.end = target;
        ShotHit h; h.victim = bid; h.zone = u8(HitZone::Chest); h.point = target; h.wall = 0;
        s.hits.push_back(h);
        a.send(encode(s), true);
    }
    // Also a real carried weapon fired at a victim the server says is not in sight (far away / through map):
    // here simply confirm the unknown weapon produced no damage.
    for (int i = 0; i < 40; ++i) pump_both(&a, &b);
    bool unowned_hit = false;
    for (size_t i = dmg0; i < b.damage_events.size(); ++i) if (b.damage_events[i] == bid) unowned_hit = true;
    check(!unowned_hit, "shoot with an unowned weapon id is rejected");

    // 3b. Shoot and Throw require the weapon in hand to be the one named (patch 2808): a carried
    //     gun on the sling and a carried grenade not in hand are rejected; the same weapon in
    //     hand is accepted (ShotFx / GrenadeFx reach Bravo).
    //     Walk Alpha up to Bravo's respawn so an accepted shot can see and hit him.
    {
        const double t0 = now_s();
        double last = 0, pt = t0;
        Vec3 ap = a.snaps[aid].position;
        while (now_s() - t0 < 16.0) {
            const Vec3 bp = b.snaps[bid].position;
            const Vec3 d{bp.x - ap.x, 0, bp.z - ap.z};
            const float dist = length(d);
            if (dist <= 220.0f) break;
            const double t = now_s(); const float dt = float(t - pt); pt = t;
            const Vec3 dir = normalize(d);
            const float mv = std::min(730.0f * dt, dist - 210.0f);
            ap = ap + Vec3{dir.x * mv, 0, dir.z * mv};
            if (t - last >= 0.033) {
                last = t;
                a.send(encode(make_input(a, ap, forward_to_yaw(dir), 0, kFlagAlive | kFlagOnGround, 0)), false);
            }
            pump_both(&a, &b);
        }
        for (int i = 0; i < 20; ++i) pump_both(&a, &b);
    }
    const MatchPlayer* aP = nullptr;
    for (auto& p : a.load.players) if (p.id == aid) aP = &p;
    const u16 primary_w = aP ? aP->loadout[0] : kNoWeapon;
    u16 sidearm = aP ? aP->loadout[1] : kNoWeapon;
    int frag_cell = -1;
    u16 frag = kNoWeapon;
    if (aP) {
        for (int c = int(kFirstThrowCell); c < int(kLoadoutSlots); ++c) {
            const WeaponDef* w = weapon(aP->loadout[c]);
            if (w && w->klass == WeaponClass::Grenade) { frag_cell = c; frag = aP->loadout[c]; break; }
        }
    }
    const WeaponDef* side_def = weapon(sidearm);
    check(sidearm != kNoWeapon && side_def && side_def->klass != WeaponClass::Grenade && frag_cell >= 0,
          "kit carries a sidearm (cell 1) and a grenade in a throw cell");
    auto send_slot = [&](u8 slot) {
        const Vec3 pos = a.snaps[aid].position;
        a.send(encode(make_input(a, pos, 0, 0, kFlagAlive | kFlagOnGround, 0, slot)), false);
    };
    auto send_shot_at_bravo = [&](u16 wid) {
        const Vec3 origin = a.snaps[aid].position + Vec3{0, 164.0f, 0};
        const Vec3 target = b.snaps[bid].position + Vec3{0, 120.0f, 0};
        const Vec3 dir = normalize(target - origin);
        Shoot s; s.tick = a.tick; s.weapon = wid; s.origin = origin; s.direction = dir; s.end = target;
        ShotHit h; h.victim = bid; h.zone = u8(HitZone::Chest); h.point = target; h.wall = 0;
        s.hits.push_back(h);
        a.send(encode(s), true);
    };
    auto send_throw = [&](u16 wid) {
        const Vec3 eye = a.snaps[aid].position + Vec3{0, 164.0f, 0};
        Throw t; t.weapon = wid; t.origin = eye + Vec3{55, 0, 0}; t.velocity = Vec3{0, 200.0f, 1000.0f};
        a.send(encode(t), true);
    };
    const bool primary_in_hand = wait_for(1000, [&] { return a.snaps[aid].weapon == primary_w; }, &a, &b);
    check(primary_in_hand, "primary is in hand before the hand-slot checks");
    {
        const int fx0 = b.shot_fx;
        const size_t d0 = b.damage_events.size();
        send_shot_at_bravo(sidearm);
        for (int i = 0; i < 40; ++i) pump_both(&a, &b);
        bool hit = false;
        for (size_t i = d0; i < b.damage_events.size(); ++i) if (b.damage_events[i] == bid) hit = true;
        check(b.shot_fx == fx0 && !hit, "shoot with a carried sidearm that is not in hand is rejected");
    }
    send_slot(1);
    check(wait_for(1500, [&] { return a.snaps[aid].weapon == sidearm; }, &a, &b), "Input::weapon_slot = 1 puts the sidearm in hand");
    {
        const int fx0 = b.shot_fx;
        send_shot_at_bravo(sidearm);
        const bool got = wait_for(800, [&] { return b.shot_fx > fx0; }, &a, &b);
        check(got && b.last_shot_fx == sidearm, "shoot with the sidearm in hand is accepted (ShotFx seen by Bravo)");
    }
    {
        const int g0 = b.grenade_fx;
        send_throw(frag);
        for (int i = 0; i < 40; ++i) pump_both(&a, &b);
        check(b.grenade_fx == g0, "throw with a carried grenade that is not in hand is rejected");
    }
    send_slot(u8(frag_cell < 0 ? 0 : frag_cell));
    check(wait_for(1500, [&] { return a.snaps[aid].weapon == frag; }, &a, &b), "Input::weapon_slot = the grenade cell puts the grenade in hand");
    {
        const int g0 = b.grenade_fx;
        send_throw(frag);
        const bool got = wait_for(800, [&] { return b.grenade_fx > g0; }, &a, &b);
        check(got && b.last_grenade_fx == frag, "throw with the grenade in hand is accepted (GrenadeFx seen by Bravo)");
    }

    // 4. Chat flood is rate limited.
    a.notices.clear();
    for (int i = 0; i < 12; ++i) { Chat c; c.scope = u8(ChatScope::Room); c.text = "flood test"; a.send(encode(c)); }
    for (int i = 0; i < 40; ++i) pump_both(&a, &b);
    bool slowed = false;
    for (auto& n : a.notices) if (n.find("Slow down") != std::string::npos) slowed = true;
    check(slowed, "chat flood is rate limited with a warning");

    // 5. Room command flood: 80 rapid SetLoadout commands (each accepted one sends a Profile
    //    and a RoomState); the server's command bucket throttles the churn to a bounded number.
    a.room_state_count = 0;
    for (int i = 0; i < 80; ++i) { SetLoadout sl; sl.force = 0; a.send(encode(sl)); }
    wait_for(500, [&] { return false; }, &a, &b);
    const int rs = a.room_state_count;
    std::printf("  room-state replies to 80 rapid SetLoadout: %d\n", rs);
    check(rs >= 3 && rs <= 40, "room command flood is throttled (bounded RoomState broadcasts)");

    // 6. Malformed message is ignored; the session keeps working.
    {
        std::vector<u8> junk;
        junk.push_back(u8(Msg::Shoot));
        for (int i = 0; i < 6; ++i) junk.push_back(0xFF);
        a.send(junk, true);
        std::vector<u8> bad(1, 0);   // message id 0: not a message
        a.send(bad, true);
    }
    const u32 tick_before = a.snap_ticks.empty() ? 0 : a.snap_ticks.back();
    for (int i = 0; i < 40; ++i) pump_both(&a, &b);
    const u32 tick_after = a.snap_ticks.empty() ? 0 : a.snap_ticks.back();
    check(tick_after > tick_before && !a.disconnected, "malformed messages are ignored and the session continues");

    char buf[1200];
    std::snprintf(buf, sizeof buf,
                  "{\"mode\":\"authority\",\"dup_move_cm\":%.1f,\"stale_move_cm\":%.1f,\"teleport_move_cm\":%.1f,\"room_state_replies\":%d,\"checks\":%d,\"failed\":%d}",
                  dup_move, length(s_after_stale - s_after_dup), tele_move, rs, g_checks, g_fail);
    print_metrics(buf);
    a.net.disconnect("done"); b.net.disconnect("done");
    return g_fail == 0 ? 0 : 1;
}

// ── reconnect ───────────────────────────────────────────────────────────────────
static int run_reconnect(u16 pa, u16 pb, u16 b_control) {
    std::printf("== reconnect ==\n");
    eng::net::startup();
    Client a, b;
    a.setup("Alpha", 0x7F000002u);
    b.setup("Bravo", 0x7F000003u);
    check(join_server(a, &b, pa, "Alpha"), "A joins");
    check(join_server(b, &a, pb, "Bravo"), "B joins");
    check(enter_room_and_start(a, b), "room and match start");
    const u32 old_b = b.my_id, aid = a.my_id;
    for (int i = 0; i < 20; ++i) pump_both(&a, &b);

    // Cut B's link for 14 s: longer than the 12 s connection timeout, shorter than the 45 s
    // reconnect grace the server keeps the seat for.
    eng::net::UdpSocket ctrl;
    if (!ctrl.open(0, 0x7F000001u)) { check(false, "control socket opens"); return 1; }
    auto caddr = Address::resolve("127.0.0.1:" + std::to_string(b_control), b_control);
    const char* cut = "cut 14";
    ctrl.send(*caddr, reinterpret_cast<const u8*>(cut), std::strlen(cut));
    std::printf("  cut B's link; waiting for client timeout...\n");
    const double cut_at = now_s();
    const bool timed_out = wait_for(17000, [&] { return b.disconnected; }, &a, &b);
    const double timeout_s = now_s() - cut_at;
    std::printf("  B disconnected after %.1f s: '%s'\n", timeout_s, b.disconnect_reason.c_str());
    check(timed_out, "client detects the dead link (connection timeout)");
    check(!a.disconnected, "A stays connected while B is cut");
    // The seat is held during the grace: the soldier stays in the match (frozen) until he comes
    // back or the 45 s grace runs out.
    const bool held = wait_for(2500, [&] { return a.last_snap_ids.count(old_b) != 0 && a.last_snap_ids.count(aid) != 0; }, &a);
    check(held, "server keeps the dropped soldier's seat during the reconnect grace");

    // Rejoin with the same dev profile (same account) before the grace runs out.
    Client b2;
    b2.setup("Bravo2", 0x7F000004u);
    for (auto* c : {&a}) c->snap_ticks.clear();
    const bool rejoined = join_server(b2, &a, pb, "Bravo");
    check(rejoined, "same profile reconnects and is welcomed");
    const bool got_load = wait_for(8000, [&] { return b2.match_load_got; }, &a, &b2);
    check(got_load, "server restores the seat and sends MatchLoad to the returning client");
    const bool in_place = wait_for(8000, [&] {
        return b2.round_started && b2.spawns.count(b2.my_id) && b2.spawns[b2.my_id].here &&
               b2.snaps.count(b2.my_id) && (b2.snaps[b2.my_id].flags & kFlagAlive) && b2.snaps[b2.my_id].health == 100;
    }, &a, &b2);
    check(in_place, "returning soldier is spawned in place (Spawn here=true, alive, 100 HP)");
    const Spawn* self = b2.spawns.count(b2.my_id) ? &b2.spawns[b2.my_id] : nullptr;
    const float moved = self ? length(self->at - b.snaps[old_b].position) : -1.0f;
    std::printf("  reconnected session %u (was %u), spawn at distance %.1f cm from old position\n", unsigned(b2.my_id), unsigned(old_b), moved);
    check(b2.my_id != old_b && b2.my_id != 0 && b2.load.you == b2.my_id, "MatchLoad names the new session as you");
    // A sees the soldier under the new session id and no longer under the old one.
    const bool a_sees_new = wait_for(5000, [&] { return a.spawns.count(b2.my_id) && a.last_snap_ids.count(b2.my_id) && !a.last_snap_ids.count(old_b); }, &a, &b2);
    check(a_sees_new, "host receives a Spawn for the new session id and snapshots drop the old one");
    bool room_ok = false;
    for (auto& m : a.room.members) if (m.id == b2.my_id) room_ok = true;
    check(room_ok, "host's room list carries the returning seat under the new session id");

    // The returning soldier can move and be hit again (server accepts his new session).
    Vec3 p1 = b2.snaps[b2.my_id].position;
    for (int i = 0; i < 8; ++i) {
        p1 = p1 + Vec3{10, 0, 0};
        b2.send(encode(make_input(b2, p1, 0, 0, kFlagAlive | kFlagOnGround, 0)), false);
        pump_both(&a, &b2, nullptr, 33);
    }
    for (int i = 0; i < 20; ++i) pump_both(&a, &b2);
    const float moved2 = length(b2.snaps[b2.my_id].position - p1);
    check(moved2 < 100.0f && !b2.disconnected, "returning soldier's inputs are accepted under the new session");

    char buf[1000];
    std::snprintf(buf, sizeof buf,
                  "{\"mode\":\"reconnect\",\"cut_to_timeout_s\":%.1f,\"total_s\":%.1f,\"old_session\":%u,\"new_session\":%u,\"spawn_shift_cm\":%.1f,\"checks\":%d,\"failed\":%d}",
                  timeout_s, now_s() - cut_at, unsigned(old_b), unsigned(b2.my_id), moved, g_checks, g_fail);
    print_metrics(buf);
    a.net.disconnect("done"); b2.net.disconnect("done");
    return g_fail == 0 ? 0 : 1;
}

int main(int argc, char** argv) {
    if (argc < 4) {
        std::printf("usage: %s <flow|authority|reconnect> <a_port> <b_port> [b_control_port]\n", argv[0]);
        return 2;
    }
    const std::string mode = argv[1];
    const u16 pa = u16(std::atoi(argv[2]));
    const u16 pb = u16(std::atoi(argv[3]));
    const u16 ctrl = argc > 4 ? u16(std::atoi(argv[4])) : 0;
    int rc = 2;
    if (mode == "flow") rc = run_flow(pa, pb);
    else if (mode == "authority") rc = run_authority(pa, pb);
    else if (mode == "reconnect") rc = run_reconnect(pa, pb, ctrl);
    std::printf("RESULT: %d checks, %d failed\n", g_checks, g_fail);
    return rc;
}
