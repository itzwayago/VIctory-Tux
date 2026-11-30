#!/usr/bin/env python3
"""
VIctory-Tux runtime log parser and A/B benchmark comparator.

Usage:
  ./tools/bench_parse.py <logfile> [logfile2 ...]
  ./tools/bench_parse.py --json <logfile>
  ./tools/bench_parse.py --compare <baseline.log> <candidate.log>
  ./tools/bench_parse.py --table runtime/logs/*.log
  ./tools/bench_parse.py --min-draws 500 --steady-skip 2 <logfile>
"""

import argparse
import json
import math
import os
import re
import statistics
from datetime import datetime
from typing import Any, Dict, List, Optional

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mK]")
TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z)")

FRAME_RE = re.compile(
    r"(?P<fps>\d+(?:\.\d+)?) fps,\s*"
    r"(?P<ms>\d+(?:\.\d+)?) ms/frame\s*"
    r"\((?P<prep>\d+(?:\.\d+)?) preparing:\s*"
    r"copies (?P<copies_ms>\d+(?:\.\d+)?) ms (?P<copies_mb>\d+(?:\.\d+)?) MB,\s*"
    r"textures (?P<tex_ms>\d+(?:\.\d+)?) ms (?P<tex_mb>\d+(?:\.\d+)?) MB;\s*"
    r"(?P<gpu_ms>\d+(?:\.\d+)?) on the GPU;\s*"
    r"(?P<copyback_ms>\d+(?:\.\d+)?) copying back (?P<copyback_mb>\d+(?:\.\d+)?) MB\),\s*"
    r"(?P<draws>\d+) draws/frame,\s*"
    r"dropped (?P<dropped_pipe>\d+) (?:without a host pipeline|draws or dispatches) \((?P<being_made>\d+) being made\) and (?P<dropped_ind>\d+) indirect"
    r"(?:\s*\((?P<dropped_rt>\d+) of all these left out on purpose:[^)]*\))?;"
)

TEX_PICKED_RE = re.compile(
    r"textures picked by index:\s*(?P<uploaded>\d+) uploaded so far \((?P<uploaded_mb>\d+(?:\.\d+)?) MB\),\s*"
    r"(?P<waiting>\d+) waiting,\s*(?P<unmapped>\d+) passed over unmapped"
)

HEAP_BUF_RE = re.compile(
    r"heap buffers (?P<passes>\d+(?:\.\d+)?) passes (?P<ms>\d+(?:\.\d+)?) ms"
)

SETTLES_RE = re.compile(
    r"submissions sent ahead per frame:\s*(?P<subs>\d+(?:\.\d+)?) in (?P<settles>\d+(?:\.\d+)?) settles"
    r"(?:\s*\([^)]*\))?,\s*(?P<wait_ms>\d+(?:\.\d+)?) ms waiting for the card in them"
)
SETTLES_BY_RE = re.compile(
    r"of the waiting for the card in settles, per frame, by what settled:.*?title memory read (?P<read_ms>\d+(?:\.\d+)?)"
)
PORT_JOURNAL_RE = re.compile(
    r"renderer port 7 \(VICTORY_PORT_JOURNAL=1\) per frame:.*?the lane waited (?P<wait_ms>\d+(?:\.\d+)?) ms.*?"
    r"(?P<asked>\d+(?:\.\d+)?) rounds asked for at the title's submit,\s*(?P<early>\d+(?:\.\d+)?) preparings found theirs"
)

DESC_RE = re.compile(
    r"descriptor records the title copied into its heap as bytes.*?"
    r"per frame (?P<pages>\d+(?:\.\d+)?) changed heap pages,\s*(?P<slots>\d+) slots looked at,\s*"
    r"(?P<mirrored>\d+(?:\.\d+)?) whose record was new and was mirrored,.*?"
    r"(?P<total_ms>\d+(?:\.\d+)?) ms \((?P<waited_ms>\d+(?:\.\d+)?) ms waited for\);.*?"
    r"(?P<ask_ms>\d+(?:\.\d+)?) ms asking,\s*(?P<read_ms>\d+(?:\.\d+)?) reading and comparing,\s*(?P<make_ms>\d+(?:\.\d+)?) making"
)

RELAY_RE = re.compile(
    r"the relay per frame \(VICTORY_RELAY=(?P<mode>\d+)\):\s*"
    r"(?P<flights>\d+(?:\.\d+)?) flights landed in (?P<landings>\d+(?:\.\d+)?) landings.*?"
    r"waited (?P<idle_ms>\d+(?:\.\d+)?) ms for the card with nothing to land and (?P<fetch_ms>\d+(?:\.\d+)?) ms for fetches.*?"
    r"and was (?P<land_ms>\d+(?:\.\d+)?) ms landing in all"
)

CLOCK_RE = re.compile(
    r"the card's clock per frame: nothing of ours queued (?P<idle_ms>\d+(?:\.\d+)?) ms "
    r"\(the card about (?P<busy_pct>\d+(?:\.\d+)?)% busy by this count\)"
)

HOST_COPIES_RE = re.compile(
    r"host copies in the card's memory:\s*(?P<copies>\d+) copies (?P<copies_mb>\d+(?:\.\d+)?) MB.*?"
    r"per frame:\s*(?P<sent_mb>\d+(?:\.\d+)?) MB sent up in (?P<ranges>\d+) ranges,\s*"
    r"(?P<compared>\d+) pieces compared on the card,\s*(?P<fetched>\d+) of them fetched \((?P<fetched_mb>\d+(?:\.\d+)?) MB\)"
    r" with (?P<waits>\d+(?:\.\d+)?) more waits for the card \((?P<waits_ms>\d+(?:\.\d+)?) ms\)"
)

VRAM_INIT_RE = re.compile(
    r"video memory as the system counts it.*?the card's own: budget (?P<budget>\d+) MB, in use (?P<used>\d+) MB"
)
VRAM_REFUSED_RE = re.compile(
    r"no card copy for a title buffer.*?the card has (?P<used>\d+) MB in use of a budget of (?P<budget>\d+) MB.*?"
    r"the copies made hold (?P<copies_mb>\d+) MB of at most (?P<max_mb>\d+) MB;\s*(?P<turned_down>\d+) buffers turned down so far"
)
ADAPTER_RE = re.compile(
    r'host D3D12 adapter adapter="(?P<name>[^"]+)" vendor=(?P<vendor>0x[0-9a-f]+) device=(?P<device>0x[0-9a-f]+) vram_mb=(?P<vram>\d+)'
)
WAIT_RESIDENT_RE = re.compile(
    r"new card memory waited for until it is mapped.*?since the start:\s*(?P<times>\d+) times,\s*(?P<ms>\d+(?:\.\d+)?) ms, the longest (?P<max_ms>\d+(?:\.\d+)?) ms"
)
NO_ROOM_RE = re.compile(
    r"a texture already on the card is brought up to date although the card has no room for new ones so_far=(?P<so_far>\d+)"
)
RES_PATCH_RE = re.compile(
    r'resolution: patched site=\S+ what="(?P<what>[^"]+)" value="(?P<value>[^"]+)"'
)
PIPE_SAVE_RE = re.compile(
    r"host pipeline library saved bytes=(?P<bytes>\d+) early=(?P<early>\d+) made=(?P<made>\d+) loaded=(?P<loaded>\d+)"
)
TEX_QUEUE_DETAIL_RE = re.compile(
    r"textures picked by index, the queue:\s*(?P<slots>\d+) slots,\s*(?P<due>\d+) of them due"
)
TEX_FREE_BLOCKS_RE = re.compile(r"(?P<free_mb>\d+) MB of texture blocks free")
HASH_PASSES_RE = re.compile(
    r"our passes over copies in the card's memory per frame:\s*(?P<hash>\d+) hash passes over (?P<pieces>\d+) pieces.*?,\s*(?P<cmp>\d+) compare passes"
)
PORT_CBV_RE = re.compile(
    r"(?P<in_place>\d+(?:\.\d+)?) tables' constant buffers read by the card in place \((?P<kb>\d+(?:\.\d+)?) KB\)"
)
PORT_GUARD_RE = re.compile(
    r"renderer port 6 \(VICTORY_PORT_GUARD=1\) per frame:\s*faults opened under the shared lock (?P<faults>\d+(?:\.\d+)?)\s*"
    r"\((?P<wait_ms>\d+(?:\.\d+)?) ms waiting for it\)"
)
LAND_MERGE_RE = re.compile(
    r"landing per frame \(VICTORY_LAND=1,.*?merging what was fetched (?P<merge_ms>\d+(?:\.\d+)?) ms"
)
BARRIERS_RE = re.compile(
    r"barrier calls per frame \(VICTORY_JOIN_BARRIERS\):\s*(?P<asked>\d+(?:\.\d+)?) asked for,\s*(?P<made>\d+(?:\.\d+)?) made of them"
)
SECTION_VIEWS_RE = re.compile(r"section_views_seen=(?P<seen>true|false)")
NV_XID_RE = re.compile(r"\bNVRM\b|\bXid\s*\(PCI|\bXid[:\s]+\d+")
MEM_NOW_RE = re.compile(
    r"memory now: committed (?P<committed>\d+) MB, the card's own (?P<used>\d+) MB in use of a budget of (?P<budget>\d+) MB, "
    r"the PC's shared with the card (?P<shared>\d+) MB in use"
)
TEX_ROOM_RE = re.compile(
    r"the texture queue's room:\s*(?P<in_use>\d+) MB in use - (?P<free_mb>\d+) MB free in texture blocks .*?"
    r"against a line of (?P<line_mb>\d+) MB \((?P<pct>\d+(?:\.\d+)?) % of a budget of (?P<budget_mb>\d+) MB"
)
FITS_FREE_RE = re.compile(
    r"a texture is made in a free piece of the blocks although the card has no room for new ones so_far=(?P<so_far>\d+)"
)
HELD_BACK_RE = re.compile(r"(?P<held>\d+) held back for room")
DLSS_FRAME_RE = re.compile(
    r"DLSS per frame:\s*(?P<per_frame>\d+(?:\.\d+)?) upscalings by DLSS,\s*(?P<failed>\d+(?:\.\d+)?) failed.*?"
    r"\((?P<total>\d+) by DLSS so far\)"
)
FSR_FG_RE = re.compile(
    r"FSR 3 frame generation:\s*(?P<on>\d+) presents with it on[^,]*,\s*(?P<off>\d+) off,\s*(?P<failed>\d+) prepare dispatches failed"
)
UPSCALING_CFG_RE = re.compile(r"^\s*upscaling\s+(?P<desc>.+)$")
DISPLAY_RECT_RE = re.compile(r"display=\[(?P<w>\d+),\s*(?P<h>\d+)\]")
SCALE_PAREN_RE = re.compile(r"scale \((?P<scale>\d+(?:\.\d+)?)\)")
BACK_BUF_RECT_RE = re.compile(r"back_buffer=\[(?P<w>\d+),\s*(?P<h>\d+)\]")


def parse_ts(line: str) -> Optional[float]:
    m = TS_RE.match(line)
    if not m:
        return None
    try:
        dt = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
        return dt.timestamp()
    except ValueError:
        return None


def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] * (c - k) + s[c] * (k - f)


def mean_or_zero(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def parse_log(path: str, min_draws: int = 500, steady_skip: int = 2) -> Dict[str, Any]:
    frames: List[Dict[str, Any]] = []
    last_settles: Optional[Dict[str, float]] = None
    last_settle_read_ms: Optional[float] = None
    last_pj: Optional[Dict[str, float]] = None
    last_desc: Optional[Dict[str, float]] = None
    last_relay: Optional[Dict[str, float]] = None
    last_clock: Optional[Dict[str, float]] = None
    last_host_copies: Optional[Dict[str, float]] = None
    last_hash_passes: Optional[Dict[str, float]] = None
    last_pg: Optional[Dict[str, float]] = None
    last_land_merge_ms: Optional[float] = None
    last_barriers: Optional[Dict[str, float]] = None
    last_tex_due: Optional[int] = None

    meta: Dict[str, Any] = {
        "file": os.path.basename(path),
        "path": os.path.abspath(path),
        "adapter": None,
        "vram_mb": None,
        "output": None,
        "render_scale": None,
        "upscaler": None,
        "vram_budget_init_mb": None,
        "vram_budget_min_mb": None,
        "vram_used_peak_mb": 0,
        "vram_shared_peak_mb": 0,
        "card_copies_peak_mb": 0,
        "buffers_turned_down": 0,
        "wait_resident_times": 0,
        "wait_resident_total_ms": 0.0,
        "wait_resident_max_ms": 0.0,
        "no_room_reuploads": 0,
        "fits_free_textures": 0,
        "held_back_peak": 0,
        "held_back_last": None,
        "dlss_total": 0,
        "fg_presents_on_total": 0,
        "fg_prepare_failed_total": 0,
        "fg_active": False,
        "tex_blocks_free_peak_mb": 0,
        "tex_blocks_free_last_mb": 0,
        "port_cbv_in_place_last": None,
        "section_views_seen": None,
        "pipeline_saved": None,
        "titlewrite_last": None,
    }

    errors: Dict[str, int] = {
        "xid_or_nvrm": 0,
        "device_lost_or_dred": 0,
        "panic": 0,
        "unhandled_exc": 0,
        "vkd3d_wave_mismatch": 0,
        "vkd3d_err_other": 0,
        "victory_error": 0,
        "victory_warn": 0,
    }
    error_samples: List[str] = []

    first_ts: Optional[float] = None
    last_ts: Optional[float] = None
    gpu_prof_blocks: List[List[str]] = []
    cur_gpu_prof: Optional[List[str]] = None

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            line = ANSI_RE.sub("", raw_line).rstrip("\r\n")
            ts = parse_ts(line)
            if ts is not None:
                if first_ts is None:
                    first_ts = ts
                last_ts = ts

            if "host D3D12 adapter" in line:
                m = ADAPTER_RE.search(line)
                if m:
                    meta["adapter"] = m.group("name")
                    meta["vram_mb"] = int(m.group("vram"))
            elif "resolution: patched" in line:
                m = RES_PATCH_RE.search(line)
                if m:
                    what, val = m.group("what"), m.group("value")
                    if "output size" in what:
                        meta["output"] = val
                    elif "render scale" in what:
                        meta["render_scale"] = val
                    elif "upscaler" in what:
                        meta["upscaler"] = val
            elif "video memory as the system counts it" in line:
                m = VRAM_INIT_RE.search(line)
                if m:
                    b, u = int(m.group("budget")), int(m.group("used"))
                    if meta["vram_budget_init_mb"] is None:
                        meta["vram_budget_init_mb"] = b
                    meta["vram_budget_min_mb"] = b if meta["vram_budget_min_mb"] is None else min(meta["vram_budget_min_mb"], b)
                    meta["vram_used_peak_mb"] = max(meta["vram_used_peak_mb"], u)
            elif "memory now:" in line:
                m = MEM_NOW_RE.search(line)
                if m:
                    b, u, sh = int(m.group("budget")), int(m.group("used")), int(m.group("shared"))
                    if meta["vram_budget_init_mb"] is None:
                        meta["vram_budget_init_mb"] = b
                    meta["vram_budget_min_mb"] = b if meta["vram_budget_min_mb"] is None else min(meta["vram_budget_min_mb"], b)
                    meta["vram_used_peak_mb"] = max(meta["vram_used_peak_mb"], u)
                    meta["vram_shared_peak_mb"] = max(meta["vram_shared_peak_mb"], sh)
            elif "the texture queue's room:" in line:
                m = TEX_ROOM_RE.search(line)
                if m:
                    fmb = int(m.group("free_mb"))
                    bmb = int(m.group("budget_mb"))
                    umb = int(m.group("in_use"))
                    if meta["vram_budget_init_mb"] is None:
                        meta["vram_budget_init_mb"] = bmb
                    meta["vram_budget_min_mb"] = bmb if meta["vram_budget_min_mb"] is None else min(meta["vram_budget_min_mb"], bmb)
                    meta["vram_used_peak_mb"] = max(meta["vram_used_peak_mb"], umb)
                    meta["tex_blocks_free_peak_mb"] = max(meta["tex_blocks_free_peak_mb"], fmb)
                    meta["tex_blocks_free_last_mb"] = fmb
            elif "no card copy for a title buffer" in line:
                m = VRAM_REFUSED_RE.search(line)
                if m:
                    b, u = int(m.group("budget")), int(m.group("used"))
                    meta["vram_budget_min_mb"] = b if meta["vram_budget_min_mb"] is None else min(meta["vram_budget_min_mb"], b)
                    meta["vram_used_peak_mb"] = max(meta["vram_used_peak_mb"], u)
                    meta["buffers_turned_down"] = max(meta["buffers_turned_down"], int(m.group("turned_down")))
            elif "new card memory waited for until it is mapped" in line:
                m = WAIT_RESIDENT_RE.search(line)
                if m:
                    meta["wait_resident_times"] = max(meta["wait_resident_times"], int(m.group("times")))
                    meta["wait_resident_total_ms"] = max(meta["wait_resident_total_ms"], float(m.group("ms")))
                    meta["wait_resident_max_ms"] = max(meta["wait_resident_max_ms"], float(m.group("max_ms")))
            elif "a texture is made in a free piece of the blocks" in line:
                m = FITS_FREE_RE.search(line)
                if m:
                    meta["fits_free_textures"] = max(meta["fits_free_textures"], int(m.group("so_far")))
            elif "although the card has no room for new ones" in line:
                m = NO_ROOM_RE.search(line)
                if m:
                    meta["no_room_reuploads"] = max(meta["no_room_reuploads"], int(m.group("so_far")))
            elif "held back for room" in line:
                m = HELD_BACK_RE.search(line)
                if m:
                    hb = int(m.group("held"))
                    meta["held_back_peak"] = max(meta["held_back_peak"], hb)
                    meta["held_back_last"] = hb
            elif "DLSS per frame:" in line:
                m = DLSS_FRAME_RE.search(line)
                if m:
                    meta["dlss_total"] = max(meta["dlss_total"], int(m.group("total")))
            elif "FSR 3 frame generation:" in line:
                m = FSR_FG_RE.search(line)
                if m:
                    on = int(m.group("on"))
                    failed = int(m.group("failed"))
                    meta["fg_presents_on_total"] += on
                    meta["fg_prepare_failed_total"] += failed
                    if on > 0:
                        meta["fg_active"] = True
            elif meta["upscaler"] is None and UPSCALING_CFG_RE.match(line):
                m = UPSCALING_CFG_RE.match(line)
                if m:
                    desc = m.group("desc").strip()
                    meta["upscaler"] = desc
                    ms = SCALE_PAREN_RE.search(desc)
                    if ms and meta["render_scale"] is None:
                        meta["render_scale"] = ms.group("scale")
            elif meta["output"] is None and ("display=[" in line or "back_buffer=[" in line):
                m = DISPLAY_RECT_RE.search(line) or BACK_BUF_RECT_RE.search(line)
                if m:
                    meta["output"] = f"{m.group('w')}x{m.group('h')}"
            elif "MB of texture blocks free" in line:
                m = TEX_FREE_BLOCKS_RE.search(line)
                if m:
                    fmb = int(m.group("free_mb"))
                    meta["tex_blocks_free_peak_mb"] = max(meta["tex_blocks_free_peak_mb"], fmb)
                    meta["tex_blocks_free_last_mb"] = fmb
            elif "tables' constant buffers read by the card in place" in line:
                m = PORT_CBV_RE.search(line)
                if m:
                    meta["port_cbv_in_place_last"] = float(m.group("in_place"))
            elif "section_views_seen=" in line:
                m = SECTION_VIEWS_RE.search(line)
                if m:
                    meta["section_views_seen"] = (m.group("seen") == "true")
            elif "host pipeline library saved" in line:
                m = PIPE_SAVE_RE.search(line)
                if m:
                    meta["pipeline_saved"] = {k: int(v) for k, v in m.groupdict().items()}
            elif "submissions sent ahead per frame:" in line:
                m = SETTLES_RE.search(line)
                if m:
                    last_settles = {k: float(v) for k, v in m.groupdict().items()}
            elif "of the waiting for the card in settles, per frame, by what settled:" in line:
                m = SETTLES_BY_RE.search(line)
                if m:
                    last_settle_read_ms = float(m.group("read_ms"))
            elif "renderer port 7 (VICTORY_PORT_JOURNAL=1) per frame:" in line:
                m = PORT_JOURNAL_RE.search(line)
                if m:
                    last_pj = {k: float(v) for k, v in m.groupdict().items()}
            elif "renderer port 6 (VICTORY_PORT_GUARD=1) per frame:" in line:
                m = PORT_GUARD_RE.search(line)
                if m:
                    last_pg = {k: float(v) for k, v in m.groupdict().items()}
            elif "landing per frame (VICTORY_LAND=1," in line:
                m = LAND_MERGE_RE.search(line)
                if m:
                    last_land_merge_ms = float(m.group("merge_ms"))
            elif "barrier calls per frame (VICTORY_JOIN_BARRIERS):" in line:
                m = BARRIERS_RE.search(line)
                if m:
                    last_barriers = {k: float(v) for k, v in m.groupdict().items()}
            elif "the title's writes beside the guards, since the start:" in line:
                idx_tw = line.find("the title's writes beside the guards")
                meta["titlewrite_last"] = line[idx_tw:]
            elif "descriptor records the title copied into its heap as bytes" in line:
                m = DESC_RE.search(line)
                if m:
                    last_desc = {k: float(v) for k, v in m.groupdict().items()}
            elif "the relay per frame" in line:
                m = RELAY_RE.search(line)
                if m:
                    last_relay = {k: float(v) for k, v in m.groupdict().items()}
            elif "the card's clock per frame:" in line:
                m = CLOCK_RE.search(line)
                if m:
                    last_clock = {k: float(v) for k, v in m.groupdict().items()}
            elif "host copies in the card's memory:" in line:
                m = HOST_COPIES_RE.search(line)
                if m:
                    last_host_copies = {k: float(v) for k, v in m.groupdict().items()}
                    meta["card_copies_peak_mb"] = max(meta["card_copies_peak_mb"], int(float(m.group("copies_mb"))))
            elif "our passes over copies in the card's memory per frame:" in line:
                m = HASH_PASSES_RE.search(line)
                if m:
                    last_hash_passes = {k: float(v) for k, v in m.groupdict().items()}
            elif "textures picked by index, the queue:" in line:
                m = TEX_QUEUE_DETAIL_RE.search(line)
                if m:
                    last_tex_due = int(m.group("due"))
            elif "GPU profile:" in line:
                idx_gp = line.find("GPU profile:")
                msg = line[idx_gp:]
                if "total over" in msg:
                    cur_gpu_prof = [msg]
                    gpu_prof_blocks.append(cur_gpu_prof)
                elif cur_gpu_prof is not None and "ops/s" in msg:
                    cur_gpu_prof.append(msg)
            elif "fps," in line and "draws/frame" in line:
                m = FRAME_RE.search(line)
                if m:
                    row: Dict[str, Any] = {
                        "ts": ts,
                        "fps": float(m.group("fps")),
                        "ms": float(m.group("ms")),
                        "prep_ms": float(m.group("prep")),
                        "copies_ms": float(m.group("copies_ms")),
                        "copies_mb": float(m.group("copies_mb")),
                        "tex_ms": float(m.group("tex_ms")),
                        "tex_mb": float(m.group("tex_mb")),
                        "gpu_ms": float(m.group("gpu_ms")),
                        "copyback_ms": float(m.group("copyback_ms")),
                        "copyback_mb": float(m.group("copyback_mb")),
                        "draws": int(m.group("draws")),
                        "dropped_pipe": int(m.group("dropped_pipe")),
                        "being_made": int(m.group("being_made")),
                        "dropped_ind": int(m.group("dropped_ind")),
                    }
                    mt = TEX_PICKED_RE.search(line)
                    if mt:
                        row["tex_uploaded"] = int(mt.group("uploaded"))
                        row["tex_uploaded_mb"] = float(mt.group("uploaded_mb"))
                        row["tex_waiting"] = int(mt.group("waiting"))
                        row["tex_unmapped"] = int(mt.group("unmapped"))
                    mh = HEAP_BUF_RE.search(line)
                    if mh:
                        row["heap_buf_ms"] = float(mh.group("ms"))
                    if last_settles:
                        row["settles_wait_ms"] = last_settles["wait_ms"]
                        row["settles_count"] = last_settles["settles"]
                    if last_settle_read_ms is not None:
                        row["settle_read_ms"] = last_settle_read_ms
                    if last_pj:
                        row["pj_wait_ms"] = last_pj["wait_ms"]
                        row["pj_asked"] = last_pj["asked"]
                        row["pj_early"] = last_pj["early"]
                    if last_desc:
                        row["desc_ms"] = last_desc["total_ms"]
                        row["desc_ask_ms"] = last_desc["ask_ms"]
                        row["desc_read_ms"] = last_desc["read_ms"]
                        row["desc_make_ms"] = last_desc["make_ms"]
                    if last_relay:
                        row["relay_mode"] = int(last_relay["mode"])
                        row["relay_land_ms"] = last_relay["land_ms"]
                        row["relay_fetch_ms"] = last_relay["fetch_ms"]
                    if last_clock:
                        row["gpu_busy_pct"] = last_clock["busy_pct"]
                    if last_host_copies:
                        row["card_copies_mb"] = last_host_copies["copies_mb"]
                        row["card_waits_ms"] = last_host_copies["waits_ms"]
                    if last_hash_passes:
                        row["hash_passes"] = last_hash_passes["hash"]
                        row["cmp_passes"] = last_hash_passes["cmp"]
                    if last_pg:
                        row["pg_faults"] = last_pg["faults"]
                        row["pg_wait_ms"] = last_pg["wait_ms"]
                    if last_land_merge_ms is not None:
                        row["land_merge_ms"] = last_land_merge_ms
                    if last_barriers:
                        row["barriers_asked"] = last_barriers["asked"]
                        row["barriers_made"] = last_barriers["made"]
                    if last_tex_due is not None:
                        row["tex_due"] = last_tex_due
                    frames.append(row)

            low = line.lower()
            if "window xid:" not in low and NV_XID_RE.search(line):
                errors["xid_or_nvrm"] += 1
                if len(error_samples) < 8:
                    error_samples.append(line[:200])
            if (
                "device_lost" in low
                or "device lost" in low
                or "dxgi_error_device_removed" in low
                or "vr -4" in low
                or ("dred" in low and "error" in low)
            ):
                errors["device_lost_or_dred"] += 1
                if len(error_samples) < 8:
                    error_samples.append(line[:200])
            if "panicked at" in low or "rust_begin_unwind" in low:
                errors["panic"] += 1
                if len(error_samples) < 8:
                    error_samples.append(line[:200])
            if "unhandled exception" in low:
                errors["unhandled_exc"] += 1
                if len(error_samples) < 8:
                    error_samples.append(line[:200])
            if "err:vkd3d-proton:" in line:
                if "Required WaveSize range" in line:
                    errors["vkd3d_wave_mismatch"] += 1
                else:
                    errors["vkd3d_err_other"] += 1
                    if len(error_samples) < 8:
                        error_samples.append(line[:200])
            if " ERROR " in line:
                errors["victory_error"] += 1
                if len(error_samples) < 8:
                    error_samples.append(line[:200])
            elif " WARN " in line:
                errors["victory_warn"] += 1

    frames_3d = [f for f in frames if f["draws"] > min_draws]
    frames_gameplay = [f for f in frames if f["draws"] >= 2000]
    frames_menu = [f for f in frames if f["draws"] <= min_draws]
    frames_3d_steady = frames_3d[steady_skip:] if len(frames_3d) > steady_skip else frames_3d

    def summarize(bucket: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not bucket:
            return {"samples": 0}
        fps_vals = [x["fps"] for x in bucket]
        ms_vals = [x["ms"] for x in bucket]
        avg_ms = mean_or_zero(ms_vals)
        res = {
            "samples": len(bucket),
            "fps_avg": round(mean_or_zero(fps_vals), 2),
            "fps_from_avg_ms": round(1000.0 / avg_ms, 2) if avg_ms > 0 else 0.0,
            "fps_median": round(statistics.median(fps_vals), 2),
            "fps_p10": round(percentile(fps_vals, 10), 2),
            "fps_1pct_low": round(percentile(fps_vals, 1), 2),
            "fps_min": round(min(fps_vals), 2),
            "fps_max": round(max(fps_vals), 2),
            "ms_avg": round(avg_ms, 1),
            "ms_median": round(statistics.median(ms_vals), 1),
            "prep_ms": round(mean_or_zero([x["prep_ms"] for x in bucket]), 1),
            "copies_ms": round(mean_or_zero([x["copies_ms"] for x in bucket]), 1),
            "copies_mb": round(mean_or_zero([x["copies_mb"] for x in bucket]), 1),
            "tex_ms": round(mean_or_zero([x["tex_ms"] for x in bucket]), 1),
            "tex_mb": round(mean_or_zero([x["tex_mb"] for x in bucket]), 1),
            "gpu_ms": round(mean_or_zero([x["gpu_ms"] for x in bucket]), 1),
            "copyback_ms": round(mean_or_zero([x["copyback_ms"] for x in bucket]), 1),
            "copyback_mb": round(mean_or_zero([x["copyback_mb"] for x in bucket]), 1),
            "draws_avg": round(mean_or_zero([x["draws"] for x in bucket]), 0),
            "dropped_pipe_avg": round(mean_or_zero([x["dropped_pipe"] for x in bucket]), 1),
            "dropped_pipe_max": max(x["dropped_pipe"] for x in bucket),
            "dropped_pipe_last": bucket[-1]["dropped_pipe"],
            "dropped_ind_avg": round(mean_or_zero([x["dropped_ind"] for x in bucket]), 1),
        }
        for key, out_key in [
            ("settles_wait_ms", "settles_ms"),
            ("settle_read_ms", "settle_read_ms"),
            ("pj_asked", "pj_asked"),
            ("pj_early", "pj_early"),
            ("desc_ms", "desc_ms"),
            ("desc_ask_ms", "desc_ask_ms"),
            ("desc_read_ms", "desc_read_ms"),
            ("desc_make_ms", "desc_make_ms"),
            ("relay_land_ms", "relay_land_ms"),
            ("relay_fetch_ms", "relay_fetch_ms"),
            ("gpu_busy_pct", "gpu_busy_pct"),
            ("hash_passes", "hash_passes"),
            ("cmp_passes", "cmp_passes"),
            ("card_waits_ms", "card_waits_ms"),
            ("heap_buf_ms", "heap_buf_ms"),
            ("pg_faults", "pg_faults"),
            ("pg_wait_ms", "pg_wait_ms"),
            ("land_merge_ms", "land_merge_ms"),
            ("barriers_asked", "barriers_asked"),
            ("barriers_made", "barriers_made"),
        ]:
            vals = [x[key] for x in bucket if key in x]
            if vals:
                res[out_key] = round(mean_or_zero(vals), 1)
        return res

    tex_stats: Dict[str, Any] = {}
    tex_frames = [f for f in frames if "tex_waiting" in f]
    if tex_frames:
        peak_f = max(tex_frames, key=lambda x: x["tex_waiting"])
        peak_idx = tex_frames.index(peak_f)
        end_f = tex_frames[peak_idx:][-1]
        d3_tex = [f for f in frames_3d if "tex_waiting" in f]
        d3_peak = max(d3_tex, key=lambda x: x["tex_waiting"]) if d3_tex else peak_f
        d3_end = d3_tex[-1] if d3_tex else end_f

        drain_rate_per_sec = None
        drain_duration_s = None
        if d3_peak.get("ts") and d3_end.get("ts") and d3_end["ts"] > d3_peak["ts"]:
            drain_duration_s = round(d3_end["ts"] - d3_peak["ts"], 1)
            drain_rate_per_sec = round((d3_peak["tex_waiting"] - d3_end["tex_waiting"]) / drain_duration_s, 1)

        upload_rate_per_sec = None
        if len(d3_tex) >= 2 and d3_tex[0].get("ts") and d3_tex[-1].get("ts") and d3_tex[-1]["ts"] > d3_tex[0]["ts"]:
            dt_3d = d3_tex[-1]["ts"] - d3_tex[0]["ts"]
            upload_rate_per_sec = round((d3_tex[-1]["tex_uploaded"] - d3_tex[0]["tex_uploaded"]) / dt_3d, 1)

        tex_stats = {
            "peak_waiting": peak_f["tex_waiting"],
            "d3_peak_waiting": d3_peak["tex_waiting"],
            "d3_end_waiting": d3_end["tex_waiting"],
            "log_end_waiting": end_f["tex_waiting"],
            "d3_uploaded_end": d3_end["tex_uploaded"],
            "d3_uploaded_mb_end": d3_end["tex_uploaded_mb"],
            "d3_drain_duration_s": drain_duration_s,
            "d3_drain_slots_per_sec": drain_rate_per_sec,
            "d3_upload_slots_per_sec": upload_rate_per_sec,
            "unmapped_end": d3_end["tex_unmapped"],
        }

    duration_s = round(last_ts - first_ts, 1) if first_ts and last_ts else None
    d3_duration_s = None
    if len(frames_3d) >= 2 and frames_3d[0].get("ts") and frames_3d[-1].get("ts"):
        d3_duration_s = round(frames_3d[-1]["ts"] - frames_3d[0]["ts"], 1)

    return {
        "meta": meta,
        "duration_s": duration_s,
        "d3_duration_s": d3_duration_s,
        "min_draws_threshold": min_draws,
        "steady_skip": steady_skip,
        "all_3d": summarize(frames_3d),
        "steady_3d": summarize(frames_3d_steady),
        "gameplay_3d": summarize(frames_gameplay),
        "menu": summarize(frames_menu),
        "textures": tex_stats,
        "errors": errors,
        "error_samples": error_samples,
        "gpu_profile_last": gpu_prof_blocks[-1] if gpu_prof_blocks else [],
    }


def fmt(val: Any, suffix: str = "") -> str:
    if val is None:
        return "-"
    return f"{val}{suffix}"


def print_report(r: Dict[str, Any]) -> None:
    m = r["meta"]
    s3 = r["all_3d"]
    st = r["steady_3d"]
    gp = r["gameplay_3d"]
    mn = r["menu"]
    tx = r["textures"]
    er = r["errors"]

    print("===================================================================================")
    print(f"Log: {m['file']}  (duration: {fmt(r['duration_s'], 's')}, 3D: {fmt(r['d3_duration_s'], 's')})")
    print(f"GPU: {m['adapter']} ({m['vram_mb']} MB) | Output: {m['output']} | Scale: {m['render_scale']} | Upscaler: {m['upscaler']}")
    print("-----------------------------------------------------------------------------------")
    print(f"{'Metric':30s} | {'3D (>500)':>11s} | {'3D steady':>11s} | {'3D >=2000':>11s} | {'Menu/Load':>10s}")
    print("-----------------------------------------------------------------------------------")

    rows = [
        ("Samples (~5s windows)", "samples", ""),
        ("FPS avg (arith)", "fps_avg", ""),
        ("FPS avg (1000/ms)", "fps_from_avg_ms", ""),
        ("FPS median", "fps_median", ""),
        ("FPS p10", "fps_p10", ""),
        ("FPS 1% low", "fps_1pct_low", ""),
        ("FPS min / max", None, ""),
        ("Frame time avg / med (ms)", None, ""),
        ("  preparing (ms)", "prep_ms", ""),
        ("    copies (ms)", "copies_ms", ""),
        ("    copies (MB/frame)", "copies_mb", ""),
        ("    textures (ms)", "tex_ms", ""),
        ("    textures (MB/frame)", "tex_mb", ""),
        ("    desc heap sync (ms)", "desc_ms", ""),
        ("      desc asking (ms)", "desc_ask_ms", ""),
        ("      desc read+cmp (ms)", "desc_read_ms", ""),
        ("      desc making (ms)", "desc_make_ms", ""),
        ("  on the GPU (ms)", "gpu_ms", ""),
        ("  settles / GPU wait (ms)", "settles_ms", ""),
        ("    settle: title mem read", "settle_read_ms", ""),
        ("  PORT_JOURNAL asked/early", None, ""),
        ("  PORT_GUARD faults (wait ms)", None, ""),
        ("  JOIN_BARRIERS asked->made", None, ""),
        ("  copying back (ms)", "copyback_ms", ""),
        ("  copying back (MB/frame)", "copyback_mb", ""),
        ("  relay landing (ms)", "relay_land_ms", ""),
        ("    land merge fetched (ms)", "land_merge_ms", ""),
        ("  GPU busy (%)", "gpu_busy_pct", "%"),
        ("  GPU hash / cmp passes", None, ""),
        ("Draws / frame", "draws_avg", ""),
        ("Dropped no-pipeline (avg)", "dropped_pipe_avg", ""),
        ("Dropped no-pipeline (last)", "dropped_pipe_last", ""),
        ("Dropped indirect (avg)", "dropped_ind_avg", ""),
    ]

    for label, key, suf in rows:
        if label == "FPS min / max":
            vals = [f"{b.get('fps_min', '-')}/{b.get('fps_max', '-')}" if b.get("samples") else "-" for b in (s3, st, gp, mn)]
        elif label == "Frame time avg / med (ms)":
            vals = [f"{b.get('ms_avg', '-')}/{b.get('ms_median', '-')}" if b.get("samples") else "-" for b in (s3, st, gp, mn)]
        elif label == "  PORT_JOURNAL asked/early":
            vals = [f"{b['pj_asked']}/{b['pj_early']}" if b.get("samples") and "pj_asked" in b else "-" for b in (s3, st, gp, mn)]
        elif label == "  PORT_GUARD faults (wait ms)":
            vals = [f"{b['pg_faults']:.0f}({b['pg_wait_ms']}ms)" if b.get("samples") and "pg_faults" in b else "-" for b in (s3, st, gp, mn)]
        elif label == "  JOIN_BARRIERS asked->made":
            vals = [f"{b['barriers_asked']:.0f}->{b['barriers_made']:.0f}" if b.get("samples") and "barriers_asked" in b else "-" for b in (s3, st, gp, mn)]
        elif label == "  GPU hash / cmp passes":
            vals = [f"{b['hash_passes']:.0f}/{b['cmp_passes']:.0f}" if b.get("samples") and "hash_passes" in b else "-" for b in (s3, st, gp, mn)]
        else:
            vals = [fmt(b.get(key), suf) if b.get("samples") and key in b else "-" for b in (s3, st, gp, mn)]
        print(f"{label:30s} | {vals[0]:>11s} | {vals[1]:>11s} | {vals[2]:>11s} | {vals[3]:>10s}")

    print("----------------------------------------------------------------------")
    if tx:
        print(
            f"Textures: peak={tx['d3_peak_waiting']} (all={tx['peak_waiting']}) -> "
            f"3D_end={tx['d3_end_waiting']} (log_end={tx['log_end_waiting']}) | "
            f"uploaded={tx['d3_uploaded_end']} ({tx['d3_uploaded_mb_end']:.0f} MB)"
        )
        print(
            f"  Drain rate (3D): {fmt(tx['d3_drain_slots_per_sec'], ' slots/s')} "
            f"(over {fmt(tx['d3_drain_duration_s'], 's')}) | "
            f"Upload rate: {fmt(tx['d3_upload_slots_per_sec'], ' slots/s')} | "
            f"unmapped={tx['unmapped_end']}"
        )
    print(
        f"VRAM/Mem: budget init={fmt(m['vram_budget_init_mb'], ' MB')}, min={fmt(m['vram_budget_min_mb'], ' MB')}, "
        f"used peak={m['vram_used_peak_mb']} MB, shared peak={m['vram_shared_peak_mb']} MB | "
        f"card_copies peak={m['card_copies_peak_mb']} MB | buffers refused={m['buffers_turned_down']}"
    )
    print(
        f"Waits/Limits: WAIT_RESIDENT={m['wait_resident_times']}x / {m['wait_resident_total_ms']:.1f} ms "
        f"(max {m['wait_resident_max_ms']:.1f} ms) | no-room reuploads={m['no_room_reuploads']} | "
        f"fits_free={m['fits_free_textures']} | held_back(peak/last)={m['held_back_peak']}/{fmt(m['held_back_last'])} | "
        f"tex_blocks_free peak/last={m['tex_blocks_free_peak_mb']}/{m['tex_blocks_free_last_mb']} MB"
    )
    if m["dlss_total"] or m["fg_active"] or m["fg_presents_on_total"]:
        print(
            f"Upscale/FG: DLSS total={m['dlss_total']} | "
            f"FSR3 FG presents(on/failed)={m['fg_presents_on_total']}/{m['fg_prepare_failed_total']}"
        )
    if m["port_cbv_in_place_last"] is not None or m["section_views_seen"] is not None:
        print(
            f"Ports/CBV: section_views_seen={m['section_views_seen']} | "
            f"port_cbv_in_place={fmt(m['port_cbv_in_place_last'])} tables/frame"
        )
    if m["titlewrite_last"]:
        print(f"TitleWrite: {m['titlewrite_last']}")
    if m["pipeline_saved"]:
        ps = m["pipeline_saved"]
        print(f"Pipeline cache: saved={ps['bytes']} B (early={ps['early']}, made={ps['made']}, loaded={ps['loaded']})")
    print(
        f"Errors: Xid/NVRM={er['xid_or_nvrm']} | DeviceLost={er['device_lost_or_dred']} | "
        f"Panic={er['panic']} | Crash(Exc)={er['unhandled_exc']} | vkd3d_wave64={er['vkd3d_wave_mismatch']} | "
        f"vkd3d_err={er['vkd3d_err_other']} | ERR={er['victory_error']} | WARN={er['victory_warn']}"
    )
    if r.get("gpu_profile_last"):
        print("GPU Profile (last window, TOP-12):")
        for s in r["gpu_profile_last"][:13]:
            print(f"  {s}")
    if r["error_samples"]:
        print("Error samples:")
        for s in r["error_samples"][:5]:
            print(f"  ! {s}")
    print("======================================================================")


def print_compare(a: Dict[str, Any], b: Dict[str, Any]) -> None:
    print(f"\n=== A/B COMPARISON (steady 3D, draws > {a['min_draws_threshold']}) ===")
    print(f"A (Base): {a['meta']['file']}  [{a['meta']['output']} scale={a['meta']['render_scale']}]")
    print(f"B (Test): {b['meta']['file']}  [{b['meta']['output']} scale={b['meta']['render_scale']}]")
    print(f"{'Metric':28s} | {'Base (A)':>10s} | {'Test (B)':>10s} | {'Delta':>12s}")
    print("-" * 69)
    sa, sb = a["steady_3d"], b["steady_3d"]
    metrics = [
        ("FPS avg", "fps_avg", True),
        ("FPS median", "fps_median", True),
        ("FPS p10", "fps_p10", True),
        ("FPS 1% low", "fps_1pct_low", True),
        ("Frame ms avg", "ms_avg", False),
        ("preparing (ms)", "prep_ms", False),
        ("  copies (ms)", "copies_ms", False),
        ("  textures (ms)", "tex_ms", False),
        ("  desc sync (ms)", "desc_ms", False),
        ("  desc asking (ms)", "desc_ask_ms", False),
        ("on GPU (ms)", "gpu_ms", False),
        ("settles wait (ms)", "settles_ms", False),
        ("copying back (ms)", "copyback_ms", False),
        ("dropped pipe (avg)", "dropped_pipe_avg", False),
    ]
    for label, key, higher_better in metrics:
        va = sa.get(key)
        vb = sb.get(key)
        if va is None or vb is None:
            delta = "-"
        else:
            diff = vb - va
            pct = (diff / va * 100.0) if va != 0 else 0.0
            sign = "+" if diff >= 0 else ""
            good = (diff > 0) if higher_better else (diff < 0)
            mark = "OK" if good else ("==" if abs(diff) < 1e-6 else "REG")
            delta = f"{sign}{diff:.1f} ({sign}{pct:.0f}%) {mark}"
        print(f"{label:28s} | {str(va):>10s} | {str(vb):>10s} | {delta:>12s}")


def print_markdown_table(results: List[Dict[str, Any]]) -> None:
    print("| Log | Output / Scale | FPS avg / med / 1% (steady) | Frame ms (med) | prep (cop / desc:ask) | GPU/settle | WAIT_RES | fits_free / FG | Tex peak->end | Errors |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in results:
        m = r["meta"]
        g = r["steady_3d"] if r["steady_3d"].get("samples") else r["all_3d"]
        tx = r["textures"]
        er = r["errors"]
        fps_str = f"**{g.get('fps_avg','-')}** / {g.get('fps_median','-')} / {g.get('fps_1pct_low','-')}" if g.get("samples") else "-"
        prep_str = f"{g.get('prep_ms','-')} ({g.get('copies_ms','-')} / {g.get('desc_ms','-')}:{g.get('desc_ask_ms','-')})" if g.get("samples") else "-"
        wr = f"{m['wait_resident_total_ms']/1000.0:.1f}s ({m['wait_resident_times']}x)" if m["wait_resident_times"] else "0s"
        ff_fg = f"{m['fits_free_textures']} / {'on' if m['fg_active'] else 'off'}"
        tx_str = f"{tx.get('d3_peak_waiting','-')}->{tx.get('d3_end_waiting','-')}" if tx else "-"
        err_cnt = er["xid_or_nvrm"] + er["device_lost_or_dred"] + er["panic"] + er["unhandled_exc"]
        err_str = "0" if err_cnt == 0 else f"ERR={err_cnt}"
        print(
            f"| `{m['file']}` | {fmt(m['output'])} ({fmt(m['render_scale'])}) | {fps_str} | "
            f"{g.get('ms_median','-')} ms | {prep_str} | {g.get('settles_ms','-')} ms | "
            f"{wr} | {ff_fg} | {tx_str} | {err_str} |"
        )


def main() -> int:
    ap = argparse.ArgumentParser(description="VIctory-Tux log parser & A/B comparator")
    ap.add_argument("logs", nargs="+", help="Path to one or more .log files")
    ap.add_argument("--min-draws", type=int, default=500, help="draws/frame threshold for 3D frames (default: 500)")
    ap.add_argument("--steady-skip", type=int, default=2, help="Initial 3D windows (~5s each) to skip for steady metrics (default: 2)")
    ap.add_argument("--json", action="store_true", help="Output JSON")
    ap.add_argument("--compare", action="store_true", help="Compare two logs (Base vs Test)")
    ap.add_argument("--table", action="store_true", help="Print Markdown summary table across logs")
    args = ap.parse_args()

    results = [parse_log(p, min_draws=args.min_draws, steady_skip=args.steady_skip) for p in args.logs]

    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2, ensure_ascii=False))
        return 0

    if args.table:
        print_markdown_table(results)
        return 0

    for r in results:
        print_report(r)
    if args.compare and len(results) >= 2:
        print_compare(results[0], results[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
