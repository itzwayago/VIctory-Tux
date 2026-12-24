# 0.9.0 nightly · December 25, 2026

## What changed in the runtime

Tux still runs a Windows executable through Proton. The launcher selects a profile, prepares an isolated Wine prefix and passes settings to the runtime. The Rust host manages the Direct3D queues, memory residency, texture upload and presentation. Replacing it with LARP wholesale would change the configuration, renderer and launcher contracts at once.

* **CPU scheduling.** Shared workers can use efficiency cores. `VICTORY_FAST_CORES=2` restores the previous preference. An explicit `VICTORY_HELPER_PRIORITY` is preserved when a worker wakes up.
* **Memory.** When a low-address allocation search fails, concurrent callers wait for a single search and back off for one second after it ends. Compiler and residency checks now use the same estimate of available commit. Use `VICTORY_COMMIT_GROWTH=0` for the current limit alone.
* **Streaming.** The Linux launcher enables `VICTORY_STAGING_GUARD=1` outside Diagnostics. When free local VRAM is smaller than the threefold catch-up allowance, the runtime holds the normal upload budget for 30 frames after the most recent pressure sample. Required draws, explicit staging budgets and preloads keep their own rules. Set it to `0` to compare. Slower texture arrival is a possible trade-off.
* **Texture conversion.** The experimental GPU path uses 8×8 groups and handles 8- and 16-byte elements in one thread. Out-of-bounds lanes return early and unavailable levels write zeros. Compare `--gpu-detile` with `--no-gpu-detile`. The CPU path remains the default.
* **Frame generation.** If the requested ML providers are missing, the runtime tries the default FidelityFX providers. The driver and installed components still determine availability. Test with frame generation off first.
* **Linux.** `--gpu=amd` reads actual VRAM from sysfs. With multiple Radeon adapters the largest reported capacity wins. This selects tuning, not the physical Vulkan device. `VICTORY_VRAM_MB=8192` overrides the memory estimate. Unknown hardware gets a neutral driver profile. Settings saved in an existing runtime take precedence over new GUI defaults.
* **Saves.** Only completed snapshots created under the new naming scheme rotate. Earlier `save-*` folders are retained. The backup helper stops on a symbolic link at the data or backup root.

## Compare runs

```bash
bash linux/play.sh balanced --no-fg --bench --no-gpu-detile
bash linux/play.sh balanced --no-fg --bench --gpu-detile
python3 tools/report.py second.csv --baseline first.csv --last 120 --out comparison.json
```

Use the actual filenames printed by the launcher. Each CSV comes from the host present loop. This measures source frame intervals, not a display capture. The report uses complete frames in the last window. `--skip 60` excludes the first minute. The tool cannot identify menus, loading screens or a change of scene. Keep resolution, route, driver, cache and frame cap fixed. For a meaningful result, repeat each run and include the settings.

Average FPS is the frame count divided by total frame time. The 1% low is the reciprocal of the mean interval of the slowest 1% of frames, rounded up to a whole frame count. It is omitted below 100 frames. The 95th and 99th percentiles are nearest-rank frame times. Frames over 50 and 100 ms are counted even when no draws were recorded. Comparisons reject short captures. JSON contains numbers and a schema identifier only.

## Build and checks

Use the toolchain pinned in `rust-toolchain.toml`. On Linux, install cargo-xwin or MinGW-w64 and run `bash linux/build.sh release --dest="$PWD/runtime/bin"`. On Windows with MSVC, set `RUSTFLAGS=-C target-cpu=x86-64-v3` and run `cargo build --release --locked -p victory`. The distributed EXE was built with MSVC. Rust's x86-64-v3 target requires AVX2 and the rest of the v3 instruction set.

```bash
cargo xtask policy
cargo test --locked -p xtask -p victory-formats -p victory-shader -p victory-pipeline
python3 -B tests/linux/test_nightly.py
bash tests/linux/nightly.sh
```

The Windows CI job also checks selected GPU, memory and scheduling tests. Software adapter parity checks are conditional on adapter availability. Neither test suite exercises a game, a real Linux driver stack or a complete Proton session.

## Source notes

* [Darner, TrustNo1 and contributors](https://git.gtahub.st/github/codefloe.com--TrustNo1--Outdated-Darner/src/commit/e6245bf56fc5e904a8553c7b4198d8312bc9cbf0) · GPL-3.0-or-later. Adapted worker priorities, upload retry handling, commit accounting, wide texture loads, tests and FidelityFX fallback to VIctory APIs.
* [VODKA RDNA pre.4](https://git.gtahub.st/VGLALALA/vodka-rdna/src/tag/v1.5.0-pre.4) and [proposed change 27](https://git.gtahub.st/VGLALALA/vodka-rdna/pulls/27) informed the streaming guard and group layout. The 30-frame guard is a Tux implementation. It does not import the LARP pager or its texture replacement data.
* [Larp More Better 0.8.1](https://git.gtahub.st/larp-more-better/larp-more-better/releases/tag/v0.8.1) was reviewed for its pressure handling. Its heap allocator, shader replacements and cache formats were not transplanted.
* [0.8.0 setup notes](https://github.com/itzwayago/VIctory-Tux/blob/v0.8.0/docs/LINUX_GUIDE.md) document the older profiles and historical measurements.
