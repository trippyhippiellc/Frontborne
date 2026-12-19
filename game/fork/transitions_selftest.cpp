// Frontborne transitions self-test (patches 1740-1779).
// Checks the pure logic behind the loading screen, the fades and the menu backdrop build:
// the loading state machine (hidden -> shown -> ready -> hidden), fade timing in and out and
// skip on input, tip rotation with no repeats back to back, and the loading screen layout at
// 1600x900, 1280x720 and 4:3 (every band inside the screen and the margins, nothing overlaps,
// the bar inside the margins). Header-only, no GPU, no game data.
// Build and run from a prepared source tree:
//   g++ -std=c++17 -O2 -IShared fork/transitions_selftest.cpp -o transitions_selftest && ./transitions_selftest
#include "Game/Transitions.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace lsf::trans;

static int g_checks = 0, g_failures = 0;

static void check(bool ok, const std::string& what) {
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::printf("  [FAIL] %s\n", what.c_str());
    }
}
static bool near(float a, float b, float eps = 1e-3f) { return std::fabs(a - b) <= eps; }

static void test_fade() {
    std::printf("Fade:\n");
    Fade f;
    check(!f.active() && f.alpha() == 0.0f, "idle fade is invisible");
    check(near(kFadeTotal, 0.30f, 0.01f), "dip to dark and back is about 0.2-0.3 s");

    f.start();
    check(f.active() && f.alpha() == 0.0f && !f.dark_hit, "start: at the picture, running");
    f.tick(kFadeOut * 0.5f);
    check(f.phase == Fade::Phase::Out && near(f.alpha(), 0.5f, 0.02f), "halfway out: half dark");
    f.tick(kFadeOut * 0.5f);
    check(f.phase == Fade::Phase::In && f.dark_hit && near(f.alpha(), 1.0f), "out ends: full dark, turning back");
    f.tick(kFadeIn * 0.5f);
    check(f.phase == Fade::Phase::In && near(f.alpha(), 0.5f, 0.02f), "halfway back: half dark");
    check(f.tick(kFadeIn * 0.5f) == false, "in ends: the fade is over");
    check(!f.active() && f.alpha() == 0.0f, "over: invisible again");

    // A single big step (a slow frame) still lands cleanly at the end.
    f.start();
    f.tick(10.0f);
    check(!f.active() && f.alpha() == 0.0f && f.dark_hit, "one long tick finishes the dip at the picture");

    // A negative delta does not move the clock back.
    f.start();
    f.tick(-1.0f);
    check(f.phase == Fade::Phase::Out && f.t >= 0.0f && f.alpha() == 0.0f, "negative dt is ignored");

    // Skip on input: a key press or click ends the fade at once (no lock-out).
    f.start();
    f.tick(kFadeOut * 0.6f);
    check(f.alpha() > 0.3f, "fade is under way before the skip");
    f.skip();
    check(!f.active() && f.alpha() == 0.0f, "skip: the fade ends at once, fully clear");

    // Starting from dark (no out phase) reaches dark immediately.
    f.start(0.0f, kFadeIn);
    check(f.active() && f.dark_hit && f.alpha() == 1.0f, "out = 0 starts at full dark");
    f.tick(kFadeIn);
    check(!f.active() && f.alpha() == 0.0f, "and fades in over kFadeIn");
}

static void test_loading_state() {
    std::printf("Loading state:\n");
    LoadingState l;
    check(!l.showing() && l.phase == LoadingState::Phase::Hidden, "starts hidden");

    l.begin();
    check(l.showing() && l.phase == LoadingState::Phase::Shown && !l.ready(), "begin: shown, not ready");
    l.tick(0.05f, false);
    check(l.phase == LoadingState::Phase::Shown && l.showing(), "not ready yet: stays shown");
    l.tick(0.01f, true);
    check(l.phase == LoadingState::Phase::Ready && l.showing(), "ready reported: shown, settling");
    l.tick(kLoadReadyHold * 0.5f, true);
    check(l.showing(), "still shown during the settle hold");
    l.tick(kLoadReadyHold, true);
    check(!l.showing() && l.phase == LoadingState::Phase::Hidden, "after the hold: hidden");
    l.tick(1.0f, true);
    check(!l.showing(), "hidden stays hidden");

    // Ready almost at once: the screen still stays up for at least kLoadMinShow.
    l.begin();
    l.tick(0.01f, true);
    check(l.phase == LoadingState::Phase::Ready, "ready on the first frame");
    l.tick(kLoadReadyHold + 0.01f, true);
    check(l.showing(), "minimum show time still holds the screen");
    l.tick(kLoadMinShow, true);
    check(!l.showing(), "shown for kLoadMinShow, then hidden");

    // Ready never reported: the screen never hides by itself.
    l.begin();
    for (int i = 0; i < 100; ++i) l.tick(0.1f, false);
    check(l.showing(), "no ready: the loading screen stays up");

    // A new load starts clean.
    l.begin();
    check(l.showing() && !l.ready() && l.shown == 0.0f, "begin resets for the next load");
    l.reset();
    check(!l.showing(), "reset hides at once");
}

static void test_tips() {
    std::printf("Tips:\n");
    check(kTipCount >= 2, "at least two tips to rotate");
    for (int i = 0; i < kTipCount; ++i) {
        const char* t = tip_text(i);
        check(t && *t, "tip " + std::to_string(i) + " has text");
        check(std::string(t).size() <= 90, "tip " + std::to_string(i) + " is a short line");
    }
    TipRotator r;
    check(r.index == 0 && r.text() == tip_text(0), "starts on the first tip");
    check(r.advance(kTipSeconds * 0.5f) == 0, "holds the tip for half its time");
    check(r.advance(kTipSeconds * 0.6f) == 1, "moves on after kTipSeconds");
    int prev = r.index, seen_mask = 0;
    for (int i = 0; i < 500; ++i) {
        const int cur = r.advance(kTipSeconds * 0.25f);
        check(cur >= 0 && cur < kTipCount, "tip index in range");
        if (i % 4 == 3) {
            check(cur != prev, "a tip never follows itself");
            prev = cur;
        }
        seen_mask |= 1 << cur;
    }
    check(seen_mask == (1 << kTipCount) - 1, "every tip comes round");

    // A manual skip also never repeats.
    TipRotator m;
    int last = m.index;
    for (int i = 0; i < 30; ++i) {
        const int cur = m.next();
        check(cur != last, "next() never repeats the tip just shown");
        check(m.t == 0.0f, "next() restarts the tip clock");
        last = cur;
    }
    check(tip_text(-1) == tip_text(0) && tip_text(kTipCount + 5) == tip_text(0), "out-of-range tip index falls back to the first");
}

struct Box {
    const char* name;
    Rect r;
};

static void layout_case(const char* name, float W, float H, bool want_compact) {
    std::printf("Layout %s:\n", name);
    const LoadingLayout L = loading_layout(W, H);
    const float s = L.s;
    check(near(s, H / kDesignH), std::string(name) + ": uniform design scale");
    check(L.compact == want_compact, std::string(name) + ": compact flag");
    const Rect screen{0, 0, W, H};
    const float m = kLoadingMargin * s - 0.01f;
    check(L.safe.x >= m && L.safe.y >= m && L.safe.x1() <= W - m && L.safe.y1() <= H - m, std::string(name) + ": safe area inside the margins");

    const std::vector<Box> boxes = {
        {"kicker", L.kicker}, {"mode", L.mode},     {"map", L.map},     {"tag", L.tag},       {"detail", L.detail},
        {"percent", L.percent}, {"status", L.status}, {"bar", L.bar},   {"tip", L.tip},       {"hint", L.hint},
    };
    for (const Box& b : boxes) {
        check(b.r.valid(), std::string(name) + ": " + b.name + " is a real box");
        check(b.r.inside(screen), std::string(name) + ": " + b.name + " stays inside the screen");
        check(b.r.inside(L.safe, 0.01f), std::string(name) + ": " + b.name + " stays inside the margins");
    }
    for (size_t i = 0; i < boxes.size(); ++i)
        for (size_t j = i + 1; j < boxes.size(); ++j) {
            if (boxes[i].r.overlaps(boxes[j].r)) std::printf("    overlap %s: %s with %s\n", name, boxes[i].name, boxes[j].name);
            check(!boxes[i].r.overlaps(boxes[j].r), std::string(name) + ": " + boxes[i].name + " vs " + boxes[j].name);
        }

    // Reading order top to bottom, and the bar inside the margins at its own band.
    check(L.kicker.y1() <= L.mode.y && L.mode.y1() <= L.map.y && L.map.y1() <= L.tag.y + 0.01f && L.tag.y1() <= L.detail.y,
          std::string(name) + ": kicker, mode, map, tag, detail stack down");
    check(L.detail.y1() < L.percent.y, std::string(name) + ": title block clears the progress row");
    check(L.percent.y1() <= L.bar.y && L.bar.y1() < L.tip.y && L.tip.y1() <= L.hint.y + 0.01f,
          std::string(name) + ": percent, bar, tip, hint stack down");
    check(near(L.bar.x, kLoadingMargin * s) && near(L.bar.x1(), W - kLoadingMargin * s), std::string(name) + ": bar spans the margins");
    check(L.percent.x1() <= L.status.x + 0.01f, std::string(name) + ": percent and status share the row without touching");
    check(L.bar.h >= 10.0f * s, std::string(name) + ": bar is at least 10 design units tall");

    // The emblem watermark is decorative, inside the screen, and clear of the text block.
    check(L.emblem.valid() && L.emblem.inside(screen), std::string(name) + ": emblem watermark inside the screen");
    check(L.emblem.y1() <= L.kicker.y, std::string(name) + ": emblem watermark above the text block");
}

static void test_layout() {
    const float cases[][2] = {{1600, 900}, {1280, 720}, {1200, 900}};
    layout_case("1600x900", cases[0][0], cases[0][1], false);
    layout_case("1280x720", cases[1][0], cases[1][1], false);
    layout_case("1200x900 4:3", cases[2][0], cases[2][1], true);

    std::printf("Layout scale:\n");
    const LoadingLayout a = loading_layout(1600, 900);
    const LoadingLayout b = loading_layout(1280, 720);
    const Rect ra[] = {a.mode, a.map, a.tag, a.bar, a.percent, a.status, a.tip};
    const Rect rb[] = {b.mode, b.map, b.tag, b.bar, b.percent, b.status, b.tip};
    for (size_t i = 0; i < sizeof(ra) / sizeof(ra[0]); ++i)
        check(near(rb[i].x, ra[i].x * 0.8f) && near(rb[i].y, ra[i].y * 0.8f) && near(rb[i].w, ra[i].w * 0.8f) && near(rb[i].h, ra[i].h * 0.8f),
              "1280x720 band " + std::to_string(i) + " is 0.8 of the 1600x900 band");
    check(kFontMode >= kFontMap && kFontMap >= kFontPercent && kFontKicker >= 13.0f && kFontHint >= 13.0f,
          "font sizes stay in the Home scale and nothing is below 13");
}

int main() {
    std::printf("Frontborne transitions self-test (patches 1740-1779)\n\n");
    test_fade();
    test_loading_state();
    test_tips();
    test_layout();
    std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
