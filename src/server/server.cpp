#include "server.hpp"

#include <chrono>
#include <cstdio>

namespace fb {

namespace {
double now_seconds() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}
}  // namespace

Server::Server() = default;

Server::~Server() {
    stop();
    sock_.close();
}

bool Server::start(const ServerConfig& cfg, std::string* err) {
    cfg_ = cfg;
    map_ = &relay_map();
    if (!sock_.open(cfg.port, err)) return false;
    peers_.clear();
    next_id_ = 1;
    tick_count_ = 0;
    next_spawn_ = 0;
    shots_ = hits_ = kills_ = players_ = 0;
    if (!cfg_.quiet) {
        std::printf("[server] listening on UDP port %u (map: %s)\n", unsigned(sock_.local_port()), map_->name.c_str());
        std::fflush(stdout);
    }
    return true;
}

void Server::stop() {
    running_ = false;
    if (thread_.joinable()) thread_.join();
    sock_.close();
}

void Server::run() {
    running_ = true;
    using namespace std::chrono;
    auto next = steady_clock::now();
    const auto step = microseconds(16667);
    while (running_.load()) {
        const double now = now_seconds();
        tick(now);
        next += step;
        const auto current = steady_clock::now();
        if (next < current - milliseconds(100)) next = current + step;  // do not spiral after a stall
        std::this_thread::sleep_until(next);
    }
}

uint16_t Server::port() const {
    return sock_.local_port();
}

void Server::spawn_peer(Peer& p, int spawn_index) {
    const MapDef& map = *map_;
    p.spawn_index = spawn_index;
    const Vec3 sp = map.spawns[size_t(spawn_index) % map.spawns.size()];
    p.move = MoveState{};
    p.move.pos = sp;
    p.move.yaw = 0;
    p.move.pitch = 0;
    p.move.on_ground = true;
    p.health = kMaxHealth;
    p.alive = true;
    p.ammo = kMagazine;
    p.reserve = kReserveMax;
    p.reloading = false;
    p.next_fire = 0;
}

void Server::broadcast_event(const Event& ev, double now) {
    const std::vector<uint8_t> bytes = ev.encode();
    for (auto& up : peers_) {
        Peer& p = *up;
        p.link.send_reliable(uint8_t(MsgType::S2C_Event), bytes, now);
        std::vector<uint8_t> pkt;
        if (p.link.build_packet(0, nullptr, 0, now, pkt)) {
            sock_.send(p.addr, pkt.data(), pkt.size());
        }
    }
}

void Server::poll_socket(double now) {
    uint8_t buf[kMaxPacketSize + 64];
    for (int n = 0; n < 128; ++n) {
        Address from;
        const int len = sock_.recv(buf, sizeof(buf), from);
        if (len <= 0) break;

        Peer* peer = nullptr;
        for (auto& up : peers_) {
            if (up->addr == from) { peer = up.get(); break; }
        }

        if (!peer) {
            // New address: only a Hello creates a player.
            if (len < 14) continue;
            PeerLink probe;
            bool hello_ok = false;
            Hello hello;
            probe.receive(buf, size_t(len), now, [&](uint8_t type, const uint8_t* d, size_t l) {
                if (type == uint8_t(MsgType::C2S_Hello) && Hello::decode(d, l, hello)) hello_ok = true;
            });
            if (!hello_ok) continue;
            if (int(peers_.size()) >= cfg_.max_players) continue;  // room full: silently ignore
            auto np = std::make_unique<Peer>();
            np->addr = from;
            np->id = next_id_++;
            np->name = hello.name.empty() ? ("Player" + std::to_string(np->id)) : hello.name;
            np->last_recv = now;
            spawn_peer(*np, next_spawn_++);
            Peer& ref = *np;
            peers_.push_back(std::move(np));
            if (!cfg_.quiet) {
                std::printf("[server] player %u '%s' joined from %s (%zu in game)\n", ref.id, ref.name.c_str(),
                            address_to_string(from).c_str(), peers_.size());
                std::fflush(stdout);
            }
            Welcome w;
            w.id = ref.id;
            w.tick_rate = kTickRate;
            w.map = map_->name;
            ref.link.send_reliable(uint8_t(MsgType::S2C_Welcome), w.encode(), now);
            Event ev;
            ev.kind = Ev_Joined;
            ev.a = ref.id;
            ev.name = ref.name;
            broadcast_event(ev, now);
            continue;
        }

        peer->last_recv = now;
        Peer* p = peer;
        p->link.receive(buf, size_t(len), now, [&](uint8_t type, const uint8_t* d, size_t l) {
            handle_message(*p, type, d, l, now);
        });
    }
}

void Server::handle_message(Peer& peer, uint8_t type, const uint8_t* data, size_t len, double now) {
    switch (MsgType(type)) {
        case MsgType::C2S_Hello:
            break;  // already connected; repeat Hellos are harmless
        case MsgType::C2S_Input: {
            InputMsg m;
            if (!InputMsg::decode(data, len, m)) return;
            if (peer.last_input_seq != 0 && m.seq <= peer.last_input_seq) return;  // old/reordered
            peer.last_input_seq = m.seq;
            peer.input.buttons = m.buttons;
            peer.input.yaw = m.yaw;
            peer.input.pitch = m.pitch;
            peer.input.forward = m.forward;
            peer.input.side = m.side;
            break;
        }
        case MsgType::C2S_Fire: {
            float yaw = peer.input.yaw, pitch = peer.input.pitch;
            if (len >= 8) {
                ByteReader r(data, len);
                const float fy = r.f32();
                const float fp = r.f32();
                if (r.ok()) {
                    yaw = fy;
                    pitch = fp;
                    peer.input.yaw = fy;
                    peer.input.pitch = fp;
                }
            }
            handle_fire(peer, now, yaw, pitch);
            break;
        }
        case MsgType::C2S_Reload:
            handle_reload(peer, now);
            break;
        default:
            break;
    }
}

void Server::handle_reload(Peer& peer, double now) {
    if (!peer.alive || peer.reloading) return;
    if (peer.ammo >= kMagazine || peer.reserve <= 0) return;
    peer.reloading = true;
    peer.reload_end = now + kReloadTime;
}

void Server::handle_fire(Peer& peer, double now, float yaw, float pitch) {
    if (!peer.alive || peer.reloading) return;
    if (now < peer.next_fire) return;
    if (peer.ammo <= 0) {
        handle_reload(peer, now);
        return;
    }
    peer.ammo--;
    peer.next_fire = now + kFireInterval;
    shots_.fetch_add(1);

    const Vec3 origin = eye_pos(peer.move.pos);
    const Vec3 dir = forward_from_angles(yaw, clampf(pitch, -89.0f, 89.0f));

    float wall_t = 0;
    const bool wall_hit = ray_map(*map_, origin, dir, kShotRange, wall_t);

    Peer* victim = nullptr;
    float best_t = kShotRange;
    uint8_t best_zone = 0;
    for (auto& up : peers_) {
        Peer& other = *up;
        if (&other == &peer || !other.alive) continue;
        float t = 0;
        uint8_t zone = 0;
        if (!ray_player(origin, dir, other.move.pos, best_t, t, zone)) continue;
        if (wall_hit && t > wall_t) continue;
        if (t < best_t) {
            best_t = t;
            best_zone = zone;
            victim = &other;
        }
    }

    Event shot;
    shot.kind = Ev_Shot;
    shot.a = peer.id;
    shot.p = origin;
    shot.d = dir;
    shot.y = victim ? 1 : 0;
    broadcast_event(shot, now);

    if (!victim) return;

    const int damage = best_zone == 1 ? kHeadDamage : kBodyDamage;
    victim->health = std::max(0, victim->health - damage);
    hits_.fetch_add(1);

    Event hit;
    hit.kind = Ev_Hit;
    hit.a = peer.id;
    hit.b = victim->id;
    hit.x = uint8_t(damage);
    hit.y = best_zone;
    hit.z = uint8_t(victim->health);
    hit.p = origin + dir * best_t;
    hit.d = dir;
    broadcast_event(hit, now);

    if (victim->health <= 0) {
        victim->alive = false;
        victim->reloading = false;
        victim->respawn_at = now + kRespawnTime;
        peer.score = uint16_t(peer.score + 1);
        kills_.fetch_add(1);
        Event kill;
        kill.kind = Ev_Kill;
        kill.a = peer.id;
        kill.b = victim->id;
        kill.y = best_zone;
        kill.z = uint8_t(damage);
        kill.p = victim->move.pos;
        broadcast_event(kill, now);
        if (!cfg_.quiet) {
            std::printf("[server] %u '%s' eliminated %u '%s' (zone %u)\n", peer.id, peer.name.c_str(), victim->id,
                        victim->name.c_str(), unsigned(best_zone));
            std::fflush(stdout);
        }
    }
}

void Server::simulate_peers(double now) {
    for (auto& up : peers_) {
        Peer& p = *up;
        if (!p.alive) {
            if (now >= p.respawn_at) {
                spawn_peer(p, next_spawn_++);
                // Keep the player facing the middle of the arena.
                const double dx = -p.move.pos.x, dz = -p.move.pos.z;
                p.move.yaw = float(std::atan2(dx, dz) * kRadToDeg);
                Event ev;
                ev.kind = Ev_Respawn;
                ev.a = p.id;
                ev.p = p.move.pos;
                ev.d = forward_from_angles(p.move.yaw, 0);
                broadcast_event(ev, now);
            }
            continue;
        }
        simulate_move(p.move, p.input, *map_, kTickDt);
        if (p.reloading && now >= p.reload_end) {
            const int need = kMagazine - p.ammo;
            const int take = std::min(need, p.reserve);
            p.ammo += take;
            p.reserve -= take;
            p.reloading = false;
        }
    }
}

void Server::send_snapshots(double now) {
    for (auto& up : peers_) {
        Peer& p = *up;
        Snapshot s;
        s.tick = tick_count_;
        s.ack_input_seq = p.last_input_seq;
        s.self_id = p.id;
        s.self_pos = p.move.pos;
        s.self_vel = p.move.vel;
        s.self_flags = uint8_t((p.move.on_ground ? kFlagOnGround : 0) | (p.alive ? kFlagAlive : 0) |
                               (p.reloading ? kFlagReloading : 0));
        s.health = uint8_t(p.health);
        s.ammo = uint8_t(p.ammo);
        s.reserve = uint8_t(p.reserve);
        s.score = p.score;
        s.respawn_in = p.alive ? 0.0f : float(std::max(0.0, p.respawn_at - now));
        for (auto& uo : peers_) {
            Peer& o = *uo;
            if (&o == &p) continue;
            PlayerSnap ps;
            ps.id = o.id;
            ps.pos = o.move.pos;
            ps.yaw = o.move.yaw;
            ps.pitch = o.move.pitch;
            ps.health = uint8_t(o.health);
            ps.flags = uint8_t((o.move.on_ground ? kFlagOnGround : 0) | (o.alive ? kFlagAlive : 0) |
                               (o.reloading ? kFlagReloading : 0));
            ps.score = o.score;
            ps.name = o.name;
            s.players.push_back(std::move(ps));
        }
        const std::vector<uint8_t> bytes = s.encode();
        std::vector<uint8_t> pkt;
        if (p.link.build_packet(uint8_t(MsgType::S2C_Snapshot), bytes.data(), bytes.size(), now, pkt)) {
            sock_.send(p.addr, pkt.data(), pkt.size());
        }
    }
}

void Server::tick(double now) {
    poll_socket(now);
    simulate_peers(now);

    // Drop peers that went silent for 10 seconds.
    for (size_t i = peers_.size(); i-- > 0;) {
        if (now - peers_[i]->last_recv > 10.0) {
            if (!cfg_.quiet) {
                std::printf("[server] player %u '%s' timed out\n", peers_[i]->id, peers_[i]->name.c_str());
                std::fflush(stdout);
            }
            Event ev;
            ev.kind = Ev_Left;
            ev.a = peers_[i]->id;
            ev.name = peers_[i]->name;
            broadcast_event(ev, now);
            peers_.erase(peers_.begin() + long(i));
        }
    }
    players_ = int(peers_.size());

    ++tick_count_;
    if ((tick_count_ & 1u) == 0) send_snapshots(now);
}

}  // namespace fb
