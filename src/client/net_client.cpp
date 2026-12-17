#include "net_client.hpp"

#include <chrono>

namespace fb {

namespace {
uint32_t make_nonce() {
    using namespace std::chrono;
    const uint64_t t = uint64_t(duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count());
    return uint32_t(t ^ (t >> 32)) | 1u;
}
}  // namespace

bool NetClient::open(const ClientConfig& cfg, std::string* err) {
    cfg_ = cfg;
    if (!resolve_address(cfg.host.c_str(), cfg.port, server_)) {
        if (err) *err = "cannot resolve host " + cfg.host;
        return false;
    }
    if (!sock_.open(0, err)) return false;
    socket_open_ = true;
    nonce_ = make_nonce();
    connected_ = false;
    self_id_ = 0;
    has_snapshot = false;
    events.clear();
    next_input_seq_ = 1;
    last_hello_ = -1e9;
    return true;
}

void NetClient::close() {
    sock_.close();
    socket_open_ = false;
}

void NetClient::flush(double now) {
    std::vector<uint8_t> pkt;
    if (link_.build_packet(0, nullptr, 0, now, pkt, true)) {
        sock_.send(server_, pkt.data(), pkt.size());
    }
}

void NetClient::update(double now) {
    if (!socket_open_) return;

    // Keep sending Hello (unreliable) until the server answers with Welcome.
    if (!connected_ && now - last_hello_ >= 0.2) {
        Hello h;
        h.nonce = nonce_;
        h.name = cfg_.name;
        const std::vector<uint8_t> bytes = h.encode();
        std::vector<uint8_t> pkt;
        if (link_.build_packet(uint8_t(MsgType::C2S_Hello), bytes.data(), bytes.size(), now, pkt)) {
            sock_.send(server_, pkt.data(), pkt.size());
        }
        last_hello_ = now;
    }

    bool got_packet = false;
    uint8_t buf[kMaxPacketSize + 64];
    for (int n = 0; n < 128; ++n) {
        Address from;
        const int len = sock_.recv(buf, sizeof(buf), from);
        if (len <= 0) break;
        if (!(from == server_)) continue;
        got_packet = true;
        link_.receive(buf, size_t(len), now, [&](uint8_t type, const uint8_t* d, size_t l) {
            switch (MsgType(type)) {
                case MsgType::S2C_Welcome: {
                    Welcome w;
                    if (!Welcome::decode(d, l, w)) return;
                    connected_ = true;
                    self_id_ = w.id;
                    map_name_ = w.map;
                    break;
                }
                case MsgType::S2C_Snapshot: {
                    Snapshot s;
                    if (!Snapshot::decode(d, l, s)) return;
                    snapshot = std::move(s);
                    has_snapshot = true;
                    last_snapshot_time = now;
                    break;
                }
                case MsgType::S2C_Event: {
                    Event ev;
                    if (!Event::decode(d, l, ev)) return;
                    events.push_back(std::move(ev));
                    break;
                }
                default:
                    break;
            }
        });
    }
    // Acknowledge whatever we received, even when we have no unreliable payload to send.
    if (got_packet) flush(now);
}

bool NetClient::send_input(const InputMsg& in, double now) {
    if (!socket_open_) return false;
    InputMsg m = in;
    m.seq = next_input_seq_++;
    const std::vector<uint8_t> bytes = m.encode();
    std::vector<uint8_t> pkt;
    if (!link_.build_packet(uint8_t(MsgType::C2S_Input), bytes.data(), bytes.size(), now, pkt)) return false;
    return sock_.send(server_, pkt.data(), pkt.size());
}

void NetClient::send_fire(double now, float yaw, float pitch) {
    if (!socket_open_ || !connected_) return;
    // The aim is sent with the shot so the server uses the view at trigger time.
    ByteWriter w;
    w.f32(yaw);
    w.f32(pitch);
    link_.send_reliable(uint8_t(MsgType::C2S_Fire), w.buf, now);
    flush(now);
}

void NetClient::send_reload(double now) {
    if (!socket_open_ || !connected_) return;
    link_.send_reliable(uint8_t(MsgType::C2S_Reload), {}, now);
    flush(now);
}

}  // namespace fb
