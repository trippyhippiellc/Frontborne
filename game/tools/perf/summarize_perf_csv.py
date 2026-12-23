#!/usr/bin/env python3
"""Summarize a Frontborne perf CSV log (FRONTBORNE_PERF_LOG, patches 2600-2602).

Usage:
  py -3 tools/perf/summarize_perf_csv.py perf.csv [--warmup 30] [--json]

The CSV has one row per second of app time:
  t_s,fps,avg_ms,p50_ms,p95_ms,p99_ms,low1_fps,cpu_ms,sim_ms,net_ms,loading_ms,mem_mb
fps and the percentiles are computed by the client over its last 2048 frames (about 14 s
at 144 fps). Rows with t_s below the first row's t_s + warmup are dropped.

Output: steady-state mean/min FPS, mean/min 1% low, mean and worst p99, section means and
peak working set. Only standard library. Exit 0 with rows, 1 with no usable rows.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

COLUMNS = ["t_s", "fps", "avg_ms", "p50_ms", "p95_ms", "p99_ms", "low1_fps",
           "cpu_ms", "sim_ms", "net_ms", "loading_ms", "mem_mb"]


def read_rows(path):
    rows = []
    with Path(path).open(encoding="utf-8", newline="") as f:
        header = f.readline().strip().split(",")
        if header != COLUMNS:
            raise SystemExit(f"ERROR: unexpected CSV header: {header}")
        for line in f:
            parts = line.strip().split(",")
            if len(parts) != len(COLUMNS):
                continue
            try:
                rows.append({k: float(v) for k, v in zip(COLUMNS, parts)})
            except ValueError:
                continue
    return rows


def summarize(rows, warmup):
    if not rows:
        raise SystemExit("ERROR: no rows in the CSV file.")
    start = rows[0]["t_s"] + max(0.0, warmup)
    steady = [r for r in rows if r["t_s"] >= start]
    if not steady:
        raise SystemExit("ERROR: no rows after the warmup time.")
    def col(name):
        return [r[name] for r in steady]
    out = {
        "rows_total": len(rows),
        "rows_steady": len(steady),
        "seconds_steady": round(steady[-1]["t_s"] - steady[0]["t_s"], 1),
        "fps_mean": round(statistics.mean(col("fps")), 1),
        "fps_min": round(min(col("fps")), 1),
        "fps_median": round(statistics.median(col("fps")), 1),
        "low1_fps_mean": round(statistics.mean(col("low1_fps")), 1),
        "low1_fps_min": round(min(col("low1_fps")), 1),
        "avg_ms_mean": round(statistics.mean(col("avg_ms")), 2),
        "p50_ms_mean": round(statistics.mean(col("p50_ms")), 2),
        "p95_ms_mean": round(statistics.mean(col("p95_ms")), 2),
        "p99_ms_mean": round(statistics.mean(col("p99_ms")), 2),
        "p99_ms_max": round(max(col("p99_ms")), 2),
        "cpu_ms_mean": round(statistics.mean(col("cpu_ms")), 2),
        "sim_ms_mean": round(statistics.mean(col("sim_ms")), 2),
        "net_ms_mean": round(statistics.mean(col("net_ms")), 2),
        "loading_ms_max": round(max(col("loading_ms")), 1),
        "mem_mb_max": round(max(col("mem_mb")), 1),
    }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--warmup", type=float, default=30.0, help="seconds to drop from the start")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    result = summarize(read_rows(args.csv), args.warmup)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for k, v in result.items():
            print(f"{k:16s} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
