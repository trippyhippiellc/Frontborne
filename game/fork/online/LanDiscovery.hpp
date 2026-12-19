// LAN discovery for Frontborne (Round 12): a tiny UDP broadcast protocol so servers on the same
// network appear by themselves on the Servers screen. No engine headers: the packet format is
// plain bytes so the client, the server, the client and a headless test all use the same code.
//
// Port: kPort (UDP 27241) on every server. A client broadcasts a query (16 bytes) to
// 255.255.255.255:27241 and to each local subnet's broadcast address; every server on that
// network answers the sender directly with a reply that carries its name, game port, player
// count, slots, map, mode, state (waiting or playing) and join code. The game itself still runs
// on its own UDP port (default 27240).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace lsf::lan {

inline constexpr std::uint16_t kPort = 27241;    // UDP, discovery only
inline constexpr std::uint16_t kVersion = 2;
inline constexpr std::size_t kQuerySize = 16;
inline constexpr std::size_t kMaxReply = 256;
inline constexpr std::size_t kNameMax = 48;
inline constexpr std::size_t kMapMax = 32;
inline constexpr std::size_t kModeMax = 24;
inline constexpr std::size_t kStateMax = 12;
inline constexpr std::size_t kCodeMax = 8;

inline constexpr std::uint8_t kQueryMagic[4] = {'F', 'B', 'L', 'Q'};
inline constexpr std::uint8_t kReplyMagic[4] = {'F', 'B', 'L', 'R'};

struct Query {
    std::uint64_t nonce = 0;
};

struct Reply {
    std::uint16_t port = 0;        // the server's game port (UDP)
    std::uint32_t protocol = 0;    // kProtocolVersion
    std::uint32_t build = 0;       // kBuildNumber
    std::uint16_t players = 0;
    std::uint16_t slots = 0;
    bool locked = false;           // needs a password
    std::uint64_t server_id = 0;   // its Frontborne service id (0: not registered)
    std::string name;              // server name (<= 48 bytes)
    std::string map;               // busiest room's map, or empty
    std::string mode;              // busiest room's game type, or empty
    std::string state;             // busiest room's state ("waiting" or "playing"), or empty
    std::string join_code;         // the host's short join code (friends type it to join)
};

namespace detail {

inline void put8(std::vector<std::uint8_t>& o, std::uint8_t v) { o.push_back(v); }
inline void put16(std::vector<std::uint8_t>& o, std::uint16_t v) {
    o.push_back(std::uint8_t(v >> 8));
    o.push_back(std::uint8_t(v));
}
inline void put32(std::vector<std::uint8_t>& o, std::uint32_t v) {
    o.push_back(std::uint8_t(v >> 24));
    o.push_back(std::uint8_t(v >> 16));
    o.push_back(std::uint8_t(v >> 8));
    o.push_back(std::uint8_t(v));
}
inline void put64(std::vector<std::uint8_t>& o, std::uint64_t v) {
    for (int s = 56; s >= 0; s -= 8) o.push_back(std::uint8_t(v >> s));
}

struct Reader {
    const std::uint8_t* p = nullptr;
    std::size_t n = 0, at = 0;
    bool need(std::size_t k) const { return at + k <= n; }
    std::uint8_t u8() { return p[at++]; }
    std::uint16_t u16() {
        const std::uint16_t v = std::uint16_t((std::uint16_t(p[at]) << 8) | p[at + 1]);
        at += 2;
        return v;
    }
    std::uint32_t u32() {
        const std::uint32_t v = (std::uint32_t(p[at]) << 24) | (std::uint32_t(p[at + 1]) << 16) | (std::uint32_t(p[at + 2]) << 8) | p[at + 3];
        at += 4;
        return v;
    }
    std::uint64_t u64() {
        std::uint64_t v = 0;
        for (int i = 0; i < 8; ++i) v = (v << 8) | p[at + std::size_t(i)];
        at += 8;
        return v;
    }
    bool magic(const std::uint8_t (&m)[4]) {
        if (!need(4) || p[at] != m[0] || p[at + 1] != m[1] || p[at + 2] != m[2] || p[at + 3] != m[3]) return false;
        at += 4;
        return true;
    }
    std::string str(std::size_t max) {
        if (!need(1)) return std::string();
        const std::size_t len = u8();
        if (len > max || !need(len)) {
            at = n + 1;   // poison: the caller checks ok()
            return std::string();
        }
        std::string s(reinterpret_cast<const char*>(p + at), len);
        at += len;
        return s;
    }
};

inline void put_str(std::vector<std::uint8_t>& o, std::string_view s, std::size_t max) {
    if (s.size() > max) s = s.substr(0, max);
    put8(o, std::uint8_t(s.size()));
    o.insert(o.end(), s.begin(), s.end());
}

}  // namespace detail

// A client's discovery query, padded to kQuerySize.
inline std::vector<std::uint8_t> build_query(std::uint64_t nonce) {
    std::vector<std::uint8_t> o;
    o.reserve(kQuerySize);
    o.insert(o.end(), std::begin(kQueryMagic), std::end(kQueryMagic));
    detail::put16(o, kVersion);
    detail::put16(o, 0);
    detail::put64(o, nonce);
    return o;
}

inline bool parse_query(const std::uint8_t* data, std::size_t n, Query& out) {
    if (!data || n < kQuerySize) return false;
    detail::Reader r{data, n};
    if (!r.magic(kQueryMagic)) return false;
    const std::uint16_t version = r.u16();
    (void)r.u16();
    out.nonce = r.u64();
    return version == kVersion;
}

// A server's answer: magic "FBLR", version, game port, protocol, build, players, slots, flags
// (bit 0: locked), server id, then name, map, mode, state and join code as length-prefixed strings.
inline std::vector<std::uint8_t> build_reply(const Reply& rep) {
    std::vector<std::uint8_t> o;
    o.reserve(64 + rep.name.size() + rep.map.size() + rep.mode.size());
    o.insert(o.end(), std::begin(kReplyMagic), std::end(kReplyMagic));
    detail::put16(o, kVersion);
    detail::put16(o, rep.port);
    detail::put32(o, rep.protocol);
    detail::put32(o, rep.build);
    detail::put16(o, rep.players);
    detail::put16(o, rep.slots);
    detail::put8(o, rep.locked ? 1 : 0);
    detail::put64(o, rep.server_id);
    detail::put_str(o, rep.name, kNameMax);
    detail::put_str(o, rep.map, kMapMax);
    detail::put_str(o, rep.mode, kModeMax);
    detail::put_str(o, rep.state, kStateMax);
    detail::put_str(o, rep.join_code, kCodeMax);
    return o;
}

inline bool parse_reply(const std::uint8_t* data, std::size_t n, Reply& out) {
    if (!data || n < 27 || n > kMaxReply) return false;
    detail::Reader r{data, n};
    if (!r.magic(kReplyMagic)) return false;
    const std::uint16_t version = r.u16();
    if (version != kVersion) return false;
    Reply rep;
    rep.port = r.u16();
    rep.protocol = r.u32();
    rep.build = r.u32();
    rep.players = r.u16();
    rep.slots = r.u16();
    rep.locked = (r.u8() & 1) != 0;
    rep.server_id = r.u64();
    rep.name = r.str(kNameMax);
    rep.map = r.str(kMapMax);
    rep.mode = r.str(kModeMax);
    rep.state = r.str(kStateMax);
    rep.join_code = r.str(kCodeMax);
    if (r.at != n || rep.port == 0) return false;
    out = std::move(rep);
    return true;
}

}  // namespace lsf::lan
