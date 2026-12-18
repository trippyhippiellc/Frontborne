#include "Game/DevContent.hpp"

#include "Engine/Core/FileSystem.hpp"
#include "Engine/Core/Json.hpp"
#include "Engine/Core/Log.hpp"
#include "Engine/Core/Strings.hpp"

#include <algorithm>
#include <cctype>
#include <fstream>
#include <map>
#include <mutex>

namespace lsf::dev {

namespace {

std::string lower(std::string_view s) {
    std::string out(s);
    for (char& c : out)
        if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
    return out;
}

struct Store {
    bool enabled = false;
    bool loaded = false;
    std::filesystem::path dir, registry, layer;
    std::vector<WeaponDef> weapons;             // added weapons and overrides (copies)
    std::vector<const WeaponDef*> public_weapons;  // appended to session_weapons()
    std::map<std::string, size_t> weapon_by_code;
    std::map<std::string, size_t> weapon_override_code;
    std::map<u16, size_t> weapon_override_id;
    std::vector<PackForce> forces;
    std::vector<const ForceDef*> public_forces;
    std::map<std::string, size_t> force_by_code;
    std::map<std::string, size_t> force_override_model;
    std::map<u8, size_t> force_override_id;
    std::vector<Prop> props;
    mutable std::mutex mutex;
};

Store& store() {
    static Store s;
    return s;
}

WeaponClass klass_of(std::string_view name) {
    const std::string k = lower(name);
    if (k == "smg" || k == "submachinegun") return WeaponClass::Smg;
    if (k == "sniper" || k == "sniperrifle") return WeaponClass::Sniper;
    if (k == "machinegun" || k == "mg") return WeaponClass::MachineGun;
    if (k == "shotgun") return WeaponClass::Shotgun;
    if (k == "pistol" || k == "sidearm") return WeaponClass::Pistol;
    if (k == "knife" || k == "melee") return WeaponClass::Knife;
    if (k == "grenade" || k == "throw") return WeaponClass::Grenade;
    return WeaponClass::Rifle;
}

Slot slot_of(std::string_view name) {
    const std::string s = lower(name);
    if (s == "secondary" || s == "pistol" || s == "sidearm" || s == "1") return Slot::Secondary;
    if (s == "melee" || s == "knife" || s == "2") return Slot::Melee;
    if (s == "throw" || s == "grenade" || s == "throwable" || s == "3") return Slot::Throw;
    return Slot::Primary;
}

const WeaponDef* base_weapon_by(std::string_view key) {
    if (key.empty()) return nullptr;
    const std::string k = lower(key);
    for (const WeaponDef& w : weapons()) {
        if (lower(w.code) == k || lower(w.model) == k || std::to_string(w.id) == k) return &w;
    }
    return nullptr;
}

const ForceDef* base_force_by(std::string_view key) {
    if (key.empty()) return nullptr;
    const std::string k = lower(key);
    for (const ForceDef& f : forces()) {
        if (lower(f.model) == k || std::to_string(f.id) == k || lower(f.name) == k) return &f;
    }
    return nullptr;
}

void apply_weapon_stats(WeaponDef& w, const eng::json::Value& o) {
    auto num = [&](const char* key, float& out) {
        if (o.has(key) && o[key].is_number()) out = float(o[key].as_double(out));
    };
    auto integer = [&](const char* key, u16& out) {
        if (o.has(key) && o[key].is_number()) out = u16(std::clamp<eng::i64>(o[key].as_int(out), 0, 65535));
    };
    num("damage", w.damage);
    num("head_multiplier", w.head_multiplier);
    num("leg_multiplier", w.leg_multiplier);
    num("range", w.range);
    num("falloff_start", w.falloff_start);
    num("falloff_min", w.falloff_min);
    num("rpm", w.rpm);
    num("reload_time", w.reload_time);
    num("draw_time", w.draw_time);
    num("spread_stand", w.spread_stand);
    num("spread_crouch", w.spread_crouch);
    num("spread_move", w.spread_move);
    num("spread_move_rate", w.spread_move_rate);
    num("spread_per_shot", w.spread_per_shot);
    num("spread_max", w.spread_max);
    num("spread_recover", w.spread_recover);
    num("run_spread", w.run_spread);
    num("air_spread", w.air_spread);
    num("walk_spread", w.walk_spread);
    num("recoil_up", w.recoil_up);
    num("recoil_up_max", w.recoil_up_max);
    num("recoil_side", w.recoil_side);
    num("recoil_recover", w.recoil_recover);
    num("recoil_side_max", w.recoil_side_max);
    num("move_speed", w.move_speed);
    num("melee_range", w.melee_range);
    integer("magazine", w.magazine);
    integer("reserve", w.reserve);
    if (o.has("automatic") && o["automatic"].is_bool()) w.automatic = o["automatic"].as_bool(w.automatic);
    if (o.has("display") && o["display"].is_string() && !o["display"].str().empty()) w.name = o["display"].str();
    else if (o.has("name") && o["name"].is_string() && !o["name"].str().empty() && w.name.empty()) w.name = o["name"].str();
    if (o.has("model") && o["model"].is_string() && !o["model"].str().empty()) w.model = o["model"].str();
    if (o.has("klass") && o["klass"].is_string()) w.klass = klass_of(o["klass"].str());
    if (o.has("slot") && o["slot"].is_string()) w.slot = slot_of(o["slot"].str());
}

Prop prop_from_json(const eng::json::Value& o) {
    Prop p;
    p.id = o["id"].str();
    p.label = o.has("label") && o["label"].is_string() ? o["label"].str() : o["name"].str();
    p.map = o["map"].str();
    p.model = o["model"].str();
    p.behaviour = o["behaviour"].str("static");
    if (p.behaviour.empty()) p.behaviour = "static";
    // Accept both "x/dev/props/crate.lma" (older registry) and "x/dev/props/crate" (current).
    for (const char* ext : {".lma", ".fxa"}) {
        const std::string e(ext);
        if (p.model.size() > e.size() && p.model.compare(p.model.size() - e.size(), e.size(), e) == 0)
            p.model.resize(p.model.size() - e.size());
    }
    p.weapon = o["weapon"].str();
    p.x = float(o["x"].as_double(0));
    p.y = float(o["y"].as_double(0));
    p.z = float(o["z"].as_double(0));
    p.yaw = float(o["yaw"].as_double(0));
    p.scale = float(o["scale"].as_double(1));
    if (p.scale <= 0) p.scale = 1.0f;
    return p;
}

bool write_registry_file(const std::filesystem::path& path, const eng::json::Value& root) {
    const std::string text = root.dump();
    std::error_code ec;
    std::filesystem::path tmp = path;
    tmp += ".tmp";
    {
        std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
        if (!f) return false;
        f.write(text.data(), std::streamsize(text.size()));
        if (!f) return false;
    }
    std::filesystem::rename(tmp, path, ec);
    if (ec) {
        std::error_code ec2;
        std::filesystem::remove(path, ec2);
        std::filesystem::rename(tmp, path, ec);
    }
    return !ec;
}

}  // namespace

bool enabled() { return store().enabled; }

void enable(bool on) { store().enabled = on; }

void unload() {
    Store& s = store();
    std::lock_guard lock(s.mutex);
    s.loaded = false;
    s.weapons.clear();
    s.public_weapons.clear();
    s.weapon_by_code.clear();
    s.weapon_override_code.clear();
    s.weapon_override_id.clear();
    s.forces.clear();
    s.public_forces.clear();
    s.force_by_code.clear();
    s.force_override_model.clear();
    s.force_override_id.clear();
    s.props.clear();
}

std::filesystem::path layer_dir() { return store().layer; }
std::filesystem::path registry_path() { return store().registry; }

bool load_near(const std::filesystem::path& dir, std::string* why) {
    Store& s = store();
    if (!s.enabled) return false;
    unload();
    std::error_code ec;
    const std::filesystem::path registry = std::filesystem::absolute(dir / "dev_registry.json", ec);
    if (!std::filesystem::is_regular_file(registry, ec)) {
        if (why) *why = "no dev_registry.json in " + dir.string();
        return false;
    }
    auto bytes = eng::fs::read_file(registry);
    if (!bytes) {
        if (why) *why = "dev_registry.json could not be read";
        return false;
    }
    eng::json::Value root;
    std::string perr;
    if (!eng::json::parse(std::string_view(reinterpret_cast<const char*>(bytes->data()), bytes->size()), root, &perr)) {
        if (why) *why = "dev_registry.json: " + perr;
        LOG_WARN("Dev Console: dev_registry.json is not valid JSON: %s", perr.c_str());
        return false;
    }
    if (!root.is_object()) {
        if (why) *why = "dev_registry.json is not an object";
        return false;
    }
    std::lock_guard lock(s.mutex);
    s.dir = dir;
    s.registry = registry;
    s.layer = std::filesystem::absolute(dir / "devdata", ec);

    // ── Weapons ────────────────────────────────────────────────────────────────
    u16 next_weapon = kFirstDevWeapon;
    if (root.has("weapons") && root["weapons"].is_array()) {
        for (const eng::json::Value& o : root["weapons"].elements()) {
            if (!o.is_object()) continue;
            const std::string replace = o["replace"].str();
            const std::string code = o["code"].str();
            const std::string name = o["name"].str();
            const std::string model = o["model"].str();
            if (model.empty()) continue;
            const WeaponDef* base = nullptr;
            if (!replace.empty()) base = base_weapon_by(replace);
            if (!base && !code.empty() && !is_pack_code(code)) base = base_weapon_by(code);
            WeaponDef w;
            if (base) {
                w = *base;
                // The dev model folder replaces the model, but sounds and HUD art keep using the
                // base gun: art_model() and Sounds::weapon_sounds() read `like`.
                w.like = base->model;
            } else {
                if (next_weapon == 0xFFFF) continue;
                // A new slot borrows the template gun's handling, carried model, HUD art and
                // sounds (GameWorld loads carried models and audio by the template's model).
                const std::string tkey = !o["template"].str().empty() ? o["template"].str() : o["like"].str();
                const WeaponDef* tmpl = base_weapon_by(tkey);
                if (tmpl) {
                    w = *tmpl;
                    w.like = tmpl->model;
                }
                w.id = next_weapon++;
                w.code = code.empty() ? "x:dev:" + lower(name) : code;
                w.name = name;
                w.shop = false;
                w.price = 0;
            }
            apply_weapon_stats(w, o);
            w.model = model;
            const size_t idx = s.weapons.size();
            if (base) {
                s.weapon_override_code[lower(base->code)] = idx;
                s.weapon_override_id[base->id] = idx;
            } else if (!w.code.empty()) {
                s.weapon_by_code[lower(w.code)] = idx;
            }
            s.weapons.push_back(std::move(w));
        }
    }
    // Pointers after the vector is final: nothing reallocates it from here on.
    for (WeaponDef& w : s.weapons)
        if (s.weapon_by_code.count(lower(w.code)) && s.weapon_by_code[lower(w.code)] == size_t(&w - s.weapons.data()))
            s.public_weapons.push_back(&w);
    for (const auto& [code, idx] : s.weapon_override_code) s.public_weapons.push_back(&s.weapons[idx]);

    // ── Characters ─────────────────────────────────────────────────────────────
    u8 next_force = kFirstDevForce;
    if (root.has("characters") && root["characters"].is_array()) {
        for (const eng::json::Value& o : root["characters"].elements()) {
            if (!o.is_object()) continue;
            const std::string model = o["model"].str();
            if (model.empty()) continue;
            const std::string replace = o["replace"].str();
            const std::string force_key = !o["force"].str().empty() ? o["force"].str() : o["art"].str();
            const ForceDef* base = base_force_by(replace.empty() ? force_key : replace);
            PackForce f;
            f.pack = "dev";
            f.code = o["code"].str().empty() ? "x:dev:" + lower(o["name"].str()) : o["code"].str();
            f.model = model;
            f.name = !o["display"].str().empty() ? o["display"].str() : o["name"].str();
            if (f.name.empty()) f.name = o["name"].str();
            f.nation = base ? base->nation : "Dev";
            f.art = !o["art"].str().empty() ? o["art"].str() : (base ? base->model : "");
            f.def.id = base && !replace.empty() ? base->id : next_force++;
            f.def.price = 0;
            f.def.speed = base ? base->speed : 1.0f;
            f.def.upper_defense = base ? base->upper_defense : 0.0f;
            f.def.lower_defense = base ? base->lower_defense : 0.0f;
            f.def.avoid_headshot = base ? base->avoid_headshot : 0.0f;
            const size_t idx = s.forces.size();
            if (base && !replace.empty()) {
                s.force_override_model[lower(base->model)] = idx;
                s.force_override_id[base->id] = idx;
            } else if (!f.code.empty()) {
                s.force_by_code[lower(f.code)] = idx;
            }
            s.forces.push_back(std::move(f));
        }
    }
    // Point the defs' const char* at the strings that now live in the vectors (stable from here on).
    for (PackForce& f : s.forces) {
        f.def.model = f.model.c_str();
        f.def.name = f.name.c_str();
        f.def.nation = f.nation.c_str();
        f.def.art = f.art.c_str();
    }
    for (auto& [key, idx] : s.force_by_code) s.public_forces.push_back(&s.forces[idx].def);
    for (auto& [key, idx] : s.force_override_model) s.public_forces.push_back(&s.forces[idx].def);

    // ── Props ──────────────────────────────────────────────────────────────────
    if (root.has("props") && root["props"].is_array()) {
        for (const eng::json::Value& o : root["props"].elements())
            if (o.is_object()) s.props.push_back(prop_from_json(o));
    }
    s.loaded = true;
    LOG_INFO("Dev Console: registry %s (%zu weapons, %zu characters, %zu props, layer %s)", registry.string().c_str(),
             s.public_weapons.size(), s.public_forces.size(), s.props.size(), s.layer.string().c_str());
    return true;
}

const WeaponDef* weapon_override(const WeaponDef* base) {
    if (!base) return nullptr;
    Store& s = store();
    if (!s.loaded) return nullptr;
    if (auto it = s.weapon_override_code.find(lower(base->code)); it != s.weapon_override_code.end()) return &s.weapons[it->second];
    if (auto it = s.weapon_override_id.find(base->id); it != s.weapon_override_id.end()) return &s.weapons[it->second];
    return nullptr;
}

const ForceDef* force_override(const ForceDef* base) {
    if (!base) return nullptr;
    Store& s = store();
    if (!s.loaded) return nullptr;
    if (auto it = s.force_override_id.find(base->id); it != s.force_override_id.end()) return &s.forces[it->second].def;
    if (auto it = s.force_override_model.find(lower(base->model)); it != s.force_override_model.end()) return &s.forces[it->second].def;
    return nullptr;
}

const WeaponDef* weapon(u16 id) {
    Store& s = store();
    if (!s.loaded) return nullptr;
    for (const WeaponDef& w : s.weapons)
        if (w.id == id && w.id >= kFirstPackWeapon) return &w;
    return nullptr;
}

const WeaponDef* weapon_by_code(std::string_view code) {
    Store& s = store();
    if (!s.loaded) return nullptr;
    const std::string k = lower(code);
    if (auto it = s.weapon_by_code.find(k); it != s.weapon_by_code.end()) return &s.weapons[it->second];
    if (const WeaponDef* base = base_weapon_by(code)) return weapon_override(base);
    return nullptr;
}

static_assert(kFirstDevWeapon >= kFirstPackWeapon, "dev weapon ids sit past the base table");

const ForceDef* force(u8 id) {
    Store& s = store();
    if (!s.loaded) return nullptr;
    for (const PackForce& f : s.forces)
        if (f.def.id == id) return &f.def;
    return nullptr;
}

const ForceDef* force_by_model(std::string_view model) {
    Store& s = store();
    if (!s.loaded) return nullptr;
    for (const PackForce& f : s.forces)
        if (eng::str::iequals(f.model, model)) return &f.def;
    return nullptr;
}

const PackForce* force_by_code(std::string_view code) {
    Store& s = store();
    if (!s.loaded) return nullptr;
    auto it = s.force_by_code.find(lower(code));
    return it == s.force_by_code.end() ? nullptr : &s.forces[it->second];
}

void append_weapons(std::vector<const WeaponDef*>& out) {
    Store& s = store();
    if (!s.loaded) return;
    for (const WeaponDef* w : s.public_weapons)
        if (w->id >= kFirstPackWeapon) out.push_back(w);
}

void append_forces(std::vector<const ForceDef*>& out) {
    Store& s = store();
    if (!s.loaded) return;
    for (const ForceDef* f : s.public_forces) out.push_back(f);
}

std::vector<Prop> props_for_map(std::string_view map) {
    Store& s = store();
    std::vector<Prop> out;
    if (!s.loaded) return out;
    std::lock_guard lock(s.mutex);
    const std::string want = lower(map);
    for (const Prop& p : s.props)
        if (lower(p.map) == want) out.push_back(p);
    return out;
}

std::vector<std::string> prop_models() {
    Store& s = store();
    std::vector<std::string> out;
    if (!s.loaded) return out;
    std::lock_guard lock(s.mutex);
    for (const Prop& p : s.props)
        if (!p.model.empty() && std::find(out.begin(), out.end(), p.model) == out.end()) out.push_back(p.model);
    return out;
}

std::vector<std::string> weapon_choices() {
    Store& s = store();
    std::vector<std::string> out;
    if (!s.loaded) return out;
    std::lock_guard lock(s.mutex);
    for (const WeaponDef& w : s.weapons)
        if (!w.code.empty() && std::find(out.begin(), out.end(), w.code) == out.end()) out.push_back(w.code);
    for (const char* base : {"ak74", "m4a1", "mp5", "awp", "m9"})
        if (std::find(out.begin(), out.end(), base) == out.end()) out.push_back(base);
    return out;
}

std::vector<std::string> prop_behaviours() {
    return {"static", "pickup", "weapon_spawn", "loot_spawn", "door", "cover"};
}

bool save_prop(const Prop& p) {
    Store& s = store();
    if (!s.loaded || s.registry.empty() || p.id.empty()) return false;
    auto bytes = eng::fs::read_file(s.registry);
    if (!bytes) return false;
    eng::json::Value root;
    if (!eng::json::parse(std::string_view(reinterpret_cast<const char*>(bytes->data()), bytes->size()), root) || !root.is_object()) return false;
    eng::json::Value obj = eng::json::Value::object();
    obj["id"] = p.id;
    obj["name"] = p.id;
    obj["label"] = p.label;
    obj["type"] = std::string("prop");
    obj["map"] = p.map;
    obj["model"] = p.model;
    obj["behaviour"] = p.behaviour.empty() ? std::string("static") : p.behaviour;
    obj["weapon"] = p.weapon;
    obj["x"] = double(p.x);
    obj["y"] = double(p.y);
    obj["z"] = double(p.z);
    obj["yaw"] = double(p.yaw);
    obj["scale"] = double(p.scale);
    if (!root.has("props") || !root["props"].is_array()) root["props"] = eng::json::Value::array();
    eng::json::Value& list = root["props"];
    bool replaced = false;
    for (eng::json::Value& e : list.elements_mut()) {
        if (e.is_object() && e["id"].str() == p.id) {
            e = obj;
            replaced = true;
            break;
        }
    }
    if (!replaced) list.push(std::move(obj));
    if (!write_registry_file(s.registry, root)) return false;
    std::lock_guard lock(s.mutex);
    bool found = false;
    for (Prop& e : s.props) {
        if (e.id == p.id) {
            e = p;
            found = true;
            break;
        }
    }
    if (!found) s.props.push_back(p);
    return true;
}

bool delete_prop(std::string_view id) {
    Store& s = store();
    if (!s.loaded || s.registry.empty()) return false;
    auto bytes = eng::fs::read_file(s.registry);
    if (!bytes) return false;
    eng::json::Value root;
    if (!eng::json::parse(std::string_view(reinterpret_cast<const char*>(bytes->data()), bytes->size()), root) || !root.is_object()) return false;
    if (root.has("props") && root["props"].is_array()) {
        auto& list = root["props"].elements_mut();
        list.erase(std::remove_if(list.begin(), list.end(), [&](const eng::json::Value& e) { return e.is_object() && e["id"].str() == id; }), list.end());
    }
    if (!write_registry_file(s.registry, root)) return false;
    std::lock_guard lock(s.mutex);
    std::erase_if(s.props, [&](const Prop& e) { return e.id == id; });
    return true;
}

}  // namespace lsf::dev
