// Frontborne Home menu layout self-test (UI polish round).
// Header-only layout shared with the game (Game/UiLayout.hpp): checks that every default screen's
// rectangles stay inside the stage and inside the panel, that no two controls overlap, and that
// the type and button sizes keep the minimums. The stage is 1600x900 fitted uniformly, so the
// same checks run at 1600x900 (scale 1.0) and 1280x720 (scale 0.8).
// Build and run from a prepared source tree:
//   g++ -std=c++17 -O2 -IShared fork/ui_layout_selftest.cpp -o ui_layout_selftest && ./ui_layout_selftest
#include "Game/UiLayout.hpp"

#include <cstdio>
#include <string>
#include <vector>

using namespace lsf::ui::lay;

static int g_checks = 0, g_failures = 0;

static void check(bool ok, const std::string& what) {
    ++g_checks;
    if (!ok) ++g_failures;
    if (!ok) std::printf("  [FAIL] %s\n", what.c_str());
}

struct Group {
    std::string name;
    std::vector<std::pair<std::string, Rect>> items;
    bool in_panel = true;
};

static void add(Group& g, const char* name, const Rect& r) {
    check(r.valid(), g.name + "/" + name + ": valid rect");
    g.items.emplace_back(name, r);
}

static void run_group(const Group& g, float s, const char* screen) {
    const Rect stage{0, 0, kW * s, kH * s};
    const Rect pn{panel().x * s, panel().y * s, panel().w * s, panel().h * s};
    for (const auto& [name, r0] : g.items) {
        const Rect r{r0.x * s, r0.y * s, r0.w * s, r0.h * s};
        check(r.inside(stage), std::string(screen) + " " + g.name + "/" + name + ": inside the screen");
        if (g.in_panel) check(r.inside(pn), std::string(screen) + " " + g.name + "/" + name + ": inside the panel");
    }
    for (size_t i = 0; i < g.items.size(); ++i) {
        for (size_t j = i + 1; j < g.items.size(); ++j) {
            const Rect& a = g.items[i].second;
            const Rect& b = g.items[j].second;
            if (a.overlaps(b)) {
                std::printf("  overlap %s %s/%s and %s/%s\n", screen, g.name.c_str(), g.items[i].first.c_str(), g.name.c_str(), g.items[j].first.c_str());
            }
            check(!a.overlaps(b), std::string(screen) + " " + g.name + ": " + g.items[i].first + " vs " + g.items[j].first);
        }
    }
}

static void test_metrics() {
    std::printf("Metrics:\n");
    check(kFontSmall >= 13.0f, "smallest body/caption font is at least 13");
    check(kFontTiny >= 12.0f, "card notes are at least 12");
    check(kFontLabel > kFontBody, "labels are larger than body text");
    check(kFontTitle >= 40.0f, "panel titles are 40 or larger");
    check(kFontHead >= 24.0f, "sub-panel headings are 24 or larger");
    check(kPad >= 32.0f, "panel padding is 32");
    check(kRowGap >= 12.0f && kGap >= 20.0f, "row and block gaps are consistent");
    check(kBtnH == 54.0f, "standard control height is 54");
    check(kBackW >= kBtnMinW, "BACK button meets the minimum width");
    check(kFooterW > 150.0f, "footer buttons fit their labels");
    check(back_button().inside(panel()), "BACK sits inside the panel");
    const Rect a = action_button();
    check(a.inside(panel()), "primary action sits inside the panel");
    check(a.y1() == back_button().y1(), "primary action and BACK share a bottom edge");
}

static void test_landing() {
    std::printf("Landing:\n");
    const Landing g = landing();
    Group top;
    top.name = "landing";
    top.in_panel = false;
    add(top, "logo", logo_title());
    add(top, "player", g.player);
    add(top, "hero", g.hero);
    add(top, "br", g.br);
    add(top, "training", g.training);
    for (int i = 0; i < kFooterCount; ++i) add(top, ("footer" + std::to_string(i)).c_str(), g.footer[i]);
    check(g.hero.overlaps(Rect{0, 0, 0, 0}) == false, "hero is a real rect");
    check(g.hero.y >= kHeaderH + 40.0f, "landing starts below the header with room");
    check(g.footer[0].y - g.hero.y1() >= 30.0f, "landing clears the footer");
    for (int i = 1; i < kFooterCount; ++i) check(g.footer[i].w == g.footer[0].w, "footer buttons share one width");
    for (float s : {0.8f, 1.0f}) {
        const char* sn = s < 0.9f ? "1280x720" : "1600x900";
        run_group(top, s, sn);
    }
}

static void test_play() {
    std::printf("Quick Play:\n");
    const Play g = play();
    Group grp;
    grp.name = "play";
    add(grp, "title", g.head);
    for (int i = 0; i < 4; ++i) add(grp, ("mode" + std::to_string(i)).c_str(), g.mode[i]);
    for (int i = 0; i < 4; ++i) add(grp, ("size" + std::to_string(i)).c_str(), g.size[i]);
    add(grp, "view0", g.view[0]);
    add(grp, "view1", g.view[1]);
    add(grp, "custom", g.custom);
    add(grp, "summary", g.summary);
    add(grp, "play", g.play);
    add(grp, "back", g.back);
    check(g.custom.y1() + 12.0f <= g.summary.y1(), "custom room chip clears the summary card vertically");
    for (float s : {0.8f, 1.0f}) run_group(grp, s, s < 0.9f ? "1280x720" : "1600x900");
}

static void test_ranked() {
    std::printf("Ranked:\n");
    const Ranked g = ranked();
    Group grp;
    grp.name = "ranked";
    add(grp, "title", g.head);
    add(grp, "queue_tab", g.tab[0]);
    add(grp, "board_tab", g.tab[1]);
    add(grp, "queue_card", g.queue);
    add(grp, "back", g.back);
    check(g.board_top + float(g.board_rows - 1) * g.board_row + 24.0f + kPanelY < g.back.y, "leaderboard rows finish above BACK");
    for (float s : {0.8f, 1.0f}) run_group(grp, s, s < 0.9f ? "1280x720" : "1600x900");
}

static void test_br() {
    std::printf("Battle Royale:\n");
    const Br g = br();
    Group grp, card;
    grp.name = "br";
    card.name = "br_card";
    add(grp, "title", g.head);
    add(grp, "unranked", g.mode[0]);
    add(grp, "ranked", g.mode[1]);
    for (int i = 0; i < 4; ++i) add(grp, ("squad" + std::to_string(i)).c_str(), g.squad[i]);
    add(grp, "match", g.match);
    add(card, "card", g.card);
    add(grp, "play", g.play);
    add(grp, "cancel", g.cancel);
    add(grp, "back", g.back);
    check(g.play.inside(g.card) && g.cancel.inside(g.card), "BR play and cancel stay inside the card");
    for (float s : {0.8f, 1.0f}) {
        const char* sn = s < 0.9f ? "1280x720" : "1600x900";
        run_group(grp, s, sn);
        run_group(card, s, sn);
    }
}

static void test_social() {
    std::printf("Social:\n");
    const Social g = social();
    Group grp;
    grp.name = "social";
    add(grp, "title", g.head);
    add(grp, "friends", g.friends);
    add(grp, "clan", g.clan);
    add(grp, "back", g.back);
    check(g.rows_top + float(g.rows_max - 1) * g.row_pitch + g.row_h + kPanelY <= g.hint_y + kPanelY - 8.0f, "friend rows finish above the hint line");
    for (float s : {0.8f, 1.0f}) run_group(grp, s, s < 0.9f ? "1280x720" : "1600x900");
}

static void test_profile() {
    std::printf("Profile:\n");
    const Profile g = profile();
    Group grp;
    grp.name = "profile";
    add(grp, "title", g.head);
    for (int i = 0; i < 3; ++i) add(grp, ("tab" + std::to_string(i)).c_str(), g.tab[i]);
    for (int i = 0; i < 9; ++i) add(grp, ("tile" + std::to_string(i)).c_str(), g.tile[i]);
    for (int i = 0; i < 3; ++i) add(grp, ("challenge" + std::to_string(i)).c_str(), g.challenge[i]);
    add(grp, "preview", g.preview);
    add(grp, "back", g.back);
    check(g.preview.y + g.preview.h + 32.0f <= g.back.y, "soldier preview and caption finish above BACK");
    for (float s : {0.8f, 1.0f}) run_group(grp, s, s < 0.9f ? "1280x720" : "1600x900");
}

static void test_loadout() {
    std::printf("Loadout:\n");
    const Loadout g = loadout();
    Group grp;
    grp.name = "loadout";
    add(grp, "title", g.head);
    for (int i = 0; i < 3; ++i) add(grp, ("tab" + std::to_string(i)).c_str(), g.tab[i]);
    for (int i = 0; i < 6; ++i) add(grp, ("cell" + std::to_string(i)).c_str(), g.cell[i]);
    add(grp, "preview", g.preview);
    add(grp, "attach", g.kit_btn);
    add(grp, "customize", g.custom_btn);
    add(grp, "clear_kit", g.clear_btn);
    for (int i = 0; i < 6; ++i) add(grp, ("owned" + std::to_string(i)).c_str(), g.owned[i]);
    add(grp, "pager_prev", g.owned_prev);
    add(grp, "pager_next", g.owned_next);
    add(grp, "back", g.back);
    check(g.kit_btn.w >= kBtnMinW && g.custom_btn.w >= kBtnMinW && g.clear_btn.w >= kBtnMinW, "attach/customize/clear meet the minimum width");
    check(g.kit_btn.w == g.custom_btn.w && g.custom_btn.w == g.clear_btn.w, "attach/customize/clear share one width");
    for (float s : {0.8f, 1.0f}) run_group(grp, s, s < 0.9f ? "1280x720" : "1600x900");
}

static void test_attach() {
    std::printf("Attach picker:\n");
    const Attach g = attach();
    Group grp, rows;
    grp.name = "attach";
    rows.name = "attach_rows";
    add(grp, "title", g.head);
    for (int i = 0; i < 3; ++i) add(grp, ("tab" + std::to_string(i)).c_str(), g.tab[i]);
    add(grp, "done", g.done);
    for (int r = 0; r < 4; ++r) {
        add(rows, ("row" + std::to_string(r)).c_str(), g.row[r]);
        add(grp, ("clear" + std::to_string(r)).c_str(), g.clear[r]);
        for (int c = 0; c < 6; ++c) {
            const Rect& it = g.item[r][c];
            add(grp, ("item" + std::to_string(r) + "_" + std::to_string(c)).c_str(), it);
            check(it.x >= g.row[r].x + 4.0f && it.x1() <= g.row[r].x1() - 4.0f && it.y >= g.row[r].y + 4.0f && it.y1() <= g.row[r].y1() - 4.0f,
                  "attach card stays inside its row with padding");
        }
    }
    add(grp, "back", g.back);
    for (float s : {0.8f, 1.0f}) {
        const char* sn = s < 0.9f ? "1280x720" : "1600x900";
        run_group(grp, s, sn);
        run_group(rows, s, sn);
    }
}

static void test_customize() {
    std::printf("Customize picker:\n");
    const Customize g = customize();
    Group grp;
    grp.name = "customize";
    add(grp, "title", g.head);
    for (int i = 0; i < 3; ++i) add(grp, ("tab" + std::to_string(i)).c_str(), g.tab[i]);
    add(grp, "done", g.done);
    for (int i = 0; i < 10; ++i) add(grp, ("look" + std::to_string(i)).c_str(), g.look[i]);
    add(grp, "soldier", g.soldier);
    add(grp, "weapon", g.weapon);
    for (int i = 0; i < 7; ++i) add(grp, ("camo" + std::to_string(i)).c_str(), g.camo[i]);
    add(grp, "back", g.back);
    check(g.camo[3].x1() <= kPanelX + kPanelW - kPad, "camo grid ends inside the panel padding");
    check(g.camo[4].y1() < g.back.y, "second camo row finishes above BACK");
    check(g.look[9].y1() < kPanelY + g.soldier_caption_y - 4.0f, "fifth look row finishes above the soldier caption");
    check(g.look[9].y1() < kPanelY + g.look_info_y - 4.0f, "fifth look row finishes above the look info text");
    for (float s : {0.8f, 1.0f}) run_group(grp, s, s < 0.9f ? "1280x720" : "1600x900");
}

static void test_shop() {
    std::printf("Shop:\n");
    const Shop g = shop();
    Group grp;
    grp.name = "shop";
    add(grp, "title", g.head);
    for (int i = 0; i < 3; ++i) add(grp, ("tab" + std::to_string(i)).c_str(), g.tab[i]);
    for (int i = 0; i < 4; ++i) add(grp, ("cat" + std::to_string(i)).c_str(), g.cat[i]);
    for (int i = 0; i < 6; ++i) add(grp, ("row" + std::to_string(i)).c_str(), g.row[i]);
    add(grp, "preview", g.preview);
    add(grp, "buy", g.buy);
    add(grp, "prev", g.prev);
    add(grp, "next", g.next);
    add(grp, "back", g.back);
    for (float s : {0.8f, 1.0f}) run_group(grp, s, s < 0.9f ? "1280x720" : "1600x900");
}

int main() {
    std::printf("Frontborne Home layout self-test\n");
    test_metrics();
    test_landing();
    test_play();
    test_ranked();
    test_br();
    test_social();
    test_profile();
    test_loadout();
    test_attach();
    test_customize();
    test_shop();
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
