// Frontborne death-flow self-test (Round 18: kill cam, spectate, Battle Royale death orbit).
// Header-only pieces shared with the game (Game/DeathCam.hpp). No window, no server, no files.
// Build and run from a prepared source tree:
//   g++ -std=c++23 -O2 -IShared fork/deathcam_selftest.cpp -o deathcam_selftest && ./deathcam_selftest
#include "Game/DeathCam.hpp"

#include <cmath>
#include <cstdio>
#include <limits>
#include <vector>

using namespace lsf;
using namespace lsf::dc;

static int g_checks = 0, g_failures = 0;

static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static bool near(float a, float b, float eps = 1e-3f) { return std::fabs(a - b) <= eps; }
static bool near3(const eng::Vec3& a, const eng::Vec3& b, float eps = 1e-2f) { return eng::length(a - b) <= eps; }
static bool finite_sample(const Sample& s) {
    return s.valid && eng::finite(s.position) && std::isfinite(s.yaw) && std::isfinite(s.pitch);
}

static Ring make_ring(int n, double step, double start_at, double shot_at) {
    Ring r;
    for (int i = 0; i < n; ++i) {
        const double t = start_at + double(i) * step;
        Pose p;
        p.position = eng::Vec3{float(i) * 10.0f, 0.0f, float(i) * 5.0f};
        p.yaw = float(i) * 3.0f;
        p.pitch = -2.0f;
        p.at = t;
        if (shot_at >= 0 && t >= shot_at && t - step < shot_at) p.fired_at = shot_at;
        r.push(p);
    }
    return r;
}

static void test_ring_and_playback() {
    std::printf("Pose ring and kill-cam playback:\n");
    Ring r;
    check(r.empty() && r.size() == 0, "a new ring is empty");
    r.push(Pose{{0, 0, 0}, 0, 0, 0.0, -10.0});
    // NaN and infinite poses are refused.
    const float nan = std::numeric_limits<float>::quiet_NaN();
    r.push(Pose{{nan, 0, 0}, 0, 0, 0.1, -10.0});
    r.push(Pose{{0, 0, 0}, 0, 0, std::numeric_limits<double>::infinity(), -10.0});
    check(r.size() == 1, "non-finite poses are not kept");

    // Wrap: 100 pushes keep the newest kRingCap, oldest first.
    Ring w = make_ring(100, 0.05, 0.0, -1.0);
    check(w.size() == kRingCap, "ring holds at most kRingCap poses");
    check(near(w.at(0).position.x, float(100 - kRingCap) * 10.0f), "oldest kept pose is the (100 - cap)th");
    check(near(w.back().position.x, 990.0f), "back() is the newest pose");
    bool ordered = true;
    for (int i = 1; i < w.size(); ++i)
        if (w.at(i).at < w.at(i - 1).at) ordered = false;
    check(ordered, "at(0..n-1) runs oldest to newest after wrapping");

    // Playback: replay the last poses at 1x from the start of the window, then hold.
    Ring k = make_ring(60, 0.05, 100.0, 102.0);   // 200.0 .. 102.95, a shot at 102.0
    Playback pb;
    check(!pb.active && !pb.sample(100.0).valid, "inactive playback has no sample");
    pb.start(k, kRingCap, 500.0);
    check(pb.active, "playback starts on a full ring");
    double from = 0, to = 0;
    check(pb.window(from, to) && near(float(to - from), 2.95f), "window is the last poses before the kill");
    Sample a = pb.sample(500.0);
    check(finite_sample(a), "sample at the start is valid and finite");
    check(near3(a.position, k.at(0).position), "sample at the start is the first pose of the window");
    Sample mid = pb.sample(501.0);
    check(finite_sample(mid), "sample 1 s in is valid and finite");
    // 1 s in is 20 poses further along the straight line (x grows 10 a pose).
    check(near(mid.position.x, a.position.x + 200.0f, 0.5f), "sample 1 s in is 1 s of the killer's movement ahead");
    check(std::fabs(mid.yaw - a.yaw) > 1.0f, "the killer's facing replays too");
    Sample last = pb.sample(510.0);
    check(finite_sample(last) && near3(last.position, k.back().position), "after the window the last pose is held");
    check(near(last.yaw, k.back().yaw) && near(last.pitch, k.back().pitch), "held pose keeps the last facing");
    check(pb.flash_at(502.0), "a recorded shot flashes when the replay reaches it");
    check(!pb.flash_at(501.0) && !pb.flash_at(503.0), "no flash away from the shot");
    // A single-pose ring holds still and is still finite.
    Ring one;
    one.push(Pose{{5, 0, 5}, 90, 0, 10.0, -10.0});
    Playback p1;
    p1.start(one, kRingCap, 20.0);
    Sample s1 = p1.sample(21.5);
    check(finite_sample(s1) && near(s1.yaw, 90.0f) && near3(s1.position, eng::Vec3{5, 0, 5}), "a one-pose ring holds that pose, finite");
    // Degenerate timestamps (two poses at the same time) never divide by zero or make a NaN.
    Ring dup;
    dup.push(Pose{{0, 0, 0}, 0, 0, 4.0, -10.0});
    dup.push(Pose{{10, 0, 0}, 10, 0, 4.0, -10.0});
    Playback pd;
    pd.start(dup, kRingCap, 0.0);
    bool dup_finite = true;
    for (int i = 0; i < 40; ++i) dup_finite = dup_finite && finite_sample(pd.sample(double(i) * 0.05));
    check(dup_finite, "identical pose times never produce a NaN");
    // A NaN pose put straight into a ring would still be refused by sample().
    Ring bad;
    bad.push(Pose{{nan, nan, nan}, nan, nan, 0.0, -10.0});
    Playback pbad;
    pbad.start(bad, kRingCap, 0.0);
    check(!pbad.active || !pbad.sample(0.5).valid, "a NaN ring never gives a valid sample");
}

static void test_state_machine() {
    std::printf("Death state machine:\n");
    State st;
    check(st.phase == Phase::Alive && !st.kill_cam(0.0) && !st.spectating() && !st.orbiting(), "starts alive, no camera");

    // Kill cam with a replay: about 3 seconds, then spectate.
    st.killed(true, 10.0);
    check(st.kill_cam_phase() && st.kill_cam(10.0), "killed with a replay enters the kill cam at once");
    check(near(st.remaining(10.0), kKillCamSeconds, 1e-3f), "kill cam lasts about 3 seconds");
    check(!st.advance(12.9), "still in the kill cam at 2.9 s");
    check(st.kill_cam(12.9), "the kill cam camera is still showing at 2.9 s");
    check(st.advance(13.0), "the kill cam hands over at 3.0 s");
    check(st.spectating() && !st.kill_cam_phase(), "after the kill cam the flow is in spectate");
    check(!st.advance(13.1), "advance only fires once per phase change");

    // Skip: the kill cam ends at once (next advance), and no camera shows in between.
    st.killed(true, 20.0);
    st.skip(20.5);
    check(!st.kill_cam(20.5) || st.remaining(20.5) <= 0.0f, "skip ends the kill cam immediately");
    check(st.advance(20.5), "skipped kill cam hands over at once");
    check(st.spectating(), "skipped kill cam goes to spectate");

    // A death with no killer view waits kNoCamSeconds, not 3 s.
    st.killed(false, 30.0);
    check(!st.kill_cam(30.0) && st.kill_cam_phase(), "no replay: no kill cam camera, short wait");
    check(!st.advance(30.5), "short wait is still running at 0.5 s");
    check(st.advance(30.7), "short wait hands over at 0.7 s");

    // Respawn cancels everything and returns to alive at once.
    st.killed(true, 40.0);
    check(st.kill_cam(40.5), "kill cam running before respawn");
    st.alive();
    check(st.phase == Phase::Alive && !st.kill_cam(40.5) && !st.spectating() && !st.orbiting(), "respawn cancels the kill cam");
    check(!st.advance(41.0), "respawn leaves nothing to advance");
    st.killed(true, 50.0);
    st.skip(53.1);
    st.advance(53.1);
    st.spectate(7);
    check(st.spectating() && st.target == 7, "spectating a soldier after death");
    st.alive();
    check(st.phase == Phase::Alive && st.target == 0, "respawn also cancels spectating");
}

static void test_targets() {
    std::printf("Spectate target switching:\n");
    std::vector<u32> ids = {2, 3, 4};
    check(next_target(ids, 0, 1) == 2, "no current target: the first soldier");
    check(next_target(ids, 2, 1) == 3 && next_target(ids, 2, -1) == 4, "next and previous go round the roster");
    check(next_target(ids, 4, 1) == 2, "next wraps past the last");
    check(has_target(ids, 3) && !has_target(ids, 9) && !has_target(ids, 0), "has_target finds only listed soldiers");
    // Teammate 3 dies: the target is lost and switches to the next living one.
    State st;
    st.killed(true, 0.0);
    st.advance(kKillCamSeconds);
    st.spectate(3);
    ids.erase(ids.begin() + 1);   // 3 is gone
    check(!has_target(ids, st.target), "a dead teammate drops out of the roster");
    const u32 next = next_target(ids, st.target, 1);
    st.spectate(next);
    check(st.target == 2 && st.target != 3, "the target switches to a living teammate when the watched one dies");
    check(next_target(ids, 2, 1) == 4, "next from the first living teammate is the one after him");
    // Last teammate dies: empty roster gives no target (Battle Royale then orbits).
    ids.clear();
    check(next_target(ids, 4, 1) == 0 && !has_target(ids, 4), "with nobody left there is no target");
    // One soldier: next and previous stay on him.
    ids = {8};
    check(next_target(ids, 8, 1) == 8 && next_target(ids, 8, -1) == 8 && next_target(ids, 0, -1) == 8, "one soldier: always him");
}

static void test_br_orbit() {
    std::printf("Battle Royale death orbit:\n");
    State st;
    st.killed(true, 100.0);
    st.advance(103.0);
    st.orbit(103.0, 30.0f);
    check(st.orbiting() && st.target == 0, "no squadmate: the flow orbits where you fell");
    check(near(st.orbit_angle(103.0), 30.0f), "orbit starts at the given heading");
    check(near(st.orbit_angle(108.0), 30.0f + kOrbitDegPerSec * 5.0f, 1e-2f), "orbit turns slowly at a steady rate");
    const eng::Vec3 centre{1000, 0, -500};
    const OrbitPose a = orbit_pose(centre, 0.0f);
    const OrbitPose b = orbit_pose(centre, 90.0f);
    check(eng::finite(a.eye) && eng::finite(a.look_at) && eng::finite(b.eye), "orbit poses are finite");
    check(near(eng::length(eng::Vec3{a.eye.x - centre.x, 0, a.eye.z - centre.z}), kOrbitDistance, 0.5f), "orbit eye stays at the orbit distance");
    check(near(a.eye.y - centre.y, kOrbitHeight, 0.5f), "orbit eye stays at the orbit height");
    check(eng::dot(eng::normalize(a.look_at - a.eye), eng::normalize(centre + eng::Vec3{0, 80, 0} - a.eye)) > 0.999f, "orbit camera looks at where you fell");
    check(eng::length(a.eye - b.eye) > kOrbitDistance, "turning the angle moves the camera round the spot");
    // Degenerate input: NaN centre or angle gives a finite pose, never a NaN camera.
    const float nan = std::numeric_limits<float>::quiet_NaN();
    const OrbitPose n1 = orbit_pose(eng::Vec3{nan, 0, 0}, 10.0f);
    const OrbitPose n2 = orbit_pose(centre, nan);
    check(eng::finite(n1.eye) && eng::finite(n1.look_at) && eng::finite(n2.eye) && eng::finite(n2.look_at), "bad centre or angle still gives a finite orbit pose");
    // Until the match ends the orbit never leaves the orbit phase on its own.
    check(st.orbiting() && !st.advance(5000.0), "the orbit stays until the match ends (or respawn)");
    st.alive();
    check(st.phase == Phase::Alive && !st.orbiting(), "respawn / reset ends the orbit");
}

int main() {
    std::printf("Frontborne death-flow self-test (Round 18: kill cam, spectate, death orbit)\n\n");
    test_ring_and_playback();
    std::printf("\n");
    test_state_machine();
    std::printf("\n");
    test_targets();
    std::printf("\n");
    test_br_orbit();
    std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
