# Changelog

All notable changes to **VIctory-Tux** are documented in this file.

## [v0.10.0-nightly.20261225.5] - 2026-12-25

No game has been run with this build and nothing about its speed has been measured. Please [report a run](docs/NIGHTLY.md#nightly-05-the-tux-engine), including one that fails to start.

- Added the Tux engine, based on Vodka Continued 1.0.2, for GeForce and Radeon. It is the default. The runtime of Nightly 04 stays available with `--engine=classic` or in the launcher under Graphics.
- Ray tracing works from programs translated on your PC. Tux finds the ray traversal in each program and turns it into a DXIL inline ray query, so no replacement shaders are included.
- The Tux engine has its own saves, shader cache and key bindings. The first start copies the classic saves and leaves the originals alone.
- Added `--no-rt`, `--simple-loops` and launcher switches for them.
- `--bench` records exact frame times in both engines, and reports compare them with each other.
- Added `linux/fetch-compiler.sh`, which fetches the tested shader compiler from Microsoft and checks it. The installer uses it when cabextract is installed.
- The installer checks both executables before replacing either.

## [v0.9.0-nightly.20261225.4] - 2026-12-25

Linux gameplay is unverified. The shader cache is rebuilt once after this update. Please [compare two runs](docs/NIGHTLY.md#compare-the-shaders) on Radeon or GeForce.

- One adaptive screen shadow program that the translator refused now translates on Radeon and GeForce. All 2,682 compute programs of the tested pack pass DXIL validation in both modes.
- On Radeon, arithmetic repeated in sibling branches of the light probe ray setup is computed once, and negated branch conditions are simplified.
- On Radeon, group barriers no longer wait for buffer writes in programs that cannot have made any. On GeForce this is opt-in with `VICTORY_SHADER_OPT=959`.
- Redesigned the launcher: original poster artwork and lettering, tabs along the top, flat settings pages and a launch bar on every page.
- Added `--previous-shaders` and a launcher switch that restore the Nightly 03 translation in a separate cache.
- Added `--keep-targets` and a launcher switch that ask the driver to move textures out of VRAM before render targets.
- Offline shader translation now applies the same per-program rules as the runtime.
- Removed cache key entries for switches that no longer exist.

## [v0.9.0-nightly.20261225.3] - 2026-12-25

Linux gameplay is unverified. Please [compare two runs](docs/NIGHTLY.md#test-one-change-at-a-time) on Radeon or GeForce and report regressions.

- Added opt-in split frame pacing for capped direct presents and a separate Wine memory reservation experiment.
- Added eight FPS targets and an uncapped setting. The 60 FPS setting used to leave the title at 59.
- Added local A/B reports for Tux CSV and LARP microsecond captures, including FPS, 1% low and P99 deltas.
- Shared automatic Proton selection across the GUI, installer and play script. Kept manual overrides.
- Added timer, queue, memory, runner selection and cross-format tests.

## [v0.9.0-nightly.20261225.2] - 2026-12-25

Launcher only. The runtime and performance settings in play.sh are unchanged.

- Replaced the single settings window with six keyboard-accessible pages and a compact sidebar.
- Added a hand-drawn vector coastline, profile cards and synchronized quick settings.
- Exposed Proton selection, GPU memory profiles, scaling quality, GameMode and the 60 FPS target.
- Added local frame report summaries, copyable JSON, live command output and setup checks.
- Added offscreen Qt integration tests for Linux CI.

## [v0.9.0-nightly.20261225] - 2026-12-25

Linux gameplay is unverified. Please [report a run](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) with hardware, driver, settings and a repeatable scene.

- Adapted Darner fixes for worker scheduling, upload allocation retries, memory accounting and FidelityFX provider fallback.
- Added a VRAM guard for texture upload bursts and optional GPU detiling with 8×8 groups.
- Fixed Radeon memory detection with an explicit profile. Unknown GPUs use neutral driver settings.
- Added frame capture, percentile reports and local A/B comparisons. No automatic uploads.
- Nightly installs check the executable digest. The launcher backs up saves before rotating completed snapshots and preserves old backups.
- Added Linux profile and installer checks plus a Windows GPU component test job.

See [engineering notes](docs/NIGHTLY.md) for test conditions, source attribution and rollback switches.

## [v0.8.0] - 2026-11-30

### Highlights
- **One-Command Linux Installer ([`linux/install.sh`](linux/install.sh)):**
  - Supports both `curl -fsSL .../linux/install.sh | bash` bootstrap and cloned checkouts without requiring a local Rust toolchain.
  - Downloads the latest `victory.exe` release binary from GitHub Releases (verified Windows PE executable), fetches AMD FidelityFX SDK v2.4.0 and NVIDIA Streamline v2.14.16 DLLs via `linux/fetch-upscalers.sh`, checks Proton and `d3dcompiler_47.dll`, and installs `~/.local/share/applications/victory-tux.desktop`.
- **Native Linux GUI Launcher ([`linux/launcher.sh`](linux/launcher.sh), [`linux/victory-launcher.py`](linux/victory-launcher.py)):**
  - Dark-themed PySide6 interface (with PyQt6 and tkinter fallbacks) auto-detecting GPU, VRAM, PCIe `BAR1`, CPU threads/RAM, and installed Proton builds.
  - Provides 5 clickable profile cards (`framegen`, `perf`, `balanced`, `1440p`, `safe`), upscaler/FG selectors, toggles (`--skip-probes`, `--sharp-1440p`, `--mnk`, `--rt`, `--sampled-evict`, `--face-fix`, MangoHud, Gamescope), live readiness pills, `victory.exe` updater, one-click upscaler fetcher, shader preloader, built-in `bindings.ini` editor, dry-run inspection, persistent JSON state (`<runtime>/launcher-ui.json`), and a live streaming log console.
- **Proton Auto-Detection Upgrade ([`linux/play.sh`](linux/play.sh)):**
  - Extended automatic Proton lookup beyond `proton-cachyos*` / `GE-Proton*` to fall back cleanly to standard Steam `Proton - Experimental` and `Proton *` installations out of the box.
- **Updated Benchmark Parser ([`tools/bench_parse.py`](tools/bench_parse.py)) & CI:**
  - Added full parsing for `v2026.11.29.05` telemetry lines (`memory now:`, `the texture queue's room:`, `fits_free`, `held back for room`, `DLSS per frame:`, `FSR 3 frame generation:`).
  - Added `linux/install.sh`, `linux/launcher.sh`, and `linux/victory-launcher.py` syntax checks to [`.github/workflows/ci.yml`](.github/workflows/ci.yml) and updated READMEs/guides with verified RTX 2060 SUPER 8 GB live benchmarks (`WAIT_RESIDENT` down from `22.1 s` to `0.7–1.5 s`, `36,000–40,000` textures admitted via `fits_free`, `~20–21 FPS` presented with FSR 3.1.6 FG 2x and `--skip-probes`).

## [v0.7.0] - 2026-11-30

### Highlights
- **Synchronized onto `trustno1-coder/VIctory-NVIDIA v2026.11.29.05` (`41adb551`):**
  - Pulls 10 community CPU/write-watch/copy speedup PRs (`VICTORY_REFUSED_KEEP`, split write-watch coalescing, single-pass `ask_once`, parallel small host copies, SSE2 small copy optimization, `RemapQueue` burst compaction, lock/alloc reductions in `shadow.rs`).
  - Includes upstream's `#3156` preload fix (short used-pipeline lists `< 1,000` no longer skip warming the full pipeline cache), XMem 8 GiB virtual-window spare reserve, and ultrawide/non-1440p monitor startup crash fix (`0ba02ea2`).
  - **Zero shader-cache invalidation:** keeps `crates/victory-shader/` identical to `v0.6.0` so existing preloaded caches run immediately without rebuilding.
- **GPU & CPU Frame-Time Reduction (Addressing `11 FPS` Bottleneck):**
  - Enabled **`VICTORY_RT_SKIP_DEAD=1`** and **`VICTORY_RT_SKIP_GATHER_COPY=1`** by default when `--rt` is off (`--no-skip-rt-dead` disables): skips unused ray-tracing skinning (`CSComputeSkinning*`), hair BVH prep (`CSGenerateHairVB`), BVH probe/reflection traces, and `CS_Primary_GatherCopy` work that burned GPU time with no active BVH builder.
  - Enabled **`VICTORY_DUE_INDEX=1`** (`O(due)` bucketed texture queue indexing) and **`VICTORY_FILL_TITLE=1`** (avoids GPU flight stalls on small title-written upload fills).
  - Added opt-in **`--skip-probes`** flag (skips 3 additional indirect light-probe compute passes when `--lit` is active and `--rt` is off).
- **8 GB VRAM Texture Admission & Sharpness Fix (Addressing `no room` Stalls & Blurry Surfaces):**
  - Added [`pool::fits_free()`](crates/victory-gpu/src/pool.rs) and **`VICTORY_FILL_FREE_PIECES=1`** in [`crates/victory-gpu/src/draw.rs`](crates/victory-gpu/src/draw.rs): admits textures that fit inside ripe free gaps of already-occupied 64 MiB blocks even when over the room line (`0` extra VRAM allocated).
  - Calibrated `nvidia-8gb` / `amd <= 9000 MiB` limits to real 8 GB usage: `VICTORY_CARD_BUFFERS_MB=800` (down from `1024`), `VICTORY_CARD_ROOM_FOR_TARGETS_MB=768` (down from `1024`), and `VICTORY_TEXTURE_ROOM_PERCENT=93` (`80` when Frame Generation is enabled), eliminating the ~`300 MB` phantom buffer reserve and ~`6,685` held-back texture uploads per 5 s window observed in `v0.6.0`.
  - Added **`--sharp-1440p`** (`gamescope -F fsr --sharpness 3` `1080p -> 1440p`) and **`--sampled-evict`** opt-in flags.

## [v0.6.0] - 2026-11-30

### Highlights
- **Synchronized codebase onto `trustno1-coder/VIctory-NVIDIA v2026.11.29.03` (`cec481f`):** pulls 490+ upstream PRs and community fixes across shader translation, DX12 memory scheduling, Streamline DLSS, AMD FSR 3 Frame Generation, and host HUD.
- **In-Game UI & Input:**
  - Live **`F1`** settings overlay persisted to `<runtime>/victory-settings.txt` (with `VICTORY_HOME` and `VICTORY_MENU_FILE` wired in `linux/play.sh`).
  - Live **`F3`** performance/telemetry stats panel.
  - Mouse & Keyboard support (`bindings.ini` synced into runtime directory via `--mnk` or F1 toggle).
- **AMD FSR 3.1.6 Frame Generation 2× & NVIDIA DLSS SR/FG:**
  - Added [`linux/fetch-upscalers.sh`](linux/fetch-upscalers.sh) to download and SHA-256 verify official **AMD FidelityFX SDK v2.4.0** signed DLLs (`amd_fidelityfx_loader_dx12.dll`, `amd_fidelityfx_framegeneration_dx12.dll`, `amd_fidelityfx_upscaler_dx12.dll`) and **NVIDIA Streamline SDK v2.14.16** binaries locally without committing proprietary DLLs.
  - Added `framegen` profile and `--fg` / `--fg-type=auto|fsr|dlss` / `--fg-x=2|3|4` options in [`linux/play.sh`](linux/play.sh): selects **FSR 3 FG 2×** automatically on RTX 20/30 & AMD GPUs (paired with DLSS SR on NVIDIA) and **DLSS-G** on RTX 40/50 when `sl.dlss_g.dll` is present, setting `VICTORY_TEXTURE_ROOM_PERCENT=80` + `VICTORY_FRAMEGEN_ROOM_RESERVE=1`.
- **Rewritten `linux/play.sh` Around Verified Upstream Settings (Fixing `v0.5.3` Regressions):**
  - Eliminated the `v0.5.3` bottlenecks where `perf720` rendered an internal `853x480` mush, fixed `VICTORY_MEMORY_CARD_MB=2048` + `VICTORY_TEXTURE_MIP_DROP=0` starved 8 GB VRAM (`1,338` nulled slots and `952`-frame stalls), and re-enabling `02384a60fda6f2d0` cost `+20–29 ms` GPU time.
  - Restored authoritative upstream defaults (`VICTORY_THIN=1`, `VICTORY_JOIN_PARTS=8`, `VICTORY_RELAY=2`, `VICTORY_WC_NO_BACK=1`, `VICTORY_SOFT_VIEWS=copies`, `VICTORY_BVH_MISS=1`, `VICTORY_NAN_SCRUB=1`, `VICTORY_EARLY_DEPTH=1`, `VICTORY_LEAVE_OUT=02384a60fda6f2d0,731a39171b568298`, `VICTORY_SLOT_EVICT=1`, `VICTORY_SAMPLED_MARKS=1`, `VICTORY_SAMPLED_EVICT=0`, `VICTORY_ALLOCATOR_TRIM=1`, `VICTORY_BUDGET_PACK=1`, `VICTORY_POOL_SMALL=0`, `VICTORY_LEVELS_ON_DEMAND=0`) and removed dead obsolete flags (`VICTORY_NO_WATCHDOG`, `VICTORY_TEXTURE_MIP_DROP`, `VICTORY_OUTPUT`, `VICTORY_RENDER_SCALE`, etc.).
  - Retained Linux/Proton 8 GB & small-BAR1 safeguards: `VK_NV_raw_access_chains` + `VK_EXT_descriptor_heap` disabled, `no_descriptor_heap`, BAR1-gated `no_upload_hvv`, `VICTORY_CARD_BUFFERS_MIN_KB=256`, `VICTORY_CARD_BUFFERS_MB=1024`, `VICTORY_WINDOW_KB=1024`, `VICTORY_WINDOW_TAILS=1`, `VICTORY_PLACED_ORDER=1`, `VICTORY_DYNAMIC_SLOTS=393216`, `VICTORY_STREAMLINE_PRESENT=1` (when DLSS runs without FG), `WINE_CPU_TOPOLOGY`, `PROTON_USE_NTSYNC=1`.
  - Added `--preload` and `--clear-shaders` commands directly into `linux/play.sh` (upstream uses a newer shader translator, so the first run rebuilds the shader cache once).
  - Updated [`xtask/src/policy.rs`](xtask/src/policy.rs) `EXCEPTIONS` for upstream's generated RVA offset table in `crates/victory-loader/src/heap_sites/frame_users.rs`.

## [v0.5.3] - 2026-11-29
- Reverted aggressive `PORT_DESCRIPTORS=1`, `WC_NO_BACK=1` (pre-upstream fix), and `AMBIENT_MOST=2.0` probe artifacts from `v0.5.2`, reducing flicker but hitting 8 GB VRAM starvation under fixed `MEMORY_CARD_MB=2048` + `02384a60fda6f2d0` compute load (`perf720` tested at 8–9 FPS). Superseded completely by `v0.6.0`.

## [v0.5.2] - 2026-11-29
- Fixed `Xid 13 MMU Fault` freezes (`no_descriptor_heap`, `pool.rs` ripe check, skip zero `code_table` bind). Tested regression flags (`PORT_DESCRIPTORS=1`, `WC_NO_BACK=1` on old base) caused texture/LOD flicker and were reverted.

## [v0.5.1] - 2026-11-29
- Integrated `SLOT_CODE_TABLE`, `VICTORY_NO_WATCHDOG`, `VICTORY_RESIDENCY=1`, 64 MiB texture blocks, and `per-lane` Wave32 retries.

## [v0.3.0] - 2026-11-27
- Added native PC temporal upscaler support (`AMD FidelityFX 3.1.6 / 4.1.2` and `NVIDIA DLSS SR`) on top of the `v0.2.0` Linux performance stack.

## [v0.2.0] - 2026-11-26
- Eliminated `VirtualQuery`/`wineserver` stalls (`desc heap sync` `-90%`), 8 GB small-BAR1 `no-room` loops (`0 no-room`), and NVIDIA `Xid 109` shader hangs (`c3ebb79`, `14.1–16.0 avg / 25.6 max FPS` on RTX 2060 SUPER 8 GB).
