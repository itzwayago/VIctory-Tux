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

### At a Glance (`v0.2.0` · `RTX 2060 SUPER 8 GB` · `i5-11400F` · `Linux 7.3.3`)

- **CPU bottleneck eliminated (`33–42 FPS` CPU ceiling):** `preparing` cut `76.7 -> 34.8 -> 20–24 ms` (`-70%`), `desc heap sync` `35.1 -> 15.1 -> 3.4 ms` (`desc asking 0.1 ms`), `copyback` `26.4 -> 6.1–12.3 ms`
- **99.94% fewer off-element view copies & 87% fewer GPU compares:** `VICTORY_SLOT_BIAS=1` (with `tbuffer_load_format_*` raw-view fix) + `VICTORY_TABLE_NAMED_ONLY=1` (`82k` slots skipped/frame)
- **Clean daylight & indoor visuals, zero `no-room` loops:** Selective `2048px+` mip-drop (`8 GB` profile), 3-tier priority `TextureQueue`, balanced bloom-free ambient fill, and `-41%` full-res post-FX bandwidth via `1280x720 x0.80 -> 1440p` `gamescope` FSR 4
- **Zero GPU hangs & full pipeline rendering:** `0` `Xid 109`, `0` `DeviceLost`, `0` crashes, `0` `no-room` evictions across interactive open-world driving (`up to 21.6–25.6 FPS`) and `4k–6k` draw indoor scenes (`up to 23.4 FPS`, `0` dropped host pipelines)

---

## Why VIctory-Tux

Running Xbox Series titles on Linux through `Wine + vkd3d-proton` hits bottlenecks that do not appear on native Windows 11:

1. **Wine `VirtualQuery`, `wineserver`, and descriptor-heap overhead:** `ntsync` + `wineserver` `rbtree` mapped-view lookup, `VirtualQuery` hole caching, and Wine `ucrtbase` `memcpy`/`memmove`/`RtlCopyMemory` hooks for `VICTORY_PORT_DESCRIPTORS=1` cut `desc heap sync` from `35.1 ms` to **`3.4 ms`** (`0.00 missed/frame` in steady state).
2. **8 GB VRAM + 256 MiB PCIe BAR1 starvation:** Combining `VICTORY_CARD_BUFFERS_MIN_KB=256` (`1 GiB` cap), `VICTORY_CARD_ROOM_FOR_TARGETS_MB=1024`, selective `VICTORY_TEXTURE_MIP_DROP=1` (`MIN_SIZE=2048` on 8 GB GPUs), `4 KiB` placement reuse, 3-tier `TextureQueue` prioritization, and `WAIT_RESIDENT=0` eliminates `52+ s` residency pauses and `no-room` eviction storms while keeping crisp textures and skin shading.
3. **NVIDIA proprietary Vulkan stability (`620.x`):** Disabling `VK_NV_raw_access_chains` and `VK_EXT_descriptor_heap`, removing forced `Wave32->Wave64` expansion lists (`c3ebb79`), narrowing `VICTORY_SKIP_RT=1` to hardware BVH/RT passes only, and removing `Xid 109`-triggering experimental passes deliver `0` `Xid 109` across heavy open-world and indoor scenes.
4. **DXIL -> SPIR-V, async readback, and GPU bandwidth:** `VICTORY_SLOT_BIAS=1`, `VICTORY_WC_NO_BACK=1`, `VICTORY_TEXBACK_ASYNC=1`, `VICTORY_TABLE_NAMED_ONLY=1`, `CopyBatch` lock-free view batching, `INPLACE=1`, `ASYNC_SUBMIT=1`, `VICTORY_MESH_DYN_COUNTS=1`, conservative `SHADER_OPT=447`, and `1280x720 x0.80 + gamescope FSR 4` unlock **33–42 FPS CPU headroom** so performance scales cleanly with GPU power.

---

## Measured Results (RTX 2060 SUPER 8 GB, Linux)

**Test System (`2026-11-26 / 2026-11-27`):**
- **OS & Kernel:** Fedora 45 KDE Plasma (Wayland), Linux `7.3.3`
- **CPU & RAM:** Intel Core i5-11400F (6c/12t Rocket Lake, `WINE_CPU_TOPOLOGY` 1:1 physical-sibling order), 32 GB DDR4
- **GPU & Driver:** NVIDIA GeForce RTX 2060 SUPER 8 GB (`0x10de:0x1f06`, PCIe 3.0 x16, BAR1 256 MiB), NVIDIA `620.70.06`
- **Display:** `2560x1440 @ 180 Hz`
- **Compatibility Stack:** `Proton-CachyOS` (`11.0-20261125-base-242-g284a5cc3-x86_64_v3`, `ntsync`), `vkd3d-proton master` (`71cae091`, 3.2.0), `gamescope 3.16.29` (FSR sharpness 4 -> `2560x1440@180`), `gamemode`

### CPU & GPU Pipeline Evolution (`Baseline #0` -> `v0.1.0` -> `v0.2.0`)

| Metric | Baseline #0 (`fast`, 720p x0.67) | `v0.1.0` (`c3ebb79`, 936p x0.67) | **`v0.2.0` (`balanced`, 720p x0.80–0.85 -> 1440p FSR 4)** | Total Gain vs Baseline |
|---|---|---|---|---|
| **CPU `preparing`** | `76.7 ms` | `34.8 ms` | **`20.0–24.0 ms`** (open world) / **`26–29 ms`** (4k–6k draws) | **`-70%`** |
| **CPU `desc heap sync`** | `35.1 ms` | `15.1 ms` (`asking 9.5 ms`) | **`3.4–3.5 ms`** (`asking 0.1 ms`, `0.00 missed`) | **`-90%`** |
| **CPU `copying back`** | `26.4 ms` | `24.7 ms` | **`6.1–8.2 ms`** (open world) / **`12.3 ms`** (dense indoor) | **`-53%` to `-77%`** |
| **`behind` async submit thread** | N/A | `43–53 ms` | **`23.5–31.7 ms`** (`33–42 FPS` CPU ceiling) | **`~2x` CPU headroom** |
| **Off-element view copies / frame** | `~2,000+` | `1,984` | **`1.3`** (`VICTORY_SLOT_BIAS=1`) | **`-99.94%`** |
| **GPU hash / compare passes** | `187 / 363` | `187 / 363` | **`12 / 56`** | **`-87%`** |
| **`WAIT_RESIDENT` / `no-room`** | `52.2 s` / `75,500+` | `0.0 s` / `0` | **`0.0 s` / `0`** (`0` refused buffers) | Eliminated |
| **Peak / Steady 3D FPS** | `6.47 avg` (`0.31` 1% low) | `15.61 avg` (`21.7 max`, ~900 dropped draws) | **`14.1–16.0 avg` / `21.6–25.6 max`** (open world), **`13.56 avg` / `23.4 max`** (`4k–6k` un-dropped indoor) | **`2.2x–2.5x` FPS, full scene** |
| **`vkd3d_wave64` / `Xid 109` / Crashes** | `2` / present / stalls | `0` / `0` / `0` | **`0` / `0` / `0`** (verified 6.2+ min live open-world driving + indoor) | Clean |

> **Visual Quality Note:** `balanced` (`1280x720 x0.80` + `gamescope -F fsr --sharpness 4`) renders `1024x576` internally while cutting full-res TAA2/post-FX/ambient bandwidth by `-41%` vs `1664x936`, producing razor-sharp HUD, signage, water, and skin shading on `1440p` monitors with zero bloom blowouts and zero `no-room` texture drops.

### Reference 10.7-Minute Endurance Run (`v0.1.0`, `c3ebb79`, Live Gameplay)

Continuous session: **110 steady 3D telemetry windows**, up to `7,764 draws/frame`, **11.0 GB** streamed textures:

| Time | GPU Temp | Board Power | VRAM Used | System RAM Used / Avail | Notes |
|---|---|---|---|---|---|
| `T+105s` | `54.8°C` | `79.9 W` | `7,136 MiB` | `27.6 GiB` / `4.3 GiB` | Cold-to-warm load |
| `T+200s` | `60.5°C` | `82.0 W` | `7,747 MiB` | — | Active movement & camera rotation |
| `T+445s` | `62.5°C` | `79.3 W` | `7,797 MiB` | — | Peak draw density (`7,764 draws/frame`) |
| `T+645s` | `63.0°C` | `81.8 W` | **`7,791 MiB`** (plateau) | `30.5 GiB` / `1.5 GiB` | P0 `1800 MHz`, `0` crashes, `0` DeviceLost |

*(On `v0.2.0`, selective `2048px+` mip-drop + `MIN_KB=256` drops steady VRAM even further to `~7,232 MiB` with `0` NVKMS sysmem fallback and `0` `Xid` across 6.2+ min live open-world driving.)*

---

## What Is Included in This Tree (`v0.2.0`)

- **Descriptor-Heap Port 2 on Wine (`VICTORY_PORT_DESCRIPTORS=1`):** Extended `ucrtbase` `memcpy`/`memmove`/`memcpy_s`/`RtlCopyMemory` and dynamic `GetProcAddress` wrapping cut `desc heap sync` by **-77%** (`15.1 -> 3.4 ms`, `0.00 missed/frame`).
- **Fixed Slot Bias (`VICTORY_SLOT_BIAS=1` v3) & Named-Only Tables (`VICTORY_TABLE_NAMED_ONLY=1`):** Handles `tbuffer_load_format_*` raw views and `Fetched`/`Phi`/`Select`/`Lanes`/`LanePhi` chains with zero HDR NaNs, cutting off-element view copies by **-99.94%** and skipping `~82k` descriptor table slots/frame.
- **Zero-Copyback WC Buffers & Fast Async Readback (`VICTORY_WC_NO_BACK=1`, `VICTORY_TEXBACK_ASYNC=1`, `Vice-Tay` opts):** Reusable `TilingCache` + async writer scratch, in-place `shadow::joined()`, zero-alloc `land_card`, and lock-free `CopyBatch` / `make_listed_batched` cut `copying back` from `24.7 ms` to **`6.1–12.3 ms`**.
- **Balanced Lighting & Clean Visuals:** Soft direct-sun bloom compression, screen-edge clamped depth/SSAO sampling (`ambient.rs`), 3-tier priority `TextureQueue` with O(n) partitioning, selective `2048px+` mip-drop (`8 GB` profile), narrowed hardware-only `VICTORY_SKIP_RT=1`, and clean `dropped` pipeline counters.
- **Zero-Xid109 Wave32 & Renderer Core (`c3ebb79`+):** Safe `wide_last` Wave32 scheduling, dynamic `GS_ALLOC_REQ` mesh counts (`VICTORY_MESH_DYN_COUNTS=1`), `SHADER_OPT=447`, `INPLACE=1`, `ASYNC_SUBMIT=1`, `PORT_GUARD=1`, `PORT_JOURNAL=1`, `PORT_CONSTANTS=1`, `AVX2` piece search, and `mimalloc`.
- **Universal Linux Tooling (`linux/`, `tools/`):**
  - [linux/play.sh](linux/play.sh) — auto-detects NVIDIA VRAM (`8 GB` / `12 GB` / `16 GB+`) or AMD RADV, physical CPU cores & SMT pairs, display resolution/refresh or headless `gamescope` FSR 4, keeps last 5 save backups, and places `gamemoderun` safely **after** `gamescope --`.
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
2. *(Optional / Recommended for latest dxil-spirv)* Place a built `vkd3d-proton-master` x64 folder containing `d3d12.dll` and `d3d12core.dll` in `./vkd3d-proton-master` or pass `--vkd3d=/path/to/x64`.
3. Provide native Microsoft **`d3dcompiler_47.dll`** once — either copy it to `./runtime/bin/d3dcompiler_47.dll` or install it into your prefix via `winetricks` (without it, movie/shader playback fails or renders black):
   ```bash
   WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47
   ```

### 4. Run

```bash
# Recommended default (balanced: 1280x720 x0.80 + auto gamescope FSR sharpness 4 + auto GPU)
./linux/play.sh balanced --game-dir=/path/to/your/title/dump

# Maximum FPS with crisp FSR scaling (1280x720 x0.70 + FSR 4)
./linux/play.sh perf720 --game-dir=/path/to/your/title/dump

# Higher base resolution for 12 GB+ GPUs (1664x936 x0.67 + FSR 4)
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
| **NVIDIA 8 GB** (`RTX 2060S`, `3060 Ti`, `3070`, `4060`) | `nvidia-8gb` | `balanced` or `perf720` | `MIN_KB=256`, `CARD_BUFFERS=1024M`, `MIP_DROP=1 (2048)`, `TEX_ROOM=92%`, `SPLIT_LDS_OPT=1`, `SKIP_RT=1`, `nodxr` |
| **NVIDIA 12 GB** (`RTX 3060 12GB`, `4070`, `4070S`) | `nvidia-12gb` | `sharp` or `1440p-fsr` | `MIN_KB=256`, `CARD_BUFFERS=1536M`, `MIP_DROP=0`, `TEX_ROOM=94%`, `STAGE=256M`, `SPLIT_LDS_OPT=1` |
| **NVIDIA 16 GB+** (`RTX 4080`, `4090`, `5080`, `5090`) | `nvidia-16gb` | `sharp` or `1440p-fsr` | `MIN_KB=256`, `CARD_BUFFERS=2048M`, `MIP_DROP=0`, `TEX_ROOM=94%`, `STAGE=384M`, `SPLIT_LDS_OPT=1` |
| **AMD RADV <= 8 GB** (`RX 6600`, `7600`) | `amd` | `balanced` or `perf720` | `MIN_KB=256`, `CARD_BUFFERS=1024M`, `MIP_DROP=1 (2048)`, `TEX_ROOM=92%`, `STAGE=192M`, `SPLIT_LDS_OPT=0` |
| **AMD RADV 12–24 GB** (`RX 6800`, `7800 XT`, `7900 XT/XTX`) | `amd` | `sharp` / `1440p-fsr` (optional `--rt`) | `MIN_KB=256`, `CARD_BUFFERS=2048M`, `MIP_DROP=0`, `TEX_ROOM=94%`, `STAGE=384M`, `SPLIT_LDS_OPT=0` |

| Preset | Console Target | Output & Internal Scale | Upscaler | Best Use Case |
|---|---|---|---|---|
| `balanced` *(default)* | `series-s` | `1280x720` (`0.80` -> `~1024x576`) | Auto `gamescope` FSR 4 | Best FPS-to-sharpness ratio & `0 no-room` on 8 GB GPUs |
| `perf720` / `fast` | `series-s` | `1280x720` (`0.70` -> `~896x504`) | Auto `gamescope` FSR 4 | Maximum GPU headroom in open-world scenes |
| `perf936` | `series-s` | `1664x936` (`0.60` -> `~998x562`) | Auto `gamescope` FSR 4 | Higher HUD base resolution |
| `sharp` | `series-s` | `1664x936` (`0.67` -> `~1115x627`) | Auto `gamescope` FSR 4 | Extra sharpness on 12 GB+ GPUs |
| `1080p` / `1440p-fsr` | `series-s` | `1920x1080` (`0.67`) | Direct / Auto `gamescope` FSR 4 | 1080p base sharpness for high-end GPUs |
| `turbo` | `series-s` | `1280x720` (`0.55`) | Direct | Minimal pixel fill load |
| `safe` | `series-s` | `1664x936` (`0.67`) | Direct | Debugging (`RELAY=1`, `INPLACE=0`, `FETCH_CHECK=1`, `SHADER_OPT=63`) |

---

## Documentation & Tooling

- **[docs/LINUX_GUIDE.md](docs/LINUX_GUIDE.md)** — Deep technical guide: NVIDIA `620.x` workarounds, `Proton-CachyOS` `v3` vs `v4-llvm` AVX-512 traps, `PORT_DESCRIPTORS` / `SLOT_BIAS` / `WC_NO_BACK` tuning, `gamescope` `cap_sys_nice` & `gamemoderun`, headless benchmarking, and thread budget.
- **[docs/REJECTED.md](docs/REJECTED.md)** — Complete log of **28 tested flags, compiler passes, and configs that were rejected** (with exact failure modes, regressions, visual artifacts, or `Xid` hangs).
- **[docs/architecture.md](docs/architecture.md)**, **[docs/findings.md](docs/findings.md)**, **[docs/fork-ray-tracing.md](docs/fork-ray-tracing.md)**, **[docs/replay.md](docs/replay.md)** — Runtime architecture and upstream research notes.
- **[docs/asset-policy.md](docs/asset-policy.md)** — Strict asset & policy rules enforced by `cargo xtask policy`.
- **[CREDITS.md](CREDITS.md)** — Upstream authors, forks, and community contributors whose work makes this possible.

### Benchmarking Tools

```bash
# Parse a runtime log and inspect frame/prep/GPU-wait/copyback percentiles
./tools/bench_parse.py runtime/logs/run-*.log

# Compare two runs side-by-side
./tools/bench_parse.py --compare baseline.log candidate.log
```

## Troubleshooting & FAQ

<details>
<summary>Common Linux & Wine issues (black cutscenes, INPLACE=1 warnings, gamescope + gamemode, reporting benchmarks)</summary>

- **Black video / missing cutscenes or shader compile failures:** Wine's builtin `d3dcompiler_47` fails here. Copy native Microsoft `d3dcompiler_47.dll` into `./runtime/bin/d3dcompiler_47.dll` or install it via `WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47`.
- **Kernel `NVRM: intermapRegisterDmaMapping` notice or instability under `INPLACE=1`:** One harmless DMA notice can appear on `620.70.06` with zero visual impact. If your kernel/GPU hits stalls or errors, override with `VICTORY_INPLACE=0 ./linux/play.sh balanced` or test `./linux/play.sh safe`.
- **`gamemoderun` fails silently with `gamescope`:** On Fedora/Arch/Ubuntu `gamescope` often carries `cap_sys_nice=ep`, causing `ld.so` to strip `LD_PRELOAD` before `--`. `linux/play.sh` automatically places `gamemoderun` **after** `gamescope --`.
- **Sharing your FPS / hardware benchmark:** Run `./tools/bench_parse.py runtime/logs/run-*.log` and submit your numbers via the **[Hardware & FPS Benchmark Report](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml)** issue template (never attach game files or screenshots).

</details>

---

## License

Licensed under **GPL-3.0-or-later** ([LICENSE](LICENSE)), matching upstream [VIctory](https://github.com/Marvisak/VIctory). External BCPack constant tables fetched by [linux/fetch-tables.sh](linux/fetch-tables.sh) are not stored in or distributed by this repository.
