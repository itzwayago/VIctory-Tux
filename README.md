<div align="center">

# VIctory-Tux

**High-FPS Linux build of the [VIctory](https://github.com/Marvisak/VIctory) Xbox Series runtime under Wine / Proton + vkd3d-proton — tuned for 8 GB+ NVIDIA & AMD GPUs**

[![CI](https://github.com/itzwayago/VIctory-Tux/actions/workflows/ci.yml/badge.svg)](https://github.com/itzwayago/VIctory-Tux/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/itzwayago/VIctory-Tux?include_prereleases&color=blue)](https://github.com/itzwayago/VIctory-Tux/releases)
[![Stars](https://img.shields.io/github/stars/itzwayago/VIctory-Tux?style=flat)](https://github.com/itzwayago/VIctory-Tux/stargazers)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPLv3%2B-blue.svg)](LICENSE)
[![Platform: Linux](https://img.shields.io/badge/Platform-Linux%20Wine%2FProton-orange.svg)](docs/LINUX_GUIDE.md)
[![Читать на русском](https://img.shields.io/badge/%D0%AF%D0%B7%D1%8B%D0%BA-%D0%A0%D1%83%D1%81%D1%81%D0%BA%D0%B8%D0%B9-red.svg)](README.ru.md)

[Quick Start](#quick-start-linux) · [Benchmarks](#measured-results-rtx-2060-super-8-gb-linux) · [Hardware Matrix](#hardware-support-matrix) · [Linux Guide](docs/LINUX_GUIDE.md) · [Rejected Flags](docs/REJECTED.md) · [Credits](CREDITS.md)

</div>

> **Legal Notice:** **This repository contains no game files, copyrighted assets, executable game data, or decryption keys.** You must supply your own legitimately obtained title dump. Check [docs/asset-policy.md](docs/asset-policy.md) before opening pull requests. This project is not affiliated with or endorsed by Microsoft or any game developer or publisher.

### At a Glance (`RTX 2060 SUPER 8 GB` · `i5-11400F` · `Linux 7.3.3`)

- **`2.41x` average FPS:** `6.47 -> 15.61 FPS avg` (peak **`21.7 FPS`**) at `936p x0.67 -> 1440p FSR`
- **`34.7x` smoother 1% lows:** `0.31 -> 10.75 FPS` (`-83%` average frame time: `379.0 -> 65.3 ms`)
- **Zero residency stalls:** `WAIT_RESIDENT` dropped from `52.2 s` to **`0.0 s`** (`0` `no-room` eviction loops)
- **Zero GPU hangs:** `0` `Xid 109`, `0` `DeviceLost`, `0` crashes over a continuous **10.7-minute** run (`7,791 MiB` VRAM plateau)

---

## Why VIctory-Tux

Running Xbox Series titles on Linux through `Wine + vkd3d-proton` hits bottlenecks that do not appear on native Windows 11:

1. **Wine `VirtualQuery` / `wineserver` contention:** `ntsync` and a patched `wineserver` (`rbtree` mapped-view lookup) cut per-frame lock stalls; `VirtualQuery` hole caching avoids ~13,000 queries/frame.
2. **8 GB VRAM + 256 MiB PCIe BAR1 starvation:** Aggressive upstream `1 MiB` card-buffer thresholds and oversized texture pools thrash 8 GB cards into `no-room` stalls and `52+ seconds` of `WAIT_RESIDENT` pauses. Lowering the threshold (`64 KiB` / `1 GiB` cap), enabling `4 KiB` placement reuse, reclaim, and room scaling (`92%`) drops `WAIT_RESIDENT` to **0.0 s** without losing textures or skin shading.
3. **NVIDIA proprietary Vulkan bugs (`620.x`):** `VK_NV_raw_access_chains`, `VK_EXT_descriptor_heap`, DXVK's default NVIDIA hiding inside D3D11/DXGI probes, and forced `Wave32->Wave64` expansion lists (`Xid 109` GPU hang / `DeviceLost`) require targeted runtime fixes (`c3ebb79`) and extension disables rather than blanket `SHADER_OPT` flags.
4. **DXIL -> SPIR-V / compute throughput:** Combining `INPLACE=1` (`VK_EXT_external_memory_host`), `ASYNC_SUBMIT=1` + `SUBMIT_FRAMES=2`, dynamic indirect mesh counts (`VICTORY_MESH_DYN_COUNTS=1`), conservative `SHADER_OPT=447`, renderer ports `1/6/7`, `AVX2` piece search/copies, `mimalloc`, and `gamescope` FSR upscaling turns a sub-7 FPS stuttery session into a smooth **15.6 FPS avg / up to 21.7 FPS** playable experience on a mid-range RTX 2060 SUPER 8 GB.

---

## Measured Results (RTX 2060 SUPER 8 GB, Linux)

**Test System (`2026-11-26 / 2026-11-27`):**
- **OS & Kernel:** Fedora 45 KDE Plasma (Wayland), Linux `7.3.3`
- **CPU & RAM:** Intel Core i5-11400F (6c/12t Rocket Lake, `WINE_CPU_TOPOLOGY` 1:1 physical-sibling order), 32 GB DDR4
- **GPU & Driver:** NVIDIA GeForce RTX 2060 SUPER 8 GB (`0x10de:0x1f06`, PCIe 3.0 x16, BAR1 256 MiB), NVIDIA `620.70.06`
- **Display:** `2560x1440 @ 180 Hz`
- **Compatibility Stack:** `Proton-CachyOS` (`11.0-20261125-base-242-g284a5cc3-x86_64_v3`, `ntsync`), `vkd3d-proton master` (`71cae091`, 3.2.0), `gamescope 3.16.29` (FSR sharpness 5 -> `2560x1440@180`), `gamemode`

### Baseline vs Final Release (`c3ebb79`)

| Metric | Baseline #0 (`fast`, 720p x0.67) | Release `c3ebb79` (`balanced`, 936p x0.67 -> 1440p FSR) | Improvement |
|---|---|---|---|
| **FPS avg** | `6.47` | **`15.61`** (min `7.3` / max **`21.7`**) | **`+141%` (`2.41x`)** |
| **FPS median** | `6.90` | **`15.60`** | **`+126%` (`2.26x`)** |
| **FPS p10** | `3.87` | **`13.18`** | **`+241%` (`3.41x`)** |
| **FPS 1% low** | `0.31` | **`10.75`** | **`+3368%` (`34.7x`)** |
| **Frame time median** | `144.3 ms` (avg `379.0 ms`) | **`64.1 ms`** (avg `65.3 ms`) | **`-56%` med / `-83%` avg** |
| **CPU prepare** (`copies` / `desc`) | `76.7 ms` (`37.5` / `35.1`) | **`34.8 ms`** (`14.9` / `15.1`) | **`-55%`** |
| **GPU settle wait** | `29.7 ms` | **`2.9 ms`** (`title mem read = 0.0 ms`) | **`-90%`** |
| **Copyback** | `26.4 ms` | `24.7 ms` | `-6%` |
| **`WAIT_RESIDENT`** | `52.2 s` total | **`0.0 s`** | Eliminated |
| **`no-room` texture evictions** | `75,500+` | **`0` / stable plateau** | Eliminated |
| **`vkd3d_wave64` / `Xid 109` / Crashes** | `2` / present / stalls | **`0` / `0` / `0`** | Clean |

> **Visual Quality Note:** Unlike `720p` baselines, `balanced` renders internally at `1664x936 * 0.67` (~`1115x627`) and upscales to native `2560x1440` through `gamescope` FSR (`-F fsr --fsr-sharpness 5`), delivering crisp HUD/edges and higher detail while still more than doubling average FPS.

### 10.7-Minute Endurance Run (`c3ebb79`, Live Gameplay)

Continuous session: **110 steady 3D telemetry windows**, 3 movement & camera-pan routes, up to `7,764 draws/frame`, **11.0 GB** streamed textures:

| Time | GPU Temp | Board Power | VRAM Used | System RAM Used / Avail | Notes |
|---|---|---|---|---|---|
| `T+105s` | `54.8°C` | `79.9 W` | `7,136 MiB` | `27.6 GiB` / `4.3 GiB` | Cold-to-warm load & courtyard |
| `T+200s` | `60.5°C` | `82.0 W` | `7,747 MiB` | — | Active movement & camera rotation |
| `T+445s` | `62.5°C` | `79.3 W` | `7,797 MiB` | — | Peak draw density (`7,764 draws/frame`) |
| `T+645s` | `63.0°C` | `81.8 W` | **`7,791 MiB`** (plateau) | `30.5 GiB` / `1.5 GiB` | P0 `1800 MHz`, `0` crashes, `0` DeviceLost |

*(One non-fatal `NVRM: intermapRegisterDmaMapping` notice occurred under `INPLACE=1` with zero rendering impact; if your kernel logs issues under `INPLACE=1`, use `VICTORY_INPLACE=0` or the `safe` preset.)*

---

## What Is Included in This Tree

- **Zero-Xid109 Wave32 Fix (`c3ebb79`):** Removed aggressive Wave64 expansion tables that hung Turing/Ampere GPUs (`Xid 109`), while keeping safe `wide_last` Wave32 scheduling.
- **Dynamic Mesh / Amplification Launch (`4cb22c4`):** Dynamic `GS_ALLOC_REQ` vertex/primitive counts (`VICTORY_MESH_DYN_COUNTS=1`) and fast safe-copy merges (`SHADER_OPT=447` bitmask).
- **8 GB VRAM Pool & Streaming Reclaim (`501939e`, `4474bd9`):** `4 KiB` placement alignment, dynamic slot bitsets, view buffer recycling, `92%` VRAM room cap, `64 KiB` card-buffer threshold, and `WAIT_RESIDENT=0` Wine default.
- **Renderer Ports & Async Pipeline (`3047515`, `e6835f1`, `3e3c9c6`, `05865b3`):** Renderer ports `1`, `6` (`PORT_GUARD=1`), `7` (`PORT_JOURNAL=1`), `PORT_CBV=1`, `INPLACE=1`, `ASYNC_SUBMIT=1`, `SUBMIT_FRAMES=2`, lockless texture reads, `AVX2` piece search, and `mimalloc`.
- **Wine / Linux Correctness (`88be30e`, `fxceless#927`, `avatarmanz#166`, `#151`, `#114`):** Working facial animations, persistent vkd3d-proton pipeline library, `VirtualQuery` hole caching, `WINE_CPU_TOPOLOGY` SMT mapping, and bounded compute-pipeline waits.
- **Universal Linux Tooling (`linux/`, `tools/`):**
  - [linux/play.sh](linux/play.sh) — auto-detects NVIDIA VRAM (`8 GB` / `12 GB` / `16 GB+`) or AMD RADV, reads physical CPU cores & SMT pairs from `/sys`, configures display resolution/refresh or headless `gamescope`, keeps last 5 save backups, and wraps `gamemoderun` safely **after** `gamescope --`.
  - [linux/build.sh](linux/build.sh) — builds `release` (ThinLTO + `x86-64-v3`) or `diag` via `cargo-xwin` or `mingw-w64-gcc`, fetching BCPack tables automatically.
  - [tools/bench_parse.py](tools/bench_parse.py) & [tools/test_helper.py](tools/test_helper.py) — A/B log analyzer (`fps`, `prep`, `GPU wait`, `copyback`, percentiles) and reproducible benchmark runner.

---

## Quick Start (Linux)

### 1. System Dependencies

- **Rust toolchain** (`rustup`, pinned via `rust-toolchain.toml`)
- **Windows cross-linker:** `cargo-xwin` (recommended) **or** `mingw-w64-gcc` (`x86_64-w64-mingw32-gcc`)
- **Standard utilities:** `curl`, `python3`, `gamescope`, `gamemode`, `winetricks` (or native `d3dcompiler_47.dll`)
- **Proton / Wine:** **Proton-CachyOS (`x86_64_v3`)** recommended for `ntsync` + `wineserver` rbtree + AVX2 (or `GE-Proton10-34` with patched `wineserver`)
- **vkd3d-proton:** `master` (`71cae091` or newer, with `dxil-spirv` recursion fix)

<details>
<summary>Install packages by distro (Fedora / Arch / Ubuntu)</summary>

**Fedora:**
```bash
sudo dnf install mingw64-gcc curl gamescope gamemode cabextract winetricks python3
```

**Arch Linux / CachyOS:**
```bash
sudo pacman -S mingw-w64-gcc curl gamescope gamemode winetricks python
```

**Ubuntu / Debian:**
```bash
sudo apt install gcc-mingw-w64-x86-64 curl gamescope gamemode winetricks python3
```

</details>

### 2. Build `victory.exe`

```bash
git clone https://github.com/itzwayago/VIctory-Tux.git
cd VIctory-Tux

# Build release executable (automatically runs linux/fetch-tables.sh)
./linux/build.sh release

# Optional: build with diagnostics enabled (used by tools/bench_parse.py)
./linux/build.sh diag
```

*(Need a custom copy location? Pass `--dest=/path/to/runtime/bin`. Want AVX-512 / host-specific codegen? Check [docs/LINUX_GUIDE.md](docs/LINUX_GUIDE.md) before passing `--native`.)*

### 3. Prepare Proton, `vkd3d-proton`, and `d3dcompiler_47.dll`

1. Place your **Proton-CachyOS (`x86_64_v3`)** directory in `~/.local/share/Steam/compatibilitytools.d/` (or `./proton-cachyos-nightly` / pass `--proton=/path/to/proton`).
2. *(Optional / Recommended for RT & latest dxil-spirv)* Place a built `vkd3d-proton-master` x64 folder containing `d3d12.dll` and `d3d12core.dll` in `./vkd3d-proton-master` or pass `--vkd3d=/path/to/x64`.
3. Provide native Microsoft **`d3dcompiler_47.dll`** once — either copy it to `./runtime/bin/d3dcompiler_47.dll` or install it into your prefix via `winetricks` (without it, movie/shader playback fails or renders black):
   ```bash
   WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47
   ```

### 4. Run

```bash
# Recommended default (balanced: Series S 1664x936 x0.67 + gamescope FSR + auto GPU)
./linux/play.sh balanced --game-dir=/path/to/your/title/dump --gamescope

# Maximum clarity (936p x0.75 + FSR)
./linux/play.sh sharp --game-dir=/path/to/your/title/dump

# Conservative stability preset if your setup hits issues with INPLACE / ASYNC_SUBMIT
./linux/play.sh safe --game-dir=/path/to/your/title/dump

# Inspect resolved paths, topology, GPU profile, and environment without launching
./linux/play.sh balanced --dry-run --game-dir=/path/to/your/title/dump
```

---

## Hardware Support Matrix & Launcher Auto-Detection

`linux/play.sh` automatically detects GPU vendor/VRAM (`nvidia-smi` / DRM `sysfs`) and physical CPU cores:

| Hardware Class | Auto `--gpu` Profile | Recommended Preset | Key Runtime Defaults |
|---|---|---|---|
| **NVIDIA 8 GB** (`RTX 2060S`, `3060 Ti`, `3070`, `4060`) | `nvidia-8gb` | `balanced --gamescope` | `CARD_BUFFERS=1024M` (`64K` min), `TEX_ROOM=92%`, `SPLIT_LDS_OPT=1`, `nodxr` |
| **NVIDIA 12 GB** (`RTX 3060 12GB`, `4070`, `4070S`) | `nvidia-12gb` | `sharp` or `1440p-fsr` | `CARD_BUFFERS=1536M`, `TEX_ROOM=94%`, `STAGE=256M`, `SPLIT_LDS_OPT=1` |
| **NVIDIA 16 GB+** (`RTX 4080`, `4090`, `5080`, `5090`) | `nvidia-16gb` | `sharp` or `1440p-fsr` | `CARD_BUFFERS=2048M`, `TEX_ROOM=94%`, `STAGE=384M`, `SPLIT_LDS_OPT=1` |
| **AMD RADV <= 8 GB** (`RX 6600`, `7600`) | `amd` | `balanced --gamescope` | `CARD_BUFFERS=1024M`, `TEX_ROOM=92%`, `STAGE=192M`, `SPLIT_LDS_OPT=0` |
| **AMD RADV 12–24 GB** (`RX 6800`, `7800 XT`, `7900 XT/XTX`) | `amd` | `sharp` / `1440p-fsr` (optional `--rt`) | `CARD_BUFFERS=2048M`, `TEX_ROOM=94%`, `STAGE=384M`, `SPLIT_LDS_OPT=0` |

| Flag / Detected Card | `CARD_BUFFERS_MIN` | `CARD_BUFFERS_MB` | `TEXTURE_ROOM_PERCENT` | `TEXTURE_STAGE_MB` | `SPLIT_LDS_OPT` |
|---|---|---|---|---|---|
| `--gpu=nvidia-8gb` (<= 9 GB) | `64 KiB` (`1 MiB` on `safe`) | `1024 MiB` | `92%` | `192 MiB` | `1` |
| `--gpu=nvidia-12gb` (`9..14 GB`) | `64 KiB` | `1536 MiB` | `94%` | `256 MiB` | `1` |
| `--gpu=nvidia-16gb` (`> 14 GB`) | `64 KiB` | `2048 MiB` | `94%` | `384 MiB` | `1` |
| `--gpu=amd` (RADV `<= 9 GB` / `> 9 GB`) | `64 KiB` | `1024` / `2048 MiB` | `92%` / `94%` | `192` / `384 MiB` | `0` |

| Preset | Console Target | Internal Resolution & Scale | Upscaler | Best Use Case |
|---|---|---|---|---|
| `balanced` *(default)* | `series-s` | `1664x936` (`0.67` -> `~1115x627`) | Optional / `--gamescope` FSR | Best FPS-to-sharpness ratio on 8 GB GPUs |
| `perf936` | `series-s` | `1664x936` (`0.58`) | Auto `gamescope` FSR | Extra FPS headroom with cleaner UI than 720p |
| `sharp` | `series-s` | `1664x936` (`0.75` -> `~1248x702`) | Auto `gamescope` FSR | Sharper image for 12 GB+ GPUs or still scenes |
| `1080p` / `1440p-fsr` | `series-s` | `1920x1080` (`0.67`) | Direct / Auto `gamescope` FSR | 1080p base sharpness |
| `fast` | `series-s` | `1280x720` (`0.67`) | Direct | Low-VRAM fallback |
| `turbo` | `series-s` | `1280x720` (`0.55`) | Direct | Minimal pixel fill load |
| `safe` | `series-s` | `1664x936` (`0.67`) | Direct | Debugging (`RELAY=1`, `INPLACE=0`, `SHADER_OPT=63`) |

---

## Documentation & Tooling

- **[docs/LINUX_GUIDE.md](docs/LINUX_GUIDE.md)** — Deep technical guide: NVIDIA `620.x` workarounds, `Proton-CachyOS` `v3` vs `v4-llvm` AVX-512 traps, `gamescope` `cap_sys_nice` & `gamemoderun`, headless benchmarking, thread budget, `VK_EXT_external_memory_host`, and kernel checks.
- **[docs/REJECTED.md](docs/REJECTED.md)** — Complete log of **17 tested flags, compiler passes, and configs that were rejected** (with exact failure modes, regressions, or `Xid` hangs).
- **[docs/architecture.md](docs/architecture.md)**, **[docs/findings.md](docs/findings.md)**, **[docs/fork-ray-tracing.md](docs/fork-ray-tracing.md)**, **[docs/replay.md](docs/replay.md)** — Runtime architecture and upstream research notes.
- **[docs/asset-policy.md](docs/asset-policy.md)** — Strict asset & policy rules enforced by `cargo xtask policy`.
- **[CREDITS.md](CREDITS.md)** — Upstream authors, forks, and community contributors whose work makes this possible.

### Benchmarking Tools

```bash
# Parse a runtime log and inspect frame/prep/GPU-wait/copyback percentiles
./tools/bench_parse.py runtime/logs/victory-*.log

# Compare two runs side-by-side
./tools/bench_parse.py --compare baseline.log candidate.log
```

## Troubleshooting & FAQ

<details>
<summary>Common Linux & Wine issues (black cutscenes, INPLACE=1 warnings, gamescope + gamemode, reporting benchmarks)</summary>

- **Black video / missing cutscenes or shader compile failures:** Wine's builtin `d3dcompiler_47` fails here. Copy native Microsoft `d3dcompiler_47.dll` into `./runtime/bin/d3dcompiler_47.dll` or install it via `WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47`.
- **Kernel `NVRM: intermapRegisterDmaMapping` notice or instability under `INPLACE=1`:** One harmless DMA notice was observed after 10+ minutes on `620.70.06` with zero visual impact. If your kernel/GPU hits stalls or errors, override with `VICTORY_INPLACE=0 ./linux/play.sh balanced` or test `./linux/play.sh safe`.
- **`gamemoderun` fails silently with `gamescope`:** On Fedora/Arch/Ubuntu `gamescope` often carries `cap_sys_nice=ep`, causing `ld.so` to strip `LD_PRELOAD` before `--`. `linux/play.sh` automatically places `gamemoderun` **after** `gamescope --`.
- **Sharing your FPS / hardware benchmark:** Run `./tools/bench_parse.py runtime/logs/victory-*.log` and submit your numbers via the **[Hardware & FPS Benchmark Report](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml)** issue template (never attach game files or screenshots).

</details>

---

## License

Licensed under **GPL-3.0-or-later** ([LICENSE](LICENSE)), matching upstream [VIctory](https://github.com/Marvisak/VIctory). External BCPack constant tables fetched by [linux/fetch-tables.sh](linux/fetch-tables.sh) are not stored in or distributed by this repository.
