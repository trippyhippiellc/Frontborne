// Frontborne — dedicated server entry point.
#include "server.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

int main(int argc, char** argv) {
    fb::ServerConfig cfg;
    for (int i = 1; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--help") || !std::strcmp(argv[i], "-h")) {
            std::printf(
                "Frontborne server\n"
                "Usage: frontborne-server [--port N] [--max-players N]\n"
                "  --port N         UDP port to listen on (default 7777)\n"
                "  --max-players N  player limit, 1..8 (default 8)\n");
            return 0;
        } else if (!std::strcmp(argv[i], "--port") && i + 1 < argc) {
            cfg.port = uint16_t(std::atoi(argv[++i]));
        } else if (!std::strcmp(argv[i], "--max-players") && i + 1 < argc) {
            cfg.max_players = std::atoi(argv[++i]);
            if (cfg.max_players < 1) cfg.max_players = 1;
            if (cfg.max_players > fb::kMaxPlayers) cfg.max_players = fb::kMaxPlayers;
        } else {
            std::printf("unknown argument: %s (try --help)\n", argv[i]);
            return 2;
        }
    }

    fb::Server server;
    std::string err;
    if (!server.start(cfg, &err)) {
        std::printf("[server] failed to start: %s\n", err.c_str());
        return 1;
    }
    std::printf("[server] Frontborne server running. Press Ctrl+C to stop.\n");
    std::fflush(stdout);
    server.run();
    return 0;
}
