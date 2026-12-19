// Online hosting (Round 12): one click starts this PC's dedicated server (FrontborneServer.exe) on
// the match port, registers the match with the Frontborne service so players using the same
// service address see it in the server list, and announces host IP and port for direct joins.
#pragma once

#include "Engine/Core/Types.hpp"

#include <filesystem>
#include <memory>
#include <string>

namespace lsf {

class Hosting {
public:
    struct Request {
        std::string service;              // service URL, e.g. http://127.0.0.1:8787/
        std::string token;                // sign-in token (owner of the hosted match)
        std::string name;                 // server name on the list
        std::string map;                  // map id (shown on the list, e.g. killhouse)
        std::string mode;                 // game type (shown on the list, e.g. TDM)
        eng::u16 port = 27240;             // UDP match port
        eng::u8 slots = 8;                 // player slots
        bool listed = true;                // public on the service list; false: friends-only (join code)
        std::filesystem::path exe_dir;    // folder of Frontborne.exe and FrontborneServer.exe
        std::filesystem::path data_dir;   // the client's game data folder
    };
    struct Info {
        bool active = false;
        eng::u64 server_id = 0;
        std::string name, map, mode, ip, service;
        std::string join_code;            // short code friends type on the Servers screen (Round 14)
        eng::u16 port = 27240;
        eng::u8 slots = 8;
        bool listed = true;               // shown on the public server list
        bool local_service = false;       // this game started the local service for the host
    };

    Hosting();
    ~Hosting();
    Hosting(const Hosting&) = delete;
    Hosting& operator=(const Hosting&) = delete;

    // Registers the match, starts the service when it is the local one and not running, writes the
    // server's folder and starts FrontborneServer.exe. False and `why` when it cannot.
    bool start(const Request& r, std::string* why);
    // Unlists the match and stops the server process.
    void stop();
    bool active() const;
    const Info& info() const { return info_; }
    // Windows: runs "FrontborneServer.exe --dir <hosted> --firewall" (UAC) to allow the server in.
    bool allow_firewall(std::string* why);
    // The first LAN IPv4 address of this PC (prefers 192.168.x.x, then 10.x, then 172.16-31.x),
    // or 127.0.0.1 when there is none.
    static std::string pick_lan_ip();

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
    Info info_;
};

}  // namespace lsf
