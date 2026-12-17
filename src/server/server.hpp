// Frontborne — authoritative game server (UDP, 60 Hz simulation, 30 Hz snapshots).
#pragma once

#include "../common/game.hpp"
#include "../common/net.hpp"
#include "../common/protocol.hpp"

#include <atomic>
#include <memory>
#include <string>
#include <thread>
#include <vector>

namespace fb {

struct ServerConfig {
    uint16_t port = 7777;
    int max_players = kMaxPlayers;
    bool quiet = false;
};

class Server {
public:
    Server();
    ~Server();
    Server(const Server&) = delete;
    Server& operator=(const Server&) = delete;

    bool start(const ServerConfig& cfg, std::string* err = nullptr);
    void stop();
    void run();               // blocking loop until stop()
    void tick(double now);    // one simulation step (tests call this directly)

    uint16_t port() const;
    int player_count() const { return players_.load(); }
    int shots_fired() const { return shots_.load(); }
    int hits() const { return hits_.load(); }
    int kills() const { return kills_.load(); }
    bool running() const { return running_.load(); }

private:
    struct Peer {
        Address addr;
        uint32_t id = 0;
        std::string name;
        PeerLink link;
        double last_recv = 0;

        MoveInput input;
        uint32_t last_input_seq = 0;

        MoveState move;
        int health = kMaxHealth;
        bool alive = true;
        int ammo = kMagazine;
        int reserve = kReserveMax;
        bool reloading = false;
        double reload_end = 0;
        double next_fire = 0;
        double respawn_at = 0;
        uint16_t score = 0;
        int spawn_index = 0;
    };

    void poll_socket(double now);
    void handle_message(Peer& peer, uint8_t type, const uint8_t* data, size_t len, double now);
    void handle_fire(Peer& peer, double now, float yaw, float pitch);
    void handle_reload(Peer& peer, double now);
    void simulate_peers(double now);
    void send_snapshots(double now);
    void broadcast_event(const Event& ev, double now);
    void spawn_peer(Peer& p, int spawn_index);

    ServerConfig cfg_;
    UdpSocket sock_;
    const MapDef* map_ = nullptr;
    std::vector<std::unique_ptr<Peer>> peers_;
    uint32_t next_id_ = 1;
    uint32_t tick_count_ = 0;
    int next_spawn_ = 0;

    std::atomic<bool> running_{false};
    std::atomic<int> players_{0};
    std::atomic<int> shots_{0};
    std::atomic<int> hits_{0};
    std::atomic<int> kills_{0};
    std::thread thread_;
};

}  // namespace fb
