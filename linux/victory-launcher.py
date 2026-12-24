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
    if runtime_dir.is_dir():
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
                if cfg.fg_type == "fsr3":
                    cfg.fg_type = "fsr"
                return cfg
            except (OSError, ValueError):
                pass
    return cfg


def save_config(cfg: LauncherConfig) -> None:
    rt = Path(cfg.runtime_dir).expanduser() if cfg.runtime_dir else default_runtime_dir()
    path = config_path_for(rt)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dataclasses.asdict(cfg), indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def find_proton_info() -> Tuple[Optional[str], Optional[str]]:
    """Return (display_name, root_dir) preferring Proton-CachyOS / GE-Proton, then Steam Proton."""
    roots = [
        Path.home() / ".local/share/Steam/compatibilitytools.d",
        Path.home() / ".steam/root/compatibilitytools.d",
        Path("/usr/share/steam/compatibilitytools.d"),
        Path.home() / ".local/share/Steam/steamapps/common",
        Path.home() / ".steam/steam/steamapps/common",
        Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common",
    ]
    preferred = ["Proton - Experimental", "Proton Hotfix", "Proton 10.0", "Proton 9.0"]
    for root in roots:
        if not root.is_dir():
            continue
        for pat in ("proton-cachyos*", "GE-Proton*"):
            for child in sorted(root.glob(pat)):
                if (child / "files/bin/wine").is_file() or (child / "bin/wine").is_file():
                    return child.name, str(child)
        for name in preferred:
            child = root / name
            if (child / "files/bin/wine").is_file() or (child / "bin/wine").is_file():
                return name, str(child)
        for child in sorted(root.iterdir()):
            if child.is_dir() and ("Proton" in child.name) and (
                (child / "files/bin/wine").is_file() or (child / "bin/wine").is_file()
            ):
                return child.name, str(child)
    return None, None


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


def inspect_runtime(runtime_dir: Path, game_dir: Path) -> Dict[str, Tuple[bool, str]]:
    bin_dir = runtime_dir / "bin"
    pfx_sys32 = runtime_dir / "pfx/drive_c/windows/system32"
    has_exe = (bin_dir / "victory.exe").is_file()
    has_game = (game_dir / "game_scarlett_master.exe").is_file()
    has_fsr = (bin_dir / "ffx/amd_fidelityfx_framegeneration_dx12.dll").is_file()
    has_dlss = (bin_dir / "dlss/nvngx_dlss.dll").is_file()
    has_d3d = (bin_dir / "d3dcompiler_47.dll").is_file() or (pfx_sys32 / "d3dcompiler_47.dll").is_file()
    has_proton = find_proton() is not None
    return {
        "victory.exe": (has_exe, str(bin_dir / "victory.exe")),
        "Game EXE": (has_game, str(game_dir / "game_scarlett_master.exe")),
        "FSR 3.1 FG": (has_fsr, str(bin_dir / "ffx")),
        "DLSS DLLs": (has_dlss, str(bin_dir / "dlss")),
        "d3dcompiler_47": (has_d3d, "bin/ or pfx/system32"),
        "Proton": (has_proton, find_proton() or "Steam Proton"),
    }


def build_play_args(cfg: LauncherConfig, *, dry_run: bool = False, preload: bool = False) -> List[str]:
    args: List[str] = [cfg.profile]
    if cfg.upscaler == "dlss":
        args.append("--dlss")
    elif cfg.upscaler == "fsr":
        args.append("--fsr")
    elif cfg.upscaler == "pc-fsr":
        args.append("--pc-fsr")
    elif cfg.upscaler == "off":
        args.append("--no-dlss")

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
    if cfg.gpu_detile and cfg.profile != "safe":
        args.append("--gpu-detile")
    if cfg.skip_probes:
        args.append("--skip-probes")
    if cfg.sharp_1440p:
        args.append("--sharp-1440p")
    if cfg.mnk:
        args.append("--mnk")
    if cfg.lighting == "on":
        args.append("--lit")
    elif cfg.lighting == "off":
        args.append("--no-lit")
    if cfg.rt_shadows:
        args.append("--rt")
    if cfg.sampled_evict:
        args.append("--sampled-evict")
    if cfg.face_fix:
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
    if not env.get("VICTORY_PROTON_DIR"):
        _, proton_root = find_proton_info()
        if proton_root:
            env["VICTORY_PROTON_DIR"] = proton_root
    return env


DARK_QSS = """
QLabel { color: #cbd5e1; }
QMainWindow, QWidget#RootWidget {
    background-color: #0d1017;
    color: #e6ecf5;
    font-family: "Inter", "Noto Sans", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#HeaderCard, QFrame#SectionCard {
    background-color: #141923;
    border: 1px solid #232b3b;
    border-radius: 12px;
}
QFrame#ProfileCard {
    background-color: #151b26;
    border: 1px solid #252f42;
    border-radius: 10px;
}
QFrame#ProfileCard:hover {
    border: 1px solid #4c6ef5;
    background-color: #192130;
}
QFrame#ProfileCard[selected="true"] {
    background-color: #1b2538;
    border: 2px solid #5c7cfa;
}
QLabel#TitleLabel {
    font-size: 20px;
    font-weight: 700;
    color: #f8fafc;
}
QLabel#SubtitleLabel {
    color: #8f9bb3;
    font-size: 12px;
}
QLabel#SectionHeader {
    font-size: 12px;
    font-weight: 700;
    color: #8fa3bf;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}
QLabel#PillOk {
    background-color: #112d21;
    color: #5eead4;
    border: 1px solid #1f5c44;
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#PillWarn {
    background-color: #2e2011;
    color: #fbbf24;
    border: 1px solid #6b491c;
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#SpecChip {
    background-color: #1b2230;
    color: #cbd5e1;
    border: 1px solid #2a3447;
    border-radius: 7px;
    padding: 4px 10px;
    font-size: 12px;
}
QLineEdit, QComboBox, QPlainTextEdit {
    background-color: #0e131c;
    color: #e2e8f0;
    border: 1px solid #283244;
    border-radius: 7px;
    padding: 6px 10px;
}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
    border: 1px solid #5c7cfa;
}
QPushButton {
    background-color: #1f2737;
    color: #e6ecf5;
    border: 1px solid #2f3b52;
    border-radius: 8px;
    padding: 7px 13px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #283347;
    border-color: #465778;
}
QPushButton:disabled {
    color: #64748b;
    background-color: #161b24;
    border-color: #202736;
}
QPushButton#LaunchBtn {
    background-color: #3b5bdb;
    border: 1px solid #5c7cfa;
    color: #ffffff;
    font-size: 14px;
    font-weight: 700;
    padding: 10px 22px;
}
QPushButton#LaunchBtn:hover {
    background-color: #4263eb;
}
QPushButton#StopBtn {
    background-color: #6b1d28;
    border: 1px solid #a83244;
    color: #ffe4e6;
    padding: 10px 16px;
}
QPushButton#StopBtn:hover {
    background-color: #822331;
}
QCheckBox {
    spacing: 7px;
    color: #dbe3ef;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3a4863;
    background-color: #0e131c;
}
QCheckBox::indicator:checked {
    background-color: #4c6ef5;
    border-color: #748ffc;
}
"""


def run_pyside_or_pyqt(qt_api: str, screenshot_out: Optional[str]) -> int:
    if qt_api == "PySide6":
        from PySide6 import QtCore, QtGui, QtWidgets
    else:
        from PyQt6 import QtCore, QtGui, QtWidgets

    class ProfileCard(QtWidgets.QFrame):
        clicked = QtCore.Signal(str) if qt_api == "PySide6" else QtCore.pyqtSignal(str)

        def __init__(self, key: str, title: str, badge: str, desc: str) -> None:
            super().__init__()
            self.key = key
            self.setObjectName("ProfileCard")
            self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            self.setProperty("selected", "false")
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(12, 10, 12, 10)
            layout.setSpacing(4)

            t = QtWidgets.QLabel(title)
            t.setStyleSheet("font-weight: 700; font-size: 13px; color: #f8fafc;")
            t.setWordWrap(True)
            b = QtWidgets.QLabel(badge)
            b.setStyleSheet("font-size: 11px; color: #748ffc; font-weight: 600;")
            d = QtWidgets.QLabel(desc)
            d.setStyleSheet("font-size: 11px; color: #94a3b8;")
            d.setWordWrap(True)

            layout.addWidget(t)
            layout.addWidget(b)
            layout.addWidget(d)
            layout.addStretch(1)

        def mousePressEvent(self, event) -> None:
            self.clicked.emit(self.key)
            super().mousePressEvent(event)

        def set_selected(self, selected: bool) -> None:
            self.setProperty("selected", "true" if selected else "false")
            self.style().unpolish(self)
            self.style().polish(self)

    class BindingsDialog(QtWidgets.QDialog):
        def __init__(self, parent: QtWidgets.QWidget, path: Path) -> None:
            super().__init__(parent)
            self.path = path
            self.setWindowTitle(f"Edit {path.name}")
            self.resize(620, 440)
            v = QtWidgets.QVBoxLayout(self)
            self.editor = QtWidgets.QPlainTextEdit()
            text = path.read_text(encoding="utf-8") if path.is_file() else ""
            self.editor.setPlainText(text)
            v.addWidget(self.editor)
            btns = QtWidgets.QHBoxLayout()
            btns.addStretch(1)
            cancel_btn = QtWidgets.QPushButton("Cancel")
            save_btn = QtWidgets.QPushButton("Save bindings.ini")
            save_btn.setObjectName("LaunchBtn")
            cancel_btn.clicked.connect(self.reject)
            save_btn.clicked.connect(self._save)
            btns.addWidget(cancel_btn)
            btns.addWidget(save_btn)
            v.addLayout(btns)

        def _save(self) -> None:
            self.path.write_text(self.editor.toPlainText(), encoding="utf-8")
            self.accept()

    class MainWindow(QtWidgets.QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle(f"VIctory-Tux   /   {BUILD}")
            self.resize(1160, 730)
            self.setMinimumSize(980, 670)

            self.runtime_hint = default_runtime_dir()
            self.cfg = load_config(self.runtime_hint)
            self.sys_info = detect_system_info()
            self.proc: Optional[QtCore.QProcess] = None
            self.profile_cards: Dict[str, ProfileCard] = {}
            self.status_pills: Dict[str, QtWidgets.QLabel] = {}

            root = QtWidgets.QWidget()
            root.setObjectName("RootWidget")
            self.setCentralWidget(root)

            main_layout = QtWidgets.QVBoxLayout(root)
            main_layout.setContentsMargins(16, 16, 16, 16)
            main_layout.setSpacing(12)

            # Header card
            header = QtWidgets.QFrame()
            header.setObjectName("HeaderCard")
            hl = QtWidgets.QVBoxLayout(header)
            hl.setContentsMargins(16, 12, 16, 12)
            hl.setSpacing(8)
            title_row = QtWidgets.QHBoxLayout()
            title_lbl = QtWidgets.QLabel("VIctory-Tux")
            title_lbl.setObjectName("TitleLabel")
            sub_lbl = QtWidgets.QLabel(
                f"{BUILD}    •    Linux / Proton    •    Community testing"
            )
            sub_lbl.setObjectName("SubtitleLabel")
            title_row.addWidget(title_lbl)
            title_row.addSpacing(12)
            title_row.addWidget(sub_lbl, 1)
            hl.addLayout(title_row)

            chips_row = QtWidgets.QHBoxLayout()
            chips_row.setSpacing(8)
            for chip_text in (
                f"GPU: {self.sys_info['gpu']} ({self.sys_info['vram']})",
                f"BAR1: {self.sys_info['bar1']}",
                self.sys_info["cpu_ram"],
                f"Proton: {self.sys_info['proton']}",
            ):
                chip = QtWidgets.QLabel(chip_text)
                chip.setObjectName("SpecChip")
                chips_row.addWidget(chip)
            chips_row.addStretch(1)
            hl.addLayout(chips_row)
            main_layout.addWidget(header)

            # Profiles section
            prof_frame = QtWidgets.QFrame()
            prof_frame.setObjectName("SectionCard")
            pv = QtWidgets.QVBoxLayout(prof_frame)
            pv.setContentsMargins(14, 12, 14, 12)
            pv.setSpacing(8)
            ph = QtWidgets.QLabel("Performance Profile")
            ph.setObjectName("SectionHeader")
            pv.addWidget(ph)
            cards_row = QtWidgets.QHBoxLayout()
            cards_row.setSpacing(10)
            for key, title, badge, desc in PROFILES:
                card = ProfileCard(key, title, badge, desc)
                card.clicked.connect(self._select_profile)
                cards_row.addWidget(card, 1)
                self.profile_cards[key] = card
            pv.addLayout(cards_row)
            prof_frame.setMaximumHeight(172)
            main_layout.addWidget(prof_frame)

            # Middle split: Tuning options (left) + Paths & Quick Actions (right)
            mid_row = QtWidgets.QHBoxLayout()
            mid_row.setSpacing(12)

            # Tuning card
            tune_card = QtWidgets.QFrame()
            tune_card.setObjectName("SectionCard")
            tv = QtWidgets.QVBoxLayout(tune_card)
            tv.setContentsMargins(14, 12, 14, 12)
            tv.setSpacing(10)
            th = QtWidgets.QLabel("Upscaling, Frame Gen & Engine Options")
            th.setObjectName("SectionHeader")
            tv.addWidget(th)

            combos = QtWidgets.QGridLayout()
            combos.setHorizontalSpacing(10)
            combos.setVerticalSpacing(8)

            self.upscaler_combo = QtWidgets.QComboBox()
            self.upscaler_combo.addItem("DLSS (NVIDIA RTX)", "dlss")
            self.upscaler_combo.addItem("Auto (Profile Default)", "auto")
            self.upscaler_combo.addItem("AMD FSR 2", "fsr")
            self.upscaler_combo.addItem("AMD FSR 3", "pc-fsr")
            self.upscaler_combo.addItem("Off (Native)", "off")

            self.fg_combo = QtWidgets.QComboBox()
            self.fg_combo.addItem("Profile Default", "auto")
            self.fg_combo.addItem("Force On (--fg)", "on")
            self.fg_combo.addItem("Force Off (--no-fg)", "off")

            self.fg_type_combo = QtWidgets.QComboBox()
            self.fg_type_combo.addItem("Auto (FSR 3 / DLSS-G)", "auto")
            self.fg_type_combo.addItem("FSR 3.1.6 Frame Gen", "fsr")
            self.fg_type_combo.addItem("DLSS Frame Gen", "dlss")

            self.lit_combo = QtWidgets.QComboBox()
            self.lit_combo.addItem("Profile Default", "auto")
            self.lit_combo.addItem("Lighting On (--lit)", "on")
            self.lit_combo.addItem("Lighting Off (--no-lit)", "off")

            combos.addWidget(QtWidgets.QLabel("Upscaler"), 0, 0)
            combos.addWidget(self.upscaler_combo, 0, 1)
            combos.addWidget(QtWidgets.QLabel("Frame Gen"), 0, 2)
            combos.addWidget(self.fg_combo, 0, 3)
            combos.addWidget(QtWidgets.QLabel("FG Backend"), 1, 0)
            combos.addWidget(self.fg_type_combo, 1, 1)
            combos.addWidget(QtWidgets.QLabel("Lighting"), 1, 2)
            combos.addWidget(self.lit_combo, 1, 3)
            tv.addLayout(combos)

            checks_grid = QtWidgets.QGridLayout()
            checks_grid.setHorizontalSpacing(12)
            checks_grid.setVerticalSpacing(6)
            self.chk_bench = QtWidgets.QCheckBox("Capture frame times (.csv)")
            self.chk_bench.setToolTip("Saved in runtime/logs. Nothing is uploaded.")
            self.chk_gpu_detile = QtWidgets.QCheckBox("GPU detiling (experimental)")
            self.chk_skip_probes = QtWidgets.QCheckBox("Skip distant probes")
            self.chk_mnk = QtWidgets.QCheckBox("Mouse && Keyboard (--mnk)")
            self.chk_1440p = QtWidgets.QCheckBox("Gamescope FSR sharpening")
            self.chk_rt = QtWidgets.QCheckBox("Raytraced Shadows (--rt)")
            self.chk_sampled = QtWidgets.QCheckBox("Sampled Eviction (--sampled-evict)")
            self.chk_face = QtWidgets.QCheckBox("Face Upload Fix (--face-fix)")
            self.chk_mangohud = QtWidgets.QCheckBox("MangoHud HUD (--mangohud)")
            self.chk_gamescope = QtWidgets.QCheckBox("Gamescope (--gamescope)")

            checks = [
                self.chk_skip_probes,
                self.chk_mnk,
                self.chk_1440p,
                self.chk_rt,
                self.chk_sampled,
                self.chk_face,
                self.chk_mangohud,
                self.chk_gamescope,
                self.chk_bench,
                self.chk_gpu_detile,
            ]
            for idx, chk in enumerate(checks):
                checks_grid.addWidget(chk, idx // 2, idx % 2)
            tv.addLayout(checks_grid)

            extra_row = QtWidgets.QHBoxLayout()
            extra_row.addWidget(QtWidgets.QLabel("Extra flags"))
            self.extra_edit = QtWidgets.QLineEdit()
            self.extra_edit.setPlaceholderText("Optional flags, e.g. --fps60 --dlss-preset=e")
            extra_row.addWidget(self.extra_edit, 1)
            tv.addLayout(extra_row)
            tv.addStretch(1)
            mid_row.addWidget(tune_card, 1)

            # Paths, Readiness & Tools card
            env_card = QtWidgets.QFrame()
            env_card.setObjectName("SectionCard")
            ev = QtWidgets.QVBoxLayout(env_card)
            ev.setContentsMargins(14, 12, 14, 12)
            ev.setSpacing(10)
            eh = QtWidgets.QLabel("Paths, Readiness & Maintenance")
            eh.setObjectName("SectionHeader")
            ev.addWidget(eh)

            path_grid = QtWidgets.QGridLayout()
            path_grid.setSpacing(8)
            self.game_edit = QtWidgets.QLineEdit()
            self.runtime_edit = QtWidgets.QLineEdit()
            browse_game = QtWidgets.QPushButton("Browse…")
            browse_rt = QtWidgets.QPushButton("Browse…")
            browse_game.clicked.connect(lambda: self._browse_dir(self.game_edit, "Select Game Directory"))
            browse_rt.clicked.connect(lambda: self._browse_dir(self.runtime_edit, "Select Runtime Directory"))

            path_grid.addWidget(QtWidgets.QLabel("Game Folder"), 0, 0)
            path_grid.addWidget(self.game_edit, 0, 1)
            path_grid.addWidget(browse_game, 0, 2)
            path_grid.addWidget(QtWidgets.QLabel("Runtime Folder"), 1, 0)
            path_grid.addWidget(self.runtime_edit, 1, 1)
            path_grid.addWidget(browse_rt, 1, 2)
            ev.addLayout(path_grid)

            pills_grid = QtWidgets.QGridLayout()
            pills_grid.setSpacing(6)
            for idx, label_key in enumerate(
                ("victory.exe", "Game EXE", "FSR 3.1 FG", "DLSS DLLs", "d3dcompiler_47", "Proton")
            ):
                pill = QtWidgets.QLabel(label_key)
                pill.setObjectName("PillWarn")
                pills_grid.addWidget(pill, idx // 3, idx % 3)
                self.status_pills[label_key] = pill
            ev.addLayout(pills_grid)

            tools_grid = QtWidgets.QGridLayout()
            tools_grid.setSpacing(8)
            btn_update = QtWidgets.QPushButton("Install nightly EXE")
            btn_sdks = QtWidgets.QPushButton("Fetch FSR / DLSS DLLs")
            btn_preload = QtWidgets.QPushButton("Preload Shaders")
            btn_bindings = QtWidgets.QPushButton("Edit bindings.ini")
            btn_logs = QtWidgets.QPushButton("Open Logs Folder")
            btn_shortcut = QtWidgets.QPushButton("Desktop Shortcut")

            btn_report = QtWidgets.QPushButton("View frame report")
            btn_report.clicked.connect(self._show_report)
            btn_update.clicked.connect(self._update_exe)
            btn_sdks.clicked.connect(self._fetch_sdks)
            btn_preload.clicked.connect(lambda: self._launch_game(preload=True))
            btn_bindings.clicked.connect(self._edit_bindings)
            btn_logs.clicked.connect(self._open_logs)
            btn_shortcut.clicked.connect(self._install_shortcut)

            tools_grid.addWidget(btn_update, 0, 0)
            tools_grid.addWidget(btn_sdks, 0, 1)
            tools_grid.addWidget(btn_preload, 0, 2)
            tools_grid.addWidget(btn_bindings, 1, 0)
            tools_grid.addWidget(btn_logs, 1, 1)
            tools_grid.addWidget(btn_shortcut, 1, 2)
            tools_grid.addWidget(btn_report, 2, 0, 1, 3)
            ev.addLayout(tools_grid)
            ev.addStretch(1)
            mid_row.addWidget(env_card, 1)

            main_layout.addLayout(mid_row, 1)

            # Action bar
            action_card = QtWidgets.QFrame()
            action_card.setObjectName("SectionCard")
            al = QtWidgets.QHBoxLayout(action_card)
            al.setContentsMargins(14, 10, 14, 10)
            al.setSpacing(10)

            self.cmd_preview = QtWidgets.QLineEdit()
            self.cmd_preview.setReadOnly(True)
            self.cmd_preview.setStyleSheet("font-family: \"Consolas\", \"DejaVu Sans Mono\", monospace; font-size: 12px; color: #93c5fd;")
            al.addWidget(self.cmd_preview, 1)

            self.btn_console = QtWidgets.QPushButton("Hide Log")
            self.btn_dry = QtWidgets.QPushButton("Dry Run")
            self.btn_stop = QtWidgets.QPushButton("Stop")
            self.btn_stop.setObjectName("StopBtn")
            self.btn_stop.setEnabled(False)
            self.btn_launch = QtWidgets.QPushButton("Launch Game")
            self.btn_launch.setObjectName("LaunchBtn")

            self.btn_console.clicked.connect(self._toggle_console)
            self.btn_dry.clicked.connect(lambda: self._launch_game(dry_run=True))
            self.btn_stop.clicked.connect(self._stop_running)
            self.btn_launch.clicked.connect(lambda: self._launch_game())

            al.addWidget(self.btn_console)
            al.addWidget(self.btn_dry)
            al.addWidget(self.btn_stop)
            al.addWidget(self.btn_launch)
            main_layout.addWidget(action_card)

            # Live Log Console
            self.console = QtWidgets.QPlainTextEdit()
            self.console.setReadOnly(True)
            self.console.setMaximumBlockCount(4000)
            self.console.setStyleSheet(
                "font-family: 'JetBrains Mono', 'DejaVu Sans Mono', monospace; font-size: 12px;"
            )
            self.console.setMinimumHeight(98)
            main_layout.addWidget(self.console, 1)

            self._apply_config_to_ui()
            self._wire_signals()
            self._refresh_state()

        def _apply_config_to_ui(self) -> None:
            self._select_profile(self.cfg.profile, save=False)
            self._set_combo(self.upscaler_combo, self.cfg.upscaler)
            self._set_combo(self.fg_combo, self.cfg.frame_gen)
            self._set_combo(self.fg_type_combo, self.cfg.fg_type)
            self._set_combo(self.lit_combo, self.cfg.lighting)
            self.chk_skip_probes.setChecked(self.cfg.skip_probes)
            self.chk_mnk.setChecked(self.cfg.mnk)
            self.chk_1440p.setChecked(self.cfg.sharp_1440p)
            self.chk_rt.setChecked(self.cfg.rt_shadows)
            self.chk_sampled.setChecked(self.cfg.sampled_evict)
            self.chk_face.setChecked(self.cfg.face_fix)
            self.chk_mangohud.setChecked(self.cfg.mangohud)
            self.chk_gamescope.setChecked(self.cfg.gamescope)
            self.chk_bench.setChecked(self.cfg.bench)
            self.chk_gpu_detile.setChecked(self.cfg.gpu_detile)
            self.extra_edit.setText(self.cfg.extra_args)
            self.game_edit.setText(self.cfg.game_dir)
            self.runtime_edit.setText(self.cfg.runtime_dir)
            self.console.setVisible(self.cfg.console_open)
            self.btn_console.setText("Hide Log" if self.cfg.console_open else "Show Log")

        @staticmethod
        def _set_combo(combo: QtWidgets.QComboBox, value: str) -> None:
            idx = combo.findData(value)
            if idx >= 0:
                combo.setCurrentIndex(idx)

        def _wire_signals(self) -> None:
            for combo in (self.upscaler_combo, self.fg_combo, self.fg_type_combo, self.lit_combo):
                combo.currentIndexChanged.connect(self._on_ui_changed)
            for chk in (
                self.chk_skip_probes,
                self.chk_mnk,
                self.chk_1440p,
                self.chk_rt,
                self.chk_sampled,
                self.chk_face,
                self.chk_mangohud,
                self.chk_gamescope,
                self.chk_bench,
                self.chk_gpu_detile,
            ):
                chk.toggled.connect(self._on_ui_changed)
            for edit in (self.extra_edit, self.game_edit, self.runtime_edit):
                edit.textChanged.connect(self._on_ui_changed)

        def _sync_cfg_from_ui(self) -> None:
            self.cfg.upscaler = str(self.upscaler_combo.currentData())
            self.cfg.frame_gen = str(self.fg_combo.currentData())
            self.cfg.fg_type = str(self.fg_type_combo.currentData())
            self.cfg.lighting = str(self.lit_combo.currentData())
            self.cfg.skip_probes = self.chk_skip_probes.isChecked()
            self.cfg.mnk = self.chk_mnk.isChecked()
            self.cfg.sharp_1440p = self.chk_1440p.isChecked()
            self.cfg.rt_shadows = self.chk_rt.isChecked()
            self.cfg.sampled_evict = self.chk_sampled.isChecked()
            self.cfg.face_fix = self.chk_face.isChecked()
            self.cfg.mangohud = self.chk_mangohud.isChecked()
            self.cfg.gamescope = self.chk_gamescope.isChecked()
            self.cfg.bench = self.chk_bench.isChecked()
            self.cfg.gpu_detile = self.chk_gpu_detile.isChecked()
            self.cfg.extra_args = self.extra_edit.text()
            self.cfg.game_dir = self.game_edit.text().strip()
            self.cfg.runtime_dir = self.runtime_edit.text().strip()
            self.cfg.console_open = self.console.isVisible()

        def _select_profile(self, key: str, save: bool = True) -> None:
            self.cfg.profile = key
            self.chk_gpu_detile.setEnabled(key != "safe")
            for k, card in self.profile_cards.items():
                card.set_selected(k == key)
            if save:
                self._on_ui_changed()

        def _on_ui_changed(self) -> None:
            self._sync_cfg_from_ui()
            save_config(self.cfg)
            self._refresh_state()

        def _refresh_state(self) -> None:
            rt = Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser()
            gd = Path(self.cfg.game_dir or default_game_dir()).expanduser()
            play_sh = detect_play_sh()
            args = build_play_args(self.cfg)
            self.cmd_preview.setText(f"{play_sh.name} " + " ".join(shlex.quote(a) for a in args))

            checks = inspect_runtime(rt, gd)
            for name, (ok, tip) in checks.items():
                pill = self.status_pills[name]
                pill.setText(("✓ " if ok else "! ") + name)
                pill.setObjectName("PillOk" if ok else "PillWarn")
                pill.setToolTip(tip)
                pill.style().unpolish(pill)
                pill.style().polish(pill)

        def _toggle_console(self) -> None:
            visible = not self.console.isVisible()
            self.console.setVisible(visible)
            self.btn_console.setText("Hide Log" if visible else "Show Log")
            self.cfg.console_open = visible
            save_config(self.cfg)

        def _browse_dir(self, target: QtWidgets.QLineEdit, caption: str) -> None:
            chosen = QtWidgets.QFileDialog.getExistingDirectory(self, caption, target.text() or str(Path.home()))
            if chosen:
                target.setText(chosen)

        def _append_log(self, text: str) -> None:
            self.console.appendPlainText(text.rstrip("\n"))

        def _run_subprocess(self, cmd: List[str], env: Optional[Dict[str, str]] = None) -> None:
            if self.proc is not None and self.proc.state() != QtCore.QProcess.ProcessState.NotRunning:
                self._append_log("[launcher] Another process is already running.")
                return
            if not self.console.isVisible():
                self._toggle_console()
            self._append_log("$ " + " ".join(shlex.quote(c) for c in cmd))
            self.proc = QtCore.QProcess(self)
            self.proc.setProcessChannelMode(QtCore.QProcess.ProcessChannelMode.MergedChannels)
            qenv = QtCore.QProcessEnvironment.systemEnvironment()
            for k, v in (env or os.environ).items():
                qenv.insert(k, str(v))
            self.proc.setProcessEnvironment(qenv)
            self.proc.readyReadStandardOutput.connect(self._read_proc_output)
            self.proc.finished.connect(self._on_proc_finished)
            self.proc.errorOccurred.connect(self._on_proc_error)
            self.btn_launch.setEnabled(False)
            self.btn_stop.setEnabled(True)
            self.proc.start(cmd[0], cmd[1:])

        def _read_proc_output(self) -> None:
            if not self.proc:
                return
            data = bytes(self.proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            for line in data.splitlines():
                self._append_log(line)

        def _on_proc_error(self, error) -> None:
            if error == QtCore.QProcess.ProcessError.FailedToStart and self.proc:
                self._append_log(self.proc.errorString())
                self.btn_launch.setEnabled(True)
                self.btn_stop.setEnabled(False)

        def _on_proc_finished(self, exit_code: int, _status) -> None:
            self._append_log(f"[launcher] Process exited with code {exit_code}.")
            self.btn_launch.setEnabled(True)
            self.btn_stop.setEnabled(False)
            self._refresh_state()

        def _launch_game(self, *, dry_run: bool = False, preload: bool = False) -> None:
            self._sync_cfg_from_ui()
            save_config(self.cfg)
            rt = Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser()
            play_sh = detect_play_sh()
            args = build_play_args(self.cfg, dry_run=dry_run, preload=preload)
            self._run_subprocess(["bash", str(play_sh), *args], env=build_launch_env(self.cfg))

        def _stop_running(self) -> None:
            if self.proc and self.proc.state() != QtCore.QProcess.ProcessState.NotRunning:
                pid = self.proc.processId()
                self._append_log(f"[launcher] Stopping running process (pid={pid})...")
                self.proc.terminate()
                if not self.proc.waitForFinished(2500):
                    self.proc.kill()
            rt = Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser()
            pfx = rt / "pfx"
            if pfx.is_dir() and shutil.which("wineserver"):
                subprocess.run(
                    ["wineserver", "-k"],
                    env={**os.environ, "WINEPREFIX": str(pfx)},
                    timeout=5,
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

        def _update_exe(self) -> None:
            rt = str(Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser())
            self._run_subprocess(
                [
                    "bash",
                    str(INSTALL_SH),
                    f"--runtime={rt}",
                    "--skip-upscalers",
                    "--no-desktop",
                    "--no-winetricks",
                ]
            )

        def _fetch_sdks(self) -> None:
            rt = Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser()
            self._run_subprocess(["bash", str(FETCH_UPSCALERS_SH), "--all", f"--dest={rt / 'bin'}"])

        def _edit_bindings(self) -> None:
            rt = Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser()
            target = rt / "bindings.ini"
            try:
                rt.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    shutil.copyfile(BINDINGS_INI, target)
            except OSError as exc:
                QtWidgets.QMessageBox.warning(self, "bindings.ini", str(exc))
                return
            dlg = BindingsDialog(self, target)
            dlg.exec()

        def _show_report(self) -> None:
            rt = Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser()
            file, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select a capture", str(rt / "logs"), "Frame times (*.csv)")
            if file:
                self._run_subprocess([sys.executable, str(REPO_ROOT / "tools" / "report.py"), file, "--last", "120"])

        def _open_logs(self) -> None:
            rt = Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser()
            logs_dir = rt / "logs"
            logs_dir.mkdir(parents=True, exist_ok=True)
            subprocess.Popen(["xdg-open", str(logs_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def _install_shortcut(self) -> None:
            rt = str(Path(self.cfg.runtime_dir or default_runtime_dir()).expanduser())
            self._run_subprocess(["bash", str(INSTALL_SH), "--desktop-only", f"--runtime={rt}"])

    app = QtWidgets.QApplication(sys.argv[:1])
    if screenshot_out and sys.platform == "win32" and app.platformName() == "offscreen":
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for font in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf"):
            QtGui.QFontDatabase.addApplicationFont(str(fonts / font))
        app.setFont(QtGui.QFont("Segoe UI", 10))
    app.setStyleSheet(DARK_QSS)
    win = MainWindow()
    win._append_log("[launcher] Ready. Select a profile and click Launch Game or Dry Run.")

    if screenshot_out:
        out_path = Path(screenshot_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        win.show()

        def _snap() -> None:
            app.processEvents()
            pixmap = win.grab()
            pixmap.save(str(out_path))
            app.quit()

        QtCore.QTimer.singleShot(250, _snap)
        return app.exec()

    win.show()
    return app.exec()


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
    fg_var = tk.BooleanVar(value=cfg.frame_gen != "off")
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
        out = subprocess.check_output(["bash", str(play_sh), *args], env=build_launch_env(cfg), text=True)
        log_box.delete("1.0", tk.END)
        log_box.insert(tk.END, out)

    btns = ttk.Frame(frm)
    btns.pack(fill=tk.X)
    ttk.Button(btns, text="Dry Run", command=lambda: _run(True)).pack(side=tk.RIGHT, padx=4)
    ttk.Button(btns, text="Launch Game", command=lambda: _run(False)).pack(side=tk.RIGHT, padx=4)

    root.mainloop()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="VIctory-Tux Linux graphical launcher")
    parser.add_argument("--screenshot-out", help="Render the window, save a PNG screenshot, and exit")
    ns = parser.parse_args(argv)

    for api in ("PySide6", "PyQt6"):
        try:
            __import__(api)
            return run_pyside_or_pyqt(api, ns.screenshot_out)
        except ImportError:
            continue

    if ns.screenshot_out:
        print("Error: PySide6 or PyQt6 is required for --screenshot-out", file=sys.stderr)
        return 1
    return run_tkinter_fallback()


if __name__ == "__main__":
    raise SystemExit(main())
