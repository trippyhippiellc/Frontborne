// Frontborne — wire protocol (version 1).
// Little-endian, explicit byte packing. One packet carries a header plus frames.
#pragma once

#include "math.hpp"

#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace fb {

inline constexpr uint16_t kProtocolVersion = 1;
inline constexpr uint32_t kMaxPacketSize = 1200;
inline constexpr uint32_t kMaxNameLength = 16;

enum class MsgType : uint8_t {
    C2S_Hello = 1,
    C2S_Input = 2,
    C2S_Fire = 3,
    C2S_Reload = 4,
    S2C_Welcome = 10,
    S2C_Snapshot = 11,
    S2C_Event = 12,
};

enum EventKind : uint8_t {
    Ev_Joined = 1,
    Ev_Left = 2,
    Ev_Hit = 3,
    Ev_Kill = 4,
    Ev_Shot = 5,
    Ev_Respawn = 6,
};

inline constexpr uint8_t kFlagOnGround = 1 << 0;
inline constexpr uint8_t kFlagAlive = 1 << 1;
inline constexpr uint8_t kFlagReloading = 1 << 2;

enum Button : uint16_t {
    Btn_Jump = 1 << 0,
    Btn_Walk = 1 << 1,
};

class ByteWriter {
public:
    std::vector<uint8_t> buf;
    void u8(uint8_t v) { buf.push_back(v); }
    void u16(uint16_t v) { buf.push_back(uint8_t(v)); buf.push_back(uint8_t(v >> 8)); }
    void u32(uint32_t v) { for (int i = 0; i < 4; ++i) buf.push_back(uint8_t(v >> (8 * i))); }
    void i8(int8_t v) { buf.push_back(uint8_t(v)); }
    void f32(float v) {
        uint32_t u;
        std::memcpy(&u, &v, 4);
        u32(u);
    }
    void vec3(const Vec3& v) { f32(v.x); f32(v.y); f32(v.z); }
    void str(const std::string& s) {
        const uint8_t n = uint8_t(s.size() > 255 ? 255 : s.size());
        u8(n);
        buf.insert(buf.end(), s.begin(), s.begin() + n);
    }
    void bytes(const void* p, size_t n) {
        const uint8_t* b = static_cast<const uint8_t*>(p);
        buf.insert(buf.end(), b, b + n);
    }
};

class ByteReader {
public:
    ByteReader(const uint8_t* data, size_t len) : p_(data), left_(len) {}
    bool ok() const { return ok_; }
    bool empty() const { return left_ == 0; }
    uint8_t u8() {
        if (left_ < 1) { ok_ = false; return 0; }
        const uint8_t v = *p_++;
        --left_;
        return v;
    }
    uint16_t u16() {
        const uint16_t a = u8();
        const uint16_t b = u8();
        return uint16_t(a | (b << 8));
    }
    uint32_t u32() {
        uint32_t v = 0;
        for (int i = 0; i < 4; ++i) v |= uint32_t(u8()) << (8 * i);
        return v;
    }
    int8_t i8() { return int8_t(u8()); }
    float f32() {
        const uint32_t u = u32();
        float v;
        std::memcpy(&v, &u, 4);
        return v;
    }
    Vec3 vec3() {
        const float x = f32();
        const float y = f32();
        const float z = f32();
        return {x, y, z};
    }
    std::string str() {
        const uint8_t n = u8();
        if (left_ < n) { ok_ = false; return {}; }
        std::string s(reinterpret_cast<const char*>(p_), n);
        p_ += n;
        left_ -= n;
        return s;
    }

private:
    const uint8_t* p_;
    size_t left_;
    bool ok_ = true;
};

struct Hello {
    uint32_t nonce = 0;
    std::string name;
    std::vector<uint8_t> encode() const {
        ByteWriter w;
        w.u32(nonce);
        w.str(name.substr(0, kMaxNameLength));
        return w.buf;
    }
    static bool decode(const uint8_t* d, size_t n, Hello& out) {
        ByteReader r(d, n);
        out.nonce = r.u32();
        out.name = r.str();
        if (out.name.size() > kMaxNameLength) out.name.resize(kMaxNameLength);
        return r.ok() && r.empty();
    }
};

struct Welcome {
    uint32_t id = 0;
    float tick_rate = 60.0f;
    std::string map;
    std::vector<uint8_t> encode() const {
        ByteWriter w;
        w.u32(id);
        w.f32(tick_rate);
        w.str(map);
        return w.buf;
    }
    static bool decode(const uint8_t* d, size_t n, Welcome& out) {
        ByteReader r(d, n);
        out.id = r.u32();
        out.tick_rate = r.f32();
        out.map = r.str();
        return r.ok() && r.empty();
    }
};

struct InputMsg {
    uint32_t seq = 0;
    uint16_t buttons = 0;
    float yaw = 0;
    float pitch = 0;
    int8_t forward = 0;
    int8_t side = 0;
    std::vector<uint8_t> encode() const {
        ByteWriter w;
        w.u32(seq);
        w.u16(buttons);
        w.f32(yaw);
        w.f32(pitch);
        w.i8(forward);
        w.i8(side);
        return w.buf;
    }
    static bool decode(const uint8_t* d, size_t n, InputMsg& out) {
        ByteReader r(d, n);
        out.seq = r.u32();
        out.buttons = r.u16();
        out.yaw = r.f32();
        out.pitch = r.f32();
        out.forward = r.i8();
        out.side = r.i8();
        if (out.forward < -1) out.forward = -1;
        if (out.forward > 1) out.forward = 1;
        if (out.side < -1) out.side = -1;
        if (out.side > 1) out.side = 1;
        return r.ok() && r.empty();
    }
};

struct PlayerSnap {
    uint32_t id = 0;
    Vec3 pos;
    float yaw = 0;
    float pitch = 0;
    uint8_t health = 0;
    uint8_t flags = 0;
    uint16_t score = 0;
    std::string name;
};

struct Snapshot {
    uint32_t tick = 0;
    uint32_t ack_input_seq = 0;
    uint32_t self_id = 0;
    Vec3 self_pos;
    Vec3 self_vel;
    uint8_t self_flags = 0;
    uint8_t health = 0;
    uint8_t ammo = 0;
    uint8_t reserve = 0;
    uint16_t score = 0;
    float respawn_in = 0;
    std::vector<PlayerSnap> players;  // other players only

    std::vector<uint8_t> encode() const {
        ByteWriter w;
        w.u32(tick);
        w.u32(ack_input_seq);
        w.u32(self_id);
        w.vec3(self_pos);
        w.vec3(self_vel);
        w.u8(self_flags);
        w.u8(health);
        w.u8(ammo);
        w.u8(reserve);
        w.u16(score);
        w.f32(respawn_in);
        w.u8(uint8_t(players.size() > 31 ? 31 : players.size()));
        for (size_t i = 0; i < players.size() && i < 31; ++i) {
            const PlayerSnap& p = players[i];
            w.u32(p.id);
            w.vec3(p.pos);
            w.f32(p.yaw);
            w.f32(p.pitch);
            w.u8(p.health);
            w.u8(p.flags);
            w.u16(p.score);
            w.str(p.name.substr(0, kMaxNameLength));
        }
        return w.buf;
    }
    static bool decode(const uint8_t* d, size_t n, Snapshot& out) {
        ByteReader r(d, n);
        out.tick = r.u32();
        out.ack_input_seq = r.u32();
        out.self_id = r.u32();
        out.self_pos = r.vec3();
        out.self_vel = r.vec3();
        out.self_flags = r.u8();
        out.health = r.u8();
        out.ammo = r.u8();
        out.reserve = r.u8();
        out.score = r.u16();
        out.respawn_in = r.f32();
        const uint8_t count = r.u8();
        out.players.clear();
        for (uint8_t i = 0; i < count; ++i) {
            PlayerSnap p;
            p.id = r.u32();
            p.pos = r.vec3();
            p.yaw = r.f32();
            p.pitch = r.f32();
            p.health = r.u8();
            p.flags = r.u8();
            p.score = r.u16();
            p.name = r.str();
            out.players.push_back(std::move(p));
        }
        return r.ok() && r.empty();
    }
};

struct Event {
    uint8_t kind = 0;
    uint32_t a = 0;  // attacker / shooter / player
    uint32_t b = 0;  // victim
    uint8_t x = 0;   // damage
    uint8_t y = 0;   // zone (0 body, 1 head) or hit flag
    uint8_t z = 0;   // remaining health
    Vec3 p;          // position (origin / respawn point)
    Vec3 d;          // direction
    std::string name;

    std::vector<uint8_t> encode() const {
        ByteWriter w;
        w.u8(kind);
        w.u32(a);
        w.u32(b);
        w.u8(x);
        w.u8(y);
        w.u8(z);
        w.vec3(p);
        w.vec3(d);
        w.str(name);
        return w.buf;
    }
    static bool decode(const uint8_t* d, size_t n, Event& out) {
        ByteReader r(d, n);
        out.kind = r.u8();
        out.a = r.u32();
        out.b = r.u32();
        out.x = r.u8();
        out.y = r.u8();
        out.z = r.u8();
        out.p = r.vec3();
        out.d = r.vec3();
        out.name = r.str();
        return r.ok() && r.empty();
    }
};

}  // namespace fb
