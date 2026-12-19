// Frontborne menu layout (UI polish round): one small set of measurements for the Home screen,
// in the 1600x900 stage units that Ui.cpp fits uniformly into the window (so 1280x720 and
// 1600x900 carry the same layout, scaled by 0.8 and 1.0). Home.cpp draws every panel, chip,
// button and list from the rectangles below, and fork/ui_layout_selftest.cpp checks them: nothing
// overlaps, everything stays inside the panel, and titles, body text and buttons keep their
// minimum sizes. Header-only and free of game includes so the self-test builds on any machine.
#pragma once

#include <algorithm>

namespace lsf::ui::lay {

// ── Stage and frame ─────────────────────────────────────────────────────────────
inline constexpr float kW = 1600.0f;
inline constexpr float kH = 900.0f;
inline constexpr float kMargin = 64.0f;
inline constexpr float kPanelX = 64.0f;
inline constexpr float kPanelY = 136.0f;
inline constexpr float kPanelW = 1472.0f;
inline constexpr float kPanelH = 650.0f;
inline constexpr float kPanelRight = kPanelX + kPanelW;   // 1536
inline constexpr float kPanelBottom = kPanelY + kPanelH;  // 786

// ── Spacing scale ───────────────────────────────────────────────────────────────
inline constexpr float kPad = 32.0f;     // inner padding of every panel
inline constexpr float kGap = 20.0f;     // gap between blocks
inline constexpr float kRowGap = 12.0f;  // gap between sibling controls
inline constexpr float kCardGap = 20.0f; // gap between landing cards

// Panel structure, relative to the panel's top-left corner.
inline constexpr float kHeadKickY = 25.0f;
inline constexpr float kHeadTitleY = 22.0f;
inline constexpr float kDividerY = 108.0f;
inline constexpr float kBodyLabelY = 128.0f; // first section label / tab content
inline constexpr float kBodyY = 152.0f;      // first control row
inline constexpr float kSubTitleY = 114.0f;  // sub-panel (kit / customize) heading
inline constexpr float kSubKickY = 122.0f;
inline constexpr float kBtnH = 54.0f;        // standard chip / button height
inline constexpr float kBtnMinW = 122.0f;    // smallest usable chip width at 15-16 px labels
inline constexpr float kBackW = 212.0f;
inline constexpr float kFooterRowY = kPanelH - 82.0f; // 568: back / bottom action row
inline constexpr float kActionH = 72.0f;
inline constexpr float kActionW = 292.0f;

// Header and footer.
inline constexpr float kHeaderH = 100.0f;
inline constexpr float kFooterY = 822.0f;
inline constexpr float kFooterH = 54.0f;
inline constexpr int kFooterCount = 8;
inline constexpr float kFooterGap = 8.0f;
inline constexpr float kFooterW = (kPanelW - kFooterGap * float(kFooterCount - 1)) / float(kFooterCount);

// Font sizes (stage units). Nothing on Home is drawn below kFontSmall.
inline constexpr float kFontHero = 74.0f;
inline constexpr float kFontCard = 44.0f;
inline constexpr float kFontTitle = 40.0f;
inline constexpr float kFontBig = 32.0f;
inline constexpr float kFontHead = 24.0f;
inline constexpr float kFontLabel = 16.0f;
inline constexpr float kFontBody = 15.0f;
inline constexpr float kFontSmall = 13.0f;
inline constexpr float kFontKicker = 13.0f; // small uppercase section labels
inline constexpr float kFontNav = 15.0f;
inline constexpr float kFontTiny = 12.0f; // card notes only, never sentences

// ── Rectangles ──────────────────────────────────────────────────────────────────
struct Rect {
    float x = 0, y = 0, w = 0, h = 0;
    float x1() const { return x + w; }
    float y1() const { return y + h; }
    bool valid() const { return w > 0 && h > 0; }
    bool overlaps(const Rect& o, float margin = 0.0f) const {
        return x < o.x1() + margin && o.x < x1() + margin && y < o.y1() + margin && o.y < y1() + margin;
    }
    bool inside(const Rect& o, float margin = 0.0f) const {
        return x >= o.x - margin && y >= o.y - margin && x1() <= o.x1() + margin && y1() <= o.y1() + margin;
    }
};

inline Rect R(float x, float y, float w, float h) { return Rect{x, y, w, h}; }
inline Rect in_panel(float x, float y, float w, float h) { return Rect{kPanelX + x, kPanelY + y, w, h}; }
inline Rect panel() { return Rect{kPanelX, kPanelY, kPanelW, kPanelH}; }
inline Rect heading() { return in_panel(kPad, kHeadTitleY, 420.0f, 70.0f); }
inline Rect back_button() { return in_panel(kPanelW - kPad - kBackW, kFooterRowY, kBackW, kBtnH); }
inline Rect back_left() { return in_panel(kPad, kFooterRowY, kBackW, kBtnH); }
inline Rect action_button(float w = kActionW) { return in_panel(kPanelW - kPad - w, kPanelH - 100.0f, w, kActionH); }
inline Rect footer_slot(int i) { return R(kPanelX + float(i) * (kFooterW + kFooterGap), kFooterY, kFooterW, kFooterH); }
inline Rect player_card() { return R(1150.0f, 18.0f, 386.0f, 64.0f); }
inline Rect logo_title() { return R(104.0f, 20.0f, 420.0f, 64.0f); }

// ── Landing ─────────────────────────────────────────────────────────────────────
struct Landing {
    Rect player, hero, br, training;
    Rect footer[kFooterCount];
};
inline Landing landing() {
    Landing g;
    g.player = player_card();
    g.hero = R(kMargin, 172.0f, 752.0f, 608.0f);
    g.br = R(836.0f, 172.0f, 700.0f, 294.0f);
    g.training = R(836.0f, 486.0f, 700.0f, 294.0f);
    for (int i = 0; i < kFooterCount; ++i) g.footer[i] = footer_slot(i);
    return g;
}

// ── Quick Play / Training ───────────────────────────────────────────────────────
struct Play {
    Rect mode[4], size[4], view[2], custom, summary, play, back, head, kicker;
    float label_mode_y = kBodyLabelY, label_size_y = kBodyLabelY, label_view_y = 296.0f;
};
inline Play play() {
    Play g;
    g.head = heading();
    g.kicker = in_panel(kPad, kHeadKickY, 120.0f, 18.0f);
    for (int i = 0; i < 4; ++i) {
        g.mode[i] = in_panel(32.0f + float(i % 2) * 344.0f, kBodyY + float(i / 2) * 84.0f, 332.0f, 72.0f);
        g.size[i] = in_panel(744.0f + float(i % 2) * 172.0f, kBodyY + float(i / 2) * 70.0f, 160.0f, 58.0f);
    }
    g.view[0] = in_panel(744.0f, 322.0f, 160.0f, 58.0f);
    g.view[1] = in_panel(916.0f, 322.0f, 160.0f, 58.0f);
    g.custom = in_panel(744.0f, 400.0f, 332.0f, 58.0f);
    g.summary = in_panel(kPanelW - kPad - 320.0f, kBodyY, 320.0f, 332.0f);
    g.play = action_button();
    g.back = back_left();
    return g;
}

// ── Ranked ──────────────────────────────────────────────────────────────────────
struct Ranked {
    Rect tab[2], queue, back, head;
    float board_top = 168.0f, board_row = 32.0f;
    int board_rows = 12;
};
inline Ranked ranked() {
    Ranked g;
    g.head = heading();
    g.tab[0] = in_panel(kPanelW - kPad - 172.0f * 2.0f - 16.0f, 24.0f, 172.0f, kBtnH);
    g.tab[1] = in_panel(kPanelW - kPad - 172.0f, 24.0f, 172.0f, kBtnH);
    g.queue = in_panel(kPanelW - kPad - 482.0f, 136.0f, 482.0f, 420.0f);
    g.back = back_button();
    return g;
}

// ── Battle Royale ───────────────────────────────────────────────────────────────
struct Br {
    Rect mode[2], squad[4], match, card, play, cancel, back, head;
    float label_mode_y = kBodyLabelY, label_squad_y = 236.0f, label_match_y = 352.0f;
    float info_y = 478.0f;
};
inline Br br() {
    Br g;
    g.head = heading();
    g.mode[0] = in_panel(32.0f, kBodyY, 220.0f, 62.0f);
    g.mode[1] = in_panel(268.0f, kBodyY, 220.0f, 62.0f);
    for (int i = 0; i < 4; ++i) g.squad[i] = in_panel(32.0f + float(i) * 176.0f, 264.0f, 164.0f, 62.0f);
    g.match = in_panel(32.0f, 376.0f, 560.0f, 62.0f);
    g.card = in_panel(kPanelW - kPad - 512.0f, 132.0f, 512.0f, 468.0f);
    g.play = R(g.card.x + g.card.w - kPad - 260.0f, g.card.y + g.card.h - 96.0f, 260.0f, 72.0f);
    g.cancel = R(g.card.x + kPad, g.card.y + g.card.h - 78.0f, 168.0f, kBtnH);
    g.back = back_left();
    return g;
}

// ── Social ──────────────────────────────────────────────────────────────────────
struct Social {
    Rect friends, clan, back, head;
    float rows_top = 168.0f, row_pitch = 36.0f, row_h = 32.0f, hint_y = 540.0f;
    int rows_max = 10;
};
inline Social social() {
    Social g;
    g.head = heading();
    g.friends = in_panel(32.0f, kFooterRowY, kBackW, kBtnH);
    g.clan = in_panel(32.0f + kBackW + kRowGap, kFooterRowY, kBackW, kBtnH);
    g.back = back_button();
    return g;
}

// ── Account tabs ────────────────────────────────────────────────────────────────
inline Rect account_tab(int i) { return in_panel(kPanelW - kPad - 536.0f + float(i) * 182.0f, 24.0f, 172.0f, kBtnH); }

// ── Profile ─────────────────────────────────────────────────────────────────────
struct Profile {
    Rect tab[3], tile[9], challenge[3], preview, back, head;
    float name_y = 122.0f, who_y = 164.0f, label_tiles_y = 180.0f;
    float tile_gap = 14.0f, label_ch_y = 506.0f;
};
inline Profile profile() {
    Profile g;
    g.head = heading();
    for (int i = 0; i < 3; ++i) g.tab[i] = account_tab(i);
    for (int i = 0; i < 9; ++i) {
        const int col = i % 3, row = i / 3;
        g.tile[i] = in_panel(32.0f + float(col) * (300.0f + g.tile_gap), 196.0f + float(row) * 102.0f, 300.0f, 88.0f);
    }
    for (int i = 0; i < 3; ++i) g.challenge[i] = in_panel(32.0f + float(i) * 332.0f, 528.0f, 322.0f, 64.0f);
    g.preview = in_panel(kPanelW - kPad - 388.0f, 128.0f, 388.0f, 392.0f);
    g.back = back_button();
    return g;
}

// ── Loadout (kit cells, preview, attach / customize / clear buttons, owned list) ─
struct Loadout {
    Rect tab[3], cell[6], preview, kit_btn, custom_btn, clear_btn, owned[6], owned_prev, owned_next, back, head;
    float label_kit_y = 124.0f, hint_y = 526.0f, owned_label_y = 124.0f, name_y = 460.0f, kit_sum_y = 488.0f;
    float owned_page_y = 506.0f;
};
inline Loadout loadout() {
    Loadout g;
    g.head = heading();
    for (int i = 0; i < 3; ++i) g.tab[i] = account_tab(i);
    for (int i = 0; i < 6; ++i) g.cell[i] = in_panel(32.0f, 148.0f + float(i) * 62.0f, 560.0f, kBtnH);
    g.preview = in_panel(616.0f, 148.0f, 384.0f, 300.0f);
    g.kit_btn = in_panel(616.0f, 514.0f, 122.0f, kBtnH);
    g.custom_btn = in_panel(747.0f, 514.0f, 122.0f, kBtnH);
    g.clear_btn = in_panel(878.0f, 514.0f, 122.0f, kBtnH);
    for (int i = 0; i < 6; ++i) g.owned[i] = in_panel(1024.0f, 148.0f + float(i) * 58.0f, 416.0f, 52.0f);
    g.owned_prev = in_panel(1024.0f, g.owned_page_y, 132.0f, 44.0f);
    g.owned_next = in_panel(1024.0f + 416.0f - 132.0f, g.owned_page_y, 132.0f, 44.0f);
    g.back = back_button();
    return g;
}

// ── Attach picker ───────────────────────────────────────────────────────────────
struct Attach {
    Rect tab[3], done, row[4], clear[4], item[4][6], back, head;
    float kicker_y = kSubKickY, title_y = kSubTitleY;
};
inline Attach attach() {
    Attach g;
    g.head = heading();
    for (int i = 0; i < 3; ++i) g.tab[i] = account_tab(i);
    g.done = in_panel(kPanelW - kPad - kBackW, 112.0f, kBackW, kBtnH);
    const float row_w = kPanelW - 2.0f * kPad; // 1408
    const float cw = (row_w - 144.0f - 5.0f * 10.0f) / 6.0f;
    for (int r = 0; r < 4; ++r) {
        const float ry = 170.0f + float(r) * 96.0f;
        g.row[r] = in_panel(32.0f, ry, row_w, 88.0f);
        g.clear[r] = in_panel(44.0f, ry + 46.0f, 104.0f, 36.0f);
        for (int c = 0; c < 6; ++c)
            g.item[r][c] = in_panel(164.0f + float(c) * (cw + 10.0f), ry + 5.0f, cw, 78.0f);
    }
    g.back = back_button();
    return g;
}

// ── Customize picker (operator looks + weapon camo) ─────────────────────────────
struct Customize {
    Rect tab[3], done, look[10], soldier, weapon, camo[7], back, head;
    float kicker_y = kSubKickY, title_y = kSubTitleY, label_look_y = 172.0f, label_camo_y = 418.0f;
    float look_info_y = 526.0f, look_desc_y = 546.0f, look_help_y = 570.0f, look_help2_y = 586.0f, soldier_caption_y = 524.0f;
    float weapon_info_x = 1256.0f;
};
inline Customize customize() {
    Customize g;
    g.head = heading();
    for (int i = 0; i < 3; ++i) g.tab[i] = account_tab(i);
    g.done = in_panel(kPanelW - kPad - kBackW, 112.0f, kBackW, kBtnH);
    // Ten operator looks (patches 2180-2219): two columns, five compact rows, ending above the info text.
    for (int i = 0; i < 10; ++i) {
        const int col = i % 2, row = i / 2;
        g.look[i] = in_panel(32.0f + float(col) * 288.0f, 190.0f + float(row) * 66.0f, 276.0f, 62.0f);
    }
    g.soldier = in_panel(612.0f, 178.0f, 296.0f, 330.0f);
    g.weapon = in_panel(924.0f, 178.0f, 320.0f, 232.0f);
    const float cw = (kPanelW - kPad - 924.0f - 3.0f * 10.0f) / 4.0f; // 121.5
    for (int i = 0; i < 7; ++i) {
        const int col = i % 4, row = i / 4;
        g.camo[i] = in_panel(924.0f + float(col) * (cw + 10.0f), 440.0f + float(row) * 64.0f, cw, 58.0f);
    }
    g.back = back_button();
    return g;
}

// ── Shop ────────────────────────────────────────────────────────────────────────
struct Shop {
    Rect tab[3], cat[4], row[6], preview, buy, prev, next, back, head;
    float coins_y = 140.0f, page_y = 548.0f;
};
inline Shop shop() {
    Shop g;
    g.head = heading();
    for (int i = 0; i < 3; ++i) g.tab[i] = account_tab(i);
    for (int i = 0; i < 4; ++i) g.cat[i] = in_panel(32.0f + float(i) * 152.0f, 124.0f, 140.0f, kBtnH);
    for (int i = 0; i < 6; ++i) g.row[i] = in_panel(32.0f, 194.0f + float(i) * 56.0f, 540.0f, 50.0f);
    g.preview = in_panel(880.0f, 124.0f, 560.0f, 372.0f);
    g.buy = in_panel(kPanelW - kPad - 200.0f, 510.0f, 200.0f, kBtnH);
    g.prev = in_panel(32.0f, 536.0f, 132.0f, 44.0f);
    g.next = in_panel(308.0f, 536.0f, 132.0f, 44.0f);
    g.back = back_button();
    return g;
}

}  // namespace lsf::ui::lay
