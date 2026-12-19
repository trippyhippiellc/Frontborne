// Frontborne shot feedback (patches 1780-1819): pooled tracers, muzzle flashes and impact puffs,
// plus the rules for teammate name tags. Plain values and fixed arrays only: no allocation, no
// textures, no renderer change. The client copies these values into the existing sprite and beam
// drawing calls; the self-test checks the pools and tag rules without a GPU.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace lsf::fb {

using u8 = std::uint8_t;
using u32 = std::uint32_t;

inline constexpr std::size_t kMaxTracers = 32;
inline constexpr std::size_t kMaxImpacts = 32;
inline constexpr std::size_t kMaxFlashes = 8;

inline constexpr float kTracerLife = 0.09f;      // seconds: short enough to read as a streak
inline constexpr float kFlashLife = 0.055f;      // seconds: a few frames at 60 fps
inline constexpr float kImpactLife = 0.34f;      // seconds: longest dust puff
inline constexpr float kMaxTagRangeCm = 2400.0f; // teammate tags stop at 24 m
inline constexpr float kTagFadeStartCm = 1900.0f;

enum TracerTeam : u8 { TracerLocal = 0, TracerAlly = 1, TracerEnemy = 2 };
enum TracerClass : u8 { Rifle = 0, SMG, Shotgun, Sniper, MG, Pistol, Other };

enum class ImpactKind : u8 { Dust = 0, Spark, Armour, Cloth };
enum class TagMode : u8 { Off = 0, Teams, BrSquad };

// Small plain vector so this header has no engine dependency and the headless test stays light.
struct V3 {
    float x = 0, y = 0, z = 0;
};

struct Tracer {
    V3 a, b;
    float age = 0, life = kTracerLife;
    u8 team = TracerLocal;
    u8 cls = Other;
    bool from_barrel = false;
    bool active = false;
    u32 shooter = 0;
};

struct Flash {
    V3 pos, dir;
    float age = 0, life = kFlashLife;
    u8 team = TracerLocal;
    u8 variant = 0;
    bool local = false;
    bool active = false;
    u32 shooter = 0;   // someone else's shot: anchored to his drawn muzzle when available
};

struct Impact {
    V3 pos, vel;
    float age = 0, life = kImpactLife;
    float size0 = 6, size1 = 20;
    u32 colour = 0xFFFFFFFFu;   // ABGR
    ImpactKind kind = ImpactKind::Dust;
    bool alpha = true;          // true: alpha sprite, false: additive (sparks)
    bool active = false;
};

// ABGR, the renderer's sprite and beam colour order.
inline constexpr u32 abgr(int r, int g, int b, int a = 255) {
    return u32(a & 255) << 24 | u32(b & 255) << 16 | u32(g & 255) << 8 | u32(r & 255);
}

inline u32 with_alpha(u32 c, float a) {
    const float k = std::clamp(a, 0.0f, 1.0f);
    return (c & 0x00FFFFFFu) | u32(k * float(c >> 24)) << 24;
}

// Enemy shots are orange-red so their source reads at once; teammates are cool blue; yours gold.
inline constexpr u32 tracer_colour(u8 team) {
    return team == TracerEnemy ? abgr(255, 86, 56) : team == TracerAlly ? abgr(120, 190, 255) : abgr(255, 214, 120);
}

inline u32 tracer_abgr(u8 team, float age, float life) {
    const float left = std::clamp(1.0f - age / std::max(life, 1e-4f), 0.0f, 1.0f);
    // Bright at birth, faded by the end; a trace stays visible for its whole short life.
    return with_alpha(tracer_colour(team), 0.30f + 0.70f * left);
}

inline float tracer_width(u8 cls) {
    if (cls == Sniper) return 3.0f;
    if (cls == Shotgun) return 2.6f;
    if (cls == MG) return 2.6f;
    return 2.2f;
}

inline float normalised_age(float age, float life) { return std::clamp(age / std::max(life, 1e-4f), 0.0f, 1.0f); }

inline float sprite_alpha(float age, float life) {
    const float t = normalised_age(age, life);
    return 1.0f - t * t;
}

inline float sprite_size(float size0, float size1, float age, float life) {
    const float t = normalised_age(age, life);
    return size0 + (size1 - size0) * (1.0f - (1.0f - t) * (1.0f - t));
}

// Hit-zone flavour: armour sparks for head and chest, a cloth puff for limbs and stomach.
inline ImpactKind hit_impact_kind(bool head_or_chest) { return head_or_chest ? ImpactKind::Armour : ImpactKind::Cloth; }

// Which tag rule applies: team modes, Battle Royale squads, or none.
inline TagMode tag_mode(bool team_mode, bool battle_royale, bool br_squad) {
    if (battle_royale) return br_squad ? TagMode::BrSquad : TagMode::Off;
    return team_mode ? TagMode::Teams : TagMode::Off;
}

struct TagRequest {
    bool viewer_alive = false;
    bool is_self = false;
    bool subject_alive = false;
    bool subject_hidden = false;
    bool same_team = false;
    bool same_squad = false;
    bool in_front = false;
    bool clear_line_of_sight = false;   // no tag through walls
    bool near_crosshair = false;
    float distance_cm = 0;
};

// Tags are for living teammates only: never enemies, never the dead, never through walls, and
// never on top of the crosshair.
inline bool tag_visible(TagMode mode, const TagRequest& r) {
    if (mode == TagMode::Off || !r.viewer_alive || r.is_self || !r.subject_alive || r.subject_hidden) return false;
    if (mode == TagMode::Teams && !r.same_team) return false;
    if (mode == TagMode::BrSquad && !r.same_squad) return false;
    if (!r.in_front || !r.clear_line_of_sight || r.near_crosshair) return false;
    return r.distance_cm >= 0.0f && r.distance_cm <= kMaxTagRangeCm;
}

inline float tag_alpha(float distance_cm) {
    if (distance_cm <= kTagFadeStartCm) return 1.0f;
    const float t = std::clamp((distance_cm - kTagFadeStartCm) / (kMaxTagRangeCm - kTagFadeStartCm), 0.0f, 1.0f);
    return 1.0f - t * t;
}

// Fixed pools. Spawning never allocates. At the cap the oldest live entry is overwritten, except
// that the local player's flash keeps slot 0 and world flashes recycle slots 1..7 around it.
class Pool {
public:
    Pool() {
        for (Tracer& t : tracers_) t = Tracer{};
        for (Impact& i : impacts_) i = Impact{};
        for (Flash& f : flashes_) f = Flash{};
    }

    bool spawn_tracer(const V3& a, const V3& b, u8 team, u8 cls, bool from_barrel = false, u32 shooter = 0) {
        Tracer* t = free_tracer();
        if (!t) return false;
        *t = Tracer{};
        t->a = a, t->b = b, t->team = team, t->cls = cls, t->from_barrel = from_barrel, t->shooter = shooter;
        t->life = kTracerLife, t->age = 0, t->active = true;
        return true;
    }

    bool spawn_flash(const V3& pos, const V3& dir, u8 team, u8 variant = 0, bool local = false, u32 shooter = 0) {
        Flash* f = local ? &flashes_[0] : free_flash();
        if (!f) return false;
        *f = Flash{};
        f->pos = pos, f->dir = dir, f->team = team, f->variant = variant, f->local = local, f->shooter = shooter;
        f->life = kFlashLife, f->age = 0, f->active = true;
        return true;
    }

    bool spawn_impact(const Impact& in) {
        Impact* p = free_impact();
        if (!p) return false;
        *p = in;
        p->age = 0;
        p->active = true;
        if (p->life <= 0.0f) p->life = kImpactLife;
        return true;
    }

    void advance(float dt) {
        if (dt <= 0.0f) return;
        for (Tracer& t : tracers_)
            if (t.active && (t.age += dt) >= t.life) t.active = false;
        for (Flash& f : flashes_)
            if (f.active && (f.age += dt) >= f.life) f.active = false;
        for (Impact& i : impacts_)
            if (i.active && (i.age += dt) >= i.life) i.active = false;
    }

    // A recording seek or a fresh match: drop everything without touching the fixed storage.
    void clear() {
        for (Tracer& t : tracers_) t.active = false;
        for (Flash& f : flashes_) f.active = false;
        for (Impact& i : impacts_) i.active = false;
    }

    const std::array<Tracer, kMaxTracers>& tracers() const { return tracers_; }
    const std::array<Flash, kMaxFlashes>& flashes() const { return flashes_; }
    const std::array<Impact, kMaxImpacts>& impacts() const { return impacts_; }
    // The client anchors a tracer to the drawn muzzle once, then clears its flags in place.
    std::array<Tracer, kMaxTracers>& tracers_mut() { return tracers_; }

    const Flash* local_flash() const { return flashes_[0].active && flashes_[0].local ? &flashes_[0] : nullptr; }

    std::size_t tracer_count() const { return count_if(tracers_); }
    std::size_t flash_count() const { return count_if(flashes_); }
    std::size_t impact_count() const { return count_if(impacts_); }

private:
    template <typename A> static std::size_t count_if(const A& a) {
        std::size_t n = 0;
        for (const auto& e : a) n += e.active ? 1u : 0u;
        return n;
    }

    Tracer* free_tracer() {
        Tracer* oldest = nullptr;
        for (Tracer& t : tracers_) {
            if (!t.active) return &t;
            if (!oldest || t.age > oldest->age) oldest = &t;
        }
        return oldest;
    }

    Impact* free_impact() {
        Impact* oldest = nullptr;
        for (Impact& i : impacts_) {
            if (!i.active) return &i;
            if (!oldest || i.age > oldest->age) oldest = &i;
        }
        return oldest;
    }

    Flash* free_flash() {
        Flash* oldest = nullptr;
        for (std::size_t k = 0; k < flashes_.size(); ++k) {
            Flash& f = flashes_[k];
            if (k == 0 && f.active && f.local) continue;   // keep the first-person burst
            if (!f.active) return &f;
            if (!oldest || f.age > oldest->age) oldest = &f;
        }
        return oldest;
    }

    std::array<Tracer, kMaxTracers> tracers_{};
    std::array<Impact, kMaxImpacts> impacts_{};
    std::array<Flash, kMaxFlashes> flashes_{};
};

}  // namespace lsf::fb
