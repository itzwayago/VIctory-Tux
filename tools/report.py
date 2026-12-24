#!/usr/bin/env python3
"""Summarize VIctory-Tux frame times locally using only the Python standard library."""

import argparse
import csv
import json
import math
import sys
from collections import deque
from pathlib import Path


def summarize(path, last=120, skip=0):
    """Count full intervals in the window, including long frames."""
    if last < 1 or last > 3600 or skip < 0:
        raise ValueError("Use a 1 to 3600 second window and a nonnegative warmup")
    frames = deque()
    prev_id = 0
    prev_time = 0.0
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, []) != ["frame", "elapsed_ms", "frame_ms", "draws"]:
            raise ValueError("Expected a CSV recorded with --bench")
        for record in rows:
            if len(record) != 4:
                raise ValueError(f"Incomplete row {rows.line_num}")
            frame, elapsed, ms, draws = int(record[0]), float(record[1]), float(record[2]), int(record[3])
            if (not math.isfinite(elapsed) or not math.isfinite(ms) or ms <= 0 or draws < 0
                    or frame != prev_id + 1 or elapsed <= prev_time or abs(elapsed - prev_time - ms) > 0.003):
                raise ValueError(f"Invalid frame sequence at row {rows.line_num}")
            if prev_time >= skip * 1000:
                frames.append((prev_time, ms, draws))
            prev_id, prev_time = frame, elapsed
            while frames and frames[0][0] < elapsed - last * 1000:
                frames.popleft()
    if not frames:
        raise ValueError("No complete frames in the selected window")
    times = sorted(frame[1] for frame in frames)
    n = len(times)
    total = sum(times)
    slow = times[-math.ceil(n / 100):]
    return {
        "frames": n,
        "duration_s": round(total / 1000, 3),
        "avg_fps": round(1000 * n / total, 2),
        "low_1pct_fps": round(1000 * len(slow) / sum(slow), 2) if n >= 100 else None,
        "p95_ms": times[math.ceil(0.95 * n) - 1],
        "p99_ms": times[math.ceil(0.99 * n) - 1],
        "max_ms": times[-1],
        "over_50ms": sum(t > 50 for t in times),
        "over_100ms": sum(t > 100 for t in times),
        "zero_draw_frames": sum(row[2] == 0 for row in frames),
        "short_capture": total < last * 1000 - 100,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--last", type=int, default=120, help="Analyze the last N seconds of the capture")
    parser.add_argument("--skip", type=int, default=0, help="Skip the first N seconds")
    parser.add_argument("--baseline", type=Path, help="Compare with a second capture under the same conditions")
    parser.add_argument("--out", type=Path, help="Create a new JSON file without replacing an existing one")
    args = parser.parse_args()
    try:
        current = summarize(args.csv, args.last, args.skip)
        report = {"schema": "tux.frames.v1", "last_s": args.last, "skip_s": args.skip, "session": current}
        if args.baseline:
            previous = summarize(args.baseline, args.last, args.skip)
            report["baseline"] = previous
            if current["short_capture"] or previous["short_capture"] or not previous["avg_fps"]:
                raise ValueError("Both recordings must cover the full window. Reduce --last")
            report["avg_fps_delta_pct"] = round((current["avg_fps"] / previous["avg_fps"] - 1) * 100, 2)
        text = json.dumps(report, indent=2, allow_nan=False)
        if args.out:
            with args.out.open("x", encoding="utf-8") as dest:
                dest.write(text + "\n")
        print(text)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"Could not generate the report. {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
