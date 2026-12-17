#include "net.hpp"

#include "protocol.hpp"

#include <cstring>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#pragma comment(lib, "ws2_32.lib")
using socket_t = SOCKET;
static constexpr socket_t kInvalidSocket = INVALID_SOCKET;
#else
#include <arpa/inet.h>
#include <netdb.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#include <fcntl.h>
#include <cerrno>
using socket_t = int;
static constexpr socket_t kInvalidSocket = -1;
#endif

namespace fb {

bool net_init() {
#ifdef _WIN32
    static bool started = false;
    if (!started) {
        WSADATA wsa;
        if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return false;
        started = true;
    }
#endif
    return true;
}

uint64_t address_key(const Address& a) {
    return (uint64_t(a.ip) << 16) | uint64_t(a.port);
}

std::string address_to_string(const Address& a) {
    in_addr in;
    in.s_addr = a.ip;
    char buf[64] = {0};
    inet_ntop(AF_INET, &in, buf, sizeof(buf));
    return std::string(buf) + ":" + std::to_string(ntohs(a.port));
}

bool resolve_address(const char* host, uint16_t port, Address& out) {
    if (!net_init()) return false;
    addrinfo hints{};
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_DGRAM;
    addrinfo* res = nullptr;
    const std::string port_str = std::to_string(port);
    if (getaddrinfo(host, port_str.c_str(), &hints, &res) != 0 || !res) return false;
    const sockaddr_in* sin = reinterpret_cast<const sockaddr_in*>(res->ai_addr);
    out.ip = sin->sin_addr.s_addr;
    out.port = sin->sin_port;
    freeaddrinfo(res);
    return true;
}

bool UdpSocket::open(uint16_t port, std::string* err) {
    if (!net_init()) {
        if (err) *err = "network init failed";
        return false;
    }
    close();
    socket_t s = ::socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (s == kInvalidSocket) {
        if (err) *err = "socket() failed";
        return false;
    }
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
    addr.sin_port = htons(port);
    if (::bind(s, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0) {
        if (err) *err = "bind() failed on port " + std::to_string(port);
#ifdef _WIN32
        ::closesocket(s);
#else
        ::close(s);
#endif
        return false;
    }
#ifdef _WIN32
    u_long mode = 1;
    ioctlsocket(s, FIONBIO, &mode);
    sock_ = uintptr_t(s);
#else
    const int flags = fcntl(s, F_GETFL, 0);
    fcntl(s, F_SETFL, flags | O_NONBLOCK);
    sock_ = s;
#endif
    return true;
}

void UdpSocket::close() {
#ifdef _WIN32
    if (sock_ != ~uintptr_t(0)) {
        ::closesocket(socket_t(sock_));
        sock_ = ~uintptr_t(0);
    }
#else
    if (sock_ >= 0) {
        ::close(sock_);
        sock_ = -1;
    }
#endif
}

bool UdpSocket::is_open() const {
#ifdef _WIN32
    return sock_ != ~uintptr_t(0);
#else
    return sock_ >= 0;
#endif
}

bool UdpSocket::send(const Address& to, const uint8_t* data, size_t len) const {
    if (!is_open()) return false;
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = to.ip;
    addr.sin_port = to.port;
#ifdef _WIN32
    const int n = ::sendto(socket_t(sock_), reinterpret_cast<const char*>(data), int(len), 0,
                           reinterpret_cast<const sockaddr*>(&addr), sizeof(addr));
#else
    const ssize_t n = ::sendto(sock_, data, len, 0, reinterpret_cast<const sockaddr*>(&addr), sizeof(addr));
#endif
    return n == int(len);
}

int UdpSocket::recv(uint8_t* buf, size_t cap, Address& from) const {
    if (!is_open()) return -1;
    sockaddr_in addr{};
    socklen_t alen = sizeof(addr);
#ifdef _WIN32
    const int n = ::recvfrom(socket_t(sock_), reinterpret_cast<char*>(buf), int(cap), 0,
                             reinterpret_cast<sockaddr*>(&addr), &alen);
#else
    const ssize_t n = ::recvfrom(sock_, buf, cap, 0, reinterpret_cast<sockaddr*>(&addr), &alen);
#endif
    if (n <= 0) return -1;
    from.ip = addr.sin_addr.s_addr;
    from.port = addr.sin_port;
    return int(n);
}

uint16_t UdpSocket::local_port() const {
    if (!is_open()) return 0;
    sockaddr_in addr{};
    socklen_t alen = sizeof(addr);
#ifdef _WIN32
    if (getsockname(socket_t(sock_), reinterpret_cast<sockaddr*>(&addr), &alen) != 0) return 0;
#else
    if (getsockname(sock_, reinterpret_cast<sockaddr*>(&addr), &alen) != 0) return 0;
#endif
    return ntohs(addr.sin_port);
}

// ---------------------------------------------------------------------------
// PeerLink
// ---------------------------------------------------------------------------

namespace {
void put_u16(std::vector<uint8_t>& b, uint16_t v) {
    b.push_back(uint8_t(v));
    b.push_back(uint8_t(v >> 8));
}
void put_u32(std::vector<uint8_t>& b, uint32_t v) {
    for (int i = 0; i < 4; ++i) b.push_back(uint8_t(v >> (8 * i)));
}
uint16_t get_u16(const uint8_t* p) { return uint16_t(p[0] | (p[1] << 8)); }
uint32_t get_u32(const uint8_t* p) {
    return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
}  // namespace

void PeerLink::send_reliable(uint8_t type, const std::vector<uint8_t>& payload, double now) {
    ReliableFrame f;
    f.id = next_rel_id_++;
    if (next_rel_id_ == 0) next_rel_id_ = 1;
    f.type = type;
    f.payload = payload;
    f.last_send = now;
    f.sent_once = false;
    reliable_.push_back(std::move(f));
}

bool PeerLink::build_packet(uint8_t type, const uint8_t* payload, size_t len, double now, std::vector<uint8_t>& out,
                            bool ack_only_if_empty) {
    const size_t header_size = 14;
    const bool has_unreliable = payload != nullptr && len > 0;

    // Collect frames that must go out: new/queued ones that are due.
    std::vector<size_t> due;
    size_t budget = header_size;
    std::vector<size_t> dropped;
    for (size_t i = 0; i < reliable_.size(); ++i) {
        ReliableFrame& f = reliable_[i];
        if (f.sent_once && now - f.last_send < kResendDelay) continue;
        if (f.sent_once && f.tries >= 20) {
            dropped.push_back(i);  // peer is gone; stop growing the queue
            continue;
        }
        const size_t frame = 5 + f.payload.size();
        if (has_unreliable && budget + frame + 5 + len > kMaxPacketSize) continue;
        if (budget + frame > kMaxPacketSize) continue;
        due.push_back(i);
        budget += frame;
    }
    for (size_t i = dropped.size(); i-- > 0;) reliable_.erase(reliable_.begin() + dropped[i]);

    if (due.empty() && !has_unreliable && !ack_only_if_empty) return false;

    out.clear();
    out.reserve(budget + (has_unreliable ? 5 + len : 0));
    out.push_back('F'); out.push_back('B'); out.push_back('R'); out.push_back('N');
    const uint16_t seq = next_seq_++;
    if (next_seq_ == 0) next_seq_ = 1;
    put_u16(out, kProtocolVersion);
    put_u16(out, seq);
    put_u16(out, last_recv_seq_);
    put_u32(out, recv_bits_);

    auto append_frame = [&](uint8_t t, uint16_t rel_id, const uint8_t* p, size_t n) {
        out.push_back(t);
        put_u16(out, rel_id);
        put_u16(out, uint16_t(n));
        out.insert(out.end(), p, p + n);
    };
    for (size_t idx : due) {
        ReliableFrame& f = reliable_[idx];
        append_frame(f.type, f.id, f.payload.data(), f.payload.size());
        f.last_send = now;
        f.last_seq = seq;
        ++f.tries;
        f.sent_once = true;
    }
    if (has_unreliable) append_frame(type, 0, payload, len);
    return true;
}

bool PeerLink::receive(const uint8_t* data, size_t len, double now, const DeliverFn& deliver) {
    (void)now;
    if (len < 14) return false;
    if (!(data[0] == 'F' && data[1] == 'B' && data[2] == 'R' && data[3] == 'N')) return false;
    if (get_u16(data + 4) != kProtocolVersion) return false;
    const uint16_t seq = get_u16(data + 6);
    const uint16_t ack = get_u16(data + 8);
    const uint32_t ack_bits = get_u32(data + 10);

    // Record which of our packets the other side has seen.
    auto note_acked = [&](uint16_t s) {
        for (uint16_t old : acked_seqs_) if (old == s) return;
        acked_seqs_.push_back(s);
        if (acked_seqs_.size() > 256) acked_seqs_.erase(acked_seqs_.begin());
    };
    if (ack != 0) note_acked(ack);
    for (int i = 0; i < 32; ++i) {
        if (ack_bits & (1u << i)) {
            const uint16_t s = uint16_t(ack - 1 - i);
            if (s != 0) note_acked(s);
        }
    }
    // Drop reliable frames that were carried by an acknowledged packet.
    for (size_t i = reliable_.size(); i-- > 0;) {
        const uint16_t ls = reliable_[i].last_seq;
        if (!reliable_[i].sent_once || ls == 0) continue;
        for (uint16_t s : acked_seqs_) {
            if (s == ls) {
                reliable_.erase(reliable_.begin() + i);
                break;
            }
        }
    }

    // Track this packet for our own ack bits.
    if (last_recv_seq_ == 0) {
        last_recv_seq_ = seq;
        recv_bits_ = 0;
    } else if (seq > last_recv_seq_) {
        const uint32_t shift = uint32_t(seq - last_recv_seq_);
        recv_bits_ = shift >= 32 ? 0u : (recv_bits_ << shift);
        if (shift <= 32) recv_bits_ |= (1u << (shift - 1));
        last_recv_seq_ = seq;
    } else {
        const uint32_t diff = uint32_t(last_recv_seq_ - seq);
        if (diff >= 1 && diff <= 32) recv_bits_ |= (1u << (diff - 1));
    }

    // Deliver frames.
    size_t off = 14;
    while (off + 5 <= len) {
        const uint8_t type = data[off];
        const uint16_t rel_id = get_u16(data + off + 1);
        const uint16_t flen = get_u16(data + off + 3);
        off += 5;
        if (off + flen > len) return false;
        const uint8_t* payload = data + off;
        off += flen;
        if (rel_id == 0) {
            deliver(type, payload, flen);
        } else {
            bool fresh = false;
            if (rel_id > highest_rel_id_) {
                const uint16_t shift = uint16_t(rel_id - highest_rel_id_);
                seen_rel_bits_ = shift >= 64 ? 0ull : (seen_rel_bits_ << shift);
                seen_rel_bits_ |= 1ull;
                highest_rel_id_ = rel_id;
                fresh = true;
            } else {
                const uint16_t diff = uint16_t(highest_rel_id_ - rel_id);
                if (diff < 64 && !(seen_rel_bits_ & (1ull << diff))) {
                    seen_rel_bits_ |= (1ull << diff);
                    fresh = true;
                }
            }
            if (fresh) deliver(type, payload, flen);
        }
    }
    return off == len;
}

}  // namespace fb
