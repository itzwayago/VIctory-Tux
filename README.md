<div align="center">

# VIctory-Tux

**Linux/Proton & `vkd3d-proton` Edition of VIctory — Synced with [VIctory-NVIDIA v2026.11.29.05](https://github.com/trustno1-coder/VIctory-NVIDIA) + Dead-RT GPU Bypass & 8 GB Texture Room Fix**

[![CI](https://github.com/itzwayago/VIctory-Tux/actions/workflows/ci.yml/badge.svg)](https://github.com/itzwayago/VIctory-Tux/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/itzwayago/VIctory-Tux?include_prereleases&color=blue)](https://github.com/itzwayago/VIctory-Tux/releases)
[![Stars](https://img.shields.io/github/stars/itzwayago/VIctory-Tux?style=flat)](https://github.com/itzwayago/VIctory-Tux/stargazers)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Platform: Linux](https://img.shields.io/badge/Platform-Linux%20Wine%2FProton-orange.svg)](docs/LINUX_GUIDE.md)
[![Читать на русском](https://img.shields.io/badge/%D0%AF%D0%B7%D1%8B%D0%BA-%D0%A0%D1%83%D1%81%D1%81%D0%BA%D0%B8%D0%B9-red.svg)](README.ru.md)

[Quick Start](#quick-start-linux) · [Profiles & Features](#launch-profiles--in-game-controls) · [Architecture](#linux--8-gb-nvidia-architecture) · [Linux Guide](docs/LINUX_GUIDE.md) · [Changelog](CHANGELOG.md) · [Rejected Flags](docs/REJECTED.md) · [Credits](CREDITS.md)

</div>

> **Legal Notice:** **This repository contains no title files, copyrighted assets, executable title data, or decryption keys.** You must supply your own legitimately obtained title files. See [docs/asset-policy.md](docs/asset-policy.md) before opening pull requests. This project is not affiliated with or endorsed by Microsoft or any publisher.

---

## Highlights in `v0.7.0`

**VIctory-Tux `v0.7.0`** syncs onto **trustno1-coder/VIctory-NVIDIA `v2026.11.29.05`** (keeping `crates/victory-shader/` unchanged for zero shader-cache invalidation) and resolves the two main bottlenecks profiled on 8 GB NVIDIA GPUs:

- **Faster GPU & CPU Frame Pacing (`v2026.11.29.05` + Dead-RT Bypass):**
  - Enables **`VICTORY_RT_SKIP_DEAD=1`** and **`VICTORY_RT_SKIP_GATHER_COPY=1`** when `--rt` is off, skipping unused RT skinning, hair BVH generation, BVH trace shaders, and `CS_Primary_GatherCopy` (`--no-skip-rt-dead` restores them; `--skip-probes` optionally skips 3 additional indirect light-probe passes).
  - Pulls 10 upstream CPU/write-watch/copy speedup PRs plus **`VICTORY_DUE_INDEX=1`** and **`VICTORY_FILL_TITLE=1`**.
- **8 GB Texture Sharpness (`pool::fits_free()` + Calibrated Admission Headroom):**
  - Implements [`pool::fits_free()`](crates/victory-gpu/src/pool.rs) + **`VICTORY_FILL_FREE_PIECES=1`**, admitting textures into ripe free ranges of already-occupied blocks with zero extra VRAM cost.
  - Tunes 8 GB card thresholds (`VICTORY_CARD_BUFFERS_MB=800`, `VICTORY_CARD_ROOM_FOR_TARGETS_MB=768`, `VICTORY_TEXTURE_ROOM_PERCENT=93` non-FG / `80` FG) to prevent thousands of `no room` holds while hundreds of MiB sit unused inside blocks.
- **In-Game UI (`F1` Menu & `F3` Live HUD):** Press **`F1`** in-game to open the live settings menu (persisted to `<runtime>/victory-settings.txt`), and **`F3`** to toggle the real-time telemetry HUD.
- **Native Mouse & Keyboard (`--mnk`):** Full mouse & keyboard input via `bindings.ini` (synced to `<runtime>/bindings.ini` and editable in the `F1` menu).
- **AMD FSR 3 Frame Generation 2× (`framegen` / `--fg`) & NVIDIA DLSS:**
  - **RTX 20 / 30 & AMD:** Uses **NVIDIA DLSS Super Resolution** (`quality` = `1280x720 -> 1920x1080`) paired with **AMD FidelityFX FSR 3.1.6 Frame Generation 2×** (`VICTORY_FSR_FRAMEGEN=1`, `VICTORY_FRAMEGEN_X=2`).
  - **RTX 40 / 50:** Automatically selects **DLSS Super Resolution + DLSS Frame Generation** (`VICTORY_FRAMEGEN=1`) when `sl.dlss_g.dll` is present, with FSR 3 fallback.
- **Hybrid Wave64/Wave32 Translator & Clean Geometry:** Translates with upstream's hybrid `VICTORY_WAVE_FOLDED` selector (~1/3 targeted folding without flooding 8 GB GPUs), `VICTORY_SOFT_VIEWS=copies`, `VICTORY_BVH_MISS=1`, `VICTORY_NAN_SCRUB=1`, `VICTORY_EARLY_DEPTH=1`, `VICTORY_ALLOCATOR_TRIM=1`, and `VICTORY_BUDGET_PACK=1`.
- **8 GB NVIDIA & Linux Small-BAR1 OOM Protection:** Disables `VK_NV_raw_access_chains` and `VK_EXT_descriptor_heap`, sets `no_descriptor_heap`, gates `no_upload_hvv` on ReBAR (`BAR1 > 512 MiB`), caps buffer windows (`VICTORY_CARD_BUFFERS_MIN_KB=256`, `VICTORY_WINDOW_KB=1024`, `VICTORY_DYNAMIC_SLOTS=393216`), and preloads caches cleanly via `--preload`.
- **One-Command SDK Fetcher (`linux/fetch-upscalers.sh`):** Downloads verified AMD FidelityFX v2.4.0 signed DLLs and NVIDIA Streamline v2.14.16 DLLs locally into `<runtime>/bin/`.

---

## Quick Start (Linux)

### 1. System Requirements

- **Rust toolchain** (`rustup`, matches `rust-toolchain.toml` — `1.98.1`)
- **Cross-compiler:** `cargo-xwin` (`x86_64-pc-windows-msvc`, recommended for full Streamline/DelayLoad support) or `mingw-w64-gcc`
- **Proton / Wine:** **Proton-CachyOS (`x86_64_v3`)** recommended (`ntsync` + `wineserver` rbtree + AVX2)
- **vkd3d-proton:** Bundled Proton `vkd3d-proton` or `vkd3d-proton master`
- **Utilities:** `curl`, `python3`, `gamemode`, optional `gamescope`, `mangohud`, and native `d3dcompiler_47.dll`

<details>
<summary>Install packages by distro (Fedora / Arch / Ubuntu)</summary>

**Fedora:**
```bash
sudo dnf install curl python3 gamemode gamescope winetricks cabextract
```

**Arch Linux / CachyOS:**
```bash
sudo pacman -S curl python gamemode gamescope winetricks
```

**Ubuntu / Debian:**
```bash
sudo apt install curl python3 gamemode gamescope winetricks cabextract
```

</details>

### 2. Build `victory.exe`

```bash
git clone https://github.com/itzwayago/VIctory-Tux.git
cd VIctory-Tux

# Cross-compile release binary with cargo-xwin -> target/x86_64-pc-windows-msvc/release/victory.exe
./linux/build.sh release --xwin --dest=./runtime/bin
```

### 3. Install Native Upscaler SDKs (Optional, Recommended)

```bash
# Downloads AMD FidelityFX SDK v2.4.0 signed DLLs (SHA-256 verified) + NVIDIA Streamline SDK v2.14.16
./linux/fetch-upscalers.sh --all --dest=./runtime/bin
```

Also ensure native Microsoft `d3dcompiler_47.dll` is present in `./runtime/bin/d3dcompiler_47.dll` or installed once via `WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47`.

### 4. Warm Shader Cache (Recommended on First Run / Update)

Because `v0.6.0` updates the DXIL translator (`VIctory-NVIDIA v2026.11.29.03`), the first launch builds a fresh shader/pipeline cache. Pre-translate once upfront:

```bash
./linux/play.sh --preload --game-dir=/path/to/title
```

### 5. Launch

```bash
# Default (Series S, 1080p output, DLSS Quality 720p->1080p, Frame Gen off for max base FPS)
./linux/play.sh --game-dir=/path/to/title

# Smooth 2x Frame Generation (FSR 3 FG on RTX 20/30 & AMD, DLSS-G on RTX 40/50)
./linux/play.sh framegen --game-dir=/path/to/title

# Higher base FPS on 8 GB GPUs (DLSS Balanced 626p->1080p, crisp output)
./linux/play.sh perf --game-dir=/path/to/title
```

---

## Launch Profiles & In-Game Controls

### Profiles

| Profile | Console Target | Upscaler & Render Scale | Notes |
|---|---|---|---|
| `balanced` *(default)* | `series-s` | DLSS `quality` (`1280x720 -> 1920x1080`) or Title FSR Path | Sharp 1080p output, lowest VRAM pressure, FG off |
| `framegen` | `series-s` | DLSS `quality` + **2× Frame Generation** | Auto-selects **FSR 3 FG 2×** (RTX 20/30/AMD) or **DLSS-G** (RTX 40/50), reserves 20% headroom (`TEXTURE_ROOM_PERCENT=80`) |
| `perf` / `fast` | `series-s` | DLSS `balanced` (`1113x626 -> 1920x1080`) | Extra GPU headroom without blurry 480p stretch |
| `perf720` / `turbo` | `series-s` | DLSS `performance` (`960x540 -> 1920x1080`) | Maximum GPU framerate while preserving 1080p HUD/AA |
| `1440p` / `series-x` / `sharp` | `series-x` | `VICTORY_NATIVE_1440P=1` + DLSS `quality` | Recommended for 12–24 GB GPUs |
| `safe` | `series-s` | Upscalers & Frame Gen off, conservative sync | Diagnostic fallback (`THIN=0`, `CARD_STEPS=0`, `WC_NO_BACK=0`, `INPLACE=0`) |

### Key Flags

| Flag | Effect |
|---|---|
| `--dlss[=quality\|balanced\|performance\|dlaa\|off]` | Configure NVIDIA DLSS SR (`dlaa` safely maps to `quality` on `series-s`) |
| `--dlss-preset=auto\|k\|j\|m\|l` | Override DLSS transformer/CNN preset (Tip: keep `default` or `k` on RTX 20/30; avoid `m`/`l` overhead) |
| `--fg` / `--no-fg` | Explicitly enable or disable 2× Frame Generation |
| `--fg-type=auto\|fsr\|dlss` | Force FSR 3 Frame Generation or DLSS Frame Generation |
| `--face-fix` | Re-enable compute pass `02384a60fda6f2d0` for cleaner decals/faces at extra GPU cost |
| `--pool-small` / `--sampled-evict` | Opt in to `VICTORY_POOL_SMALL=1` or `VICTORY_SAMPLED_EVICT=1` (both off by default against foliage flicker) |
| `--no-skip-rt-dead` / `--skip-probes` | Keep dead RT passes running, or skip 3 extra indirect light-probe shaders with `--lit` |
| `--sharp-1440p` | Run inside `gamescope -F fsr --sharpness 3` for crisp `1080p -> 1440p` output |
| `--mnk` | Enable Mouse & Keyboard (`VICTORY_MNK=1`, manages `<runtime>/bindings.ini`) |
| `--preload` / `--clear-shaders` | Pre-translate caches or reset translated shader/pipeline cache cleanly |
| `--lit` / `--no-lit` | Toggle ambient lighting fill (`VICTORY_AMBIENT=0.8`, `VICTORY_AMBIENT_AIR=1`) |
| `--rt` | Enable title ray-tracing passes (`VICTORY_BVH_MISS=0` and drops `nodxr`) |
| `--gamescope` / `--mangohud` / `--dry-run` | Optional Gamescope compositor, MangoHud overlay, or dry-run inspection |

### Hotkeys In-Game

- **`F1`** — Open/close live **Settings Menu** (`VICTORY_MENU_FILE` -> `<runtime>/victory-settings.txt`, applied at next launch alongside `bindings.ini` keybind editor)
- **`F3`** — Toggle live **Performance & Telemetry HUD**

---

## Linux & 8 GB NVIDIA Architecture

Running translated DX12 workloads on Linux with 8 GB Turing/Ampere GPUs requires handling driver quirks absent on Windows:

1. **Vulkan Extensions (`vkd3d-proton` on NVIDIA `620.x`):** `VKD3D_DISABLE_EXTENSIONS=VK_NV_raw_access_chains,VK_EXT_descriptor_heap` and `VKD3D_CONFIG=...,no_descriptor_heap` prevent shader warp hangs (`Xid 109`), descriptor-heap stalls, and early MMU faults (`Xid 13`).
2. **BAR1-Aware Upload Allocation:** `no_upload_hvv` is enabled automatically only when PCIe `BAR1 > 512 MiB` (Resizable BAR), protecting 256 MiB small-BAR1 GPUs (e.g. RTX 2060 SUPER) from pinned kernel memory exhaustion.
3. **8 GB Card & Copy Windows:** Sets `VICTORY_CARD_BUFFERS_MIN_KB=256`, `VICTORY_CARD_BUFFERS_MB=800`, `VICTORY_WINDOW_KB=1024`, `VICTORY_WINDOW_TAILS=1`, `VICTORY_PLACED_ORDER=1`, `VICTORY_DYNAMIC_SLOTS=393216`, `VICTORY_CARD_ROOM_FOR_TARGETS_MB=768`, `VICTORY_TEXTURE_ROOM_PERCENT=93` (`80` with FG), and enables `VICTORY_FILL_FREE_PIECES=1` (`pool::fits_free()`) + `VICTORY_BUDGET_PACK=1` + `VICTORY_SLOT_EVICT=1` + `VICTORY_ALLOCATOR_TRIM=1` so textures promote cleanly without `no room` stalls.
4. **SMT Topology & Kernel Sync:** Automatically builds `WINE_CPU_TOPOLOGY` in physical-sibling pairs, enables `PROTON_USE_NTSYNC=1`, and scales `VICTORY_PIPELINE_WORKERS` / `VICTORY_LAND_THREADS` by physical cores.
5. **Visual Cleanliness & Upscaler Sync:** Uses upstream `VICTORY_SOFT_VIEWS=copies`, `VICTORY_WC_NO_BACK=1`, `VICTORY_BVH_MISS=1`, `VICTORY_NAN_SCRUB=1`, `VICTORY_EARLY_DEPTH=1`, and `VICTORY_STREAMLINE_PRESENT=1` (when DLSS SR runs without Frame Gen) to avoid dark scenes, black/rainbow blobs, foliage flicker, and swapchain warnings.

---

## Repository Layout

- `apps/victory/` — CLI, `run`, `play`, `preload`, `warm`, `shader`, `translate`, `census`
- `crates/victory-{core,formats,game,gpu,hle,loader,shader}/` — Runtime engine synced to `VIctory-NVIDIA v2026.11.29.03`
- `linux/play.sh` — Unified Proton/`vkd3d-proton` launcher with GPU/VRAM/BAR1 auto-detection
- `linux/fetch-upscalers.sh` — Verified AMD FidelityFX v2.4.0 & NVIDIA Streamline v2.14.16 downloader
- `linux/build.sh` — Cross-compiler wrapper (`cargo-xwin` MSVC & MinGW)
- `tools/` — Log & benchmark helpers ([tools/bench_parse.py](tools/bench_parse.py), [tools/test_helper.py](tools/test_helper.py))
- `docs/` — [LINUX_GUIDE.md](docs/LINUX_GUIDE.md), [REJECTED.md](docs/REJECTED.md), [asset-policy.md](docs/asset-policy.md)

---

## Contributing & Asset Policy

All contributions must comply strictly with [docs/asset-policy.md](docs/asset-policy.md) and pass before merging:

```bash
cargo xtask policy
cargo test -p victory-shader -p victory-formats -p victory-core -p xtask
bash -n linux/play.sh linux/build.sh linux/fetch-upscalers.sh
```

See [CREDITS.md](CREDITS.md) for upstream authors and contributors across the VIctory ecosystem.
