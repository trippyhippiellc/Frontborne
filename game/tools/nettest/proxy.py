#!/usr/bin/env python3
"""UDP impairment proxy for the Frontborne network test matrix.

Sits between one protocol client and the dedicated server and adds real delay,
jitter, packet loss, duplication and extra reordering delay in both directions.
A small control port accepts "cut <seconds>" to drop all traffic for a while
(a temporary disconnect) and "stats" to read counters.

Standard library only. Linux/macOS.
"""
import argparse
import heapq
import random
import socket
import sys
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", type=int, required=True, help="port the client connects to")
    ap.add_argument("--target", type=int, required=True, help="server UDP port")
    ap.add_argument("--delay-ms", type=float, default=0.0, help="base one-way delay in ms")
    ap.add_argument("--jitter-ms", type=float, default=0.0, help="uniform jitter +-ms")
    ap.add_argument("--loss", type=float, default=0.0, help="drop chance 0..1 (each way)")
    ap.add_argument("--dup", type=float, default=0.0, help="duplicate chance 0..1")
    ap.add_argument("--reorder-ms", type=float, default=0.0, help="extra random delay in ms")
    ap.add_argument("--control", type=int, default=0, help="UDP control port (0: none)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--duration", type=float, default=0.0, help="exit after this many seconds (0: forever)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    front = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    front.bind(("127.0.0.1", args.listen))
    front.setblocking(False)
    up = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    up.bind(("127.0.0.1", 0))
    up.setblocking(False)
    target = ("127.0.0.1", args.target)
    ctrl = None
    if args.control:
        ctrl = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        ctrl.bind(("127.0.0.1", args.control))
        ctrl.setblocking(False)

    client = None
    queue = []  # (due, seq, direction, payload)
    seq = 0
    cut_until = 0.0
    started = time.monotonic()
    stats = {"fwd": 0, "back": 0, "dropped": 0, "dup": 0, "reordered": 0, "cut_dropped": 0, "sent": 0}
    last_stat = started

    def schedule(now, direction, payload):
        nonlocal seq
        delay = args.delay_ms / 1000.0
        if args.jitter_ms > 0:
            delay += rng.uniform(-args.jitter_ms, args.jitter_ms) / 1000.0
        if delay < 0:
            delay = 0.0
        extra = 0.0
        if args.reorder_ms > 0 and rng.random() < 0.35:
            extra = rng.uniform(0, args.reorder_ms) / 1000.0
            stats["reordered"] += 1
        due = now + delay + extra + 0.0005
        if due < cut_until:
            stats["cut_dropped"] += 1
            return
        for _ in range(2 if rng.random() < args.dup else 1):
            seq += 1
            heapq.heappush(queue, (due + (0.001 * (seq & 3)), seq, direction, payload))
            if _ == 1:
                stats["dup"] += 1

    def drain(now):
        while queue and queue[0][0] <= now:
            due, _, direction, payload = heapq.heappop(queue)
            if due < cut_until:
                stats["cut_dropped"] += 1
                continue
            try:
                if direction == 0 and client:
                    front.sendto(payload, client)
                elif direction == 1:
                    up.sendto(payload, target)
                stats["sent"] += 1
            except OSError:
                pass

    try:
        while True:
            now = time.monotonic()
            if args.duration and now - started >= args.duration:
                break
            wait = 0.002
            if queue:
                wait = max(0.0, min(wait, queue[0][0] - now))
            import select
            socks = [front, up] + ([ctrl] if ctrl else [])
            r, _, _ = select.select(socks, [], [], wait)
            now = time.monotonic()
            for s in r:
                if s is ctrl:
                    data, _ = ctrl.recvfrom(256)
                    text = data.decode("ascii", "replace").strip().split()
                    if text and text[0] == "cut":
                        secs = float(text[1]) if len(text) > 1 else 10.0
                        cut_until = now + secs
                        if not args.quiet:
                            print(f"proxy {args.listen}: cut for {secs}s", flush=True)
                    elif text and text[0] == "stats":
                        ctrl.sendto(repr(stats).encode(), _)
                    continue
                try:
                    data, src = s.recvfrom(4096)
                except OSError:
                    continue
                cut = now < cut_until
                if s is front:
                    client = src
                    stats["fwd"] += 1
                    if cut or rng.random() < args.loss:
                        stats["cut_dropped" if cut else "dropped"] += 1
                        continue
                    schedule(now, 1, data)
                else:
                    stats["back"] += 1
                    if cut or rng.random() < args.loss:
                        stats["cut_dropped" if cut else "dropped"] += 1
                        continue
                    if client:
                        schedule(now, 0, data)
            drain(now)
            if now - last_stat > 1.0:
                last_stat = now
                drain(now)
    except KeyboardInterrupt:
        pass
    finally:
        if not args.quiet:
            print(f"proxy {args.listen}: {stats}", flush=True)
        for s in (front, up, ctrl):
            if s:
                s.close()


if __name__ == "__main__":
    sys.exit(main())
