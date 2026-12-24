#!/usr/bin/env python3
"""Compare VIctory-Tux CSV and LARP_FRAMETIMES captures locally using only the Python standard library."""

import argparse
import csv
import json
import math
import sys
from collections import deque
from itertools import chain
from pathlib import Path


def samples(stream, kind):
    """Yield the start, duration and draw count of each complete interval."""
    if kind == "larp-us":
        # RDNA writes integer microseconds and optional '# label' markers.
        # Labels can contain private text and never enter the report.
        elapsed_us = 0
        for line_no, text in enumerate(stream, 1):
            value = text.strip()
            if not value or value.startswith("#"):
                continue
            if len(value) > 20 or not value.isascii() or not value.isdecimal() or not int(value):
                raise ValueError(f"Expected a Tux CSV or positive LARP microseconds at line {line_no}")
            us = int(value)
            yield elapsed_us / 1000, us / 1000, None
            elapsed_us += us
        return
    prev_time = 0.0
    rows = csv.reader(stream, strict=True)
    next(rows)
    for frame, record in enumerate(rows, 1):
        try:
            number, elapsed, ms, draws = record
            number, elapsed, ms, draws = int(number), float(elapsed), float(ms), int(draws)
        except ValueError:
            raise ValueError(f"Invalid frame at row {rows.line_num}") from None
        if (not math.isfinite(elapsed) or not math.isfinite(ms) or ms <= 0 or draws < 0
                or number != frame or elapsed <= prev_time or abs(elapsed - prev_time - ms) > 0.003):
            raise ValueError(f"Invalid frame sequence at row {rows.line_num}")
        yield prev_time, ms, draws
        prev_time = elapsed


def summarize(path, last=120, skip=0):
    """Count full intervals in the window, including long frames."""
    if last < 1 or last > 3600 or skip < 0:
        raise ValueError("Use a 1 to 3600 second window and a nonnegative warmup")
    frames = deque()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        first = stream.readline()
        header = ["frame", "elapsed_ms", "frame_ms", "draws"]
        kind = "tux-csv" if next(csv.reader([first]), []) == header else "larp-us"
        for start, ms, draws in samples(chain([first], stream), kind):
            if start >= skip * 1000:
                frames.append((start, ms, draws))
            while frames and frames[0][0] < start + ms - last * 1000 - 0.003:
                frames.popleft()
    if not frames:
        raise ValueError("No complete frames in the selected window")
    times = sorted(frame[1] for frame in frames)
    n = len(times)
    total = sum(times)
    slow = times[-math.ceil(n / 100):]
    return {
        "format": kind,
        "frames": n,
        "duration_s": round(total / 1000, 3),
        "avg_fps": round(1000 * n / total, 2),
        "low_1pct_fps": round(1000 * len(slow) / sum(slow), 2) if n >= 100 else None,
        "p95_ms": times[math.ceil(0.95 * n) - 1],
        "p99_ms": times[math.ceil(0.99 * n) - 1],
        "max_ms": times[-1],
        "over_50ms": sum(t > 50 for t in times),
        "over_100ms": sum(t > 100 for t in times),
        "zero_draw_frames": sum(row[2] == 0 for row in frames) if kind == "tux-csv" else None,
        "short_capture": total < last * 1000 - 100,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="Tux CSV or LARP_FRAMETIMES in microseconds")
    parser.add_argument("--last", type=int, default=120, help="Analyze the last N seconds of the capture")
    parser.add_argument("--skip", type=int, default=0, help="Skip the first N seconds")
    parser.add_argument("--baseline", type=Path, help="Compare with a second capture under the same conditions")
    parser.add_argument("--out", type=Path, help="Create a new JSON file without replacing an existing one")
    args = parser.parse_args()
    try:
        current = summarize(args.capture, args.last, args.skip)
        report = {"schema": "tux.frames.v1", "last_s": args.last, "skip_s": args.skip, "session": current}
        if args.baseline:
            previous = summarize(args.baseline, args.last, args.skip)
            report["baseline"] = previous
            if current["short_capture"] or previous["short_capture"] or not previous["avg_fps"]:
                raise ValueError("Both recordings must cover the full window. Reduce --last")
            for key in ("avg_fps", "low_1pct_fps", "p99_ms"):
                if current[key] is not None and previous[key]:
                    report[key + "_delta_pct"] = round((current[key] / previous[key] - 1) * 100, 2)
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
