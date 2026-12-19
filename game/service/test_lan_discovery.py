#!/usr/bin/env python3
"""Headless test for Frontborne LAN discovery (Round 12): the UDP broadcast protocol in
Shared/Game/LanDiscovery.hpp, mirrored here byte for byte.

Run: python3 -m unittest test_lan_discovery   (from game/service)

It proves the packet format and a real loopback exchange: a browser broadcasts a query on UDP
27241, a mock server receives it, answers with its match details, and the browser parses it into
a server-list entry. The C++ side of the same format is tested by fork/online_selftest.cpp.
"""

import socket
import struct
import threading
import unittest

PORT = 27241
VERSION = 2
MAGIC_QUERY = b"FBLQ"
MAGIC_REPLY = b"FBLR"
MAX_REPLY = 256


def build_query(nonce):
    return MAGIC_QUERY + struct.pack(">HHQ", VERSION, 0, nonce & 0xFFFFFFFFFFFFFFFF)


def parse_query(data):
    if len(data) < 16 or data[:4] != MAGIC_QUERY:
        return None
    version, _reserved, nonce = struct.unpack(">HHQ", data[4:16])
    if version != VERSION:
        return None
    return nonce


def _put_str(text, limit):
    raw = str(text or "").encode("utf-8")[:limit]
    return bytes([len(raw)]) + raw


def build_reply(port, protocol, build, players, slots, locked, server_id, name, map_id, mode, state="", join_code=""):
    return (
        MAGIC_REPLY
        + struct.pack(">HHIIHHBQ", VERSION, port, protocol, build, players, slots, 1 if locked else 0, server_id)
        + _put_str(name, 48)
        + _put_str(map_id, 32)
        + _put_str(mode, 24)
        + _put_str(state, 12)
        + _put_str(join_code, 8)
    )


def _read_str(data, at, limit):
    if at >= len(data):
        raise ValueError("short string")
    length = data[at]
    at += 1
    if length > limit or at + length > len(data):
        raise ValueError("bad string length")
    return data[at:at + length].decode("utf-8", "replace"), at + length


def parse_reply(data):
    if len(data) < 32 or len(data) > MAX_REPLY or data[:4] != MAGIC_REPLY:
        return None
    version, port, protocol, build, players, slots, flags, server_id = struct.unpack(">HHIIHHBQ", data[4:29])
    if version != VERSION or port == 0:
        return None
    try:
        name, at = _read_str(data, 29, 48)
        map_id, at = _read_str(data, at, 32)
        mode, at = _read_str(data, at, 24)
        state, at = _read_str(data, at, 12)
        join_code, at = _read_str(data, at, 8)
    except ValueError:
        return None
    if at != len(data):
        return None
    return {
        "port": port, "protocol": protocol, "build": build, "players": players, "slots": slots,
        "locked": bool(flags & 1), "server_id": server_id, "name": name, "map": map_id, "mode": mode,
        "state": state, "join_code": join_code,
    }


class MockLanServer:
    """Stands in for a FrontborneServer.exe answering LAN queries on the discovery port."""

    def __init__(self, reply_args, host="127.0.0.1", port=0):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.reply_args = reply_args
        self.queries = 0
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.running:
            try:
                data, addr = self.sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break
            nonce = parse_query(data)
            if nonce is None:
                continue
            self.queries += 1
            reply = build_reply(*self.reply_args)
            self.sock.sendto(reply, addr)

    def close(self):
        self.running = False
        self.thread.join(timeout=2)
        self.sock.close()


class LanDiscoveryPacketTests(unittest.TestCase):
    def test_query_roundtrip_and_validation(self):
        q = build_query(0x1122334455667788)
        self.assertEqual(len(q), 16)
        self.assertEqual(parse_query(q), 0x1122334455667788)
        self.assertIsNone(parse_query(q[:15]))
        self.assertIsNone(parse_query(b"XXXX" + q[4:]))
        self.assertIsNone(parse_query(b"FBLQ" + struct.pack(">HHQ", VERSION - 1, 0, 1)))
        self.assertIsNone(parse_query(b"FBLR" + q[4:]))

    def test_reply_roundtrip_and_validation(self):
        raw = build_reply(27240, 28, 1001, 3, 8, True, 42, "Host's match", "killhouse", "TDM")
        self.assertLessEqual(len(raw), MAX_REPLY)
        rep = parse_reply(raw)
        self.assertIsNotNone(rep)
        self.assertEqual(rep["port"], 27240)
        self.assertEqual(rep["protocol"], 28)
        self.assertEqual(rep["build"], 1001)
        self.assertEqual(rep["players"], 3)
        self.assertEqual(rep["slots"], 8)
        self.assertTrue(rep["locked"])
        self.assertEqual(rep["server_id"], 42)
        self.assertEqual(rep["name"], "Host's match")
        self.assertEqual(rep["map"], "killhouse")
        self.assertEqual(rep["mode"], "TDM")
        self.assertEqual(rep["state"], "")
        self.assertEqual(rep["join_code"], "")
        # Round 14: the reply carries the room state (waiting/playing) and the host's join code.
        live = build_reply(27240, 33, 1, 3, 8, False, 42, "Host's match", "killhouse", "TDM", "playing", "ABC12")
        got = parse_reply(live)
        self.assertEqual(got["state"], "playing")
        self.assertEqual(got["join_code"], "ABC12")
        cut_code = parse_reply(build_reply(27240, 33, 1, 0, 8, False, 42, "H", "killhouse", "TDM", "waiting" + "x" * 40, "ABCDEFGH" + "x" * 20))
        self.assertEqual(len(cut_code["state"]), 12)
        self.assertEqual(len(cut_code["join_code"]), 8)
        # Never bigger than 256 bytes; long fields are cut to their limits.
        big = build_reply(27240, 28, 1, 0, 16, False, 1, "N" * 200, "M" * 200, "D" * 200)
        self.assertLessEqual(len(big), MAX_REPLY)
        cut = parse_reply(big)
        self.assertEqual(len(cut["name"]), 48)
        self.assertEqual(len(cut["map"]), 32)
        self.assertEqual(len(cut["mode"]), 24)
        # Broken packets are refused.
        self.assertIsNone(parse_reply(raw[:20]))
        self.assertIsNone(parse_reply(raw + b"\x00"))
        self.assertIsNone(parse_reply(b"FBLQ" + raw[4:]))
        self.assertIsNone(parse_reply(raw[:4] + struct.pack(">H", 9) + raw[6:]))
        self.assertIsNone(parse_reply(b"FBLR" + struct.pack(">HHIIHHBQ", 1, 0, 28, 1, 0, 8, 0, 1) + b"\x00\x00\x00"))
        self.assertIsNone(parse_reply(b"x" * (MAX_REPLY + 1)))


class LanDiscoverySocketTests(unittest.TestCase):
    def test_browser_finds_server_on_loopback(self):
        server = MockLanServer((27240, 33, 1001, 2, 8, False, 7, "Lan Host", "killhouse", "TDM", "waiting", "Q7K2M"))
        try:
            client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            client.bind(("127.0.0.1", 0))
            client.settimeout(2.0)
            found = {}
            for nonce in (1, 2):
                client.sendto(build_query(nonce), ("127.0.0.1", server.port))
                data, addr = client.recvfrom(512)
                rep = parse_reply(data)
                self.assertIsNotNone(rep, "a valid LAN reply is parsed")
                found[(addr[0], rep["port"])] = rep
            client.close()
            self.assertGreaterEqual(server.queries, 2)
            rep = found[("127.0.0.1", 27240)]
            self.assertEqual(rep["name"], "Lan Host")
            self.assertEqual(rep["server_id"], 7)
            self.assertEqual(rep["players"], 2)
            self.assertEqual(rep["map"], "killhouse")
            self.assertEqual(rep["mode"], "TDM")
            self.assertEqual(rep["state"], "waiting")
            self.assertEqual(rep["join_code"], "Q7K2M")
        finally:
            server.close()

    def test_server_ignores_foreign_datagrams(self):
        server = MockLanServer((27240, 28, 1001, 0, 4, True, 9, "Lan Host", "", ""))
        try:
            client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            client.bind(("127.0.0.1", 0))
            client.settimeout(0.4)
            client.sendto(b"GET / HTTP/1.1\r\n\r\n", ("127.0.0.1", server.port))
            client.sendto(build_query(5)[:10], ("127.0.0.1", server.port))
            with self.assertRaises(socket.timeout):
                client.recvfrom(512)
            client.close()
            self.assertEqual(server.queries, 0)
        finally:
            server.close()


if __name__ == "__main__":
    unittest.main()
