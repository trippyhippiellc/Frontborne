// Shot feedback drawing (patches 1780-1819): pooled tracers, muzzle flashes and impact puffs,
// plus small living-teammate tags. All state lives in Game/Feedback.hpp (fixed caps, no heap);
// this file only feeds the existing beam and sprite drawing calls and VanGUI text. No new art,
// no new shader, no renderer change.
#include "Game/World/GameWorld.hpp"

#include "Game/App.hpp"
#include "Game/HudFeedback.hpp"
#include "Game/Ui/Ui.hpp"

#include <algorithm>
#include <cmath>

namespace lsf {

using eng::Vec3;

namespace {

Vec3 to_vec(const fb::V3& v) { return {v.x, v.y, v.z}; }

}  // namespace

// Under the HUD, over the world: every pooled tracer, muzzle flash and impact puff.
void GameWorld::draw_feedback(double now) {
    // Tracers: anchored once to the drawn muzzle, then a short faded streak to the hit point.
    for (fb::Tracer& t : feedback_.tracers_mut()) {
        if (!t.active) continue;
        if (t.from_barrel) {
            Vec3 from = to_vec(t.a);
            if (tp_blend_ > 0.02f && players_.contains(me_) && now - players_[me_].muzzle_at < 0.25) from = players_[me_].muzzle;
            else if (vm_posed_) from = vm_muzzle_;
            // How far apart this frame's barrel and the streak's first start are on screen (tests).
            if (vm_posed_ && !third_person_) {
                const eng::Vec4 a = camera_.view_proj.transform({vm_muzzle_.x, vm_muzzle_.y, vm_muzzle_.z, 1});
                const eng::Vec4 b = camera_.view_proj.transform({to_vec(t.a).x, to_vec(t.a).y, to_vec(t.a).z, 1});
                if (a.w > 1e-3f && b.w > 1e-3f) {
                    const float dx = (a.x / a.w - b.x / b.w) * 0.5f * float(app_.picture_width());
                    const float dy = (a.y / a.w - b.y / b.w) * 0.5f * float(app_.picture_height());
                    tracer_gap_px_ = std::sqrt(dx * dx + dy * dy);
                }
            }
            t.a = {from.x, from.y, from.z};
            t.from_barrel = false;
        } else if (t.shooter) {
            if (auto it = players_.find(t.shooter); it != players_.end() && now - it->second.muzzle_at < 0.25) {
                t.a = {it->second.muzzle.x, it->second.muzzle.y, it->second.muzzle.z};
                ++tracers_muzzle_;
            } else {
                ++tracers_eye_;
            }
            t.shooter = 0;
        }
        if (!flare_.tail) continue;
        const Vec3 a = to_vec(t.a), b = to_vec(t.b);
        if (eng::length_sq(b - a) < 1.0f) continue;
        const float alpha = std::clamp(1.0f - t.age / std::max(t.life, 1e-4f), 0.0f, 1.0f);
        const u32 ink = fb::tracer_abgr(t.team, t.age, t.life);
        renderer_.beam(*flare_.tail, a, b, fb::tracer_width(t.cls) * (0.65f + 0.35f * alpha), ink);
    }

    // Muzzle flashes for everyone else, and your own in third person; the first-person burst is
    // drawn in the view-model pass by draw_local_flash().
    const bool own_first = alive_ && ((!third_person_ && tp_blend_ <= 0.02f) || scoped_);
    for (const fb::Flash& f : feedback_.flashes()) {
        if (!f.active) continue;
        if (f.local && own_first) continue;
        Vec3 at = to_vec(f.pos);
        const u32 sid = f.local ? me_ : f.shooter;
        if (auto it = players_.find(sid); sid && it != players_.end() && now - it->second.muzzle_at < 0.25) at = it->second.muzzle + it->second.muzzle_dir * 6.0f;
        const float a = fb::sprite_alpha(f.age, f.life);
        if (!a) continue;
        if (flare_.point) renderer_.sprite(*flare_.point, at, 27.0f, fb::with_alpha(fb::abgr(255, 220, 165), a), 0.0f);
        if (const TexInfo* star = flare_.star[f.variant % 3]) renderer_.sprite(*star, at, 16.0f, fb::with_alpha(0xFFFFFFFFu, a), 0.6f);
    }

    // Small pooled impact puffs: dust and sparks on the map, armour sparks or a cloth puff on a soldier.
    for (const fb::Impact& i : feedback_.impacts()) {
        if (!i.active) continue;
        const TexInfo* tex = nullptr;
        if (i.kind == fb::ImpactKind::Spark || i.kind == fb::ImpactKind::Armour) tex = fx_.spark ? fx_.spark : fx_.dust;
        else tex = fx_.dust ? fx_.dust : fx_.impact_smoke ? fx_.impact_smoke : fx_.blood_puff;
        if (!tex) continue;
        const float a = fb::sprite_alpha(i.age, i.life);
        if (!a) continue;
        const Vec3 at = to_vec(i.pos) + to_vec(i.vel) * i.age;
        const float size = fb::sprite_size(i.size0, i.size1, i.age, i.life);
        renderer_.sprite(*tex, at, size, fb::with_alpha(i.colour, a), 0.0f, nullptr, i.alpha);
    }
}

// Your own first-person burst: a small warm point, a short star and a thin side flame, in the
// view model's own pass. Short (0.055 s) and kept away from the centre of the screen.
void GameWorld::draw_local_flash(double now) {
    (void)now;
    const fb::Flash* f = feedback_.local_flash();
    if (!f || !f->active) return;
    const float a = fb::sprite_alpha(f->age, f->life);
    if (a <= 0.0f) return;
    const Vec3 at = vm_flame_ + vm_flame_dir_ * 3.0f;
    if (flare_.point) renderer_.sprite(*flare_.point, at - vm_flame_dir_ * 2.0f, 27.0f, fb::with_alpha(fb::abgr(255, 200, 140), a), 0.0f);
    if (const TexInfo* star = flare_.star[f->variant % 3]) renderer_.sprite(*star, at, 17.0f, fb::with_alpha(0xFFFFFFFFu, a), 0.6f);
    if (flare_.side) {
        const float cell[4] = {0.0f, 0.0f, 0.5f, 1.0f / 6.0f};
        renderer_.beam(*flare_.side, at - vm_flame_dir_ * 2.0f, at + vm_flame_dir_ * 24.0f, 8.0f, fb::with_alpha(0xFFFFFFFFu, a), cell);
    }
    renderer_.flush_sprites(camera_);
}

// A wall or floor hit: one small dust puff, plus one warm spark on hard surfaces. Pooled, cap 32.
void GameWorld::spawn_wall_impact(const Vec3& at, const Vec3& normal, u8 surface) {
    if (!app_.settings().impact_dust) return;
    const sf::Surface s = sf::Surface(std::min<u8>(surface, u8(sf::Surface::Count) - 1));
    u32 dust_ink = fb::abgr(200, 192, 180, 220);
    float dust_scale = 1.0f;
    bool hard = false;
    switch (s) {
        case sf::Surface::Metal: dust_ink = fb::abgr(186, 186, 190, 150), dust_scale = 0.7f, hard = true; break;
        case sf::Surface::Glass: dust_ink = fb::abgr(214, 226, 234, 180), dust_scale = 0.7f; break;
        case sf::Surface::Tile: dust_ink = fb::abgr(214, 210, 204, 220), hard = true; break;
        case sf::Surface::Concrete: hard = true; break;
        case sf::Surface::Wood: dust_ink = fb::abgr(186, 156, 116, 200); break;
        case sf::Surface::Dirt: dust_ink = fb::abgr(132, 112, 86, 220); break;
        case sf::Surface::Grass: dust_ink = fb::abgr(118, 126, 82, 200); break;
        case sf::Surface::Sand: dust_ink = fb::abgr(212, 192, 152, 220); break;
        default: break;
    }
    fb::Impact dust;
    dust.pos = {at.x + normal.x * 2.0f, at.y + normal.y * 2.0f, at.z + normal.z * 2.0f};
    dust.vel = {normal.x * 26.0f, normal.y * 26.0f + 12.0f, normal.z * 26.0f};
    dust.size0 = 6.0f * dust_scale;
    dust.size1 = 21.0f * dust_scale;
    dust.life = 0.30f;
    dust.colour = dust_ink;
    dust.kind = fb::ImpactKind::Dust;
    dust.alpha = true;
    feedback_.spawn_impact(dust);
    if (!hard) return;
    fb::Impact spark;
    const Vec3 right = eng::normalize(eng::cross(std::fabs(normal.y) > 0.9f ? Vec3{1, 0, 0} : Vec3{0, 1, 0}, normal));
    spark.pos = dust.pos;
    spark.vel = {normal.x * 90.0f + right.x * 55.0f, normal.y * 90.0f + 45.0f, normal.z * 90.0f + right.z * 55.0f};
    spark.size0 = s == sf::Surface::Metal ? 4.2f : 3.2f;
    spark.size1 = 0.8f;
    spark.life = 0.16f;
    spark.colour = fb::abgr(255, 214, 130, 255);
    spark.kind = fb::ImpactKind::Spark;
    spark.alpha = false;
    feedback_.spawn_impact(spark);
}

// A soldier hit: warm armour sparks for head and chest, a small pale cloth puff otherwise.
void GameWorld::spawn_player_hit_impact(const Vec3& at, const Vec3& dir_in, proto::HitZone zone) {
    const Vec3 dir = eng::length_sq(dir_in) > 1e-6f ? eng::normalize(dir_in) : Vec3{0, 0, 1};
    const bool armour = zone == proto::HitZone::Head || zone == proto::HitZone::Chest;
    fb::Impact in;
    in.pos = {at.x, at.y, at.z};
    in.kind = fb::hit_impact_kind(armour);
    if (armour) {
        in.vel = {dir.x * 45.0f, dir.y * 45.0f + 18.0f, dir.z * 45.0f};
        in.size0 = 4.0f;
        in.size1 = 0.9f;
        in.life = 0.18f;
        in.colour = fb::abgr(255, 216, 136, 255);
        in.alpha = false;
    } else {
        in.vel = {dir.x * 34.0f, dir.y * 34.0f + 14.0f, dir.z * 34.0f};
        in.size0 = 5.0f;
        in.size1 = 18.0f;
        in.life = 0.26f;
        in.colour = fb::abgr(214, 202, 186, 205);
        in.alpha = true;
    }
    feedback_.spawn_impact(in);
}

// Small tags over living teammates: TDM and Team Battle (including S&D), and Battle Royale
// squads. Hidden through walls (one cheap eye-to-head ray), past 24 m, and near the crosshair.
void GameWorld::draw_teammate_tags(double now) {
    (void)now;
    tags_drawn_ = 0;   // overlay counter: tags actually drawn this frame
    if (!alive_ || scoped_ || !collision_) return;
    const bool team_mode = settings_.mode == Mode::TeamBattle || settings_.mode == Mode::TeamDeathmatch;
    const fb::TagMode mode = fb::tag_mode(team_mode, settings_.mode == Mode::BattleRoyale, br_squad_mode());
    if (mode == fb::TagMode::Off) return;
    VanDrawList* dl = VanGui::GetBackgroundDrawList();
    const float stage_w = ui::stage_w(), stage_h = ui::stage_h();
    const float clear = ui::px(58.0f);
    for (const auto& [id, p] : players_) {
        if (id == me_ || !p.alive || p.hidden || p.escaped) continue;
        const float height = hull_height_by_flags(move_def_, p.flags);
        const Vec3 head = p.position + Vec3{0, height + 26.0f, 0};
        VanVec2 s;
        if (!to_screen(head, s)) continue;
        const float dist = eng::length(head - camera_.eye);
        bool clear_los = true;
        if (dist > 40.0f) {
            const Vec3 to_head = eng::normalize(head - camera_.eye);
            clear_los = !collision_->trace_ray(camera_.eye, head - to_head * 4.0f).hit();
        }
        const float dx = s.x - stage_w * 0.5f, dy = s.y - stage_h * 0.5f;
        fb::TagRequest req;
        req.viewer_alive = alive_;
        req.is_self = id == me_;
        req.subject_alive = p.alive;
        req.subject_hidden = p.hidden || p.escaped;
        req.same_team = p.team == team_ && p.team != Team::None && p.team != Team::Observer;
        req.same_squad = same_squad(me_, id);
        req.in_front = true;
        req.clear_line_of_sight = clear_los;
        req.near_crosshair = dx * dx + dy * dy < clear * clear;
        req.distance_cm = dist;
        if (!fb::tag_visible(mode, req)) continue;
        const float a = fb::tag_alpha(dist);
        if (a <= 0.01f) continue;
        const VanU32 ink = ui::col(ui::team_colour(u8(p.team)), a);
        const VanU32 dark = VAN_COL32(6, 10, 14, int(a * 200.0f));
        // Tiny downward marker just above the head, with a dark rim.
        const float r = ui::px(5.5f), half = ui::px(6.5f);
        dl->AddTriangleFilled(ui::stage(s.x, s.y + ui::px(1.5f)), ui::stage(s.x - half, s.y - r + ui::px(1.5f)), ui::stage(s.x + half, s.y - r + ui::px(1.5f)), dark);
        dl->AddTriangleFilled(ui::stage(s.x, s.y), ui::stage(s.x - r, s.y - r), ui::stage(s.x + r, s.y - r), ink);
        // Small bold name above it, dark outline first so it reads on bright and dark maps.
        ui::text(dl, ui::font_bold(), hudv2::kFontSmall, s.x + 1.0f, s.y - ui::px(21.0f) + 1.0f, dark, p.name, ui::Align::Center);
        ui::text(dl, ui::font_bold(), hudv2::kFontSmall, s.x, s.y - ui::px(21.0f), ink, p.name, ui::Align::Center);
        ++tags_drawn_;
    }
}

}  // namespace lsf
