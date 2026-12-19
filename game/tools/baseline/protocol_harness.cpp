// Frontborne baseline protocol harness: two real clients against a real server process.
// Exercises: connect, Hello/ServerInfo/Join(dev ticket)/Ready/Welcome, channels, room create,
// room join, ready, match start, map load, spawn, movement input, shooting, reload, death, respawn.
#include "Game/Protocol.hpp"
#include "Engine/Net/NetHost.hpp"
#include "Engine/Core/Time.hpp"
#include "Engine/Core/Log.hpp"

#include <chrono>
#include <cstdio>
#include <cstring>
#include <map>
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

struct Client {
    NetClient net;
    const char* tag = "";
    u32 local_ip = 0;
    bool connected = false, disconnected = false;
    std::string disconnect_reason;
    bool server_info = false;
    ServerInfo info;
    bool welcomed = false;
    bool channels_got = false;
    ChannelList channels;
    bool channel_joined = false;
    u8 want_channel = 0;
    bool in_chan = false;
    bool room_state_got = false;
    RoomState room;
    bool match_load_got = false;
    MatchLoad load;
    bool begun = false;
    bool round_started = false;
    int round = 0;
    bool left = false;
    std::map<u32, PlayerSnap> snaps;
    std::map<u32, u16> health;
    std::map<u32, Spawn> spawns;
    int welcome_count = 0, spawn_count = 0, damage_count = 0, kill_count = 0;
    int shotfx_count = 0;
    int damage_to_me = 0;
    u16 last_damage_amount = 0;
    u32 last_killer = 0, last_victim = 0;
    std::vector<std::string> notices;
    u32 tick = 0;
    u16 my_id = 0;
    u32 last_snapshot_tick = 0;

    void setup(const char* t, u32 ip) { tag = t; local_ip = ip; net.set_local_ip(ip); }
    void send(std::vector<u8> msg, bool reliable = true) { net.send(std::move(msg), reliable); }

    void pump(double now) {
        std::vector<NetEvent> evs;
        net.poll(now, evs);
        for (auto& e : evs) {
            if (e.type == NetEvent::Type::Connected) { connected = true; std::printf("  %s: connected\n", tag); }
            else if (e.type == NetEvent::Type::Disconnected) { disconnected = true; disconnect_reason = e.reason; std::printf("  %s: DISCONNECTED (%s)\n", tag, e.reason.c_str()); }
            else if (e.type == NetEvent::Type::Message) on_message(e.data, now);
        }
        net.flush(now);
    }

    void on_message(const std::vector<u8>& data, double now) {
        switch (peek_id(data)) {
            case Msg::ServerInfo: {
                ServerInfo m; if (decode(data, m)) { info = m; server_info = true; std::printf("  %s: ServerInfo name='%s' id=%llu manifest='%s' build=%u\n", tag, m.name.c_str(), (unsigned long long)m.server_id, m.manifest.c_str(), m.build); }
                break;
            }
            case Msg::ManifestPart: {
                ManifestPart m; if (decode(data, m)) std::printf("  %s: ManifestPart %u/%u (%zu bytes)\n", tag, m.index, m.count, m.bytes.size());
                // No packs in this baseline: answer Ready with the announced hash.
                Ready r; r.manifest = info.manifest; send(encode(r));
                break;
            }
            case Msg::Welcome: {
                Welcome m; if (decode(data, m)) { ++welcome_count; welcomed = true; my_id = m.session; std::printf("  %s: Welcome session=%u server='%s' motd='%s'\n", tag, m.session, m.server_name.c_str(), m.motd.c_str()); }
                break;
            }
            case Msg::Refused: {
                Refused m; if (decode(data, m)) std::printf("  %s: REFUSED '%s'\n", tag, m.reason.c_str());
                break;
            }
            case Msg::Notice: {
                Notice m; if (decode(data, m)) { notices.push_back(m.text); std::printf("  %s: Notice(%u) '%s'\n", tag, unsigned(m.kind), m.text.c_str()); }
                break;
            }
            case Msg::ChannelList: {
                ChannelList m; if (decode(data, m)) { channels = m; channels_got = true; std::printf("  %s: ChannelList %zu channels: ", tag, m.channels.size()); for (auto& c : m.channels) std::printf("[%u %s allowed=%d maps=%zu] ", unsigned(c.id), c.name.c_str(), int(c.allowed), c.maps.size()); std::printf("\n"); }
                break;
            }
            case Msg::ChannelJoined: {
                ChannelJoined m; if (decode(data, m)) { channel_joined = true; in_chan = true; std::printf("  %s: ChannelJoined id=%u name='%s'\n", tag, unsigned(m.id), m.name.c_str()); }
                break;
            }
            case Msg::RoomState: {
                RoomState m; if (decode(data, m)) {
                    room = m; room_state_got = true;
                    std::printf("  %s: RoomState id=%u phase=%u title='%s' mode=%u map='%s' members=%zu\n", tag, unsigned(m.id), unsigned(m.phase), m.settings.title.c_str(), unsigned(u8(m.settings.mode)), m.settings.map.c_str(), m.members.size());
                    for (auto& mm : m.members) std::printf("      member #%u '%s' team=%u slot=%u state=%u host=%d\n", mm.id, mm.name.c_str(), unsigned(mm.team), unsigned(mm.slot), unsigned(mm.state), int(mm.host));
                }
                break;
            }
            case Msg::RoomLeft: {
                RoomLeft m; if (decode(data, m)) std::printf("  %s: RoomLeft '%s'\n", tag, m.reason.c_str());
                left = true;
                break;
            }
            case Msg::MatchLoad: {
                MatchLoad m; if (decode(data, m)) {
                    load = m; match_load_got = true;
                    std::printf("  %s: MatchLoad you=%u seed=%u players=%zu map='%s' mode=%u\n", tag, m.you, m.seed, m.players.size(), m.settings.map.c_str(), unsigned(u8(m.settings.mode)));
                    for (auto& p : m.players) std::printf("      player #%u '%s' team=%u force=%u loadout=[%u %u %u %u]\n", p.id, p.name.c_str(), unsigned(p.team), unsigned(p.force), p.loadout[0], p.loadout[1], p.loadout[2], p.loadout[3]);
                    LoadDone d; send(encode(d));
                }
                break;
            }
            case Msg::MatchBegin: {
                MatchBegin m; if (decode(data, m)) { begun = true; std::printf("  %s: MatchBegin tick=%u\n", tag, m.tick); }
                break;
            }
            case Msg::RoundStart: {
                RoundStart m; if (decode(data, m)) { round_started = true; round = m.round; std::printf("  %s: RoundStart round=%u seconds=%.1f\n", tag, unsigned(m.round), double(m.seconds)); }
                break;
            }
            case Msg::Spawn: {
                Spawn m; if (decode(data, m)) {
                    ++spawn_count; spawns[m.player] = m;
                    std::printf("  %s: Spawn player=%u team=%u index=%u health=%u loadout=[%u %u %u %u] here=%d at=(%.1f,%.1f,%.1f)\n", tag, m.player, unsigned(m.team), unsigned(m.index), unsigned(m.health), m.loadout[0], m.loadout[1], m.loadout[2], m.loadout[3], int(m.here), m.at.x, m.at.y, m.at.z);
                }
                break;
            }
            case Msg::Snapshot: {
                Snapshot m; if (decode(data, m)) {
                    last_snapshot_tick = m.tick;
                    for (auto& p : m.players) { snaps[p.id] = p; health[p.id] = p.health; }
                }
                break;
            }
            case Msg::Damage: {
                Damage m; if (decode(data, m)) {
                    ++damage_count; last_damage_amount = m.amount;
                    if (m.victim == my_id) ++damage_to_me;
                    std::printf("  %s: Damage attacker=%u victim=%u amount=%u health_left=%u zone=%u\n", tag, m.attacker, m.victim, unsigned(m.amount), unsigned(m.health), unsigned(m.zone));
                }
                break;
            }
            case Msg::Kill: {
                Kill m; if (decode(data, m)) { ++kill_count; last_killer = m.killer; last_victim = m.victim; std::printf("  %s: Kill killer=%u victim=%u weapon=%u flags=%u\n", tag, m.killer, m.victim, unsigned(m.weapon), unsigned(m.flags)); }
                break;
            }
            case Msg::ShotFx: {
                ShotFx m; if (decode(data, m)) ++shotfx_count;
                break;
            }
            case Msg::Inventory: { InventoryMsg m; if (decode(data, m)) { std::printf("  %s: Inventory weapons=%zu coins=%u\n", tag, m.weapons.size(), m.coins); } break; }
            default: break;
        }
    }
};

static double now_s() { return eng::time::now(); }

static void pump_both(Client& a, Client& b, int ms = 2) {
    double t = now_s();
    a.pump(t);
    b.pump(t);
    std::this_thread::sleep_for(std::chrono::milliseconds(ms));
}

template <typename F>
static bool wait_until(Client& a, Client& b, F cond, int timeout_ms, const char* label) {
    double start = now_s();
    while ((now_s() - start) * 1000.0 < timeout_ms) {
        pump_both(a, b);
        if (cond()) return true;
    }
    std::printf("  TIMEOUT waiting for %s\n", label);
    return false;
}

static void join_flow(Client& c, Client& other, const char* name) {
    c.net.connect(Address::resolve("127.0.0.1:27240", 27240).value(), kProtocolVersion, now_s());
    wait_until(c, other, [&] { return c.connected || c.disconnected; }, 4000, "connect");
    Hello h; h.version = kProtocolVersion; h.platform = u8(Platform::Linux); h.build = kBuildNumber; h.caps = 0;
    c.send(encode(h));
    wait_until(c, other, [&] { return c.server_info || c.disconnected; }, 4000, "ServerInfo");
    Join j; j.ticket = std::string("frontborne-dev:") + name;
    c.send(encode(j));
    wait_until(c, other, [&] { return c.welcomed || c.disconnected; }, 5000, "Welcome");
    wait_until(c, other, [&] { return c.channels_got || c.disconnected; }, 3000, "ChannelList");
}

static Input make_input(Client& c, Vec3 pos, float yaw, float pitch, u16 flags, u16 buttons, Vec3 vel = {}) {
    Input in;
    in.tick = ++c.tick;
    in.position = pos; in.velocity = vel;
    in.yaw = yaw; in.pitch = pitch;
    in.flags = flags; in.weapon_slot = 0; in.buttons = buttons;
    return in;
}

int main(int argc, char** argv) {
    const char* portArg = argc > 1 ? argv[1] : "27240";
    u16 port = u16(std::atoi(portArg));
    eng::net::startup();
    Client a, b;
    a.setup("Alpha", 0x7F000002u);
    b.setup("Bravo", 0x7F000003u);
    std::string addr = "127.0.0.1:" + std::to_string(port);
    auto resolved = Address::resolve(addr, port);
    if (!resolved) { std::printf("bad address\n"); return 2; }

    std::printf("== Handshake ==\n");
    a.net.connect(*resolved, kProtocolVersion, now_s());
    wait_until(a, b, [&] { return a.connected || a.disconnected; }, 4000, "Alpha connect");
    check(a.connected, "server accepts Alpha connect");
    Hello h; h.version = kProtocolVersion; h.platform = u8(Platform::Linux); h.build = kBuildNumber; h.caps = 0;
    a.send(encode(h));
    wait_until(a, b, [&] { return a.server_info || a.disconnected; }, 4000, "ServerInfo");
    check(a.server_info, "server sends ServerInfo");
    Join j; j.ticket = "frontborne-dev:Alpha";
    a.send(encode(j));
    wait_until(a, b, [&] { return a.welcomed || a.disconnected; }, 5000, "Welcome");
    check(a.welcomed, "dev-ticket Join authenticates and server sends Welcome");
    wait_until(a, b, [&] { return a.channels_got || a.disconnected; }, 3000, "ChannelList");
    check(a.channels_got && !a.channels.channels.empty(), "server sends lobby channel list");

    b.net.connect(*resolved, kProtocolVersion, now_s());
    wait_until(a, b, [&] { return b.connected || b.disconnected; }, 4000, "Bravo connect");
    check(b.connected, "server accepts Bravo connect");
    b.send(encode(h));
    wait_until(a, b, [&] { return b.server_info || b.disconnected; }, 4000, "Bravo ServerInfo");
    Join jb; jb.ticket = "frontborne-dev:Bravo";
    b.send(encode(jb));
    wait_until(a, b, [&] { return b.welcomed || b.disconnected; }, 5000, "Bravo Welcome");
    check(b.welcomed, "second dev-ticket client authenticates");
    check(!a.disconnected, "second dev profile does not kick the first (no 'signed in elsewhere')");
    wait_until(a, b, [&] { return b.channels_got || b.disconnected; }, 3000, "Bravo ChannelList");

    // Pick an allowed channel that plays FreeForAll and has maps.
    const ChannelInfo* chosen = nullptr;
    for (auto& c : a.channels.channels) if (c.allowed && c.name.find("Free Channel") != std::string::npos) { chosen = &c; break; }
    if (!chosen) for (auto& c : a.channels.channels) if (c.allowed) { chosen = &c; break; }
    if (!chosen) { std::printf("no allowed channel\n"); return 2; }
    std::printf("== Channel %u '%s' ==\n", unsigned(chosen->id), chosen->name.c_str());
    JoinChannel jc; jc.id = chosen->id;
    a.send(encode(jc));
    wait_until(a, b, [&] { return a.in_chan || a.disconnected; }, 3000, "Alpha JoinChannel");
    b.send(encode(jc));
    wait_until(a, b, [&] { return b.in_chan || b.disconnected; }, 3000, "Bravo JoinChannel");
    check(a.in_chan && b.in_chan, "both clients join a channel");

    std::printf("== Room create/join ==\n");
    CreateRoom cr;
    cr.settings.title = "Baseline Test";
    cr.settings.password = "";
    cr.settings.mode = Mode::SingleBattle;
    cr.settings.map = chosen->maps.empty() ? "brickyard" : chosen->maps.front();
    cr.settings.max_players = 4;
    cr.settings.goal = 20;
    cr.settings.minutes = 10;
    cr.settings.view_mode = ViewMode::FirstPerson;
    cr.settings.observers = true;
    cr.settings.free_join = true;
    cr.settings.team_balance = true;
    cr.settings.time_of_day = TimeOfDay::Day;
    cr.settings.bots = 0; cr.settings.bot_skill = 1;
    cr.settings.no_snipers = false;
    cr.settings.ranked = false;
    a.send(encode(cr));
    wait_until(a, b, [&] { return a.room_state_got || a.disconnected; }, 4000, "Alpha RoomState");
    check(a.room_state_got && a.room.id != 0, "host creates a room and gets RoomState");
    u16 rid = a.room.id;
    std::string map = a.room.settings.map;
    std::printf("  room id=%u map='%s' mode=%u\n", unsigned(rid), map.c_str(), unsigned(u8(a.room.settings.mode)));

    JoinRoom jr; jr.id = rid;
    b.send(encode(jr));
    wait_until(a, b, [&] { return b.room_state_got || b.disconnected; }, 4000, "Bravo RoomState");
    check(b.room_state_got && b.room.id == rid, "second client joins the room");
    wait_until(a, b, [&] { return a.room.members.size() == 2 || a.disconnected; }, 3000, "Alpha sees 2 members");
    check(a.room.members.size() == 2, "room lists both members");
    check(a.room.settings.mode == Mode::SingleBattle, "room mode is SingleBattle (solo free-for-all, respawn)");

    SetReady sr; sr.ready = true;
    b.send(encode(sr));
    wait_until(a, b, [&] {
        for (auto& m : a.room.members) if (m.id == b.my_id && m.state == u8(SlotState::Ready)) return true;
        return false;
    }, 3000, "Bravo ready");
    bool b_ready = false;
    for (auto& m : a.room.members) if (m.id == b.my_id && m.state == u8(SlotState::Ready)) b_ready = true;
    check(b_ready, "guest ready state reaches the host");

    std::printf("== Match start ==\n");
    a.send(encode(StartMatch{}));
    wait_until(a, b, [&] { return a.match_load_got && b.match_load_got; }, 6000, "MatchLoad both");
    check(a.match_load_got && b.match_load_got, "both clients receive MatchLoad");
    check(a.load.players.size() == 2 && b.load.players.size() == 2, "MatchLoad lists both players");
    wait_until(a, b, [&] { return (a.begun && b.begun) || a.disconnected || b.disconnected; }, 5000, "MatchBegin");
    check(a.begun && b.begun, "server sends MatchBegin after LoadDone");
    wait_until(a, b, [&] { return a.round_started && b.round_started; }, 5000, "RoundStart");
    check(a.round_started && b.round_started, "RoundStart received (round phase is live)");
    wait_until(a, b, [&] {
        return a.spawns.count(a.my_id) && a.spawns.count(b.my_id) && b.spawns.count(a.my_id) && b.spawns.count(b.my_id);
    }, 4000, "Spawns");
    bool spawned = a.spawns.count(a.my_id) && a.spawns.count(b.my_id) && b.spawns.count(a.my_id) && b.spawns.count(b.my_id);
    check(spawned, "both soldiers spawn (Spawn messages for both)");

    // Wait for snapshots with both soldiers' positions.
    wait_until(a, b, [&] { return a.snaps.count(a.my_id) && a.snaps.count(b.my_id) && b.snaps.count(a.my_id) && b.snaps.count(b.my_id); }, 4000, "first Snapshot");
    bool snaps_ok = a.snaps.count(a.my_id) && a.snaps.count(b.my_id) && b.snaps.count(a.my_id) && b.snaps.count(b.my_id);
    check(snaps_ok, "Snapshots carry both soldiers");
    if (!snaps_ok) return 1;

    u32 aid = a.my_id, bid = b.my_id;
    const MatchPlayer* aP = nullptr; const MatchPlayer* bP = nullptr;
    for (auto& p : a.load.players) { if (p.id == aid) aP = &p; if (p.id == bid) bP = &p; }
    u16 primary = aP ? aP->loadout[0] : 0;
    const WeaponDef* wd = weapon(primary);
    std::printf("  Alpha id=%u Bravo id=%u primary=%u (%s) mag=%d reload=%.2f rpm=%.0f range=%.0f\n", aid, bid, unsigned(primary), wd ? wd->model.c_str() : "?", wd ? wd->magazine : -1, wd ? double(wd->reload_time) : -1.0, wd ? double(wd->rpm) : -1.0, wd ? double(wd->range) : -1.0);

    // Helper: send input for both (keeps positions; alive flag set).
    double last_input = 0;
    auto send_inputs = [&](Vec3 apos, Vec3 bpos, float ayaw, float apitch, float byaw, float bpitch, u16 aflags, u16 bflags, u16 abuttons, u16 bbuttons) {
        double t = now_s();
        if (t - last_input >= 0.033) {
            last_input = t;
            a.send(encode(make_input(a, apos, ayaw, apitch, aflags, abuttons)), false);
            b.send(encode(make_input(b, bpos, byaw, bpitch, bflags, bbuttons)), false);
        }
    };
    Vec3 apos = a.snaps[aid].position;
    Vec3 bpos = b.snaps[bid].position;
    std::printf("  Alpha spawn=(%.1f,%.1f,%.1f) Bravo spawn=(%.1f,%.1f,%.1f) dist=%.1f\n", apos.x, apos.y, apos.z, bpos.x, bpos.y, bpos.z, double(length(bpos - apos)));

    // Movement test: Alpha moves forward in small steps for 1.2 s.
    std::printf("== Movement ==\n");
    Vec3 moved_from = apos;
    double mv_start = now_s();
    double prev_t = mv_start;
    while (now_s() - mv_start < 1.2) {
        double t = now_s();
        float dt = float(t - prev_t); prev_t = t;
        // step along +X on the ground at 200 cm/s
        Vec3 step{200.0f * dt, 0, 0};
        apos = apos + step;
        send_inputs(apos, bpos, 0, 0, 0, 0, kFlagAlive | kFlagOnGround, kFlagAlive | kFlagOnGround, 0, 0);
        pump_both(a, b);
    }
    // Let snapshot reflect it
    wait_until(a, b, [&] { return length(a.snaps[aid].position - moved_from) > 20.0f; }, 1000, "movement in snapshot");
    float moved = float(length(a.snaps[aid].position - moved_from));
    std::printf("  Alpha moved %.1f cm (sent %.1f cm)\n", moved, double(length(apos - moved_from)));
    check(moved > 20.0f, "movement input is accepted and appears in server Snapshot");

    // Enemy position from Bravo's own snapshots is authoritative.
    bpos = b.snaps[bid].position;
    apos = a.snaps[aid].position;
    bool hit_seen = false;
    int dmg_before = a.damage_count + b.damage_count;

    // Approach: move Alpha to 180 cm in front of Bravo on ground (slow steps within server clamp), if not close.
    auto approach = [&](float want_dist) {
        double start = now_s();
        double pt = start;
        while (now_s() - start < 12.0) {
            double t = now_s(); float dt = float(t - pt); pt = t;
            bpos = b.snaps[bid].position;
            Vec3 d{bpos.x - apos.x, 0, bpos.z - apos.z};
            float dist = length(d);
            if (dist <= want_dist + 5.0f) break;
            Vec3 dir = normalize(d);
            float sp = 600.0f;
            float mv = std::min(sp * dt, dist - want_dist);
            apos = apos + Vec3{dir.x * mv, 0, dir.z * mv};
            send_inputs(apos, bpos, forward_to_yaw(dir), 0, 0, 0, kFlagAlive | kFlagOnGround, kFlagAlive | kFlagOnGround, 0, 0);
            pump_both(a, b);
        }
    };
    if (length(bpos - apos) > 400.0f) { std::printf("  approaching: dist was %.1f\n", double(length(bpos - apos))); approach(180.0f); }

    // Aim helper
    auto aim_at = [&](const Vec3& from_feet, const Vec3& target_point, float& yaw, float& pitch) {
        Vec3 origin = from_feet + Vec3{0, 164.0f, 0};
        Vec3 dir = normalize(target_point - origin);
        yaw = forward_to_yaw(dir); pitch = forward_to_pitch(dir);
    };
    auto fire_once = [&](u16 buttons) {
        bpos = b.snaps[bid].position;
        apos = a.snaps[aid].position;
        Vec3 target = bpos + Vec3{0, 120.0f, 0};
        Vec3 origin = apos + Vec3{0, 164.0f, 0};
        Vec3 dir = normalize(target - origin);
        float yaw = forward_to_yaw(dir), pitch = forward_to_pitch(dir);
        // Input with aim first so the server records the aim.
        send_inputs(apos, bpos, yaw, pitch, 0, 0, kFlagAlive | kFlagOnGround, kFlagAlive | kFlagOnGround, buttons, 0);
        Shoot s;
        s.tick = a.tick; s.weapon = primary; s.origin = origin; s.direction = dir; s.end = target;
        ShotHit h; h.victim = bid; h.zone = u8(HitZone::Chest); h.point = target; h.wall = 0;
        s.hits.push_back(h);
        a.send(encode(s), true);
        return yaw;
    };

    // Close the distance first so every shot has a clear line of sight.
    {
        bpos = b.snaps[bid].position; apos = a.snaps[aid].position;
        if (length(bpos - apos) > 300.0f) approach(180.0f);
    }
    // Make sure server sees the current positions/aim before firing.
    {
        bpos = b.snaps[bid].position; apos = a.snaps[aid].position;
        Vec3 target = bpos + Vec3{0, 120.0f, 0};
        Vec3 origin = apos + Vec3{0, 164.0f, 0};
        Vec3 dir = normalize(target - origin);
        float yaw = forward_to_yaw(dir), pitch = forward_to_pitch(dir);
        double t0 = now_s();
        while (now_s() - t0 < 0.25) {
            bpos = b.snaps[bid].position; apos = a.snaps[aid].position;
            target = bpos + Vec3{0, 120.0f, 0}; origin = apos + Vec3{0, 164.0f, 0}; dir = normalize(target - origin);
            yaw = forward_to_yaw(dir); pitch = forward_to_pitch(dir);
            send_inputs(apos, bpos, yaw, pitch, 0, 0, kFlagAlive | kFlagOnGround, kFlagAlive | kFlagOnGround, 0, 0);
            pump_both(a, b);
        }
    }

    std::printf("== Shooting ==\n");
    int dmg_before_shot = b.damage_to_me;
    a.snaps.erase(bid);
    fire_once(0);
    wait_until(a, b, [&] { return b.damage_to_me > dmg_before_shot; }, 1500, "first Damage on Bravo");
    check(b.damage_to_me > dmg_before_shot, "Alpha shot is accepted by the server and deals Damage");
    pump_both(a, b, 20);

    // Fire at M4A1 rate until Bravo dies.
    std::printf("== Death ==\n");
    int kills_before = b.kill_count;
    double death_gap = 60.0 / std::max(1.0f, wd ? wd->rpm : 600.0f) * 1.08;
    double t_start = now_s(), last_shot_t = now_s();
    int shots = 0;
    while (now_s() - t_start < 8.0 && b.kill_count == kills_before) {
        bpos = b.snaps[bid].position;
        apos = a.snaps[aid].position;
        Vec3 target = bpos + Vec3{0, 120.0f, 0};
        Vec3 origin = apos + Vec3{0, 164.0f, 0};
        Vec3 dir = normalize(target - origin);
        float yaw = forward_to_yaw(dir), pitch = forward_to_pitch(dir);
        send_inputs(apos, bpos, yaw, pitch, 0, 0, kFlagAlive | kFlagOnGround, kFlagAlive | kFlagOnGround, 0, 0);
        if (now_s() - last_shot_t >= death_gap) {
            last_shot_t = now_s();
            Shoot s; s.tick = a.tick; s.weapon = primary; s.origin = origin; s.direction = dir; s.end = target;
            ShotHit h; h.victim = bid; h.zone = u8(HitZone::Chest); h.point = target; h.wall = 0;
            s.hits.push_back(h);
            a.send(encode(s), true);
            ++shots;
        }
        pump_both(a, b);
    }
    check(b.kill_count > kills_before, "repeated fire kills Bravo (Kill message)");
    check(b.kill_count > kills_before && (b.last_killer == aid && b.last_victim == bid), "Kill names Alpha as killer and Bravo as victim");

    std::printf("== Respawn ==\n");
    int spawns_before = b.spawn_count;
    bool respawned = wait_until(a, b, [&] { return b.spawn_count > spawns_before; }, 6000, "Bravo respawn Spawn");
    check(respawned, "server respawns Bravo after death (new Spawn message)");
    wait_until(a, b, [&] { return b.health[bid] == 100 && (b.snaps[bid].flags & kFlagAlive); }, 2500, "Bravo alive again");
    check(b.health[bid] == 100 && (b.snaps[bid].flags & kFlagAlive), "respawned Bravo has 100 HP and is alive in Snapshot");

    // Reload test: fire until the magazine is empty, confirm empty shots are rejected, reload,
    // then fire again. Alpha stays close to Bravo (and follows respawns) so every shot has sight.
    std::printf("== Reload ==\n");
    int mag = wd ? wd->magazine : 30;
    double reload_time = wd ? double(wd->reload_time) : 2.0;
    double shot_gap = 60.0 / std::max(1.0f, wd ? wd->rpm : 600.0f) * 1.08;
    auto aim_values = [&](Vec3& apos2, Vec3& bpos2, float& yaw, float& pitch, Vec3& origin, Vec3& target) {
        bpos2 = b.snaps[bid].position; apos2 = a.snaps[aid].position;
        target = bpos2 + Vec3{0, 120.0f, 0};
        origin = apos2 + Vec3{0, 164.0f, 0};
        Vec3 dir = normalize(target - origin);
        yaw = forward_to_yaw(dir); pitch = forward_to_pitch(dir);
    };
    auto reposition = [&]() {
        // Wait for Bravo alive, then walk Alpha to 150 cm.
        wait_until(a, b, [&] { return (b.snaps[bid].flags & kFlagAlive) != 0; }, 5000, "Bravo alive");
        apos = a.snaps[aid].position;
        bpos = b.snaps[bid].position;
        if (length(bpos - apos) > 260.0f) approach(150.0f);
    };
    auto send_shot = [&]() {
        Vec3 apos2, bpos2, origin, target; float yaw, pitch;
        aim_values(apos2, bpos2, yaw, pitch, origin, target);
        send_inputs(apos2, bpos2, yaw, pitch, 0, 0, kFlagAlive | kFlagOnGround, kFlagAlive | kFlagOnGround, 0, 0);
        Shoot s; s.tick = a.tick; s.weapon = primary; s.origin = origin; s.direction = normalize(target - origin); s.end = target;
        ShotHit h; h.victim = bid; h.zone = u8(HitZone::Chest); h.point = target; h.wall = 0;
        s.hits.push_back(h);
        a.send(encode(s), true);
    };

    reposition();
    int already = 1 + shots;
    int remaining = std::max(0, mag - already);
    int fired = 0;
    double rf_start = now_s(), rf_last = now_s() - 1.0;
    while (fired < remaining && now_s() - rf_start < 30.0) {
        if (!(b.snaps[bid].flags & kFlagAlive)) {          // died: wait respawn, come close again
            reposition();
            rf_last = now_s() - 1.0;
        }
        Vec3 apos2, bpos2, origin, target; float yaw, pitch;
        aim_values(apos2, bpos2, yaw, pitch, origin, target);
        send_inputs(apos2, bpos2, yaw, pitch, 0, 0, kFlagAlive | kFlagOnGround, kFlagAlive | kFlagOnGround, 0, 0);
        if (now_s() - rf_last >= shot_gap) {
            rf_last = now_s();
            send_shot();
            ++fired;
        }
        pump_both(a, b);
    }
    std::printf("  fired %d more rounds (magazine %d, already %d)\n", fired, mag, already);
    pump_both(a, b, 300);
    // Empty magazine: the next shot must be rejected by the server (no Damage).
    reposition();
    pump_both(a, b, 150);
    int dmg_empty_before = b.damage_to_me;
    a.snaps.erase(bid);
    send_shot();
    pump_both(a, b, 450);
    check(b.damage_to_me == dmg_empty_before, "shot with an empty magazine is rejected by the server");

    // Reload: hold kFlagReloading for reload_time + margin.
    double rl_start = now_s();
    while (now_s() - rl_start < reload_time + 0.6) {
        Vec3 apos2, bpos2, origin, target; float yaw, pitch;
        aim_values(apos2, bpos2, yaw, pitch, origin, target);
        send_inputs(apos2, bpos2, yaw, pitch, 0, 0, kFlagAlive | kFlagOnGround | kFlagReloading, kFlagAlive | kFlagOnGround, 0, 0);
        pump_both(a, b);
    }
    {
        Vec3 apos2, bpos2, origin, target; float yaw, pitch;
        aim_values(apos2, bpos2, yaw, pitch, origin, target);
        send_inputs(apos2, bpos2, yaw, pitch, 0, 0, kFlagAlive | kFlagOnGround, kFlagAlive | kFlagOnGround, 0, 0);
        pump_both(a, b, 120);
    }
    reposition();
    pump_both(a, b, 120);
    int dmg_after_reload = b.damage_to_me;
    a.snaps.erase(bid);
    send_shot();
    wait_until(a, b, [&] { return b.damage_to_me > dmg_after_reload; }, 1500, "Damage after reload");
    check(b.damage_to_me > dmg_after_reload, "shot after reloading is accepted and deals Damage");

    // Leave room cleanly.
    std::printf("== Leave ==\n");
    a.send(encode(LeaveRoom{}));
    wait_until(a, b, [&] { return a.left; }, 2000, "RoomLeft");
    check(a.left, "client leaves room cleanly");

    std::printf("\nRESULT: %d checks, %d failed\n", g_checks, g_fail);
    a.net.disconnect("done"); b.net.disconnect("done");
    for (int i = 0; i < 10; ++i) pump_both(a, b, 5);
    return g_fail == 0 ? 0 : 1;
}
