#include "Game/Net/Hosting.hpp"

#include "Engine/Core/Crypto.hpp"
#include "Engine/Core/FileSystem.hpp"
#include "Engine/Core/Json.hpp"
#include "Engine/Core/Log.hpp"
#include "Engine/Core/Strings.hpp"
#include "Engine/Core/Time.hpp"
#include "Engine/Net/Https.hpp"
#include "Engine/Net/Socket.hpp"
#include "Game/LanDiscovery.hpp"
#include "Game/Protocol.hpp"
#include "Game/Rules.hpp"
#include "Game/Tvas.hpp"

#include <chrono>
#include <ctime>
#include <thread>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <shellapi.h>
#endif

namespace lsf {

namespace {

std::string trim_slash(std::string s) {
    while (!s.empty() && s.back() == '/') s.pop_back();
    return s;
}

u16 url_port(const std::string& service) {
    std::string_view a = service;
    if (a.starts_with("https://")) a.remove_prefix(8);
    else if (a.starts_with("http://")) a.remove_prefix(7);
    const size_t slash = a.find('/');
    if (slash != std::string_view::npos) a = a.substr(0, slash);
    const size_t colon = a.rfind(':');
    int port = 0;
    if (colon != std::string_view::npos && eng::str::parse_int(a.substr(colon + 1), port) && port > 0 && port <= 65535) return u16(port);
    return service.starts_with("https://") ? u16(443) : u16(8787);
}

eng::net::HttpResponse ask(const std::string& method, const std::string& url, const std::string& token, const eng::json::Value* body, double timeout) {
    eng::net::HttpRequest r;
    r.method = method;
    r.url = url;
    r.timeout = timeout;
    if (!token.empty()) r.headers.emplace_back("Authorization", "Bearer " + token);
    if (body) {
        r.headers.emplace_back("Content-Type", "application/json");
        r.body = body->dump();
    }
    return eng::net::http_request(r);
}

eng::net::HttpResponse ask_signed(const std::string& url, const std::string& body, const std::vector<std::pair<std::string, std::string>>& headers, double timeout) {
    eng::net::HttpRequest r;
    r.method = "POST";
    r.url = url;
    r.timeout = timeout;
    r.body = body;
    r.headers.emplace_back("Content-Type", "application/json");
    for (const auto& [k, v] : headers) r.headers.emplace_back(k, v);
    return eng::net::http_request(r);
}

bool service_up(const std::string& service, double timeout = 2.0) {
    const auto res = ask("GET", tvas::url(service, "/v1/status"), {}, nullptr, timeout);
    return res.ok();
}

std::string answer_text(const eng::net::HttpResponse& res) {
    eng::json::Value v;
    if (eng::json::parse(res.body, v) && v.is_object() && v.has("error")) return v["error"].str();
    if (!res.error.empty()) return "the service cannot be reached (" + res.error + ")";
    return eng::str::format("the service answered %d", res.status);
}

// The service script beside the game: game\service\frontborne_service.py (bin\..\service).
std::filesystem::path service_script(const std::filesystem::path& exe_dir) {
    for (const auto& rel : {"../service/frontborne_service.py", "service/frontborne_service.py", "../../service/frontborne_service.py"}) {
        std::error_code ec;
        const auto p = std::filesystem::weakly_canonical(exe_dir / rel, ec);
        if (!ec && std::filesystem::is_regular_file(p, ec)) return p;
    }
    return {};
}

// Starts the service on all interfaces (this PC's service is shared with the other players), hidden.
bool spawn_service(const std::filesystem::path& script, u16 port) {
#ifdef _WIN32
    const std::filesystem::path data = script.parent_path() / "data";
    std::wstring interpreter;
    wchar_t found[MAX_PATH * 2];
    if (SearchPathW(nullptr, L"py.exe", nullptr, DWORD(std::size(found)), found, nullptr) > 0 || SearchPathW(nullptr, L"python.exe", nullptr, DWORD(std::size(found)), found, nullptr) > 0)
        interpreter = found;
    if (interpreter.empty()) return false;
    std::wstring cmd = L"\"" + interpreter + L"\"";
    if (eng::str::lower(eng::str::narrow(interpreter)).find("py.exe") != std::string::npos) cmd += L" -3";
    cmd += L" \"" + script.wstring() + L"\" --host 0.0.0.0 --port " + std::to_wstring(unsigned(port)) + L" --data \"" + data.wstring() + L"\"";
    STARTUPINFOW si{sizeof(si)};
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};
    std::vector<wchar_t> line(cmd.begin(), cmd.end());
    line.push_back(0);
    if (!CreateProcessW(nullptr, line.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi)) return false;
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return true;
#else
    (void)script;
    (void)port;
    return false;
#endif
}

// True once the server answers the list query on its game port (127.0.0.1:port).
bool server_answers(u16 port, double seconds) {
    eng::net::UdpSocket sock;
    if (!sock.open(0, 0x7F000001u)) return false;
    const auto target = eng::net::Address{0x7F000001u, port};
    u64 nonce = 0;
    eng::crypto::random_bytes(std::span<u8>(reinterpret_cast<u8*>(&nonce), sizeof nonce));
    eng::ByteWriter w(proto::kAnswerSize);
    w.u32(proto::kQueryMagic);
    w.u64(nonce);
    std::vector<u8> q = w.take();
    q.resize(proto::kAnswerSize, 0);
    const double until = eng::time::now() + seconds;
    double next_send = 0;
    u8 buffer[512];
    while (eng::time::now() < until) {
        const double now = eng::time::now();
        if (now >= next_send) {
            sock.send(target, q.data(), q.size());
            next_send = now + 0.15;
        }
        eng::net::Address from;
        for (int n = sock.receive(from, buffer, sizeof buffer); n >= 0; n = sock.receive(from, buffer, sizeof buffer)) {
            if (size_t(n) < 26) continue;
            eng::ByteReader r(buffer, size_t(n));
            if (r.u32() != proto::kAnswerMagic) continue;
            if (r.u64() != nonce) continue;
            return true;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    return false;
}

std::string quote_cfg(const std::string& s) { return "\"" + s + "\""; }

}  // namespace

struct Hosting::Impl {
    u64 server_id = 0;
    tvas::ServerKey key{};
    std::string service, token, join_code;
    std::filesystem::path host_dir;
    std::filesystem::path exe_dir;
#ifdef _WIN32
    HANDLE process = nullptr;
    HANDLE job = nullptr;
#endif
};

Hosting::Hosting() : impl_(std::make_unique<Impl>()) {}
Hosting::~Hosting() { stop(); }

bool Hosting::active() const { return info_.active; }

std::string Hosting::pick_lan_ip() {
    const std::vector<u32> addrs = eng::net::local_addresses();
    u32 best = 0;
    int best_score = -1;
    for (u32 ip : addrs) {
        const u8 a = u8(ip >> 24), b = u8(ip >> 16);
        int score = 0;
        if (a == 192 && b == 168) score = 4;
        else if (a == 10) score = 3;
        else if (a == 172 && b >= 16 && b <= 31) score = 2;
        else if (eng::net::is_private(ip)) score = 1;
        if (score > best_score) best_score = score, best = ip;
    }
    if (!best) return "127.0.0.1";
    return eng::net::Address{best, 0}.ip_string();
}

bool Hosting::start(const Request& r, std::string* why) {
    auto fail = [&](std::string text) {
        if (why) *why = std::move(text);
        LOG_WARN("Hosting: %s", text.c_str());
        stop();
        return false;
    };
    stop();
    info_ = Info{};
    impl_->server_id = 0;
    const std::string service = trim_slash(r.service);
    if (service.empty()) return fail("No online service address is set.");
    if (r.token.empty()) return fail("Sign in to your Frontborne account first.");

    bool local_service = false;
    if (!service_up(service)) {
        // The default service on this PC is started on demand (all interfaces, so friends can use it).
        if (tvas::loopback(service)) {
            const std::filesystem::path script = service_script(r.exe_dir);
            if (!script.empty() && spawn_service(script, url_port(service))) {
                local_service = true;
                double until = eng::time::now() + 8.0;
                bool up = false;
                while (eng::time::now() < until) {
                    if (service_up(service, 1.0)) {
                        up = true;
                        break;
                    }
                    std::this_thread::sleep_for(std::chrono::milliseconds(150));
                }
                if (!up)
                    return fail("The local Frontborne service did not start. Start it by hand: py -3 service\\frontborne_service.py --host 0.0.0.0");
            }
        }
        if (!service_up(service))
            return fail("The Frontborne service is not running at " + service + ". Start it with py -3 service\\frontborne_service.py --host 0.0.0.0");
    }

    // Register the match with the service: it gives the server its id and lists it for every player
    // using the same service address.
    const std::string ip = pick_lan_ip();
    const tvas::ServerKey key = tvas::make_server_key();
    const std::string name = r.name.empty() ? std::string("Frontborne match") : r.name;
    const u16 port = r.port ? r.port : u16(kDefaultPort);
    // The service registers the match for this account and hands back the server id this PC's
    // FrontborneServer.exe heartbeats under (POST /v1/thispc, the same route This PC uses).
    eng::json::Value body = eng::json::Value::object();
    body["pubkey"] = eng::crypto::to_hex(key.pub);
    auto res = ask("POST", tvas::url(service, "/v1/thispc"), r.token, &body, 8.0);
    eng::json::Value reply;
    if (!eng::json::parse(res.body, reply) || !res.ok())
        return fail("The service refused to host the match: " + answer_text(res) + ".");
    const u64 sid = reply["server_id"].as_uint();
    if (!sid) return fail("The service did not give the match a server id.");
    impl_->server_id = sid;
    impl_->key = key;
    impl_->service = service;
    impl_->token = r.token;

    // Round 14: the service makes a short join code for the match. Friends type it on the
    // Servers screen; the service turns it into this match's address, port, map, mode, state and a
    // join ticket. A friends-only match is not listed, but its code still works.
    eng::json::Value code_body = eng::json::Value::object();
    code_body["server"] = sid;
    auto code_res = ask("POST", tvas::url(service, "/v1/joincode"), r.token, &code_body, 8.0);
    eng::json::Value code_reply;
    if (!eng::json::parse(code_res.body, code_reply) || !code_res.ok())
        return fail("The service refused to make a join code: " + answer_text(code_res) + ".");
    std::string join_code = code_reply["code"].str();
    if (join_code.empty()) return fail("The service did not give the match a join code.");
    impl_->join_code = join_code;

    // The server's own folder beside the game: server.cfg, server.key and its working files.
    std::error_code ec;
    const std::filesystem::path host_dir = r.exe_dir / "hosted";
    std::filesystem::create_directories(host_dir, ec);
    impl_->host_dir = host_dir;
    impl_->exe_dir = r.exe_dir;
    const std::string seed = tvas::server_key_text(key) + "\n";
    if (!eng::fs::write_file(host_dir / "server.key", seed.data(), seed.size())) return fail("Could not write hosted\\server.key.");
    const std::string cfg =
        "# Frontborne hosted match (written by the game: HOST on the Servers screen)\n"
        "server_id = " + std::to_string(sid) + "\n"
        "name = " + quote_cfg(name) + "\n"
        "motd = " + quote_cfg("Frontborne hosted match. Direct IP: " + ip + ":" + std::to_string(unsigned(port))) + "\n"
        "region = \n"
        "bind_address = \n"
        "port = " + std::to_string(unsigned(port)) + "\n"
        "public_address = " + ip + "\n"
        "public_port = \n"
        "max_players = " + std::to_string(unsigned(std::max<u8>(r.slots, 2))) + "\n"
        "reserved_slots = 0\n"
        "min_rank = 0\n"
        "max_rank = 74\n"
        "min_kd = 0\n"
        "password = \n"
        "listed = " + std::string(r.listed ? "yes" : "no") + "\n"
        "join_code = " + join_code + "\n"
        "client_data = " + quote_cfg(eng::str::narrow(r.data_dir.wstring())) + "\n"
        "upload_kbps = 4000\n"
        "max_downloaders = 4\n"
        "log_days = 14\n";
    if (!eng::fs::write_file(host_dir / "server.cfg", cfg.data(), cfg.size())) return fail("Could not write hosted\\server.cfg.");

#ifdef _WIN32
    const std::filesystem::path exe = r.exe_dir / "FrontborneServer.exe";
    if (!std::filesystem::is_regular_file(exe, ec)) return fail("FrontborneServer.exe was not found beside Frontborne.exe.");
    const std::wstring args = L"--dir \"" + host_dir.wstring() + L"\" --tvas \"" + eng::str::widen(service) + L"/\"";
    STARTUPINFOW si{sizeof(si)};
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};
    std::wstring cmd = L"\"" + exe.wstring() + L"\" " + args;
    std::vector<wchar_t> line(cmd.begin(), cmd.end());
    line.push_back(0);
    if (!CreateProcessW(nullptr, line.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, host_dir.wstring().c_str(), &si, &pi))
        return fail(eng::str::format("FrontborneServer.exe could not start (error %lu).", static_cast<unsigned long>(GetLastError())));
    impl_->process = pi.hProcess;
    CloseHandle(pi.hThread);
    // The server stops with the game: a job object that kills its process when the game closes it.
    impl_->job = CreateJobObjectW(nullptr, nullptr);
    if (impl_->job) {
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION info{};
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        SetInformationJobObject(impl_->job, JobObjectExtendedLimitInformation, &info, sizeof info);
        AssignProcessToJobObject(impl_->job, impl_->process);
    }
#else
    return fail("Hosting in the game needs Windows: run FrontborneServer.exe on its own here.");
#endif

    // Wait for the server to answer on its match port; a server that exits at once did not start
    // (port taken, game data missing: its log in hosted\\logs says why).
    bool up = false;
    const double until = eng::time::now() + 8.0;
    while (eng::time::now() < until) {
#ifdef _WIN32
        if (WaitForSingleObject(impl_->process, 0) == WAIT_OBJECT_0) break;
#endif
        if (server_answers(port, 0.4)) {
            up = true;
            break;
        }
    }
    if (!up) return fail("The hosted server did not start on UDP " + std::to_string(unsigned(port)) +
                         ". The port may be in use or the game data missing (see hosted\\logs).");

    info_.active = true;
    info_.server_id = sid;
    info_.name = name;
    info_.map = r.map;
    info_.mode = r.mode;
    info_.ip = ip;
    info_.port = port;
    info_.slots = r.slots;
    info_.join_code = join_code;
    info_.listed = r.listed;
    info_.service = service + "/";
    info_.local_service = local_service;
    LOG_INFO("Hosting: \"%s\" on %s:%u (server id %llu, join code %s, service %s%s)", name.c_str(), ip.c_str(), unsigned(port), (unsigned long long)sid, join_code.c_str(),
             info_.service.c_str(), local_service ? ", service started by the game" : "");
    return true;
}

void Hosting::stop() {
    if (impl_ && impl_->server_id && !impl_->service.empty() && impl_->token.size()) {
        // Retire the join code at once so it cannot reach a match that has stopped.
        eng::json::Value close_body = eng::json::Value::object();
        close_body["server"] = impl_->server_id;
        ask("POST", tvas::url(impl_->service, "/v1/joincode/close"), impl_->token, &close_body, 2.0);
    }
    if (impl_ && impl_->server_id && !impl_->service.empty() && impl_->key.valid) {
        // Unlist at once with the server's own signed heartbeat (the 90 s timeout is the fallback),
        // so the match leaves every player's list as soon as the host stops or closes the game.
        eng::json::Value body = eng::json::Value::object();
        body["name"] = info_.name.empty() ? std::string("Frontborne match") : info_.name;
        body["port"] = unsigned(info_.port);
        body["players"] = 0;
        body["slots"] = unsigned(info_.slots);
        body["listed"] = false;
        const std::string text = body.dump();
        const std::string path = "/v1/server/heartbeat";
        const auto headers = tvas::sign_request(impl_->server_id, impl_->key, "POST", path, text, u64(std::time(nullptr)));
        ask_signed(tvas::url(impl_->service, path), text, headers, 2.0);
    }
#ifdef _WIN32
    if (impl_ && impl_->process) {
        TerminateProcess(impl_->process, 0);
        CloseHandle(impl_->process);
        impl_->process = nullptr;
    }
    if (impl_ && impl_->job) {
        CloseHandle(impl_->job);
        impl_->job = nullptr;
    }
#endif
    if (impl_) impl_->server_id = 0, impl_->key = tvas::ServerKey{}, impl_->service.clear(), impl_->token.clear(), impl_->join_code.clear();
    info_.active = false;
}

bool Hosting::allow_firewall(std::string* why) {
#ifdef _WIN32
    if (impl_->exe_dir.empty()) {
        if (why) *why = "Start hosting first.";
        return false;
    }
    const std::filesystem::path exe = impl_->exe_dir / "FrontborneServer.exe";
    const std::wstring args = L"--dir \"" + impl_->host_dir.wstring() + L"\" --firewall";
    SHELLEXECUTEINFOW sei{sizeof(sei)};
    sei.fMask = SEE_MASK_NOCLOSEPROCESS;
    sei.lpVerb = L"runas";
    sei.lpFile = exe.wstring().c_str();
    sei.lpParameters = args.c_str();
    sei.lpDirectory = impl_->host_dir.wstring().c_str();
    sei.nShow = SW_HIDE;
    if (!ShellExecuteExW(&sei) || !sei.hProcess) {
        if (why) *why = "Windows did not allow the firewall rule (cancelled, or not an administrator).";
        return false;
    }
    WaitForSingleObject(sei.hProcess, 30000);
    DWORD code = 1;
    GetExitCodeProcess(sei.hProcess, &code);
    CloseHandle(sei.hProcess);
    if (code != 0) {
        if (why) *why = "The firewall rule was not added.";
        return false;
    }
    return true;
#else
    (void)why;
    return false;
#endif
}

}  // namespace lsf
