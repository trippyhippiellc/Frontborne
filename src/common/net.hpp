// Frontborne — UDP socket wrapper and small reliability layer (Windows + POSIX).
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace fb {

bool net_init();  // WSAStartup on Windows; safe to call many times.

struct Address {
    uint32_t ip = 0;    // network byte order
    uint16_t port = 0;  // network byte order
    bool operator==(const Address& o) const { return ip == o.ip && port == o.port; }
};
uint64_t address_key(const Address& a);
std::string address_to_string(const Address& a);
bool resolve_address(const char* host, uint16_t port, Address& out);

class UdpSocket {
public:
    UdpSocket() = default;
    ~UdpSocket() { close(); }
    UdpSocket(const UdpSocket&) = delete;
    UdpSocket& operator=(const UdpSocket&) = delete;

    bool open(uint16_t port, std::string* err = nullptr);
    void close();
    bool is_open() const;
    bool send(const Address& to, const uint8_t* data, size_t len) const;
    // Returns bytes read, or -1 when no packet is waiting.
    int recv(uint8_t* buf, size_t cap, Address& from) const;
    uint16_t local_port() const;

private:
#ifdef _WIN32
    uintptr_t sock_ = ~uintptr_t(0);
#else
    int sock_ = -1;
#endif
};

// Packet layout:
//   "FBRN" | u16 version | u16 seq | u16 ack | u32 ack_bits
//   then frames: u8 type | u16 rel_id (0 = unreliable) | u16 len | payload
// Reliable frames are resent every kResendDelay seconds until the other side
// acknowledges the packet that carried them.
class PeerLink {
public:
    using DeliverFn = std::function<void(uint8_t type, const uint8_t* data, size_t len)>;

    void send_reliable(uint8_t type, const std::vector<uint8_t>& payload, double now);
    // Appends one packet (due reliable frames + one optional unreliable frame) to out.
    // Returns false when there is nothing to send. When ack_only_if_empty is true a
    // header-only packet is made if needed, so the other side learns our ack state.
    bool build_packet(uint8_t type, const uint8_t* payload, size_t len, double now, std::vector<uint8_t>& out,
                      bool ack_only_if_empty = false);
    // Parses a packet and delivers new frames. Returns false for a bad header.
    bool receive(const uint8_t* data, size_t len, double now, const DeliverFn& deliver);
    size_t pending_reliable() const { return reliable_.size(); }

    static constexpr double kResendDelay = 0.1;

private:
    struct ReliableFrame {
        uint16_t id = 0;
        uint8_t type = 0;
        std::vector<uint8_t> payload;
        uint16_t last_seq = 0;
        double last_send = 0;
        int tries = 0;
        bool sent_once = false;
    };

    uint16_t next_seq_ = 1;
    uint16_t next_rel_id_ = 1;
    std::vector<ReliableFrame> reliable_;
    std::vector<uint16_t> acked_seqs_;  // recently acknowledged packet seqs

    uint16_t last_recv_seq_ = 0;
    uint32_t recv_bits_ = 0;
    uint16_t highest_rel_id_ = 0;
    uint64_t seen_rel_bits_ = 0;
};

}  // namespace fb
