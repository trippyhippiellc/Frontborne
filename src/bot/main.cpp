// Frontborne — headless bot client. Joins a server, walks around and fires at other
// players on sight. Useful to test the server when only one PC is available.
#include "client/net_client.hpp"
#include "common/game.hpp"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>

using namespace fb;

namespace {
double now_s() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}
void sleep_until(double t) {
    using namespace std::chrono;
    std::this_thread::sleep_until(steady_clock::time_point(duration_cast<steady_clock::duration>(duration<double>(t))));
}
}  // namespace

int main(int argc, char** argv) {
    ClientConfig cfg;
    cfg.name = "Bot";
    int seconds = 0;  // 0 = run until Ctrl+C
    for (int i = 1; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--help") || !std::strcmp(argv[i], "-h")) {
            std::printf(
                "Frontborne headless bot\n"
                "Usage: frontborne-bot [--host H] [--port N] [--name NAME] [--seconds N]\n"
                "  --host H      server address (default 127.0.0.1)\n"
                "  --port N      server UDP port (default 7777)\n"
                "  --name NAME   player name (default Bot)\n"
                "  --seconds N   stop after N seconds (default 0 = forever)\n");
            return 0;
        } else if (!std::strcmp(argv[i], "--host") && i + 1 < argc) {
            cfg.host = argv[++i];
        } else if (!std::strcmp(argv[i], "--port") && i + 1 < argc) {
            cfg.port = uint16_t(std::atoi(argv[++i]));
        } else if (!std::strcmp(argv[i], "--name") && i + 1 < argc) {
            cfg.name = argv[++i];
        } else if (!std::strcmp(argv[i], "--seconds") && i + 1 < argc) {
            seconds = std::atoi(argv[++i]);
        } else {
            std::printf("unknown argument: %s (try --help)\n", argv[i]);
            return 2;
        }
    }

    NetClient client;
    std::string err;
    if (!client.open(cfg, &err)) {
        std::printf("[bot] %s\n", err.c_str());
        return 1;
    }
    std::printf("[bot] connecting to %s:%u as '%s'\n", cfg.host.c_str(), unsigned(cfg.port), cfg.name.c_str());
    std::fflush(stdout);

    const double start = now_s();
    double next = start;
    double next_move = start + 1.0;
    double next_fire = start + 2.0;
    double connect_warned = start;
    uint32_t seq = 1;
    MoveInput in;
    int8_t forward = 0, side = 0;

    for (;;) {
        const double now = now_s();
        if (seconds > 0 && now - start >= seconds) break;
        client.update(now);
        for (const Event& ev : client.events) {
            if (ev.kind == Ev_Kill) std::printf("[bot] kill: %u -> %u\n", ev.a, ev.b);
        }
        client.events.clear();
        if (!client.connected()) {
            if (now - connect_warned > 1.0) {
                std::printf("[bot] waiting for server...\n");
                std::fflush(stdout);
                connect_warned = now;
            }
            next += kTickDt;
            sleep_until(next);
            continue;
        }
        if (client.has_snapshot) {
            const Snapshot& s = client.snapshot;
            const bool alive = (s.self_flags & kFlagAlive) != 0;
            // Turn toward the first other player we see.
            for (const PlayerSnap& p : s.players) {
                if (!(p.flags & kFlagAlive)) continue;
                const float dx = p.pos.x - s.self_pos.x;
                const float dz = p.pos.z - s.self_pos.z;
                const float dist = std::sqrt(dx * dx + dz * dz);
                if (dist < 0.1f) continue;
                const float wanted = std::atan2(dx, dz) * kRadToDeg;
                float diff = wanted - in.yaw;
                while (diff > 180) diff -= 360;
                while (diff < -180) diff += 360;
                in.yaw += clampf(diff, -180.0f * kTickDt, 180.0f * kTickDt);
                const float eye_y = kEyeHeight;
                in.pitch = clampf(std::atan2((p.pos.y + 1.0f) - eye_y, dist) * kRadToDeg, -89.0f, 89.0f);
                if (std::fabs(diff) < 4.0f && alive && now >= next_fire) {
                    client.send_fire(now, in.yaw, in.pitch);
                    next_fire = now + kFireInterval;
                }
                break;
            }
            if (alive && now >= next_move) {
                // Walk forward for a second, pause, then strafe a little.
                static int phase = 0;
                phase = (phase + 1) % 4;
                forward = phase == 1 ? 1 : (phase == 2 ? 0 : (phase == 3 ? 1 : 0));
                side = phase == 3 ? 1 : 0;
                if (phase == 0) in.yaw += 90.0f;
                next_move = now + 1.0;
            }
            if (!alive) { forward = 0; side = 0; }
        }
        in.forward = forward;
        in.side = side;
        InputMsg m;
        m.seq = seq++;
        m.buttons = in.buttons;
        m.yaw = in.yaw;
        m.pitch = in.pitch;
        m.forward = in.forward;
        m.side = in.side;
        client.send_input(m, now);
        next += kTickDt;
        sleep_until(next);
    }
    return 0;
}
