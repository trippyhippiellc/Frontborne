// Frontborne — client side network connection. Used by the SDL client, the headless bot
// and the integration test.
#pragma once

#include "../common/net.hpp"
#include "../common/protocol.hpp"

#include <string>
#include <vector>

namespace fb {

struct ClientConfig {
    std::string host = "127.0.0.1";
    uint16_t port = 7777;
    std::string name = "Player";
};

class NetClient {
public:
    NetClient() = default;
    ~NetClient() { close(); }
    NetClient(const NetClient&) = delete;
    NetClient& operator=(const NetClient&) = delete;

    bool open(const ClientConfig& cfg, std::string* err = nullptr);
    void close();
    void update(double now);
    bool connected() const { return connected_; }
    uint32_t self_id() const { return self_id_; }
    const std::string& map_name() const { return map_name_; }
    bool send_input(const InputMsg& in, double now);
    void send_fire(double now, float yaw, float pitch);
    void send_reload(double now);

    bool has_snapshot = false;
    Snapshot snapshot;
    double last_snapshot_time = 0;
    std::vector<Event> events;  // the caller drains this

private:
    void flush(double now);

    UdpSocket sock_;
    Address server_;
    PeerLink link_;
    ClientConfig cfg_;
    uint32_t nonce_ = 0;
    bool connected_ = false;
    uint32_t self_id_ = 0;
    std::string map_name_;
    double last_hello_ = -1e9;
    uint32_t next_input_seq_ = 1;
    bool socket_open_ = false;
};

}  // namespace fb
