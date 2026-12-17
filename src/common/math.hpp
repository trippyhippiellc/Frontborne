// Frontborne — small math helpers shared by client and server.
#pragma once

#include <algorithm>
#include <cmath>

namespace fb {

struct Vec3 {
    float x = 0, y = 0, z = 0;
    constexpr Vec3() = default;
    constexpr Vec3(float x_, float y_, float z_) : x(x_), y(y_), z(z_) {}
    Vec3 operator+(const Vec3& o) const { return {x + o.x, y + o.y, z + o.z}; }
    Vec3 operator-(const Vec3& o) const { return {x - o.x, y - o.y, z - o.z}; }
    Vec3 operator-() const { return {-x, -y, -z}; }
    Vec3 operator*(float s) const { return {x * s, y * s, z * s}; }
    Vec3 operator/(float s) const { return {x / s, y / s, z / s}; }
    Vec3& operator+=(const Vec3& o) { x += o.x; y += o.y; z += o.z; return *this; }
    Vec3& operator-=(const Vec3& o) { x -= o.x; y -= o.y; z -= o.z; return *this; }
    Vec3& operator*=(float s) { x *= s; y *= s; z *= s; return *this; }
};

inline float dot(const Vec3& a, const Vec3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline Vec3 cross(const Vec3& a, const Vec3& b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
inline float length_sq(const Vec3& v) { return dot(v, v); }
inline float length(const Vec3& v) { return std::sqrt(length_sq(v)); }
inline Vec3 normalize(const Vec3& v) {
    const float l = length(v);
    return l > 1e-6f ? v / l : Vec3{};
}
inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }
inline float lerpf(float a, float b, float t) { return a + (b - a) * t; }
inline Vec3 lerp(const Vec3& a, const Vec3& b, float t) { return a + (b - a) * t; }

inline constexpr float kPi = 3.14159265358979323846f;
inline constexpr float kDegToRad = kPi / 180.0f;
inline constexpr float kRadToDeg = 180.0f / kPi;

// Yaw 0 looks along +Z; positive yaw turns toward +X. Pitch is degrees, positive looks up.
inline Vec3 forward_from_angles(float yaw_deg, float pitch_deg) {
    const float y = yaw_deg * kDegToRad, p = pitch_deg * kDegToRad;
    const float cp = std::cos(p);
    return {std::sin(y) * cp, std::sin(p), std::cos(y) * cp};
}
inline Vec3 right_from_yaw(float yaw_deg) {
    const float y = yaw_deg * kDegToRad;
    return {std::cos(y), 0.0f, -std::sin(y)};
}

}  // namespace fb
