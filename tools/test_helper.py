#!/usr/bin/env python3
"""
Reproducible Linux benchmark helper for VIctory-Tux (Wayland / XWayland / headless gamescope).
Features: start/stop via systemd-run, screenshots (spectacle, gamescopectl, PipeWire),
virtual keyboard input (/dev/uinput and isolated X11 xdotool), and kernel NVRM/Xid checks.

Examples:
  ./tools/test_helper.py stop
  ./tools/test_helper.py start balanced --gamescope
  ./tools/test_helper.py status
  ./tools/test_helper.py screenshot /tmp/shot.png
  ./tools/test_helper.py input tour
  ./tools/test_helper.py check-gpu --since "5 minutes ago"
  ./tools/test_helper.py latest-log --parse
"""

import argparse
import fcntl
import glob
import json
import os
import re
import signal
import struct
import subprocess
import sys
import time
from typing import Dict, List, Optional


def _detect_base() -> str:
    env_base = os.environ.get("VICTORY_BASE_DIR")
    if env_base:
        return os.path.abspath(env_base)
    here = os.path.dirname(os.path.abspath(__file__))
    parent = os.path.dirname(here)
    if os.path.exists(os.path.join(parent, "linux", "play.sh")):
        return parent
    if os.path.exists(os.path.join(here, "linux", "play.sh")):
        return here
    return parent


BASE = _detect_base()
RT_DIR = os.path.abspath(
    os.environ.get(
        "VICTORY_RUNTIME_DIR",
        os.path.join(BASE, "runtime") if os.path.exists(os.path.join(BASE, "runtime")) else os.path.join(BASE, "mutant-runtime"),
    )
)
PROTON_DIR = os.path.abspath(os.environ.get("VICTORY_PROTON_DIR", os.path.join(BASE, "proton-cachyos-nightly")))
PLAY_SH = os.path.join(BASE, "linux", "play.sh")
LOGS_DIR = os.path.join(RT_DIR, "logs")
WINESERVER = os.path.join(PROTON_DIR, "files", "bin", "wineserver")
WINEPREFIX = os.path.join(RT_DIR, "pfx")
BENCH_PARSE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bench_parse.py")
UNIT_NAME = "victory-tux"

EV_SYN = 0x00
EV_KEY = 0x01
SYN_REPORT = 0
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_DEV_SETUP = 0x405C5503
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
BUS_USB = 0x03

KEYCODES: Dict[str, int] = {
    "esc": 1,
    "escape": 1,
    "backspace": 14,
    "tab": 15,
    "q": 16,
    "w": 17,
    "e": 18,
    "r": 19,
    "y": 21,
    "i": 23,
    "enter": 28,
    "return": 28,
    "a": 30,
    "s": 31,
    "d": 32,
    "f": 33,
    "g": 34,
    "h": 35,
    "j": 36,
    "k": 37,
    "l": 38,
    "z": 44,
    "x": 45,
    "c": 46,
    "space": 57,
    "up": 103,
    "left": 105,
    "right": 106,
    "down": 108,
}


class UInputKeyboard:
    """Minimal virtual keyboard using /dev/uinput."""

    def __init__(self, name: bytes = b"victory-bench-kbd"):
        self.fd: Optional[int] = None
        self.name = name

    def __enter__(self) -> "UInputKeyboard":
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_SYN)
        for code in set(KEYCODES.values()):
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, code)
        setup = struct.pack("<HHHH80sI", BUS_USB, 0x1234, 0x5678, 1, self.name[:79], 0)
        fcntl.ioctl(self.fd, UI_DEV_SETUP, setup)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        time.sleep(0.35)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self.fd is not None:
            try:
                fcntl.ioctl(self.fd, UI_DEV_DESTROY)
            except OSError:
                pass
            os.close(self.fd)
            self.fd = None

    def _emit(self, ev_type: int, code: int, value: int) -> None:
        assert self.fd is not None
        now = time.time()
        sec = int(now)
        usec = int((now - sec) * 1_000_000)
        os.write(self.fd, struct.pack("<qqHHi", sec, usec, ev_type, code, value))

    def key_down(self, key: str) -> None:
        self._emit(EV_KEY, KEYCODES[key.lower()], 1)
        self._emit(EV_SYN, SYN_REPORT, 0)

    def key_up(self, key: str) -> None:
        self._emit(EV_KEY, KEYCODES[key.lower()], 0)
        self._emit(EV_SYN, SYN_REPORT, 0)

    def hold(self, keys: List[str], duration: float) -> None:
        for k in keys:
            self.key_down(k)
        time.sleep(max(0.05, duration))
        for k in reversed(keys):
            self.key_up(k)
        time.sleep(0.08)

    def tap(self, key: str, hold_s: float = 0.12) -> None:
        self.hold([key], hold_s)


def run_cmd(cmd: List[str], check: bool = False, env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, check=check, env=env)


def check_cargo_busy() -> List[str]:
    p = run_cmd(["pgrep", "-af", "cargo|rustc"])
    return [l for l in p.stdout.splitlines() if l.strip() and "pgrep" not in l]


def kill_matching_procs(pattern: str, sig: int = signal.SIGTERM, exact_comm: bool = False) -> List[int]:
    my_pids = {os.getpid(), os.getppid()}
    cmd = ["pgrep", "-x" if exact_comm else "-f", pattern]
    p = run_cmd(cmd)
    killed: List[int] = []
    for tok in p.stdout.split():
        try:
            pid = int(tok)
        except ValueError:
            continue
        if pid in my_pids:
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmdline = f.read().replace(b"\x00", b" ").decode("utf-8", errors="ignore").lower()
        except OSError:
            continue
        if "test_helper.py" in cmdline:
            continue
        try:
            os.kill(pid, sig)
            killed.append(pid)
        except OSError:
            pass
    return killed


def cmd_stop(_args: argparse.Namespace) -> int:
    print("Stopping runtime (victory.exe + wineserver + gamescope + systemd unit)...")
    kill_matching_procs("victory.exe", signal.SIGTERM, exact_comm=False)
    env = os.environ.copy()
    env["WINEPREFIX"] = WINEPREFIX
    if os.path.exists(WINESERVER):
        run_cmd([WINESERVER, "-k"], env=env)
    kill_matching_procs("gamescope", signal.SIGTERM, exact_comm=True)
    kill_matching_procs("gamescope-wl", signal.SIGTERM, exact_comm=True)
    time.sleep(0.8)
    run_cmd(["systemctl", "--user", "stop", UNIT_NAME])
    run_cmd(["systemctl", "--user", "kill", "-s", "SIGKILL", UNIT_NAME])
    run_cmd(["systemctl", "--user", "reset-failed", UNIT_NAME])
    kill_matching_procs("victory.exe", signal.SIGKILL, exact_comm=False)
    kill_matching_procs("gamescope", signal.SIGKILL, exact_comm=True)
    kill_matching_procs("gamescope-wl", signal.SIGKILL, exact_comm=True)
    print("Stopped cleanly.")
    return 0


def cmd_start(args: argparse.Namespace, extra_play_args: Optional[List[str]] = None) -> int:
    if not args.allow_cargo:
        busy = check_cargo_busy()
        if busy:
            print("ERROR: cargo/rustc is running; FPS benchmark would be biased:", file=sys.stderr)
            for b in busy:
                print(" ", b, file=sys.stderr)
            return 2

    cmd_stop(args)

    systemd_cmd = [
        "systemd-run",
        "--user",
        f"--unit={UNIT_NAME}",
        "--collect",
        "--property=TimeoutStopSec=5",
        f"--working-directory={BASE}",
    ]
    for var in [
        "DISPLAY",
        "XAUTHORITY",
        "WAYLAND_DISPLAY",
        "XDG_RUNTIME_DIR",
        "XDG_SESSION_TYPE",
        "XDG_CURRENT_DESKTOP",
        "KDE_FULL_SESSION",
        "DBUS_SESSION_BUS_ADDRESS",
    ]:
        if var in os.environ:
            systemd_cmd.append(f"--setenv={var}={os.environ[var]}")
    for kv in args.env or []:
        if "=" not in kv:
            print(f"Invalid --env '{kv}', expected KEY=VAL", file=sys.stderr)
            return 1
        systemd_cmd.append(f"--setenv={kv}")

    systemd_cmd.append(PLAY_SH)
    systemd_cmd.append(args.preset)
    if extra_play_args:
        systemd_cmd.extend(extra_play_args)

    print("Launching:", " ".join(systemd_cmd))
    res = run_cmd(systemd_cmd)
    if res.returncode != 0:
        print(res.stdout)
        print(res.stderr, file=sys.stderr)
        return res.returncode
    print(res.stdout.strip() or f"Unit {UNIT_NAME}.service started.")
    time.sleep(1.5)
    latest = get_latest_log()
    if latest:
        print(f"Latest log: {latest}")
    return 0


def get_latest_log() -> Optional[str]:
    logs = sorted(glob.glob(os.path.join(LOGS_DIR, "run-*.log")), key=os.path.getmtime)
    return logs[-1] if logs else None


def cmd_status(_args: argparse.Namespace) -> int:
    st = run_cmd(["systemctl", "--user", "is-active", UNIT_NAME]).stdout.strip()
    print(f"Unit {UNIT_NAME}: {st}")
    pg = run_cmd(["pgrep", "-af", "victory.exe|gamescope"])
    for l in pg.stdout.splitlines():
        if "pgrep" not in l:
            print("  proc:", l)
    nv = run_cmd([
        "nvidia-smi",
        "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu,clocks.gr,power.draw",
        "--format=csv,noheader",
    ])
    if nv.returncode == 0:
        print("  GPU :", nv.stdout.strip())
    latest = get_latest_log()
    if latest:
        print(f"  Log : {latest} ({os.path.getsize(latest) / (1024*1024):.2f} MB)")
        tail_fps = run_cmd(["grep", "-E", "fps,.*draws/frame", latest])
        lines = tail_fps.stdout.splitlines()
        print(f"  FPS windows: {len(lines)}")
        for l in lines[-3:]:
            clean = re.sub(r"\x1b\[[0-9;]*[mK]", "", l)
            print("   ", clean[:190])
    return 0


def has_active_monitor() -> bool:
    p = run_cmd(["kscreen-doctor", "-o"])
    out = p.stdout or ""
    if "connected" in out and "enabled" in out:
        return True
    xr = run_cmd(["xrandr", "--current"])
    return " connected " in (xr.stdout or "")


def is_gamescope_running() -> bool:
    return (
        run_cmd(["pgrep", "-x", "gamescope"]).returncode == 0
        or run_cmd(["pgrep", "-x", "gamescope-wl"]).returncode == 0
    )


def find_gamescope_wayland_socket() -> Optional[str]:
    if not is_gamescope_running():
        return None
    rdir = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    for s in sorted(glob.glob(os.path.join(rdir, "gamescope-*"))):
        name = os.path.basename(s)
        if re.fullmatch(r"gamescope-\d+", name):
            return name
    return None


def find_gamescope_pipewire_node() -> Optional[str]:
    latest = get_latest_log()
    if latest:
        try:
            with open(latest, "r", errors="replace") as f:
                head = f.read(65536)
            m = re.search(r"pipewire: stream available on node ID:\s*(\d+)", head)
            if m:
                return m.group(1)
        except OSError:
            pass
    p = run_cmd(["pw-dump"])
    if p.returncode == 0 and p.stdout:
        try:
            for obj in json.loads(p.stdout):
                props = obj.get("info", {}).get("props", {})
                txt = f"{props.get('node.name', '')} {props.get('application.name', '')}".lower()
                if "gamescope" in txt and obj.get("id"):
                    return str(obj["id"])
        except Exception:
            pass
    return None


def find_gamescope_xdisplay() -> Optional[str]:
    latest = get_latest_log()
    if latest:
        try:
            with open(latest, "r", errors="replace") as f:
                head = f.read(65536)
            m = re.search(r"Starting Xwayland on (:\d+)", head)
            if m:
                return m.group(1)
        except OSError:
            pass
    return None


def is_gamescope_headless_running() -> bool:
    if not is_gamescope_running():
        return False
    p = run_cmd(["pgrep", "-af", "gamescope"])
    for l in p.stdout.splitlines():
        if "pgrep" in l or "test_helper.py" in l:
            continue
        if "--backend headless" in l or "--backend=headless" in l:
            return True
    return False


def cmd_display_status(_args: argparse.Namespace) -> int:
    mon = has_active_monitor()
    gs_sock = find_gamescope_wayland_socket()
    gs_headless = is_gamescope_headless_running()
    gs_pw = find_gamescope_pipewire_node() if gs_sock else None
    gs_xd = find_gamescope_xdisplay() if gs_sock else None
    print(f"Physical monitor: {'ACTIVE' if mon else 'OFF / NO OUTPUTS'}")
    print(f"Gamescope socket: {gs_sock or 'none'} | headless={gs_headless} | pipewire_node={gs_pw} | xdisplay={gs_xd}")
    return 0


def cmd_screenshot(args: argparse.Namespace) -> int:
    out = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out):
        try:
            os.remove(out)
        except OSError:
            pass

    mon = has_active_monitor()
    gs_sock = find_gamescope_wayland_socket()
    gs_headless = is_gamescope_headless_running()

    if gs_sock and (gs_headless or not mon or args.gamescope_direct):
        env = os.environ.copy()
        env["WAYLAND_DISPLAY"] = gs_sock
        env["GAMESCOPE_WAYLAND_DISPLAY"] = gs_sock
        res = run_cmd(["timeout", "6", "gamescopectl", "screenshot", out], env=env)
        deadline = time.time() + 3.5
        prev_size = -1
        while time.time() < deadline:
            if os.path.exists(out):
                sz = os.path.getsize(out)
                if sz >= 4096 and sz == prev_size:
                    print(f"Screenshot saved ({gs_sock}): {out} ({sz} bytes)")
                    return 0
                prev_size = sz
            time.sleep(0.15)
        if os.path.exists(out) and os.path.getsize(out) >= 4096:
            print(f"Screenshot saved ({gs_sock}): {out} ({os.path.getsize(out)} bytes)")
            return 0
        pw_node = find_gamescope_pipewire_node()
        if pw_node:
            run_cmd([
                "timeout", "10", "gst-launch-1.0", "-q",
                "pipewiresrc", f"path={pw_node}", "num-buffers=1",
                "!", "videoconvert", "!", "pngenc", "!", "filesink", f"location={out}",
            ])
            if os.path.exists(out) and os.path.getsize(out) >= 1024:
                print(f"Screenshot saved (PipeWire node {pw_node}): {out} ({os.path.getsize(out)} bytes)")
                return 0
        print("gamescopectl warning:", (res.stdout + " " + res.stderr).strip(), file=sys.stderr)

    use_active = args.active or (not mon)
    cmd = ["spectacle", "-a" if use_active else "-f", "-b", "-n", "-o", out]
    res = run_cmd(cmd)
    if res.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) < 1024:
        print("spectacle error:", res.stderr, file=sys.stderr)
        return 1
    print(f"Screenshot saved: {out} ({os.path.getsize(out)} bytes)")
    return 0


XDOTOOL_KEYMAP: Dict[str, str] = {
    "esc": "Escape",
    "escape": "Escape",
    "backspace": "BackSpace",
    "tab": "Tab",
    "enter": "Return",
    "return": "Return",
    "space": "space",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
}


class X11Keyboard:
    """Keyboard injection into gamescope's isolated XWayland display."""

    def __init__(self, display: str):
        self.env = os.environ.copy()
        self.env["DISPLAY"] = display

    def __enter__(self) -> "X11Keyboard":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        pass

    def _xkey(self, key: str) -> str:
        k = key.lower()
        return XDOTOOL_KEYMAP.get(k, k)

    def hold(self, keys: List[str], duration: float) -> None:
        xkeys = [self._xkey(k) for k in keys]
        for xk in xkeys:
            run_cmd(["xdotool", "keydown", xk], env=self.env)
        time.sleep(max(0.05, duration))
        for xk in reversed(xkeys):
            run_cmd(["xdotool", "keyup", xk], env=self.env)
        time.sleep(0.08)

    def tap(self, key: str, hold_s: float = 0.12) -> None:
        self.hold([key], hold_s)


def cmd_input(args: argparse.Namespace) -> int:
    gs_xd = find_gamescope_xdisplay() if is_gamescope_headless_running() else None
    if gs_xd and not args.force_uinput:
        ctx = X11Keyboard(gs_xd)
        backend_lbl = f"xdotool({gs_xd})"
    else:
        if not os.access("/dev/uinput", os.W_OK):
            print("No write permission for /dev/uinput.", file=sys.stderr)
            return 1
        ctx = UInputKeyboard()
        backend_lbl = "uinput"

    with ctx as kbd:
        action = args.action
        if action == "tap":
            kbd.tap(args.key, hold_s=args.duration or 0.12)
            print(f"{backend_lbl} tap: {args.key}")
        elif action == "hold":
            dur = args.duration or 1.5
            kbd.hold([args.key], dur)
            print(f"{backend_lbl} hold: {args.key} ({dur}s)")
        elif action == "tour":
            steps = [
                (["w"], 2.5, "forward"),
                (["l"], 1.5, "camera right"),
                (["w", "d"], 2.0, "forward-right"),
                (["j"], 3.0, "camera left"),
                (["w", "a"], 2.0, "forward-left"),
                (["l"], 1.5, "camera center"),
                (["s"], 1.5, "back"),
            ]
            print(f"Running 14s reproducible 3D tour ({backend_lbl})...")
            for keys, dur, desc in steps:
                print(f"  -> {desc} ({'+'.join(keys)} {dur}s)")
                kbd.hold(keys, dur)
            print("Tour finished.")
        elif action == "menu-enter":
            for _ in range(args.count):
                kbd.tap("enter", 0.15)
                time.sleep(args.pause)
            print(f"{backend_lbl} menu-enter: {args.count}x")
        else:
            print(f"Unknown action: {action}", file=sys.stderr)
            return 1
    return 0


def cmd_check_gpu(args: argparse.Namespace) -> int:
    p = run_cmd(["journalctl", "-k", "--since", args.since, "--no-pager"])
    bad = [l for l in p.stdout.splitlines() if re.search(r"NVRM|Xid", l, re.I)]
    if bad:
        print(f"NVRM/Xid events found ({len(bad)}):")
        for l in bad[-20:]:
            print("  !", l)
        return 1
    print(f"NVRM/Xid since '{args.since}': CLEAN (0 errors).")
    return 0


def cmd_latest_log(args: argparse.Namespace) -> int:
    latest = get_latest_log()
    if not latest:
        print("No logs found.", file=sys.stderr)
        return 1
    print(latest)
    if args.parse:
        os.execv(sys.executable, [sys.executable, BENCH_PARSE, latest])
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="VIctory-Tux automated Linux test helper")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stop", help="Stop victory.exe, gamescope and wineserver cleanly")

    p_start = sub.add_parser("start", help="Launch via systemd-run (extra flags forwarded to linux/play.sh)")
    p_start.add_argument("preset", nargs="?", default="balanced", help="linux/play.sh preset")
    p_start.add_argument("--env", action="append", help="Extra KEY=VAL env var (repeatable)")
    p_start.add_argument("--allow-cargo", action="store_true", help="Allow starting while cargo/rustc is running")

    sub.add_parser("status", help="Show process, GPU and recent FPS windows")
    sub.add_parser("display-status", help="Inspect physical display and headless gamescope status")

    p_shot = sub.add_parser("screenshot", help="Capture PNG screenshot")
    p_shot.add_argument("output", help="Output PNG path")
    p_shot.add_argument("--active", action="store_true", help="Capture active window (-a)")
    p_shot.add_argument("--gamescope-direct", action="store_true", help="Force gamescopectl/PipeWire capture")

    p_in = sub.add_parser("input", help="Simulate keyboard input")
    p_in.add_argument("action", choices=["tap", "hold", "tour", "menu-enter"])
    p_in.add_argument("key", nargs="?", default="enter")
    p_in.add_argument("duration", nargs="?", type=float, default=None)
    p_in.add_argument("--count", type=int, default=2)
    p_in.add_argument("--pause", type=float, default=1.5)
    p_in.add_argument("--force-uinput", action="store_true")

    p_gpu = sub.add_parser("check-gpu", help="Check journalctl -k for NVRM/Xid errors")
    p_gpu.add_argument("--since", default="5 minutes ago")

    p_log = sub.add_parser("latest-log", help="Print latest log path (and optionally parse)")
    p_log.add_argument("--parse", action="store_true")

    args, unknown = ap.parse_known_args()
    extra_play_args = [a for a in unknown if a != "--"]

    if args.cmd == "start":
        return cmd_start(args, extra_play_args=extra_play_args)
    if unknown:
        ap.error(f"Unknown arguments: {' '.join(unknown)}")

    handlers = {
        "stop": cmd_stop,
        "status": cmd_status,
        "display-status": cmd_display_status,
        "screenshot": cmd_screenshot,
        "input": cmd_input,
        "check-gpu": cmd_check_gpu,
        "latest-log": cmd_latest_log,
    }
    return handlers[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
