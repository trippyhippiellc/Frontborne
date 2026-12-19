// Headless self-test for Frontborne's LAN discovery packet format (Round 12,
// Shared/Game/LanDiscovery.hpp). Build and run on Linux:
//
//   g++ -std=c++23 -O1 -I<prepared tree>/Shared/Game game/fork/online_selftest.cpp -o /tmp/online_selftest && /tmp/online_selftest
//
// It checks the query and reply packets and, when built for Linux/macOS, one real UDP exchange on
// the loopback interface: a browser sends a query, a mock server answers, the browser parses it.
#include "LanDiscovery.hpp"

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#ifndef _WIN32
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>
#endif

namespace {

int g_fail = 0, g_pass = 0;

void check(bool ok, const char* what) {
    if (ok) {
        ++g_pass;
        std::printf("  ok    %s\n", what);
    } else {
        ++g_fail;
        std::printf("  FAIL  %s\n", what);
    }
}

void packet_tests() {
    using namespace lsf::lan;
    std::printf("packets\n");
    const std::vector<std::uint8_t> q = build_query(0x1122334455667788ull);
    check(q.size() == kQuerySize, "query is 16 bytes");
    Query parsed;
    check(parse_query(q.data(), q.size(), parsed) && parsed.nonce == 0x1122334455667788ull, "query round-trips");
    check(!parse_query(q.data(), q.size() - 1, parsed), "short query refused");
    std::vector<std::uint8_t> bad = q;
    bad[0] = 'X';
    check(!parse_query(bad.data(), bad.size(), parsed), "wrong query magic refused");
    bad = q;
    bad[4] = 0;
    bad[5] = 9;
    check(!parse_query(bad.data(), bad.size(), parsed), "wrong query version refused");

    Reply out;
    out.port = 27240;
    out.protocol = 28;
    out.build = 1001;
    out.players = 3;
    out.slots = 8;
    out.locked = true;
    out.server_id = 42;
    out.name = "Host's match";
    out.map = "killhouse";
    out.mode = "TDM";
    out.state = "playing";
    out.join_code = "ABC12";
    const std::vector<std::uint8_t> raw = build_reply(out);
    check(raw.size() <= kMaxReply, "reply fits in 256 bytes");
    Reply in;
    const bool ok = parse_reply(raw.data(), raw.size(), in);
    check(ok && in.port == 27240 && in.protocol == 28 && in.build == 1001 && in.players == 3 && in.slots == 8 && in.locked && in.server_id == 42 &&
              in.name == "Host's match" && in.map == "killhouse" && in.mode == "TDM" && in.state == "playing" && in.join_code == "ABC12",
          "reply round-trips");
    check(!parse_reply(raw.data(), 10, in), "truncated reply refused");
    std::vector<std::uint8_t> extra = raw;
    extra.push_back(0);
    check(!parse_reply(extra.data(), extra.size(), in), "trailing byte refused");
    std::vector<std::uint8_t> wrong = raw;
    wrong[0] = 'F';
    wrong[3] = 'Q';
    check(!parse_reply(wrong.data(), wrong.size(), in), "wrong reply magic refused");
    wrong = raw;
    wrong[5] = 9;
    check(!parse_reply(wrong.data(), wrong.size(), in), "wrong reply version refused");

    Reply big;
    big.port = 27240;
    big.name = std::string(200, 'N');
    big.map = std::string(200, 'M');
    big.mode = std::string(200, 'D');
    const std::vector<std::uint8_t> capped = build_reply(big);
    check(capped.size() <= kMaxReply, "long reply stays within 256 bytes");
    Reply cut;
    check(parse_reply(capped.data(), capped.size(), cut) && cut.name.size() == kNameMax && cut.map.size() == kMapMax && cut.mode.size() == kModeMax && cut.state.size() <= kStateMax && cut.join_code.size() <= kCodeMax, "long fields cut to limits");
}

#ifndef _WIN32
void socket_tests() {
    using namespace lsf::lan;
    std::printf("udp loopback\n");
    // The mock server: a UDP socket on an ephemeral loopback port.
    const int server = ::socket(AF_INET, SOCK_DGRAM, 0);
    sockaddr_in sa{};
    sa.sin_family = AF_INET;
    sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    sa.sin_port = 0;
    bool ok = server >= 0 && ::bind(server, reinterpret_cast<sockaddr*>(&sa), sizeof sa) == 0;
    socklen_t slen = sizeof sa;
    getsockname(server, reinterpret_cast<sockaddr*>(&sa), &slen);
    check(ok && sa.sin_port != 0, "mock server bound on loopback");

    const int client = ::socket(AF_INET, SOCK_DGRAM, 0);
    sockaddr_in ca{};
    ca.sin_family = AF_INET;
    ca.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    ca.sin_port = 0;
    ok = client >= 0 && ::bind(client, reinterpret_cast<sockaddr*>(&ca), sizeof ca) == 0;
    timeval tv{2, 0};
    setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(server, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    check(ok, "browser socket bound");

    const std::vector<std::uint8_t> q = build_query(0xA1B2C3D4E5F60718ull);
    check(::sendto(client, q.data(), q.size(), 0, reinterpret_cast<sockaddr*>(&sa), sizeof sa) == std::ptrdiff_t(q.size()), "browser sent query");
    std::uint8_t buf[512];
    sockaddr_in from{};
    socklen_t flen = sizeof from;
    const ssize_t n = ::recvfrom(server, buf, sizeof buf, 0, reinterpret_cast<sockaddr*>(&from), &flen);
    Query got;
    check(n == ssize_t(kQuerySize) && parse_query(buf, size_t(n < 0 ? 0 : n), got) && got.nonce == 0xA1B2C3D4E5F60718ull, "server parsed the query");

    // A foreign datagram is ignored before a valid query.
    const char junk[] = "GET / HTTP/1.1";
    ::sendto(client, junk, sizeof junk - 1, 0, reinterpret_cast<sockaddr*>(&sa), sizeof sa);
    Reply rep;
    rep.port = 27240;
    rep.protocol = 28;
    rep.build = 1001;
    rep.players = 2;
    rep.slots = 8;
    rep.locked = false;
    rep.server_id = 7;
    rep.name = "Lan Host";
    rep.map = "killhouse";
    rep.mode = "TDM";
    rep.state = "waiting";
    rep.join_code = "Q7K2M";
    const std::vector<std::uint8_t> answer = build_reply(rep);
    check(::sendto(server, answer.data(), answer.size(), 0, reinterpret_cast<sockaddr*>(&from), flen) == std::ptrdiff_t(answer.size()), "server sent reply");
    const ssize_t m = ::recvfrom(client, buf, sizeof buf, 0, nullptr, nullptr);
    Reply back;
    check(m > 0 && parse_reply(buf, size_t(m), back) && back.port == 27240 && back.name == "Lan Host" && back.server_id == 7 && back.players == 2 && back.map == "killhouse" &&
              back.mode == "TDM" && back.state == "waiting" && back.join_code == "Q7K2M",
          "browser parsed the reply");

    ::close(client);
    ::close(server);
}
#endif

}  // namespace

int main() {
    packet_tests();
#ifndef _WIN32
    socket_tests();
#else
    std::printf("udp loopback: skipped on Windows\n");
#endif
    std::printf("%d passed, %d failed\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
