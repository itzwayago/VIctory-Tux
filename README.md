# VIctory-Tux

**Linux / Proton compatibility runtime for Xbox Series titles.** Run your own supported game files with Wine, vkd3d-proton and a Vulkan driver.

[Stable 0.8.0](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.8.0) · [0.10.0 nightly](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.10.0-nightly.20261225.5) · [Testers wanted](https://github.com/itzwayago/VIctory-Tux/issues/3) · [Benchmark report](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) · [Report a bug](https://github.com/itzwayago/VIctory-Tux/issues/new?template=bug-report.yml)

![The VIctory-Tux launcher with Tux in aviators on the Play page](https://github.com/itzwayago/VIctory-Tux/releases/download/v0.9.0-nightly.20261225.4/VIctory-Tux-04-Play.png)

## Nightly 05: a new engine for Radeon and GeForce

Tux now has a second engine, based on Vodka Continued. It covers Radeon and GeForce and supports ray tracing, DLSS, FSR and frame generation. Ray tracing code is found and translated on your PC, so the package contains no shaders from the game. The previous runtime is still included as the classic engine, one switch away in the launcher.

## Help test 0.10.0 on Linux

I no longer have the Fedora and RTX 2060 SUPER setup I used for the November releases. The new build passes its automated checks, but I haven't run a game with it and have no FPS numbers yet. I'd like to hear from Radeon and GeForce users, and from anyone with 8 GB of VRAM, a Steam Deck or an Intel Arc card.

Try a short drive with frame generation off, then [leave a comment in the testing thread](https://github.com/itzwayago/VIctory-Tux/issues/3). A failed launch is useful feedback too.

| Choose a build | What you get |
| --- | --- |
| [Stable 0.8.0](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.8.0) | The November release, Linux launcher and original 8 GB profiles. The setup guide below applies to this branch. |
| [Nightly 05](https://github.com/itzwayago/VIctory-Tux/releases/tag/v0.10.0-nightly.20261225.5) | A separate portable package with both engines, the new launcher and local frame reports. Use a fresh directory. |

[Testing instructions](https://github.com/itzwayago/VIctory-Tux/blob/nightly/2026-12-25/docs/NIGHTLY.md) · [Linux guide](docs/LINUX_GUIDE.md) · [Stable changelog](CHANGELOG.md) · [Credits](CREDITS.md) · [License](LICENSE) · [Russian guide](README.ru.md)

## Stable 0.8.0 setup and November results

The measurements below are from the previous test machine. They do not predict nightly performance.

> **Legal Notice:** **This repository contains no title files, copyrighted assets, executable title data, or decryption keys.** You must supply your own legitimately obtained title files. See [docs/asset-policy.md](docs/asset-policy.md) before opening pull requests. This project is not affiliated with or endorsed by Microsoft or any publisher.

---

## One-Command Install

No Rust compiler or manual SDK downloads required. Run:

```bash
curl -fsSL https://raw.githubusercontent.com/itzwayago/VIctory-Tux/main/linux/install.sh | bash
```

Or from a cloned repository:

```bash
git clone https://github.com/itzwayago/VIctory-Tux.git
cd VIctory-Tux
./linux/install.sh
```

What [`linux/install.sh`](linux/install.sh) automates:
1. Downloads the latest prebuilt `victory.exe` from [GitHub Releases](https://github.com/itzwayago/VIctory-Tux/releases) into `<runtime>/bin/victory.exe`.
2. Runs [`linux/fetch-upscalers.sh`](linux/fetch-upscalers.sh) to fetch and SHA-256 verify official **AMD FidelityFX SDK v2.4.0** (FSR 3.1.6 FG & Upscaler) and **NVIDIA Streamline SDK v2.14.16** (DLSS) DLLs locally.
3. Detects installed **Proton** (`Proton-CachyOS`, `GE-Proton`, or Steam `Proton - Experimental`) and checks/installs `d3dcompiler_47.dll`.
4. Registers **`VIctory-Tux Launcher`** (`~/.local/share/applications/victory-tux.desktop`) in your desktop application menu.

---

## Native Linux GUI Launcher

Open **`VIctory-Tux Launcher`** from your application menu, or run:

```bash
./linux/launcher.sh
```

[`linux/victory-launcher.py`](linux/victory-launcher.py) provides a dark-themed PySide6 interface (with PyQt6 / tkinter fallback):
- **Auto-detected hardware bar:** Displays GPU, VRAM, PCIe `BAR1` size, CPU threads / RAM, and active Proton build.
- **5 clickable profile cards:** `framegen` (Recommended for 8 GB), `perf`, `balanced`, `1440p`, and `safe`.
- **Toggles & upscalers:** Choose DLSS / FSR 2 / FSR 3 / Native, Frame Generation backend (`auto` / `fsr` / `dlss`), `--skip-probes`, `--sharp-1440p`, `--mnk`, `--rt`, `--sampled-evict`, `--face-fix`, MangoHud, Gamescope, and custom flags.
- **Readiness pills & maintenance actions:** Live status checks for `victory.exe`, `Game EXE`, `FSR 3.1 FG`, `DLSS DLLs`, `d3dcompiler_47`, and `Proton`, plus one-click buttons to update `victory.exe`, fetch SDKs, preload shaders, edit `bindings.ini`, open logs, dry-run, stop Wine cleanly, and watch live streaming logs.

---

## Verified Benchmarks (RTX 2060 SUPER 8 GB, Linux)

Measured on Linux (`driver 620.70.06`, `256 MiB BAR1`, `1920x1080` output, synchronized onto `VIctory-NVIDIA v2026.11.29.05` with zero shader-cache invalidation from `v0.6.0`):

| Build / Profile | Scaling & Frame Gen | Base FPS (med / max) | Presented FPS (with FG) | GPU Frame Time | `WAIT_RESIDENT` Pauses | `fits_free` Admitted | `no_room` Events | Crashes / Xid |
|---|---|---|---|---|---|---|---|---|
| **`v0.6.0` `balanced`** | DLSS Quality `720p -> 1080p`, FG off | `10.9` steady med | — | `~72–85 ms` | `22.1 s` (`28,800x`) | `0` | `293,500` | `0 / 0` |
| **`v0.8.0` `balanced`** | DLSS Quality `720p -> 1080p`, FG off | **`9.56`** / `14.14` | — | `80.5 ms` | **`1.5 s`** (`5,600x`) | **`36,000`** | **`11,000`** | `0 / 0` |
| **`v0.8.0` `framegen`** | DLSS Quality `720p -> 1080p` + FSR 3.1 FG 2x | **`9.58`** / `13.65` | **~19–20 FPS** | `80.6 ms` | **`0.9 s`** (`5,600x`) | **`40,000`** | **`10,000`** | `0 / 0` |
| **`v0.8.0` `framegen --skip-probes`** *(Recommended)* | DLSS Quality `720p -> 1080p` + FSR 3.1 FG 2x | **`9.79`** / `14.09` | **~20–21 FPS** (`FG: 20.8–21.0`) | **`73.6 ms`** (`-7.0 ms`) | **`0.7 s`** (`5,600x`) | **`38,500`** | **`9,500`** | `0 / 0` |
| **`v0.8.0` `perf --fg --skip-probes`** | DLSS Balanced `626p -> 1080p` + FSR 3.1 FG 2x | **`9.45`** / `14.32` | **~19–22 FPS** (`FG: 21.6`) | `75.5 ms` | **`1.0 s`** (`5,800x`) | **`39,500`** | **`10,000`** | `0 / 0` |

Key wins verified in telemetry & live capture:
- **`WAIT_RESIDENT` reduced 93–97% (`22.1 s -> 0.7–1.5 s`):** [`pool::fits_free()`](crates/victory-gpu/src/pool.rs) + `VICTORY_FILL_FREE_PIECES=1` and tuned 8 GB headroom (`800 MB` card buffers, `768 MB` targets reserve, `93%` non-FG / `80%` FG texture room) admit **`36,000–40,000`** textures into free gaps instead of holding thousands back.
- **`--skip-probes` + Dead-RT Bypass:** Cuts median GPU pass time by **`-7.0 ms`** (`80.6 -> 73.6 ms`) on RTX 2060 SUPER while keeping clean indoor/outdoor lighting and crisp character textures.
- **FSR 3.1.6 Frame Gen on RTX 20/30 & AMD:** Smooth 2× interpolation works reliably under Proton + `vkd3d-proton` with `0` failed prepare dispatches.

---

## Highlights in `v0.8.0` (including `v0.7.0` engine stack)

- **One-Command Installer & Native GUI Launcher:** [`linux/install.sh`](linux/install.sh), [`linux/launcher.sh`](linux/launcher.sh), and [`linux/victory-launcher.py`](linux/victory-launcher.py).
- **Updated Log & Benchmark Tooling:** [`tools/bench_parse.py`](tools/bench_parse.py) now parses `v2026.11.29.05` `memory now:`, `the texture queue's room:`, `fits_free`, `held back`, `DLSS per frame`, and `FSR 3 frame generation` lines directly.
- **Upstream `VIctory-NVIDIA v2026.11.29.05` + Dead-RT Bypass:** Enables `VICTORY_RT_SKIP_DEAD=1`, `VICTORY_RT_SKIP_GATHER_COPY=1`, `VICTORY_DUE_INDEX=1`, `VICTORY_FILL_TITLE=1`, and 10 community CPU/write-watch/copy speedup PRs while keeping `crates/victory-shader/` untouched (no shader rebuild needed when updating from `v0.6.0`).
- **In-Game `F1` Menu, `F3` HUD & `--mnk`:** Live runtime tuning (`<runtime>/victory-settings.txt`), `bindings.ini` Mouse & Keyboard support, and real-time telemetry HUD.
- **8 GB NVIDIA & Linux Small-BAR1 OOM Protection:** Disables `VK_NV_raw_access_chains` and `VK_EXT_descriptor_heap`, sets `no_descriptor_heap`, gates `no_upload_hvv` on ReBAR (`BAR1 > 512 MiB`), spreads threads via `WINE_CPU_TOPOLOGY`, and enforces `PROTON_USE_NTSYNC=1`.

---

<details>
<summary>Build From Source & Manual Setup (Optional — Rust 1.98.1 + cargo-xwin)</summary>

### 1. System Requirements
- **Rust toolchain** (`rustup`, matches `rust-toolchain.toml` — `1.98.1`)
- **Cross-compiler:** `cargo-xwin` (`x86_64-pc-windows-msvc`, recommended for full Streamline/DelayLoad support) or `mingw-w64-gcc`
- **Proton / Wine:** **Proton-CachyOS (`x86_64_v3`)**, `GE-Proton`, or Steam `Proton - Experimental`
- **Utilities:** `curl`, `python3` (`python3-pyside6` optional for GUI), `gamemode`, optional `gamescope`, `mangohud`, and native `d3dcompiler_47.dll`

```bash
git clone https://github.com/itzwayago/VIctory-Tux.git
cd VIctory-Tux

# Cross-compile release binary with cargo-xwin -> target/x86_64-pc-windows-msvc/release/victory.exe
./linux/build.sh release --xwin --dest=./runtime/bin

# Fetch AMD FidelityFX v2.4.0 & NVIDIA Streamline v2.14.16 DLLs locally
./linux/fetch-upscalers.sh --all --dest=./runtime/bin

# Warm shader cache before first play session
./linux/play.sh --preload --game-dir=/path/to/title
```

</details>

---

## Launch Profiles & In-Game Controls

### Profiles

| Profile | Console Target | Upscaler & Render Scale | Notes |
|---|---|---|---|
| `framegen` *(Recommended for 8 GB)* | `series-s` | DLSS `quality` (`1280x720 -> 1920x1080`) + **2× Frame Generation** | Auto-selects **FSR 3 FG 2×** (RTX 20/30/AMD) or **DLSS-G** (RTX 40/50), reserves 20% headroom (`TEXTURE_ROOM_PERCENT=80`) |
| `balanced` *(CLI default)* | `series-s` | DLSS `quality` (`1280x720 -> 1920x1080`) or Title FSR Path | Sharp 1080p native cadence, lowest latency, FG off |
| `perf` / `fast` | `series-s` | DLSS `balanced` (`1113x626 -> 1920x1080`) | Extra GPU headroom without blurry 480p stretch |
| `perf720` / `turbo` | `series-s` | DLSS `performance` (`960x540 -> 1920x1080`) | Maximum GPU framerate while preserving 1080p HUD/AA |
| `1440p` / `series-x` / `sharp` | `series-x` | `VICTORY_NATIVE_1440P=1` + DLSS `quality` | Recommended for 12–24 GB GPUs |
| `safe` | `series-s` | Upscalers & Frame Gen off, conservative sync | Diagnostic fallback (`THIN=0`, `CARD_STEPS=0`, `WC_NO_BACK=0`, `INPLACE=0`) |

### Key Flags

| Flag | Effect |
|---|---|
| `--dlss[=quality\|balanced\|performance\|dlaa\|off]` | Configure NVIDIA DLSS SR (`dlaa` safely maps to `quality` on `series-s`) |
| `--dlss-preset=auto\|k\|j\|m\|l` | Override DLSS preset (Tip: keep `default` or `k` on RTX 20/30; avoid `m`/`l` overhead) |
| `--fg` / `--no-fg` | Explicitly enable or disable 2× Frame Generation |
| `--fg-type=auto\|fsr\|dlss` | Force FSR 3 Frame Generation or DLSS Frame Generation |
| `--skip-probes` | Skip 3 indirect light-probe compute passes when `--lit` is active (`-7.0 ms` GPU time on RTX 2060 SUPER) |
| `--no-skip-rt-dead` | Keep dead ray-tracing passes active (skipped by default when `--rt` is off) |
| `--sharp-1440p` | Run inside `gamescope -F fsr --sharpness 3` for crisp `1080p -> 1440p` output |
| `--face-fix` | Re-enable compute pass `02384a60fda6f2d0` for cleaner decals/faces at extra GPU cost |
| `--pool-small` / `--sampled-evict` | Opt in to `VICTORY_POOL_SMALL=1` or `VICTORY_SAMPLED_EVICT=1` (both off by default against foliage flicker) |
| `--mnk` | Enable Mouse & Keyboard (`VICTORY_MNK=1`, manages `<runtime>/bindings.ini`) |
| `--preload` / `--clear-shaders` | Pre-translate caches or reset translated shader/pipeline cache cleanly |
| `--lit` / `--no-lit` / `--rt` | Toggle ambient lighting fill or title ray-tracing passes |
| `--gamescope` / `--mangohud` / `--dry-run` | Optional Gamescope compositor, MangoHud overlay, or dry-run inspection |

### Hotkeys In-Game

- **`F1`** — Open/close live **Settings Menu** (`VICTORY_MENU_FILE` -> `<runtime>/victory-settings.txt`, including `bindings.ini` keybind editor)
- **`F3`** — Toggle live **Performance & Telemetry HUD**

---

## Linux & 8 GB NVIDIA Architecture

1. **Vulkan Extensions (`vkd3d-proton` on NVIDIA `620.x`):** `VKD3D_DISABLE_EXTENSIONS=VK_NV_raw_access_chains,VK_EXT_descriptor_heap` and `VKD3D_CONFIG=...,no_descriptor_heap` prevent shader warp hangs (`Xid 109`), descriptor-heap stalls, and early MMU faults (`Xid 13`).
2. **BAR1-Aware Upload Allocation:** `no_upload_hvv` is enabled automatically only when PCIe `BAR1 > 512 MiB` (Resizable BAR), protecting 256 MiB small-BAR1 GPUs from pinned kernel memory exhaustion.
3. **8 GB Card & Copy Windows:** Sets `VICTORY_CARD_BUFFERS_MIN_KB=256`, `VICTORY_CARD_BUFFERS_MB=800`, `VICTORY_WINDOW_KB=1024`, `VICTORY_WINDOW_TAILS=1`, `VICTORY_PLACED_ORDER=1`, `VICTORY_DYNAMIC_SLOTS=393216`, `VICTORY_CARD_ROOM_FOR_TARGETS_MB=768`, `VICTORY_TEXTURE_ROOM_PERCENT=93` (`80` with FG), and enables `VICTORY_FILL_FREE_PIECES=1` (`pool::fits_free()`) + `VICTORY_BUDGET_PACK=1` + `VICTORY_SLOT_EVICT=1` + `VICTORY_ALLOCATOR_TRIM=1`.
4. **SMT Topology & Kernel Sync:** Automatically builds `WINE_CPU_TOPOLOGY` in physical-sibling pairs, enables `PROTON_USE_NTSYNC=1`, and scales `VICTORY_PIPELINE_WORKERS` / `VICTORY_LAND_THREADS` by physical cores.
5. **Visual Cleanliness & Upscaler Sync:** Uses upstream `VICTORY_SOFT_VIEWS=copies`, `VICTORY_WC_NO_BACK=1`, `VICTORY_BVH_MISS=1`, `VICTORY_NAN_SCRUB=1`, `VICTORY_EARLY_DEPTH=1`, and `VICTORY_STREAMLINE_PRESENT=1` (when DLSS SR runs without Frame Gen).

---

## Repository Layout

- `apps/victory/` — CLI, `run`, `play`, `preload`, `warm`, `shader`, `translate`, `census`
- `crates/victory-{core,formats,game,gpu,hle,loader,shader}/` — Runtime engine synced to `VIctory-NVIDIA v2026.11.29.05`
- `linux/install.sh` — One-command Linux installer (release `victory.exe`, SDK DLLs, `.desktop` shortcut)
- `linux/launcher.sh` & `linux/victory-launcher.py` — Native PySide6 GUI launcher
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
cargo test -p victory-formats -p victory-shader -p victory-core -p victory-pipeline -p xtask
bash -n linux/play.sh linux/build.sh linux/fetch-tables.sh linux/fetch-upscalers.sh linux/install.sh linux/launcher.sh
python3 -m py_compile tools/bench_parse.py tools/test_helper.py linux/victory-launcher.py
```

See [CREDITS.md](CREDITS.md) for upstream authors and contributors across the VIctory ecosystem.
