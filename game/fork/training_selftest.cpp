// Frontborne training range self-test (patches 2420-2459).
// Build from the game folder:
//   g++ -std=c++23 -O2 -IShared -Ivendor/SFSDK/include fork/training_selftest.cpp \
//       Shared/Game/{Rules,Modes,Navigation,DevContent,Registry,Shop,Items,Wear,Movement}.cpp \
//       Shared/Engine/Physics/CollisionMesh.cpp \
//       Shared/Engine/Core/{Config,Strings,FileSystem,Log,Json,Xml,Time,Crypto}.cpp -o training_selftest
// Run from the game folder (it reads maps/training_range.json).
#include "Game/Modes.hpp"
#include "Game/Rules.hpp"
#include "Game/Training.hpp"
#include "Game/Cosmetics.hpp"

#include "Engine/Core/FileSystem.hpp"
#include "Engine/Core/Json.hpp"
#include "Engine/Core/Log.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace {
int checks = 0, fails = 0;
void check(bool ok, const char* what) {
    ++checks;
    if (!ok) {
        ++fails;
        std::printf("FAIL  %s\n", what);
    }
}
bool near(float a, float b, float eps = 1e-3f) { return std::fabs(a - b) <= eps; }
}  // namespace

int main() {
    using namespace lsf;
    using namespace lsf::training;

    // 1. Entry and mode rules: solo, nothing counts, no service room.
    check(solo_only(1), "range is solo: one player");
    check(!solo_only(0), "range refuses an empty seat list as solo");
    check(!solo_only(2), "range refuses two players");
    check(!records_stats(), "range records no stats");
    check(!changes_shop(), "range changes no shop");
    check(!service_room(), "range has no service room");
    check(!service_queue_mode("training"), "service queue has no training mode");
    check(service_queue_mode("tdm"), "service queue keeps tdm");
    check(service_queue_mode("ffa"), "service queue keeps ffa");
    check(!reportable_mode(u8(Mode::Training)), "training is not reportable");
    check(reportable_mode(u8(Mode::Tdm)), "tdm is reportable");
    check(!mode_offers(Mode::Training, "arena01"), "training is not offered on other maps");
    check(mode_offers(Mode::Training, kMapId), "training is offered on training_range");

    // 2. Rules sanitize: one seat, no bots, no goal, no team room, no observers.
    MatchSettings s;
    s.mode = Mode::Training;
    s.max_players = 12;
    s.bots = 7;
    s.team_balance = true;
    s.free_join = true;
    s.observers = true;
    s.goal = 30;
    s.minutes = 10;
    check(sanitize(s), "sanitize accepts the range settings");
    check(s.max_players == 1, "sanitize: range is one seat");
    check(s.bots == 0, "sanitize: range has no seat-filling bots");
    check(!s.team_balance, "sanitize: range has no team balance");
    check(!s.free_join, "sanitize: range has no free join");
    check(!s.observers, "sanitize: range has no observers");
    check(s.goal == 0, "sanitize: range has no score goal");
    check(s.minutes == 60, "sanitize: range has no short timer");

    // 3. Lanes: 25 m and 50 m, fixed spacing, four still plates each, two moving targets.
    check(kLaneCount == 2, "two lanes");
    check(near(kLaneRanges[0], 25.0f), "lane 1 is 25 m");
    check(near(kLaneRanges[1], 50.0f), "lane 2 is 50 m");
    const auto ps = plates();
    check(int(ps.size()) == kLaneCount * kPlatesPerLane + 2, "plates: 4 + 4 still and 2 moving");
    int still25 = 0, still50 = 0, moving = 0, fast = 0;
    for (const Plate& p : ps) {
        if (p.moving) {
            ++moving;
            if (p.fast) ++fast;
        } else if (near(p.range, 25.0f)) {
            ++still25;
        } else if (near(p.range, 50.0f)) {
            ++still50;
        }
    }
    check(still25 == 4, "25 m lane has 4 still plates");
    check(still50 == 4, "50 m lane has 4 still plates");
    check(moving == 2, "two moving targets");
    check(fast == 1, "one moving target is fast");
    {
        float prev = -100.0f, gap_min = 1e9f, gap_max = 0.0f;
        for (const Plate& p : ps) {
            if (p.moving || !near(p.range, 25.0f)) continue;
            if (prev > -50.0f) {
                const float gap = p.x - prev;
                gap_min = std::min(gap_min, gap);
                gap_max = std::max(gap_max, gap);
            }
            prev = p.x;
        }
        check(near(gap_min, kPlateSpacing) && near(gap_max, kPlateSpacing), "plates are 2.5 m apart");
    }
    // Moving speed: slow / fast at scale 1, clamped at the limits.
    {
        const Plate* slow = nullptr;
        const Plate* quick = nullptr;
        for (const Plate& p : ps)
            if (p.moving) (p.fast ? quick : slow) = &p;
        check(slow && near(target_speed(*slow, 1.0f), kMoveSlow), "slow target runs 1.5 m/s");
        check(quick && near(target_speed(*quick, 1.0f), kMoveFast), "fast target runs 4 m/s");
        check(near(target_speed(*slow, 100.0f), kMoveMax), "speed scale clamps at the fast limit");
        check(near(target_speed(*slow, 0.0001f), kMoveMin), "speed scale clamps at the slow limit");
        check(near(target_speed(*slow, NAN), kMoveSlow), "NaN scale falls back to 1");
        if (slow) {
            const float x0 = rail_x(*slow, 0.0f, 1.0f);
            const float x1 = rail_x(*slow, 1.0f, 1.0f);
            const float back = rail_x(*slow, 2.0f * 2.0f * 3.75f / kMoveSlow, 1.0f);
            check(!near(x0, x1), "moving target moves along the rail");
            check(near(x0, back), "moving target returns after one sweep");
            check(std::fabs(x1) <= kPlateSpacing * 1.5f + 1e-3f, "moving target stays on the rail span");
        }
    }

    // 4. Hit zones map onto the existing hit feedback parts and the board.
    check(zone_rank(u8(proto::HitZone::Head)) == ZoneRank::Head, "head ranks best");
    check(zone_rank(u8(proto::HitZone::Chest)) == ZoneRank::Body, "chest is body");
    check(zone_rank(u8(proto::HitZone::Stomach)) == ZoneRank::Body, "stomach is body");
    check(zone_rank(u8(proto::HitZone::Arms)) == ZoneRank::Body, "arms are body");
    check(zone_rank(u8(proto::HitZone::Legs)) == ZoneRank::Limb, "legs are limb");
    check(zone_rank(0) == ZoneRank::None, "hit zone 0 is none");
    check(std::string(zone_part(u8(proto::HitZone::Head))) == "head", "part: head");
    check(std::string(zone_part(u8(proto::HitZone::Chest))) == "body", "part: body");
    check(std::string(zone_part(u8(proto::HitZone::Arms))) == "arm", "part: arm");
    check(std::string(zone_part(u8(proto::HitZone::Legs))) == "leg", "part: leg");
    check(zone_part(0) == nullptr, "part: none for hit zone 0");
    check(std::string(zone_rank_name(ZoneRank::None)) == "NONE", "rank name NONE");
    check(std::string(zone_rank_name(ZoneRank::Head)) == "HEAD", "rank name HEAD");
    check(std::string(zone_rank_name(ZoneRank::Body)) == "BODY", "rank name BODY");
    check(std::string(zone_rank_name(ZoneRank::Limb)) == "LIMB", "rank name LIMB");
    {
        Board b;
        check(b.hits == 0 && b.best == ZoneRank::None, "board starts empty");
        check(!b.record(0), "hit zone 0 does not count");
        check(b.hits == 0, "hit zone 0 leaves hits at 0");
        check(b.record(u8(proto::HitZone::Legs)), "leg hit is the first best");
        check(b.hits == 1 && b.best == ZoneRank::Limb, "board records limb");
        check(!b.record(u8(proto::HitZone::Chest)), "chest replaces limb as best");
        check(b.hits == 2 && b.best == ZoneRank::Body, "board records body");
        check(!b.record(u8(proto::HitZone::Chest)), "body is not a new best over body");
        check(b.record(u8(proto::HitZone::Head)), "head is the new best");
        check(b.hits == 4 && b.best == ZoneRank::Head, "board hits 4, best head");
        check(!b.record(u8(proto::HitZone::Arms)), "arms do not beat head");
        check(b.hits == 5 && b.head_hits == 1 && b.body_hits == 2 && b.limb_hits == 1, "board counts the zones");
        b.reset();
        check(b.hits == 0 && b.best == ZoneRank::None && b.head_hits == 0 && b.body_hits == 0 && b.limb_hits == 0, "board reset clears");
        Board& shared = board();
        shared.reset();
        shared.record(u8(proto::HitZone::Chest));
        check(&shared == &board() && board().hits == 1, "board() is one shared board");
        board().reset();
        check(board().hits == 0, "shared board reset");
    }

    // 5. Weapon wall: every gun the game knows, cycling in roster order and wrapping.
    {
        const auto wall = wall_weapons();
        check(wall.size() >= 30, "wall carries the full gun roster");
        bool has_pack = false, has_grenade = false, has_dupe = false;
        for (size_t i = 0; i < wall.size(); ++i) {
            if (wall[i]->grenade != GrenadeKind::None) has_grenade = true;
            if (wall[i]->id >= 82 && wall[i]->id <= 87) has_pack = true;
            for (size_t j = i + 1; j < wall.size(); ++j)
                if (wall[i]->id == wall[j]->id) has_dupe = true;
        }
        check(has_pack, "wall includes pack guns 82-87");
        check(!has_grenade, "wall leaves throwables to the bins");
        check(!has_dupe, "wall lists each gun once");
        const WeaponDef* first = wall_next(nullptr);
        check(first && first == wall.front(), "wall with no gun in hand gives the first gun");
        const WeaponDef* second = wall_next(first);
        check(second == wall[1], "wall moves to the next gun");
        const WeaponDef* after = wall_next(wall.back());
        check(after == wall.front(), "wall wraps round to the first gun");
        check(wall_next_id(kNoWeapon) == wall.front()->id, "wall_next_id with no gun gives the first id");
        check(wall_next_id(wall.front()->id) == wall[1]->id, "wall_next_id moves to the next id");
        check(wall_next_id(wall.back()->id) == wall.front()->id, "wall_next_id wraps round");
        // Walk the whole wall once and land back on the first gun.
        const WeaponDef* cur = nullptr;
        int steps = 0;
        do {
            cur = wall_next(cur);
            ++steps;
        } while (cur != wall.front() && steps <= int(wall.size()) + 2);
        check(steps == int(wall.size()), "walking the wall visits every gun once");
        // Unlimited reserve: more than the gun's own reserve, capped at 999.
        bool reserve_ok = true, cap_ok = true;
        for (const WeaponDef* w : wall)
            if (wall_reserve(*w) <= w->reserve) reserve_ok = false;
        const WeaponDef big{999, "big", "BIG", WeaponClass::Rifle, 30, 999, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, GrenadeKind::None, {}};
        if (wall_reserve(big) != 999) cap_ok = false;
        check(reserve_ok, "wall gives more reserve than the field carry");
        check(cap_ok, "wall reserve is capped at 999");
    }

    // 6. Mannequins: one per look id, derived from Cosmetics.hpp, evenly spaced.
    {
        const auto mq = mannequins();
        const auto all = looks();
        check(mq.size() == all.size(), "one mannequin per look");
        check(mq.size() >= 8, "at least the eight base looks");
        bool ids_ok = true, names_ok = true, model_ok = true, spaced_ok = true;
        for (size_t i = 0; i < mq.size() && i < all.size(); ++i) {
            if (mq[i].look != all[i].id) ids_ok = false;
            if (mq[i].name != std::string_view(all[i].name)) names_ok = false;
            if (const char* lm = look_model(all[i].id)) {
                if (mq[i].model != lm) model_ok = false;
            } else if (!mq[i].model.empty()) {
                model_ok = false;
            }
            if (i > 0) {
                const float gap = mq[i].x - mq[i - 1].x;
                if (!(gap > 0.0f) || !near(gap, mq[1].x - mq[0].x, 1e-2f)) spaced_ok = false;
            }
        }
        check(ids_ok, "mannequin looks follow the cosmetics table");
        check(names_ok, "mannequin names follow the cosmetics table");
        check(model_ok, "mannequin models follow look_model");
        check(spaced_ok, "mannequins are evenly spaced");
        if (!mq.empty()) {
            check(near(mq.front().x + mq.back().x, 0.0f, 1e-2f), "mannequin row is centred");
            check(near(mq.back().x - mq.front().x, kMannequinSpan, 1e-2f), "mannequin row spans 14 m");
        }
        bool has_v3 = false;
        for (const Mannequin& m : mq)
            if (m.model == "v3recon") has_v3 = true;
        check(has_v3, "a look uses the v3recon body model (same path as a player)");
    }

    // 7. Throwable bay: frag, smoke and flash again.
    check(kBayKinds == 3, "three throwable bins");
    check(bay_give(kFragBin) == 1, "frag bin gives one frag");
    check(bay_give(kSmokeBin) == 1, "smoke bin gives one smoke");
    check(bay_give(kFlashBin) == 1, "flash bin gives one flash");
    check(bay_give(9) == 0, "unknown bin gives nothing");
    check(std::string(bay_name(kFragBin)) == "FRAG", "bin name FRAG");
    check(std::string(bay_name(kSmokeBin)) == "SMOKE", "bin name SMOKE");
    check(std::string(bay_name(kFlashBin)) == "FLASH", "bin name FLASH");

    // 8. Actor count: mannequins + 8 still plates + 2 moving targets.
    check(actor_count() == int(mannequins().size()) + 8 + 2, "actor count is looks + 8 plates + 2 moving");

    // 9. Map file: valid JSON with the range layout the rules expect.
    {
        const char* path = "maps/training_range.json";
        eng::FileData fd;
        check(eng::read_file(path, fd), "training_range.json is readable");
        if (fd.data.empty() && fd.bytes.empty()) {
            std::printf("note: run from the game folder with maps/training_range.json\n");
        }
        const std::string text(reinterpret_cast<const char*>(fd.data ? fd.data : fd.bytes.data()), fd.data ? fd.size : fd.bytes.size());
        eng::JsonValue root;
        std::string err;
        const bool parsed = !text.empty() && eng::parse_json(text, root, err);
        check(parsed, "training_range.json parses as JSON");
        if (parsed) {
            const eng::JsonValue* id = root.get("id");
            check(id && id->str == "training_range", "map id is training_range");
            const eng::JsonValue* modes = root.get("modes");
            bool training_only = modes && modes->arr.size() == 1 && modes->arr[0].str == "training";
            check(training_only, "map is offered for training only");
            const eng::JsonValue* size = root.get("size");
            check(size && size->arr.size() == 2 && size->arr[0].num >= 60 && size->arr[1].num >= 60, "map is at least 60 x 60 m");
            const eng::JsonValue* spawns = root.get("spawns");
            const eng::JsonValue* personal = spawns ? spawns->get("personal") : nullptr;
            const eng::JsonValue* points = personal ? personal->get("points") : nullptr;
            check(points && points->arr.size() >= size_t(actor_count()) + 1, "map has a personal start for the player and every actor");
            if (points && points->arr.size() > 20) {
                const auto& start = points->arr[0];
                check(near(float(start.arr[0].num), 0.0f, 0.01f) && near(float(start.arr[1].num), -20.0f, 0.01f), "player starts at the firing line (0, -20)");
                // The lane plates stand at z = 5 m and z = 30 m (the 25 m and 50 m lanes from z = -20).
                bool p25 = false, p50 = false;
                for (const auto& pt : points->arr) {
                    const float x = float(pt.arr[0].num), z = float(pt.arr[1].num);
                    if (near(z, 5.0f, 0.01f) && near(std::fabs(x), 3.75f, 0.01f)) p25 = true;
                    if (near(z, 30.0f, 0.01f) && near(std::fabs(x), 3.75f, 0.01f)) p50 = true;
                }
                check(p25, "25 m lane plates are placed at z = 5");
                check(p50, "50 m lane plates are placed at z = 30");
            }
            const eng::JsonValue* scatter = personal ? personal->get("scatter") : nullptr;
            check(scatter && scatter->get("count") && scatter->get("count")->num == 0, "no random scatter spawns on the range");
            const eng::JsonValue* cover = root.get("cover");
            check(cover && cover->arr.size() >= 14, "map has the plates, backstops, weapon wall and bins");
        }
    }

    std::printf("training_selftest: %d checks, %d failed\n", checks, fails);
    return fails == 0 ? 0 : 1;
}
