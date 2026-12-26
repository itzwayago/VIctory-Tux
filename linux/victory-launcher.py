#!/usr/bin/env python3
"""Native Linux GUI launcher and configuration tool for VIctory-Tux.

Supports PySide6 (primary), PyQt6 (fallback), and tkinter (minimal fallback),
with persistent JSON settings and offscreen screenshot export for verification.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(os.environ.get("VICTORY_REPO_ROOT") or SCRIPT_DIR.parent).resolve()
INSTALL_SH = SCRIPT_DIR / "install.sh"
BUILD = (SCRIPT_DIR / "version.txt").read_text(encoding="utf-8").strip()
FETCH_UPSCALERS_SH = SCRIPT_DIR / "fetch-upscalers.sh"
BINDINGS_INI = REPO_ROOT / "bindings.ini"

PROFILES: List[Tuple[str, str, str, str]] = [
    ("balanced", "Balanced", "Series S · Quality", "Start here. No frame generation by default."),
    ("perf", "Performance", "Series S · Balanced", "Reduce render resolution on slower GPUs."),
    ("framegen", "Frame generation", "FSR 3 or DLSS", "Requires compatible SDKs. Compare base FPS separately."),
    ("1440p", "1440p", "Series X · 2560×1440", "Higher output resolution and memory use."),
    ("safe", "Diagnostics", "Conservative settings", "Start here after a crash or a black screen."),
]


@dataclasses.dataclass
class LauncherConfig:
    profile: str = "balanced"
    engine: str = "tux"  # tux | classic
    ray_tracing: bool = True  # Tux engine
    simple_loops: bool = False  # Tux engine
    game_dir: str = ""
    runtime_dir: str = ""
    upscaler: str = "auto"  # auto | dlss | fsr | pc-fsr | off
    frame_gen: str = "auto"  # auto | on | off
    fg_type: str = "auto"  # auto | fsr | dlss
    skip_probes: bool = False
    bench: bool = False
    gpu_detile: bool = False
    sharp_1440p: bool = False
    mnk: bool = True
    lighting: str = "auto"  # auto | on | off
    rt_shadows: bool = False
    sampled_evict: bool = False
    face_fix: bool = False
    mangohud: bool = False
    gamescope: bool = False
    console_open: bool = False
    proton_dir: str = ""
    gpu_profile: str = "auto"
    fps_cap: str = "auto"
    split_pacing: bool = False
    wine_reserved_pages: bool = False
    previous_shaders: bool = False
    keep_targets: bool = False
    gamemode: bool = True
    scale_mode: str = "auto"
    extra_args: str = ""


def detect_play_sh() -> Path:
    """Resolve launcher shell entrypoint (`VICTORY_PLAY_SH` override or repo play.sh)."""
    env_play = os.environ.get("VICTORY_PLAY_SH")
    if env_play and Path(env_play).expanduser().is_file():
        return Path(env_play).expanduser()
    return SCRIPT_DIR / "play.sh"


def default_runtime_dir() -> Path:
    env_rt = os.environ.get("VICTORY_RUNTIME_DIR")
    if env_rt:
        return Path(env_rt).expanduser()
    for cand in (
        REPO_ROOT / "runtime",
        REPO_ROOT / "mutant-runtime",
        REPO_ROOT.parent / "mutant-runtime",
    ):
        if cand.is_dir():
            return cand
    return REPO_ROOT / "runtime"


def default_game_dir() -> Path:
    env_game = os.environ.get("VICTORY_GAME_DIR")
    if env_game:
        return Path(env_game).expanduser()
    home = Path.home()
    for base in (home / "Games", home / "Downloads", REPO_ROOT.parent):
        if not base.is_dir():
            continue
        try:
            for child in sorted(base.iterdir()):
                if child.is_dir() and (child / "game_scarlett_master.exe").is_file():
                    return child
        except OSError:
            pass
    return home / "Games"


def config_path_for(runtime_dir: Path) -> Path:
    if runtime_dir.is_dir() or os.environ.get("VICTORY_RUNTIME_DIR"):
        return runtime_dir / "launcher-ui.json"
    cfg_dir = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "victory-tux"
    return cfg_dir / "launcher-ui.json"


def load_config(runtime_hint: Path) -> LauncherConfig:
    cfg = LauncherConfig(
        game_dir=str(default_game_dir()),
        runtime_dir=str(runtime_hint),
    )
    candidates = [
        config_path_for(runtime_hint),
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        / "victory-tux"
        / "launcher-ui.json",
    ]
    if os.environ.get("VICTORY_RUNTIME_DIR"):
        candidates = [runtime_hint / "launcher-ui.json"]
    for path in candidates:
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    continue
                for f in dataclasses.fields(LauncherConfig):
                    if f.name in raw and isinstance(raw[f.name], type(getattr(cfg, f.name))):
                        setattr(cfg, f.name, raw[f.name])
                if not cfg.runtime_dir:
                    cfg.runtime_dir = str(runtime_hint)
                if not cfg.game_dir:
                    cfg.game_dir = str(default_game_dir())
                if cfg.profile not in {p[0] for p in PROFILES}:
                    cfg.profile = "balanced"
                if "fps_cap" not in raw and raw.get("fps60") is True:
                    cfg.fps_cap = "60"
                if cfg.fg_type == "fsr3":
                    cfg.fg_type = "fsr"
                if cfg.engine not in ("tux", "classic"):
                    cfg.engine = "tux"
                for field, options in {
                    "frame_gen": ("on", "off", "auto"), "lighting": ("on", "off", "auto"),
                    "fg_type": ("dlss", "fsr", "auto"),
                    "upscaler": ("fsr", "pc-fsr", "dlss", "off", "auto"),
                    "gpu_profile": ("amd", "generic", "auto", "nvidia-8gb", "nvidia-12gb", "nvidia-16gb"),
                    "fps_cap": ("auto", "off", "30", "40", "45", "50", "60", "72", "90", "120"),
                    "scale_mode": ("auto", "quality", "balanced", "performance", "ultraperformance"),
                }.items():
                    if getattr(cfg, field) not in options:
                        setattr(cfg, field, "auto")
                return cfg
            except (OSError, ValueError):
                pass
    return cfg


def save_config(cfg: LauncherConfig, settings_root: Optional[Path] = None) -> bool:
    rt = Path(cfg.runtime_dir).expanduser() if cfg.runtime_dir else default_runtime_dir()
    path = config_path_for(settings_root or rt)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
            tmp.write(json.dumps(dataclasses.asdict(cfg), indent=2) + "\n")
        os.replace(tmp.name, path)
        return True
    except OSError:
        if "tmp" in locals():
            try:
                Path(tmp.name).unlink(missing_ok=True)
            except OSError:
                pass
        return False


def find_proton_info() -> Tuple[Optional[str], Optional[str]]:
    from proton_runner import discover
    root = discover(Path(os.environ.get("VICTORY_BASE_DIR") or REPO_ROOT),
                    os.environ.get("VICTORY_PROTON_DIR") or "auto")
    return (root.name, str(root)) if root else (None, None)


def find_proton() -> Optional[str]:
    return find_proton_info()[0]


def detect_system_info() -> Dict[str, str]:
    info: Dict[str, str] = {
        "gpu": "Unknown GPU",
        "vram": "—",
        "bar1": "—",
        "cpu_ram": f"{os.cpu_count() or '?'} threads",
        "proton": find_proton() or "Not found",
    }

    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                text=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            ).strip()
            if out:
                parts = [p.strip() for p in out.splitlines()[0].split(",")]
                info["gpu"] = parts[0]
                if len(parts) > 1:
                    info["vram"] = parts[1]
            q_out = subprocess.check_output(
                ["nvidia-smi", "-q", "-d", "MEMORY"],
                text=True,
                timeout=3,
                stderr=subprocess.DEVNULL,
            )
            m = re.search(r"BAR1 Memory Usage.*?Total\s*:\s*([^\n]+)", q_out, re.S)
            if m:
                info["bar1"] = m.group(1).strip()
        except (OSError, subprocess.SubprocessError):
            pass

    if info["gpu"] == "Unknown GPU":
        sizes = []
        for vendor in Path("/sys/class/drm").glob("card[0-9]*/device/vendor"):
            try:
                if vendor.read_text().strip().lower() == "0x1002":
                    sizes.append(int(vendor.with_name("mem_info_vram_total").read_text()) // 1048576)
            except (OSError, ValueError):
                continue
        if sizes:
            info["gpu"] = "AMD Radeon"
            info["vram"] = f"{max(sizes)} MiB"

    try:
        meminfo = Path("/proc/meminfo").read_text(encoding="utf-8")
        m = re.search(r"MemTotal:\s*(\d+)\s*kB", meminfo)
        if m:
            gb = round(int(m.group(1)) / (1024 * 1024))
            info["cpu_ram"] = f"{os.cpu_count() or '?'} threads · {gb} GB RAM"
    except OSError:
        pass

    return info


def engine_exe(cfg: LauncherConfig) -> str:
    return "victory.exe" if cfg.engine == "classic" else "victory-tux.exe"


def inspect_runtime(runtime_dir: Path, game_dir: Path, exe: str = "victory-tux.exe") -> Dict[str, Tuple[bool, str]]:
    bin_dir = runtime_dir / "bin"
    pfx_sys32 = runtime_dir / "pfx/drive_c/windows/system32"
    has_exe = (bin_dir / exe).is_file()
    has_game = (game_dir / "game_scarlett_master.exe").is_file()
    has_fsr = (bin_dir / "ffx/amd_fidelityfx_framegeneration_dx12.dll").is_file()
    has_dlss = (bin_dir / "dlss/nvngx_dlss.dll").is_file()
    has_d3d = (bin_dir / "d3dcompiler_47.dll").is_file() or (pfx_sys32 / "d3dcompiler_47.dll").is_file()
    runner, runner_path = find_proton_info()
    return {
        "Runtime": (has_exe, str(bin_dir / exe)),
        "Game EXE": (has_game, str(game_dir / "game_scarlett_master.exe")),
        "FSR 3.1 FG": (has_fsr, str(bin_dir / "ffx")),
        "DLSS DLLs": (has_dlss, str(bin_dir / "dlss")),
        "d3dcompiler_47": (has_d3d, "bin/ or pfx/system32"),
        "Proton": (runner is not None, runner_path or "Steam Proton"),
    }


def split_available(cfg: LauncherConfig) -> bool:
    generated = cfg.frame_gen == "on" or (cfg.frame_gen == "auto" and cfg.profile == "framegen")
    return cfg.engine == "classic" and cfg.profile != "safe" and cfg.fps_cap not in ("auto", "off") and not generated


def build_play_args(cfg: LauncherConfig, *, dry_run: bool = False, preload: bool = False) -> List[str]:
    args: List[str] = [cfg.profile]
    classic = cfg.engine == "classic"
    if cfg.upscaler == "dlss":
        args.append("--dlss")
    elif cfg.upscaler == "fsr":
        args.append("--fsr")
    elif cfg.upscaler == "pc-fsr":
        args.append("--pc-fsr" if classic else "--fsr")
    elif cfg.upscaler == "off":
        args.append("--no-dlss")

    if cfg.upscaler in ("dlss", "fsr", "pc-fsr") and cfg.scale_mode != "auto":
        flag = "--dlss" if cfg.upscaler == "dlss" else "--fsr"
        args[1:2] = [f"{flag}={cfg.scale_mode}"]
        if cfg.upscaler == "pc-fsr" and classic:
            args.append("--pc-fsr")
    if cfg.gpu_profile != "auto":
        args.append(f"--gpu={cfg.gpu_profile}")
    if cfg.profile != "safe":
        if cfg.fps_cap != "auto":
            args.append(f"--fps={cfg.fps_cap}")
        if split_available(cfg) and cfg.split_pacing:
            args.append("--split-pacing")
        if classic and cfg.wine_reserved_pages:
            args.append("--wine-reserved-pages")
        if classic and cfg.previous_shaders:
            args.append("--previous-shaders")
        if classic and cfg.keep_targets:
            args.append("--keep-targets")
    if not cfg.gamemode:
        args.append("--no-gamemode")
    if cfg.frame_gen == "on":
        args.append("--fg")
    elif cfg.frame_gen == "off":
        args.append("--no-fg")
    if cfg.fg_type and cfg.fg_type != "auto" and (
        cfg.frame_gen == "on" or (cfg.frame_gen == "auto" and cfg.profile == "framegen")
    ):
        args.append(f"--fg-type={cfg.fg_type}")

    if cfg.bench and not preload:
        args.append("--bench")
    if classic:
        args.append("--engine=classic")
    else:
        if not cfg.ray_tracing:
            args.append("--no-rt")
        if cfg.simple_loops:
            args.append("--simple-loops")
    if classic and cfg.gpu_detile and cfg.profile != "safe":
        args.append("--gpu-detile")
    if classic and cfg.skip_probes:
        args.append("--skip-probes")
    if cfg.sharp_1440p:
        args.append("--sharp-1440p")
    if cfg.mnk:
        args.append("--mnk")
    if classic and cfg.lighting == "on":
        args.append("--lit")
    elif classic and cfg.lighting == "off":
        args.append("--no-lit")
    if classic and cfg.rt_shadows:
        args.append("--rt")
    if classic and cfg.sampled_evict:
        args.append("--sampled-evict")
    if classic and cfg.face_fix:
        args.append("--face-fix")
    if cfg.mangohud:
        args.append("--mangohud")
    if cfg.gamescope and not cfg.sharp_1440p:
        args.append("--gamescope")
    if preload:
        args.append("--preload")
    if dry_run:
        args.append("--dry-run")
    if cfg.extra_args.strip():
        try:
            args.extend(shlex.split(cfg.extra_args.strip()))
        except ValueError:
            args.extend(cfg.extra_args.strip().split())
    return args


def build_launch_env(cfg: LauncherConfig) -> Dict[str, str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if cfg.runtime_dir:
        env["VICTORY_RUNTIME_DIR"] = str(Path(cfg.runtime_dir).expanduser())
    if cfg.game_dir:
        env["VICTORY_GAME_DIR"] = str(Path(cfg.game_dir).expanduser())
    if cfg.proton_dir:
        env["VICTORY_PROTON_DIR"] = str(Path(cfg.proton_dir).expanduser())
    if not env.get("VICTORY_PROTON_DIR"):
        _, proton_root = find_proton_info()
        if proton_root:
            env["VICTORY_PROTON_DIR"] = proton_root
    return env


def run_pyside_or_pyqt(qt_api, screenshot_out, page="play"):
    from tux_window import run
    return run(sys.modules[__name__], qt_api, screenshot_out, page)


def run_tkinter_fallback() -> int:
    import tkinter as tk
    from tkinter import filedialog, ttk

    cfg = load_config(default_runtime_dir())
    root = tk.Tk()
    root.title("VIctory-Tux Launcher (Fallback UI)")
    root.geometry("760x520")

    frm = ttk.Frame(root, padding=14)
    frm.pack(fill=tk.BOTH, expand=True)

    ttk.Label(frm, text="VIctory-Tux Linux Launcher", font=("Sans", 15, "bold")).pack(anchor=tk.W)
    prof_var = tk.StringVar(value=cfg.profile)
    game_var = tk.StringVar(value=cfg.game_dir)
    rt_var = tk.StringVar(value=cfg.runtime_dir)
    fg_var = tk.BooleanVar(value=cfg.frame_gen == "on" or (cfg.frame_gen == "auto" and cfg.profile == "framegen"))
    mnk_var = tk.BooleanVar(value=cfg.mnk)

    row1 = ttk.Frame(frm)
    row1.pack(fill=tk.X, pady=6)
    ttk.Label(row1, text="Profile:").pack(side=tk.LEFT)
    ttk.Combobox(row1, textvariable=prof_var, values=[p[0] for p in PROFILES], state="readonly").pack(
        side=tk.LEFT, padx=8
    )

    for label, var in (("Game Folder:", game_var), ("Runtime Folder:", rt_var)):
        r = ttk.Frame(frm)
        r.pack(fill=tk.X, pady=4)
        ttk.Label(r, text=label, width=16).pack(side=tk.LEFT)
        ttk.Entry(r, textvariable=var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        ttk.Button(
            r,
            text="Browse",
            command=lambda v=var: v.set(filedialog.askdirectory(initialdir=v.get() or str(Path.home())) or v.get()),
        ).pack(side=tk.LEFT)

    opts = ttk.Frame(frm)
    opts.pack(fill=tk.X, pady=6)
    ttk.Checkbutton(opts, text="Frame Generation (--fg)", variable=fg_var).pack(side=tk.LEFT, padx=6)
    ttk.Checkbutton(opts, text="Mouse & Keyboard (--mnk)", variable=mnk_var).pack(side=tk.LEFT, padx=6)

    log_box = tk.Text(frm, height=16)
    log_box.pack(fill=tk.BOTH, expand=True, pady=8)

    def _run(dry: bool) -> None:
        cfg.profile = prof_var.get()
        cfg.game_dir = game_var.get()
        cfg.runtime_dir = rt_var.get()
        cfg.frame_gen = "on" if fg_var.get() else "off"
        cfg.mnk = mnk_var.get()
        save_config(cfg)
        play_sh = detect_play_sh()
        args = build_play_args(cfg, dry_run=dry)
        log_box.delete("1.0", tk.END)
        try:
            proc = subprocess.Popen(["bash", str(play_sh), *args], env=build_launch_env(cfg),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        except OSError as exc:
            log_box.insert(tk.END, str(exc))
            return
        import queue
        import threading
        pending = queue.Queue()
        for b in btns.winfo_children():
            b.configure(state="disabled")

        def read_output():
            with proc.stdout:
                for line in proc.stdout:
                    pending.put(line)
            pending.put(proc.wait())

        def drain():
            for _ in range(250):
                try:
                    line = pending.get_nowait()
                except queue.Empty:
                    break
                if isinstance(line, int):
                    for b in btns.winfo_children():
                        b.configure(state="normal")
                    log_box.insert(tk.END, f"Exit code {line}\n")
                    return
                log_box.insert(tk.END, line)
            log_box.see(tk.END)
            root.after(100, drain)

        threading.Thread(target=read_output, daemon=True).start()
        drain()

    btns = ttk.Frame(frm)
    btns.pack(fill=tk.X)
    ttk.Button(btns, text="Dry Run", command=lambda: _run(True)).pack(side=tk.RIGHT, padx=4)
    ttk.Button(btns, text="Launch Game", command=lambda: _run(False)).pack(side=tk.RIGHT, padx=4)

    root.mainloop()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="VIctory-Tux Linux graphical launcher")
    parser.add_argument("--page", choices=("play", "graphics", "controls", "system", "benchmarks", "console"), default="play")
    parser.add_argument("--screenshot-out", help="Render the window, save a PNG screenshot, and exit")
    ns = parser.parse_args(argv)

    for api in ("PySide6", "PyQt6"):
        try:
            __import__(api + ".QtSvg")
            __import__(api + ".QtWidgets")
        except ImportError:
            continue
        return run_pyside_or_pyqt(api, ns.screenshot_out, ns.page)

    if ns.screenshot_out:
        print("Error: PySide6 or PyQt6 is required for --screenshot-out", file=sys.stderr)
        return 1
    return run_tkinter_fallback()


if __name__ == "__main__":
    raise SystemExit(main())
