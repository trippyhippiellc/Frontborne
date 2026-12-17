// Frontborne — playable SDL3 + OpenGL 3.3 client.
// First-person view of the "Relay" blockout map. Connects to the authoritative server,
// predicts own movement, sends input and fire, renders the world + HUD.
#include "common/game.hpp"
#include "gl33.hpp"
#include "net_client.hpp"
#include "renderer.hpp"

#include <SDL3/SDL.h>

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>

using namespace fb;

namespace {

double now_s() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

Vec3 rgb255(int r, int g, int b) { return Vec3(r / 255.0f, g / 255.0f, b / 255.0f); }

const uint32_t kPlayerColors[] = {0xE0603A, 0x3AA6E0, 0x6FD36A, 0xC46FE0, 0xE0C83A, 0xE06F9E};

uint32_t player_color(uint32_t id) { return kPlayerColors[id % 6]; }

struct RemoteView {
    Vec3 prev_pos, cur_pos;
    double prev_t = 0, cur_t = 0;
    float yaw = 0;
    uint8_t health = 0, flags = 0;
    uint16_t score = 0;
    std::string name;
};

struct FeedLine {
    std::string text;
    double until = 0;
};

}  // namespace

int main(int argc, char** argv) {
    ClientConfig cfg;
    cfg.name = "Player";
    int win_w = 1280, win_h = 720;
    for (int i = 1; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--help") || !std::strcmp(argv[i], "-h")) {
            std::printf(
                "Frontborne client\n"
                "Usage: frontborne-client [--host H] [--port N] [--name NAME] [--width W] [--height H]\n"
                "  --host H      server address (default 127.0.0.1)\n"
                "  --port N      server UDP port (default 7777)\n"
                "  --name NAME   player name (default Player)\n"
                "  --width W     window width (default 1280)\n"
                "  --height H    window height (default 720)\n");
            return 0;
        } else if (!std::strcmp(argv[i], "--host") && i + 1 < argc) {
            cfg.host = argv[++i];
        } else if (!std::strcmp(argv[i], "--port") && i + 1 < argc) {
            cfg.port = uint16_t(std::atoi(argv[++i]));
        } else if (!std::strcmp(argv[i], "--name") && i + 1 < argc) {
            cfg.name = argv[++i];
        } else if (!std::strcmp(argv[i], "--width") && i + 1 < argc) {
            win_w = std::atoi(argv[++i]);
        } else if (!std::strcmp(argv[i], "--height") && i + 1 < argc) {
            win_h = std::atoi(argv[++i]);
        } else {
            std::printf("unknown argument: %s (try --help)\n", argv[i]);
            return 2;
        }
    }

    if (!SDL_Init(SDL_INIT_VIDEO)) {
        std::printf("[client] SDL_Init failed: %s\n", SDL_GetError());
        return 1;
    }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);

    SDL_Window* window = SDL_CreateWindow("Frontborne", win_w, win_h, SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE);
    if (!window) {
        std::printf("[client] SDL_CreateWindow failed: %s\n", SDL_GetError());
        SDL_Quit();
        return 1;
    }
    SDL_GLContext glctx = SDL_GL_CreateContext(window);
    if (!glctx) {
        std::printf("[client] OpenGL 3.3 context failed: %s\n", SDL_GetError());
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    SDL_GL_MakeCurrent(window, glctx);
    SDL_GL_SetSwapInterval(1);
    SDL_SetWindowRelativeMouseMode(window, true);

    std::string err;
    if (!fbgl::load_api(&err)) {
        std::printf("[client] %s\n", err.c_str());
        SDL_GL_DestroyContext(glctx);
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    Renderer renderer;
    if (!renderer.init(&err)) {
        std::printf("[client] renderer init failed: %s\n", err.c_str());
        SDL_GL_DestroyContext(glctx);
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    std::printf("[client] OpenGL: %s\n", renderer.gl_summary().c_str());

    NetClient client;
    if (!client.open(cfg, &err)) {
        std::printf("[client] %s\n", err.c_str());
        return 1;
    }
    std::printf("[client] connecting to %s:%u as '%s'\n", cfg.host.c_str(), unsigned(cfg.port), cfg.name.c_str());
    std::fflush(stdout);

    const MapDef& map = relay_map();
    const float kFovY = 65.0f;
    const float kMouseSens = 0.12f;

    // Input and own movement state.
    float yaw = 180.0f, pitch = 0.0f;
    uint32_t seq = 1;
    bool has_pred = false;
    MoveState pred;
    double next_fire = 0, muzzle_time = -1, hit_mark_time = -1, reload_sent = -1;
    uint32_t last_ammo_seen = kMagazine;
    std::map<uint32_t, RemoteView> remotes;
    std::map<uint32_t, std::string> names;
    std::vector<FeedLine> feed;
    double acc = 0.0;
    double prev_time = now_s();
    bool running = true;
    int frames = 0;
    double fps_time = prev_time;
    bool fired_this_press = false;

    while (running) {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_EVENT_QUIT) running = false;
            else if (ev.type == SDL_EVENT_KEY_DOWN) {
                if (ev.key.scancode == SDL_SCANCODE_ESCAPE) running = false;
                if (ev.key.scancode == SDL_SCANCODE_R && !ev.key.repeat && client.connected()) client.send_reload(now_s());
            } else if (ev.type == SDL_EVENT_MOUSE_MOTION) {
                if (SDL_GetWindowRelativeMouseMode(window)) {
                    yaw += float(ev.motion.xrel) * kMouseSens;
                    pitch = clampf(pitch - float(ev.motion.yrel) * kMouseSens, -89.0f, 89.0f);
                    if (yaw > 360.0f) yaw -= 360.0f;
                    if (yaw < -360.0f) yaw += 360.0f;
                }
            } else if (ev.type == SDL_EVENT_MOUSE_BUTTON_DOWN && ev.button.button == SDL_BUTTON_LEFT) {
                SDL_SetWindowRelativeMouseMode(window, true);
            }
        }

        const double now = now_s();
        client.update(now);

        // Events from the server.
        for (const Event& e : client.events) {
            if (e.kind == Ev_Hit && e.a == client.self_id()) hit_mark_time = now;
            if (e.kind == Ev_Kill) {
                auto name_of = [&](uint32_t id) {
                    if (id == client.self_id()) return cfg.name;
                    auto it = names.find(id);
                    return it != names.end() ? it->second : ("#" + std::to_string(id));
                };
                FeedLine l;
                l.text = name_of(e.a) + "  >  " + name_of(e.b) + (e.y == 1 ? "  [HEAD]" : "");
                l.until = now + 5.0;
                feed.push_back(l);
            }
            if (e.kind == Ev_Left && !e.name.empty()) {
                FeedLine l;
                l.text = e.name + " LEFT";
                l.until = now + 4.0;
                feed.push_back(l);
            }
        }
        client.events.clear();

        const bool connected = client.connected();
        const bool have_snap = client.has_snapshot;
        const Snapshot& s = client.snapshot;
        const bool alive = have_snap && (s.self_flags & kFlagAlive) != 0;
        const bool reloading = have_snap && (s.self_flags & kFlagReloading) != 0;

        // Reconcile own prediction with the authoritative server state.
        if (have_snap) {
            if (!alive) {
                pred.pos = s.self_pos;
                pred.vel = Vec3{};
                pred.on_ground = false;
                has_pred = true;
            } else if (!has_pred) {
                pred.pos = s.self_pos;
                pred.vel = s.self_vel;
                pred.on_ground = (s.self_flags & kFlagOnGround) != 0;
                has_pred = true;
            } else {
                const float e2 = length_sq(s.self_pos - pred.pos);
                if (e2 > 0.75f * 0.75f) {
                    pred.pos = s.self_pos;
                    pred.vel = s.self_vel;
                    pred.on_ground = (s.self_flags & kFlagOnGround) != 0;
                }
            }
        }

        // Remote player interpolation records.
        if (have_snap) {
            std::map<uint32_t, RemoteView> next;
            for (const PlayerSnap& p : s.players) {
                names[p.id] = p.name;
                RemoteView rv;
                auto it = remotes.find(p.id);
                if (it != remotes.end()) {
                    rv = it->second;
                    rv.prev_pos = rv.cur_pos;
                    rv.prev_t = rv.cur_t;
                } else {
                    rv.prev_pos = p.pos;
                    rv.prev_t = now;
                }
                rv.cur_pos = p.pos;
                rv.cur_t = now;
                rv.yaw = p.yaw;
                rv.health = p.health;
                rv.flags = p.flags;
                rv.score = p.score;
                rv.name = p.name;
                next[p.id] = rv;
            }
            remotes.swap(next);
        }

        // Fixed 60 Hz input + prediction steps.
        double frame_dt = now - prev_time;
        if (frame_dt > 0.1) frame_dt = 0.1;
        prev_time = now;
        acc += frame_dt;
        const SDL_MouseButtonFlags buttons = SDL_GetMouseState(nullptr, nullptr);
        const bool mouse_fire = (buttons & SDL_BUTTON_MASK(SDL_BUTTON_LEFT)) != 0;
        const bool* keys = SDL_GetKeyboardState(nullptr);

        MoveInput in;
        in.yaw = yaw;
        in.pitch = pitch;
        in.forward = int8_t((keys[SDL_SCANCODE_W] ? 1 : 0) - (keys[SDL_SCANCODE_S] ? 1 : 0));
        in.side = int8_t((keys[SDL_SCANCODE_D] ? 1 : 0) - (keys[SDL_SCANCODE_A] ? 1 : 0));
        in.buttons = uint16_t((keys[SDL_SCANCODE_SPACE] ? Btn_Jump : 0) | (keys[SDL_SCANCODE_LSHIFT] ? Btn_Walk : 0));

        while (acc >= kTickDt) {
            acc -= kTickDt;
            if (alive && has_pred) simulate_move(pred, in, map, kTickDt);
            if (connected) {
                InputMsg m;
                m.seq = seq++;
                m.buttons = in.buttons;
                m.yaw = in.yaw;
                m.pitch = in.pitch;
                m.forward = in.forward;
                m.side = in.side;
                client.send_input(m, now);
            }
        }

        // Firing: one shot per press or held at the weapon rate.
        (void)fired_this_press;
        if (mouse_fire && connected && alive && !reloading && now >= next_fire) {
            const bool has_ammo = !have_snap || s.ammo > 0;
            if (has_ammo) {
                client.send_fire(now, yaw, pitch);
                next_fire = now + kFireInterval;
                muzzle_time = now;
            } else if (now - reload_sent > 0.5) {
                client.send_reload(now);
                reload_sent = now;
            }
        }
        last_ammo_seen = have_snap ? s.ammo : 0;

        // ------------------------------------------------------------------
        // Render
        // ------------------------------------------------------------------
        int fbw = win_w, fbh = win_h;
        SDL_GetWindowSizeInPixels(window, &fbw, &fbh);
        if (fbw < 1) fbw = 1;
        if (fbh < 1) fbh = 1;
        const float aspect = float(fbw) / float(fbh);

        Vec3 eye{0.0f, kEyeHeight, 16.0f};
        if (has_pred) eye = eye_pos(pred.pos);

        renderer.begin_frame(fbw, fbh, eye, yaw, pitch, kFovY, 0x7d97b0);

        // Map.
        for (const MapBox& b : map.boxes) {
            const Vec3 center = (b.box.min + b.box.max) * 0.5f;
            const Vec3 half = (b.box.max - b.box.min) * 0.5f;
            renderer.draw_box(center, half, b.color);
        }

        // Other players, interpolated 80 ms in the past.
        const double rt = now - 0.08;
        for (const auto& kv : remotes) {
            const RemoteView& rv = kv.second;
            if (!(rv.flags & kFlagAlive)) continue;
            float t = 1.0f;
            if (rv.cur_t > rv.prev_t) t = clampf(float((rt - rv.prev_t) / (rv.cur_t - rv.prev_t)), 0.0f, 1.0f);
            const Vec3 p = lerp(rv.prev_pos, rv.cur_pos, t);
            const uint32_t col = player_color(kv.first);
            const Vec3 fwd = forward_from_angles(rv.yaw, 0.0f);
            const Vec3 right = right_from_yaw(rv.yaw);
            const Vec3 up{0, 1, 0};
            // legs, torso, head, shoulder stripe, gun
            Renderer& r = renderer;
            r.draw_box({p.x, p.y + 0.4f, p.z}, {0.2f, 0.4f, 0.17f}, 0x2b3038);
            r.draw_box_rgb({p.x, p.y + 1.1f, p.z}, {0.28f, 0.32f, 0.2f}, [&] {
                const float cr = float((col >> 16) & 0xFF) / 255.0f, cg = float((col >> 8) & 0xFF) / 255.0f,
                            cb = float(col & 0xFF) / 255.0f;
                return Vec3(cr, cg, cb);
            }());
            r.draw_box({p.x, p.y + 1.62f, p.z}, {0.17f, 0.17f, 0.17f}, 0x1d2a36);
            // bright shoulder stripe so players read at distance
            r.draw_box_rgb({p.x + fwd.x * 0.02f, p.y + 1.42f, p.z + fwd.z * 0.02f}, {0.3f, 0.05f, 0.21f},
                           rgb255(240, 240, 240));
            r.draw_oriented_box(p + fwd * 0.42f + up * 1.12f, right, up, fwd, {0.05f, 0.06f, 0.36f}, 0x22262b);
        }

        // First-person view model (own weapon) and muzzle flash.
        {
            const Vec3 f = forward_from_angles(yaw, pitch);
            const Vec3 r = right_from_yaw(yaw);
            const Vec3 u = cross(f, r);
            Renderer& rr = renderer;
            rr.draw_oriented_box(eye + f * 0.5f + r * 0.2f - u * 0.21f, r, u, f, {0.04f, 0.065f, 0.27f}, 0x30353c);
            rr.draw_oriented_box(eye + f * 0.84f + r * 0.2f - u * 0.18f, r, u, f, {0.02f, 0.022f, 0.2f}, 0x4d545d);
            rr.draw_oriented_box(eye + f * 0.4f + r * 0.2f - u * 0.31f, r, u, f, {0.028f, 0.085f, 0.045f}, 0x1e2126);
            rr.draw_oriented_box(eye + f * 0.32f + r * 0.2f - u * 0.26f, r, u, f, {0.035f, 0.05f, 0.09f}, 0x3b4048);
            if (now - muzzle_time < 0.05) {
                rr.draw_oriented_box(eye + f * 1.08f + r * 0.2f - u * 0.18f, r, u, f, {0.06f, 0.06f, 0.08f}, 0xffe08a);
            }
        }
        renderer.flush_world();

        // ------------------------------------------------------------------
        // HUD
        // ------------------------------------------------------------------
        const float cx = float(fbw) * 0.5f, cy = float(fbh) * 0.5f;
        const Vec3 white = rgb255(245, 247, 250);
        const Vec3 dark = rgb255(15, 18, 22);
        const Vec3 accent = rgb255(255, 196, 64);

        // Crosshair.
        const Vec3 cross_col = (now - hit_mark_time < 0.15) ? rgb255(255, 70, 70) : white;
        const float gap = 4.0f, len = 8.0f, th = 2.0f;
        renderer.hud_quad(cx - gap - len, cy - th * 0.5f, len, th, cross_col);
        renderer.hud_quad(cx + gap, cy - th * 0.5f, len, th, cross_col);
        renderer.hud_quad(cx - th * 0.5f, cy - gap - len, th, len, cross_col);
        renderer.hud_quad(cx - th * 0.5f, cy + gap, th, len, cross_col);

        if (!connected) {
            const std::string msg = "CONNECTING TO " + cfg.host + ":" + std::to_string(cfg.port);
            const float px = 4.0f;
            renderer.hud_text(cx - renderer.text_width(px, msg) * 0.5f, cy - 60.0f, px, msg, white);
            const std::string hint = "START FRONTBORNE-SERVER FIRST";
            renderer.hud_text(cx - renderer.text_width(2.0f, hint) * 0.5f, cy - 20.0f, 2.0f, hint, accent);
        } else if (have_snap) {
            // Health bar bottom-left.
            const float bx = 28.0f, by = float(fbh) - 52.0f, bw = 260.0f, bh = 18.0f;
            renderer.hud_quad(bx - 4.0f, by - 4.0f, bw + 8.0f, bh + 8.0f, dark);
            const float frac = clampf(float(s.health) / float(kMaxHealth), 0.0f, 1.0f);
            renderer.hud_quad(bx, by, bw * frac, bh, s.health > 50 ? rgb255(86, 200, 120) : (s.health > 25 ? accent : rgb255(220, 70, 70)));
            const std::string hp = "HP " + std::to_string(int(s.health));
            renderer.hud_text(bx + 6.0f, by - 28.0f, 3.0f, hp, white);

            // Ammo bottom-right.
            const std::string ammo = std::to_string(int(s.ammo)) + " / " + std::to_string(int(s.reserve));
            const float apx = 4.0f;
            renderer.hud_text(float(fbw) - renderer.text_width(apx, ammo) - 28.0f, float(fbh) - 76.0f, apx, ammo, s.ammo <= 5 ? accent : white);
            const std::string gun = "VK-7 CARBINE";
            renderer.hud_text(float(fbw) - renderer.text_width(2.0f, gun) - 28.0f, float(fbh) - 36.0f, 2.0f, gun, white);

            // Score top-right.
            const std::string score = "SCORE " + std::to_string(int(s.score));
            renderer.hud_text(float(fbw) - renderer.text_width(3.0f, score) - 28.0f, 24.0f, 3.0f, score, white);

            // Kill feed top-left.
            float fy = 24.0f;
            for (size_t i = feed.size(); i-- > 0;) {
                if (now > feed[i].until) { feed.erase(feed.begin() + long(i)); continue; }
            }
            for (const FeedLine& l : feed) {
                renderer.hud_quad(20.0f, fy - 4.0f, renderer.text_width(2.0f, l.text) + 16.0f, 26.0f, dark);
                renderer.hud_text(28.0f, fy, 2.0f, l.text, white);
                fy += 32.0f;
            }

            if (!alive) {
                const std::string dead = "ELIMINATED";
                renderer.hud_text(cx - renderer.text_width(5.0f, dead) * 0.5f, cy - 110.0f, 5.0f, dead, rgb255(255, 90, 90));
                char buf[64];
                std::snprintf(buf, sizeof(buf), "RESPAWN IN %.1f", double(s.respawn_in));
                renderer.hud_text(cx - renderer.text_width(3.0f, buf) * 0.5f, cy - 50.0f, 3.0f, buf, white);
            } else if (reloading) {
                const std::string rl = "RELOADING";
                renderer.hud_text(cx - renderer.text_width(2.0f, rl) * 0.5f, cy + 40.0f, 2.0f, rl, accent);
            }
        }

        const std::string hint = "WASD MOVE  SPACE JUMP  SHIFT WALK  LMB FIRE  R RELOAD  ESC QUIT";
        renderer.hud_text(cx - renderer.text_width(2.0f, hint) * 0.5f, float(fbh) - 26.0f, 2.0f, hint, rgb255(200, 208, 220));

        renderer.flush_hud();
        SDL_GL_SwapWindow(window);

        ++frames;
        if (now - fps_time >= 2.0) {
            char title[128];
            std::snprintf(title, sizeof(title), "Frontborne - %dx%d - %.0f FPS", fbw, fbh, double(frames) / (now - fps_time));
            SDL_SetWindowTitle(window, title);
            frames = 0;
            fps_time = now;
        }
        (void)aspect;
        (void)last_ammo_seen;
    }

    renderer.shutdown();
    SDL_GL_DestroyContext(glctx);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
