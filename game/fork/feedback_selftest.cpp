// Frontborne shot feedback self-test (patches 1780-1819).
// Checks the shared header Game/Feedback.hpp without a GPU or game data: fixed caps and oldest
// reuse, lifetime expiry, tracer start and end points, muzzle flash pool and local slot, impact
// kinds, teammate tag rules (ally shown, enemy and dead hidden, range, wall and crosshair), and
// no heap allocation on spawn after warm-up.
// Build and run from a prepared source tree:
//   g++ -std=c++23 -O2 -IShared fork/feedback_selftest.cpp -o feedback_selftest && ./feedback_selftest
#include "Game/Feedback.hpp"

#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <new>
#include <string>

using namespace lsf::fb;

// Allocation counter: every global new / delete in this translation unit goes through these.
static std::atomic<long> g_allocs{0};
void* operator new(std::size_t n) {
    g_allocs.fetch_add(1, std::memory_order_relaxed);
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void* operator new[](std::size_t n) { return ::operator new(n); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const std::string& what) {
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::printf("  [FAIL] %s\n", what.c_str());
    }
}
static bool near(float a, float b, float eps = 1e-4f) { return std::fabs(a - b) <= eps; }

static void test_caps_and_expiry() {
    std::printf("Caps, reuse and lifetimes\n");
    Pool p;
    check(p.tracer_count() == 0 && p.flash_count() == 0 && p.impact_count() == 0, "new pool is empty");
    check(kMaxTracers == 32 && kMaxImpacts == 32 && kMaxFlashes == 8, "caps are 32 / 32 / 8");
    check(kTracerLife >= 0.05f && kTracerLife <= 0.12f, "tracer life is inside 0.05..0.12 s");

    // Tracers: fill to the cap, then one more reuses the oldest live entry.
    for (std::size_t i = 0; i < kMaxTracers; ++i)
        check(p.spawn_tracer({0, 0, 0}, {float(i + 1), 0, 0}, TracerLocal, Rifle), "tracer spawned below the cap");
    p.advance(0.02f);
    check(p.tracer_count() == kMaxTracers, "tracer pool full at 32");
    check(p.spawn_tracer({0, 0, 0}, {999, 0, 0}, TracerEnemy, Sniper), "tracer spawned at the cap");
    check(p.tracer_count() == kMaxTracers, "tracer pool stays at 32 after reuse");
    bool newest = false, oldest = false;
    for (const Tracer& t : p.tracers()) {
        if (t.active && near(t.b.x, 999.0f)) newest = true;
        if (t.active && near(t.b.x, 1.0f)) oldest = true;
    }
    check(newest && !oldest, "spawn at the cap overwrites the oldest tracer");

    // Lifetime expiry.
    Pool q;
    q.spawn_tracer({0, 0, 0}, {100, 0, 0}, TracerEnemy, Rifle);
    q.advance(kTracerLife * 0.5f);
    check(q.tracer_count() == 1, "tracer live at half life");
    q.advance(kTracerLife * 0.6f);
    check(q.tracer_count() == 0, "tracer gone after its short life");

    // Muzzle flashes: local burst keeps slot 0, world flashes recycle slots 1..7.
    Pool f;
    check(f.spawn_flash({1, 2, 3}, {1, 0, 0}, TracerLocal, 1, true), "local flash spawned");
    for (std::size_t i = 0; i < kMaxFlashes + 6; ++i)
        check(f.spawn_flash({float(i), 0, 0}, {1, 0, 0}, TracerEnemy, u8(i % 3), false), "world flash spawned");
    check(f.flash_count() <= kMaxFlashes, "flash pool never exceeds 8");
    check(f.local_flash() != nullptr, "local flash survives world flash pressure");
    check(f.spawn_flash({9, 9, 9}, {1, 0, 0}, TracerLocal, 2, true), "new local flash replaces slot 0");
    check(f.local_flash() && near(f.local_flash()->pos.x, 9.0f) && f.local_flash()->variant == 2, "local flash is the newest one");
    f.advance(kFlashLife * 0.5f);
    check(f.local_flash() != nullptr, "local flash live at half life");
    f.advance(kFlashLife);
    check(f.local_flash() == nullptr && f.flash_count() == 0, "flashes expire together after their short life");

    // Impacts: cap, oldest reuse, expiry.
    Pool im;
    for (std::size_t i = 0; i < kMaxImpacts; ++i) {
        Impact in;
        in.pos = {float(i), 0, 0};
        in.kind = ImpactKind::Dust;
        in.life = 0.3f;
        check(im.spawn_impact(in), "impact spawned below the cap");
    }
    im.advance(0.05f);
    Impact late;
    late.pos = {777, 0, 0};
    late.kind = ImpactKind::Armour;
    late.alpha = false;
    late.life = 0.2f;
    check(im.spawn_impact(late), "impact spawned at the cap");
    check(im.impact_count() == kMaxImpacts, "impact pool stays at 32 after reuse");
    bool latest = false, first = false;
    for (const Impact& i : im.impacts()) {
        if (i.active && near(i.pos.x, 777.0f) && i.kind == ImpactKind::Armour && !i.alpha) latest = true;
        if (i.active && near(i.pos.x, 0.0f)) first = true;
    }
    check(latest && !first, "spawn at the cap overwrites the oldest impact");
    im.advance(0.25f);
    check(im.impact_count() == 0, "impacts expire after their life");

    check(hit_impact_kind(true) == ImpactKind::Armour && hit_impact_kind(false) == ImpactKind::Cloth,
          "armour sparks for head/chest, cloth puff otherwise");
}

static void test_tracer_endpoints_and_colour() {
    std::printf("Tracer points, fade and colour\n");
    Pool p;
    p.spawn_tracer({12, 34, 56}, {1200, 400, -300}, TracerEnemy, Sniper);
    const Tracer& t = p.tracers()[0];
    check(t.active && near(t.a.x, 12) && near(t.a.y, 34) && near(t.a.z, 56), "tracer starts at the muzzle");
    check(near(t.b.x, 1200) && near(t.b.y, 400) && near(t.b.z, -300), "tracer ends at the hit point or max range");
    check(t.team == TracerEnemy && t.cls == Sniper && near(t.life, kTracerLife), "tracer keeps team, class and short life");

    const u32 e = tracer_colour(TracerEnemy), a = tracer_colour(TracerAlly), l = tracer_colour(TracerLocal);
    check(e != a && e != l && a != l, "local, ally and enemy tracers have distinct colours");
    check((e & 0xFFu) > ((e >> 16) & 0xFFu), "enemy tracer is warm red-orange");
    const u32 bright = tracer_abgr(TracerEnemy, 0.0f, kTracerLife), dim = tracer_abgr(TracerEnemy, kTracerLife * 0.9f, kTracerLife);
    check((bright >> 24) > (dim >> 24), "tracer fades toward the end of its life");
    check(dim >> 24 >= 60, "tracer stays visible during its life");
    check(tracer_width(Sniper) > tracer_width(Rifle) && tracer_width(Rifle) <= 3.0f, "tracers stay thin");
}

static void test_teammate_tags() {
    std::printf("Teammate tags\n");
    check(tag_mode(true, false, false) == TagMode::Teams, "team modes use team tags");
    check(tag_mode(true, true, true) == TagMode::BrSquad, "BR squads use squad tags");
    check(tag_mode(true, true, false) == TagMode::Off, "BR solo has no teammate tags");
    check(tag_mode(false, false, false) == TagMode::Off, "free-for-all has no teammate tags");

    TagRequest ally;
    ally.viewer_alive = true;
    ally.subject_alive = true;
    ally.same_team = true;
    ally.in_front = true;
    ally.clear_line_of_sight = true;
    ally.distance_cm = 900;
    check(tag_visible(TagMode::Teams, ally), "living ally in view and range shows a tag");

    TagRequest r = ally;
    r.same_team = false;
    check(!tag_visible(TagMode::Teams, r), "enemy never shows a tag");

    r = ally;
    r.subject_alive = false;
    check(!tag_visible(TagMode::Teams, r), "dead teammate shows no tag");

    r = ally;
    r.subject_hidden = true;
    check(!tag_visible(TagMode::Teams, r), "hidden teammate shows no tag");

    r = ally;
    r.is_self = true;
    check(!tag_visible(TagMode::Teams, r), "your own head shows no tag");

    r = ally;
    r.viewer_alive = false;
    check(!tag_visible(TagMode::Teams, r), "dead viewer sees no teammate tags");

    r = ally;
    r.clear_line_of_sight = false;
    check(!tag_visible(TagMode::Teams, r), "no tag through walls");

    r = ally;
    r.near_crosshair = true;
    check(!tag_visible(TagMode::Teams, r), "no tag on the crosshair");

    r = ally;
    r.in_front = false;
    check(!tag_visible(TagMode::Teams, r), "no tag behind the viewer");

    r = ally;
    r.distance_cm = kMaxTagRangeCm + 1.0f;
    check(!tag_visible(TagMode::Teams, r), "tag beyond 24 m is hidden");
    r.distance_cm = kMaxTagRangeCm;
    check(tag_visible(TagMode::Teams, r), "tag at 24 m is still visible");
    check(near(tag_alpha(1000.0f), 1.0f) && tag_alpha(kMaxTagRangeCm * 0.99f) < 0.1f && tag_alpha(kMaxTagRangeCm) == 0.0f,
          "tag fades out near the range limit");

    TagRequest squad = ally;
    squad.same_team = false;
    squad.same_squad = true;
    check(tag_visible(TagMode::BrSquad, squad), "BR squadmate shows a tag even on another team slot");
    squad.same_squad = false;
    check(!tag_visible(TagMode::BrSquad, squad), "BR enemy squad shows no tag");
    check(!tag_visible(TagMode::Off, ally), "tags off in modes without teammates");
}

static void test_no_allocation() {
    std::printf("No allocation on spawn after warm-up\n");
    Pool p;
    // Warm up every code path.
    for (int i = 0; i < 64; ++i) {
        p.spawn_tracer({0, 0, 0}, {float(i), 0, 0}, TracerLocal, Rifle);
        p.spawn_flash({0, 0, 0}, {1, 0, 0}, TracerLocal, 0, (i & 3) == 0);
        p.spawn_flash({1, 0, 0}, {1, 0, 0}, TracerEnemy, u8(i % 3), false);
        Impact in;
        in.kind = ImpactKind(i % 4);
        p.spawn_impact(in);
        p.advance(0.011f);
    }
    const long before = g_allocs.load();
    for (int i = 0; i < 4096; ++i) {
        p.spawn_tracer({0, 0, 0}, {float(i), 0, 0}, u8(i % 3), u8(i % 6));
        p.spawn_flash({0, 0, 0}, {1, 0, 0}, u8(i % 3), u8(i % 3), false);
        p.spawn_flash({0, 0, 0}, {1, 0, 0}, TracerLocal, 0, true);
        Impact in;
        in.pos = {float(i), 1, 2};
        in.kind = ImpactKind(i % 4);
        p.spawn_impact(in);
        p.advance(0.01f);
        (void)p.tracer_count();
        (void)p.flash_count();
        (void)p.impact_count();
    }
    const long after = g_allocs.load();
    check(after == before, "spawn, advance and counts cause zero heap allocations");
    if (after != before) std::printf("  allocations during loop: %ld\n", after - before);
}

int main() {
    std::printf("Frontborne shot feedback self-test (patches 1780-1819)\n\n");
    test_caps_and_expiry();
    std::printf("\n");
    test_tracer_endpoints_and_colour();
    std::printf("\n");
    test_teammate_tags();
    std::printf("\n");
    test_no_allocation();
    std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
