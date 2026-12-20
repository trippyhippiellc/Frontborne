// Frontborne training range self-test (patches 2420-2459): the shared range rules
// (Shared/Game/Training.hpp), the Training mode entry (Game/Rules.cpp, Game/Modes.cpp), the
// weapon wall over the real weapon list (shipped guns, pack guns 82-87), the target lanes and
// hit board, the mannequin list derived from Cosmetics.hpp, and the map JSON.
// Not part of the game build. Build from a prepared source tree (game root):
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/training_selftest.cpp
//     Shared/Game/{Rules,DevContent,Registry,Shop,Items,Wear,Movement}.cpp
//     Shared/Engine/Physics/CollisionMesh.cpp
//     Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp -o training_selftest
#include "Game/Modes.hpp"
#include "Game/Rules.hpp"
#include "Game/Training.hpp"
#include "Game/Cosmetics.hpp"

#include <algorithm>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

using namespace lsf;

static int g_checks = 0, g_failures = 0;
static void check(bool ok, const char* what) {
    ++g_checks;
    if (!ok) ++g_failures;
    std::printf("  [%s] %s\n", ok ? "ok" : "FAIL", what);
}

static void test_mode_rules() {
    std::printf("Training mode rules (Game/Rules.cpp, Game/Modes.cpp):\n");
    const ModeInfo& t = mode_info(Mode::Training);
    check(!t.teams, "no teams: a training range is solo");
    check(t.goal == GoalKind::None, "no score goal");
    check(!t.rounds, "one open session, not rounds");
    check(t.respawn, "the soldier comes back");
    check(training::solo_only(1), "solo only: one player is allowed");
    check(!training::solo_only(2) && !training::solo_only(8), "solo only: two or more players are refused");
    check(!training::records_stats(), "nothing counts: rank, stats and K/D are not recorded");
    check(!training::changes_shop(), "nothing counts: the shop and weapon wear are not changed");
    check(!training::service_room(), "the service makes no room for it");
    check(!training::service_queue_mode("training"), "the service refuses the training queue mode");
    check(training::service_queue_mode("ffa") && training::service_queue_mode("tdm"), "the other queue modes still pass");
    check(!training::reportable_mode(u8(Mode::Training)), "the fair-play report skips the Training mode");
    check(training::reportable_mode(u8(Mode::FreeForAll)), "other modes are still reportable");

    RoomSettings r;
    r.mode = Mode::Training;
    r.max_players = 8;
    r.bots = 6;
    r.goal = 30;
    check(sanitize(r), "sanitize accepts a Training room");
    check(r.max_players == 1, "Training room is cut to one seat (solo)");
    check(r.bots == 0, "Training room has no seat-filling bots (the range places its own actors)");
    check(r.goal == 0, "Training room has no score goal");
    check(r.bot_skill == u8(BotSkill::Target), "any Training bot is a target that never fires");

    MapRules range;
    range.id = training::kMapId;
    MapRules other;
    other.id = "foundry";
    check(mode_offers(Mode::Training, range), "the training range map offers the Training mode");
    check(!mode_offers(Mode::Training, other), "other maps do not offer the Training mode");
}

static void test_weapon_wall() {
    std::printf("Weapon wall (Training.hpp over Game/Rules.cpp weapons):\n");
    const std::vector<const WeaponDef*> wall = training::wall_weapons();
    check(wall.size() >= 80, "the wall lists the shipped roster (80+ guns)");
    auto has_id = [&](u16 id) {
        return std::any_of(wall.begin(), wall.end(), [&](const WeaponDef* w) { return w->id == id; });
    };
    check(has_id(82) && has_id(83) && has_id(84) && has_id(85) && has_id(86) && has_id(87),
          "the wall includes all six pack guns (82-87)");
    check(!has_id(u16(kNoWeapon)), "no empty weapon entry on the wall");
    bool no_grenades = true;
    for (const WeaponDef* w : wall) no_grenades = no_grenades && w->grenade == GrenadeKind::None;
    check(no_grenades, "throwables are left to the bins, not the wall");
    // Cycling visits every gun once and wraps back to the first.
    const u16 first = wall.front()->id;
    u16 cur = first;
    std::vector<u16> seen;
    for (size_t i = 0; i < wall.size(); ++i) {
        seen.push_back(cur);
        cur = training::wall_next_id(cur);
    }
    check(cur == first, "cycling wraps back to the first gun");
    check(seen.size() == wall.size() && std::adjacent_find(seen.begin(), seen.end()) == seen.end(),
          "cycling visits every gun on the wall once");
    // The pack guns are reachable in the cycle, not skipped.
    check(std::find(seen.begin(), seen.end(), u16(82)) != seen.end() && std::find(seen.begin(), seen.end(), u16(87)) != seen.end(),
          "the cycle reaches the pack guns");
    // Same pick by pointer and by id.
    const WeaponDef* next_ptr = training::wall_next(wall.front());
    check(next_ptr && next_ptr->id == training::wall_next_id(first), "wall_next and wall_next_id pick the same gun");
    // The wall keeps the normal reload numbers and only enlarges the reserve.
    const WeaponDef* ak = wall.front();
    check(ak->magazine > 0 && training::wall_reserve(*ak) >= ak->reserve && training::wall_reserve(*ak) <= 999,
          "the wall gives a larger reserve and keeps the magazine size");
}

static void test_lanes_and_board() {
    std::printf("Target lanes and the hit board:\n");
    const std::vector<training::Plate> all = training::plates();
    check(training::kLaneRanges[0] == 25.0f && training::kLaneRanges[1] == 50.0f, "two lanes: 25 m and 50 m");
    check(all.size() == size_t(2 * training::kPlatesPerLane + 2), "each lane has fixed plates plus two moving targets");
    bool lanes_ok = true, spacing_ok = true;
    for (int lane = 0; lane < 2; ++lane) {
        std::vector<float> xs;
        for (const training::Plate& p : all)
            if (p.lane == lane && !p.moving) {
                lanes_ok = lanes_ok && p.range == training::kLaneRanges[lane];
                xs.push_back(p.x);
            }
        std::sort(xs.begin(), xs.end());
        check(xs.size() == size_t(training::kPlatesPerLane), lane == 0 ? "25 m lane has four still plates" : "50 m lane has four still plates");
        for (size_t i = 1; i < xs.size(); ++i) spacing_ok = spacing_ok && std::abs((xs[i] - xs[i - 1]) - training::kPlateSpacing) < 1e-4f;
    }
    check(lanes_ok, "every plate sits at its lane's range");
    check(spacing_ok, "plates have fixed 2.5 m spacing");
    int moving = 0, fast = 0;
    for (const training::Plate& p : all)
        if (p.moving) {
            ++moving;
            if (p.fast) ++fast;
        }
    check(moving == 2 && fast == 1, "two moving targets: one slow and one fast");
    const training::Plate* slow = nullptr;
    const training::Plate* rapid = nullptr;
    for (const training::Plate& p : all)
        if (p.moving) (p.fast ? rapid : slow) = &p;
    check(slow && rapid && training::target_speed(*slow, 1.0f) == training::kMoveSlow && training::target_speed(*rapid, 1.0f) == training::kMoveFast,
          "the slow and fast targets have their own speeds");
    check(training::clamp_move_scale(100.0f) < 100.0f && training::clamp_move_scale(-3.0f) >= training::kMoveMin / training::kMoveSlow,
          "the speed scale is clamped for the dev console");
    const float s1 = training::target_speed(*rapid, 1.0f), s2 = training::target_speed(*rapid, 2.0f);
    check(s2 > s1, "the dev console speed scale changes the moving target speed");
    check(std::abs(training::rail_x(*slow, 1.0f, 1.0f)) <= training::kPlateSpacing * 1.5f + 1e-3f, "the rail target stays on its rail");
    check(std::abs(training::rail_x(*(&all[0]), 1.0f, 1.0f) - all[0].x) < 1e-5f, "a still plate does not move");

    training::Board b;
    check(b.hits == 0 && b.best == training::ZoneRank::None, "board starts empty");
    check(b.record(u8(proto::HitZone::Legs)) && b.hits == 1 && b.best == training::ZoneRank::Limb, "a leg hit counts and is the first best (LIMB)");
    check(b.record(u8(proto::HitZone::Chest)) && b.best == training::ZoneRank::Body, "a body hit becomes the best (BODY)");
    check(!b.record(u8(proto::HitZone::Arms)) && b.best == training::ZoneRank::Body, "an arm hit is BODY and does not lower the best");
    check(b.record(u8(proto::HitZone::Head)) && b.best == training::ZoneRank::Head, "a head hit is the best (HEAD)");
    check(!b.record(0), "no-zone does not count");
    check(b.hits == 4 && b.head_hits == 1 && b.body_hits == 2 && b.limb_hits == 1, "zone counts add up");
    check(std::string(training::zone_part(u8(proto::HitZone::Head))) == "head" && std::string(training::zone_part(u8(proto::HitZone::Stomach))) == "body" &&
              std::string(training::zone_part(u8(proto::HitZone::Legs))) == "leg" && std::string(training::zone_part(u8(proto::HitZone::Arms))) == "arm",
          "the hit zone maps to the existing hit-zone diagram parts (head/body/arm/leg)");
    b.reset();
    check(b.hits == 0 && b.best == training::ZoneRank::None, "reset clears the target scores");
}

static void test_mannequins() {
    std::printf("Look mannequins derived from Cosmetics.hpp:\n");
    const auto all = looks();
    const std::vector<training::Mannequin> mq = training::mannequins();
    check(!all.empty(), "the Cosmetics look table is not empty");
    check(mq.size() == all.size(), "one mannequin for each look in Cosmetics.hpp");
    bool ids_ok = true, models_ok = true;
    for (size_t i = 0; i < mq.size() && i < all.size(); ++i) {
        ids_ok = ids_ok && mq[i].look == all[i].id && std::string(mq[i].name) == all[i].name;
        const char* m = look_model(all[i].id);
        models_ok = models_ok && std::string(mq[i].model) == (m ? m : "");
    }
    check(ids_ok, "each mannequin carries its look id and name");
    check(models_ok, "each mannequin carries the look's own model id (or empty for recolour looks)");
    bool v3_model = false;
    for (const training::Mannequin& m : mq)
        if (m.look == 8 && m.model == "v3recon") v3_model = true;
    check(v3_model, "LOOK08 (Recon V3) uses its v3recon model path, the same as a real player");
    bool even = mq.size() < 2;
    if (mq.size() >= 2) {
        const float step = mq[1].x - mq[0].x;
        even = true;
        for (size_t i = 2; i < mq.size(); ++i)
            even = even && std::abs((mq[i].x - mq[i - 1].x) - step) < 1e-4f;
    }
    check(even, "the mannequins are evenly spaced");
    check(training::actor_count() == int(mq.size()) + 2 * training::kPlatesPerLane + 2, "the actor count is mannequins plus lane plates plus moving targets");
}

static void test_throwables() {
    std::printf("Throwable bay:\n");
    check(training::kBayKinds == 3, "three bins: frag, smoke and flashbang");
    check(training::bay_give(training::kFragBin) == 1 && training::bay_give(training::kSmokeBin) == 1 && training::bay_give(training::kFlashBin) == 1,
          "a pick-up gives one of each again");
    check(std::string(training::bay_name(training::kFragBin)) == "FRAG" && std::string(training::bay_name(training::kSmokeBin)) == "SMOKE" &&
              std::string(training::bay_name(training::kFlashBin)) == "FLASH",
          "the bins are named frag, smoke and flashbang");
}

static void test_map_json() {
    std::printf("Training range map JSON:\n");
    std::ifstream f("maps/training_range.json");
    check(f.good(), "maps/training_range.json exists");
    if (!f.good()) return;
    std::stringstream ss;
    ss << f.rdbuf();
    const std::string s = ss.str();
    check(s.find("\"id\": \"training_range\"") != std::string::npos, "the map id is training_range");
    check(s.find("\"training\"") != std::string::npos, "the map offers the training mode");
    check(s.find("\"personal\"") != std::string::npos && s.find("\"points\"") != std::string::npos, "the map has the range's personal spawn row");
    check(s.find("\"size\"") != std::string::npos && s.find("\"walls\"") != std::string::npos, "the map has a size and perimeter walls");
}

int main() {
    test_mode_rules();
    test_weapon_wall();
    test_lanes_and_board();
    test_mannequins();
    test_throwables();
    test_map_json();
    std::printf("\ntraining_selftest: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
