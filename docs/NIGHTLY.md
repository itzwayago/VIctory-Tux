# 0.10.0 nightly · December 25, 2026

## Nightly 05: the Tux engine

Tux now has two engines. The new one is the default and comes from the LARP and VODKA family, the same family as the fastest Windows runtimes. The runtime of Nightly 04 is still included as the classic engine.

**No game has been run with this build, on Linux or Windows, and I have no FPS numbers for it.** Please [report a run](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml), including one that fails to start.

### What is different

| | Tux engine | Classic |
| --- | --- | --- |
| Option | `--engine=tux` (default) | `--engine=classic` |
| Executable | `victory-tux.exe` | `victory.exe` |
| Ray tracing | on, for Radeon and GeForce | off unless you pass `--rt` |
| Upscaling | DLSS on GeForce, FSR on Radeon | DLSS, the game's FSR path or PC FSR |
| Saves | `runtime/data-tux`, copied from the classic saves once | `runtime/data` |
| Shader cache | `runtime/cache/tux` | `runtime/cache` |
| `--fps=off` | 120 FPS, the highest rate in the engine's menu | no cap |
| Key bindings | `runtime/bindings-tux.ini`, or F10 in the game | `runtime/bindings.ini` |

Progress in one engine does not carry over to the other after the first copy. Both keep their last five save backups.

### Ray tracing without files from the game

The engine family normally ships replacement shaders for the ray tracing programs. Tux ships none, because they derive from the game. It finds the ray traversal loop in each program on your PC and rewrites it as a DXIL inline ray query. The detector was adapted from PengVIn. The translation to DXIL is new in Tux.

### If something goes wrong

Try these one at a time and say in your report which one helped.

1. `--simple-loops` if the driver hangs or crashes while shaders compile.
2. `--no-rt` if the game stops at the start. Some interiors may turn blue or white, so it is only a test.
3. `bash linux/fetch-compiler.sh` if the launcher says that the shader compiler is not the tested build.
4. `safe` turns upscaling and frame generation off and records more about a crash.
5. `--engine=classic` goes back to the runtime of Nightly 04.

The engine's own log is `runtime/logs/engine-last.log`.

### Compare the engines

```bash
bash linux/play.sh balanced --no-fg --no-rt --bench --engine=tux
bash linux/play.sh balanced --no-fg --bench --engine=classic
python3 tools/report.py tux.us --baseline classic.csv --last 120
```

The Tux engine writes microseconds per frame to a `.us` file and the classic one writes CSV. The report reads both. Drive the same route from the same point after a warm-up run of each engine. A run with ray tracing is worth sending too, but it cannot be compared with classic, which has it off.

### What was checked

These checks ran on Windows. They cover translation and startup code, not a game.

* All 2,682 compute programs of the tested pack translate and pass DXIL validation, as Radeon (64 lanes) and as GeForce (32 lanes) would get them.
* A sample of 1,917 graphics programs passes too, in both modes.
* All 64 programs that trace rays were recognised and rewritten as inline ray queries.
* The Windows driver of an RX 6800 created pipelines for all 2,682 compute programs in the Radeon form.
* 4,869 engine tests pass. Another 108 need game files or special hardware and were skipped.

One decal program needed a fix for GeForce. The upstream translator refuses it on 32-lane cards and relies on a replacement shader, which Tux does not ship. I have no NVIDIA card, so GeForce pipelines have not been created by a real driver.

## Nightly 04: shaders for Radeon and GeForce

No game has been run with this build on Linux, and no performance gain has been measured. The checks below cover the translated code. Please [report a run](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) either way.

The translator changed, so the shader cache is built again on the first launch. Finish a warm-up run before recording.

### What changed

| Change | Radeon | GeForce | Turn off with |
| --- | --- | --- | --- |
| An adaptive screen shadow program translates instead of being refused | on | on | `VICTORY_ONE_WAVE_FORMS=0` |
| Values that sibling branches compute again are computed once, before the branch | on | not used | `VICTORY_RADEON_PASSES=0` |
| Branches on a negated condition swap their targets instead | on | not used | `VICTORY_RADEON_PASSES=0` |
| Group barriers drop the buffer fence where no buffer access can come first | on | opt-in, `VICTORY_SHADER_OPT=959` | `VICTORY_RADEON_PASSES=0` |

The branch change is a workaround as well as a clean-up. Its author found that AMD's Windows compiler mishandled the negated form in the shadow tile classifier on an RX 7800 XT and the scene lost direct sunlight. If sunlight is missing on your Radeon under Linux, please report it with your Mesa version.

Value placement targets `CS_ScreenProbes_ActivateRays`, the program that prepares light probe rays. Its original authors measured 0.72 ms falling below 0.12 ms on an RX 7900 GRE under Windows. That is their result for their runtime. It says nothing yet about Tux or the Linux drivers.

The barrier change is opt-in on GeForce because an older barrier pass once hung an RTX card under vkd3d-proton. This is a different and narrower pass, but Tux has no test of it on GeForce. If you can afford a possible GPU hang, try it and tell me what happened.

### Compare the shaders

`--previous-shaders` restores the Nightly 03 translation. It keeps a separate cache, so warm up both before recording. The Safe profile always uses the previous translation.

```bash
bash linux/play.sh balanced --no-fg --bench --previous-shaders
bash linux/play.sh balanced --no-fg --bench
python3 tools/report.py second.csv --baseline first.csv --last 120
```

Test `--keep-targets` separately. It sets the highest residency priority on render targets and frequently used buffers. vkd3d-proton passes this to the driver only where the Vulkan driver supports pageable device memory, so it may do nothing on your system. When VRAM is short, textures may arrive later.

### What was checked

* All 2,682 compute programs of the tested pack translate and pass DXIL validation with 64-lane and 32-lane host settings. Nightly 03 refused one of them.
* Compared with the previous translation, 134 of those programs change on Radeon and 3 on GeForce, plus the one that used to be refused.
* In a sample of 1,917 graphics programs, 7 pixel programs change on Radeon and none on GeForce. Three mesh programs in the sample exceed an output size limit of the validator, as they did before.
* The host driver created pipelines on an RX 6800 under Windows for every compute program that the Radeon changes touch.
* A new test runs the repaired wave form on the GPU with 64-lane and 32-lane waves and compares every lane with the expected count.

## Nightly 03: pacing and Wine memory

I no longer have my original Fedora and RTX 2060 SUPER machine. I can check the build, launcher, timers, data formats and memory tests here. I still need Linux users to check startup, frame delivery and stability under Proton. Please [report a run](https://github.com/itzwayago/VIctory-Tux/issues/new?template=benchmark-report.yml) or [describe a launch failure](https://github.com/itzwayago/VIctory-Tux/issues/new?template=bug-report.yml). No performance gain has been measured for this build.

### Test one change at a time

1. Use a separate runtime and keep the same Proton version, resolution, upscaler, driver and save throughout. Warm the shader cache. Choose a cap you usually exceed.
2. Run the first command, drive a repeatable route for a little over two minutes and quit immediately. Repeat with the second command.
3. Open the second capture under **Benchmarks**. Choose **Compare with baseline** and select the first file. Copy the JSON and include the actual route, settings and hardware. Report visible judder even if the numbers look good.

```bash
bash linux/play.sh balanced --fps=40 --no-fg --bench --no-split-pacing
bash linux/play.sh balanced --fps=40 --no-fg --bench --split-pacing
python3 tools/report.py second.csv --baseline first.csv --last 120
```

**Pacing.** `--fps=` takes `30`, `40`, `45`, `50`, `60`, `72`, `90`, `120` or `off`. The last choice removes both caps. Without an explicit target, the normal profile keeps its previous timing. `--fps60` and older launcher settings still work. Split pacing shares one deadline between a blocking flip and the final direct Present. It estimates the time needed to prepare a frame, reserves up to 6 ms and drops the old schedule after a stall. Look for `Split frame pacing reached the direct presenter` in the runtime log. Disabled by default, with frame generation, in Diagnostics and without a cap.

**Wine memory.** For a separate stability test use `--wine-reserved-pages` with split pacing off. Repeat the same route with `--no-wine-reserved-pages`. This changes anonymous physical sections on Wine to reserve memory and commit views when mapped. A configured sparse file pool keeps its existing behavior. Report any change in launch failures, freezes or texture corruption. Stop using the option if a regression appears.

**Proton.** The GUI, installer and play script now check for both Wine and wineserver. Auto selection prefers GE-Proton 11-16 or newer, Proton Experimental, CachyOS, older GE and finally other Steam builds. Choose a directory on the System page or set `VICTORY_PROTON_DIR` to keep a particular build.

### Compare Tux with VODKA RDNA

On a build that supports `LARP_FRAMETIMES`, record to a fresh file. The recorder appends a positive integer in microseconds per interval. Comments starting with `#` mark segments. The importer skips those labels and treats the file as one timeline. Never append two runs to the same file. Tux records CSV. Open either format as the session or baseline.

```bash
python3 tools/report.py tux.csv --baseline rdna.us --last 120 --out comparison.json
```

Each delta is relative to the baseline. Higher FPS and lower P99 milliseconds are preferable. With frame generation off, both logs measure time between presents, but the two runtimes may sample at different points. Match scene, graphics, cap, warmup and driver manually. An imported file has no draw counts, so the report returns `null` for that metric. The comparison cannot verify the settings or tell whether the frame reached the monitor.

## What changed in the runtime

Tux still runs a Windows executable through Proton. The launcher selects a profile, prepares an isolated Wine prefix and passes settings to the runtime. The Rust host manages the Direct3D queues, memory residency, texture upload and presentation. This section describes the classic engine.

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

Average FPS is the frame count divided by total frame time. The 1% low is the reciprocal of the mean interval of the slowest 1% of frames, rounded up to a whole frame count. It is omitted below 100 frames. The 95th and 99th percentiles are nearest-rank frame times. Frames over 50 and 100 ms are counted even when no draws were recorded. Comparisons reject short captures. JSON includes metrics and format identifiers. It omits file paths and marker text.

## Build and checks

Use the toolchain pinned in `rust-toolchain.toml`. On Linux, install cargo-xwin or MinGW-w64 and run `bash linux/build.sh release --dest="$PWD/runtime/bin"`. With cargo-xwin this builds both engines, with MinGW only the classic one. On Windows with MSVC, set `RUSTFLAGS=-C target-cpu=x86-64-v3` and run `cargo build --release --locked -p victory`. The distributed EXE was built with MSVC. Rust's x86-64-v3 target requires AVX2 and the rest of the v3 instruction set.

```bash
cargo xtask policy
cargo test --locked -p xtask -p victory-formats -p victory-shader -p victory-pipeline
python3 -B tests/linux/test_nightly.py
bash tests/linux/nightly.sh
```

The Windows CI job also checks selected GPU, memory and scheduling tests. Software adapter parity checks are conditional on adapter availability. Neither test suite exercises a game, a real Linux driver stack or a complete Proton session.

## Source notes

* [Vodka Continued](https://git.gtahub.st/ClemEsBot1/vodka-continued) 1.0.2, revision b585238a, ClemEsBot1 and contributors · GPL-3.0-or-later. Base of the Tux engine, without its replacement shaders and launcher. The full list of people is in [engine/CREDITS.md](../engine/CREDITS.md).
* [PengVIn](https://git.gtahub.st/joshdude/PengVIn) 0.3.2, revision d3d6687, joshdude and contributors · GPL-3.0-or-later. Detection of ray traversal loops.
* [VODKA RDNA](https://git.gtahub.st/VGLALALA/vodka-rdna) v1.5.0-pre.4 · GPL-3.0-or-later. The frame time recorder in the Tux engine.
* [VODKA RDNA](https://git.gtahub.st/VGLALALA/vodka-rdna), VGLALALA and contributors · GPL-3.0-or-later. Shared value placement from revision e7a7645, by Neutralepflaume, JonasGMorsch, soothad and conewaffler ([Larp PR 6596](https://github.com/larpcity/larp/pull/6596), SKUZA's VODKA). Branch condition clean-up from revision 6b35050, originally iceboerg00/larp-amd 5414ec2. Tux adds a check that takes a placement back if it keeps more values alive.
* Darner, trustno1-coder · GPL-3.0-or-later. Lighter group barriers from revision 6a86c2e2 and wave-wide forms after revision c763783c. Tux extends the forms to 32-lane programs, which is what the shadow program needs on GeForce.

* [VODKA 0.9.2, SKUZA and contributors](https://git.gtahub.st/github/git.vodka.build--skuza--vodka/src/commit/330ec3044bb28214297d22537148ecd81efd78fd) · GPL-3.0-or-later. Adapted the split deadline to the VIctory queue and host presenter, and the runner selection to Tux's local CachyOS paths. Both experimental runtime options are opt-in here.
* The Wine reservation change follows timsan's VODKA PR 23, credited there to [jfm1894's LarpCity PR 6330](https://github.com/larpcity/larp/pull/6330). Tux keeps its own commit and file-backed paths.
* [RDNA frame time writer](https://git.gtahub.st/VGLALALA/vodka-rdna/src/tag/v1.5.0-pre.4/crates/larp-gpu/src/frametimes.rs) defines the microsecond format accepted by the new importer.
* [Darner, TrustNo1 and contributors](https://git.gtahub.st/github/codefloe.com--TrustNo1--Outdated-Darner/src/commit/e6245bf56fc5e904a8553c7b4198d8312bc9cbf0) · GPL-3.0-or-later. Adapted worker priorities, upload retry handling, commit accounting, wide texture loads, tests and FidelityFX fallback to VIctory APIs.
* [VODKA RDNA pre.4](https://git.gtahub.st/VGLALALA/vodka-rdna/src/tag/v1.5.0-pre.4) and [proposed change 27](https://git.gtahub.st/VGLALALA/vodka-rdna/pulls/27) informed the streaming guard and group layout. The 30-frame guard is a Tux implementation. It does not import the LARP pager or its texture replacement data.
* [Larp More Better 0.8.1](https://git.gtahub.st/larp-more-better/larp-more-better/releases/tag/v0.8.1) was reviewed for its pressure handling. Its heap allocator, shader replacements and cache formats were not transplanted.
* [0.8.0 setup notes](https://github.com/itzwayago/VIctory-Tux/blob/v0.8.0/docs/LINUX_GUIDE.md) document the older profiles and historical measurements.
