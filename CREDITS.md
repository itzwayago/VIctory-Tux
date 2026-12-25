# Credits

**VIctory-Tux** builds upon extensive upstream engineering from the VIctory community, paired with Linux/Proton, `vkd3d-proton`, and 8 GB NVIDIA optimizations.

## December 2026 backports

Nightly 05 adds the Tux engine. It is based on **[Vodka Continued](https://git.gtahub.st/ClemEsBot1/vodka-continued)** by ClemEsBot1 and contributors, which continues SKUZA's VODKA. The detection of ray tracing programs was adapted from **[PengVIn](https://git.gtahub.st/joshdude/PengVIn)** by joshdude and contributors, and the frame time recorder from VGLALALA's VODKA RDNA. Everyone named by those projects is listed in [engine/CREDITS.md](engine/CREDITS.md).

Nightly 04 ports shader work by several people. Shared value placement was written by Neutralepflaume, JonasGMorsch, soothad and conewaffler for Larp and VODKA, and reached Tux by way of VGLALALA's VODKA RDNA. The branch condition clean-up comes from iceboerg00's larp-amd. The lighter group barriers and the wave-wide forms come from trustno1-coder's Darner. See the [source notes](docs/NIGHTLY.md#source-notes).

Nightly 03 adapts the frame limiter from SKUZA and the VODKA 0.9.2 contributors. Thanks to timsan and jfm1894 for the Wine page reservation work in VODKA and LarpCity. The benchmark reader supports the VODKA RDNA pre.4 frame time format. See the [source notes](docs/NIGHTLY.md#source-notes) for the revisions and scope.

Thanks to TrustNo1 and the Darner contributors for the scheduling, upload, detiling and FidelityFX fixes. The VIctory-Tux adaptations and tests are based on Darner revision e6245bf5 (GPL-3.0-or-later). VGLALALA and the VODKA RDNA contributors proposed 8×8 compute groups. Their work and Larp More Better informed the streaming changes. See [specific revisions and scope](docs/NIGHTLY.md#source-notes).

## Upstream Foundation

- **[trustno1-coder/VIctory-NVIDIA](https://github.com/trustno1-coder/VIctory-NVIDIA)** *(current base since `v0.6.0`, synced at **`v2026.11.29.05`**, 500+ merged pull requests from 170+ contributors)*:
  - **Hybrid Wave64/Wave32 shader folding** (`VICTORY_WAVE_FOLDED` selector), translator correctness fixes (`VICTORY_SOFT_VIEWS=copies`, `VICTORY_BVH_MISS`, `VICTORY_NAN_SCRUB`, `VICTORY_EARLY_DEPTH`), and shader/pipeline preloading (`victory preload`, `victory warm`).
  - **NVIDIA Streamline DLSS Super Resolution & DLSS Frame Generation**, plus **AMD FidelityFX FSR 3.1.6 Frame Generation 2×** for RTX 20/30 & AMD GPUs.
  - **In-game `F1` settings overlay & `F3` live telemetry HUD** (`victory-settings.txt` persistence).
  - **skornuta memory & eviction stack** (`VICTORY_SLOT_EVICT`, `VICTORY_SAMPLED_MARKS`, `VICTORY_ALLOCATOR_TRIM`, `VICTORY_BUDGET_PACK`).
  - **ItsMK1** (`VIctory-MnK-patches`, GPL-3.0) — Mouse & Keyboard support and `bindings.ini` keybind integration.
- **[Marvisak/VIctory](https://github.com/Marvisak/VIctory) and core contributors** — Original runtime: loader, HLE services, Direct3D 12 host back end, and DXIL shader recompiler.
- **Additional ecosystem forks whose ideas and discoveries shaped earlier milestones (`v0.1.0`–`v0.5.x`):**
  - **[DoubleGhosty/cool_fox](https://github.com/DoubleGhosty/cool_fox)** — `fits_free` free-piece texture admission idea, `768 MB` targets room calibration, `-SkipRayWork` dead-RT pass discovery, 8 GB window/card sizing, and Linux Proton findings.
  - **[Dathinel/victory-4gb](https://github.com/Dathinel/victory-4gb)** — `VICTORY_FILL_TITLE=1` write-watch latency measurements, `rt_work_off` profiling, and light-probe compute pass measurements.
  - **[avatarmanz/VIctory-7900XTX](https://github.com/avatarmanz/VIctory-7900XTX)** — Early relay stage 2 (`VICTORY_FETCH_CHECK`), `VirtualQuery` hole workarounds, `CARDS_ROOM_FOR_TARGETS_MB` measurements, and null pipeline library compatibility for `vkd3d-proton`.
  - **[DexNom/VIctory](https://github.com/DexNom/VIctory)**, **[Belobug/VIctory-Belobug-AMD](https://github.com/Belobug/VIctory-Belobug-AMD)**, **[fxceless/victory-fork](https://github.com/fxceless/victory-fork)** — Ambient fill, pipeline workers, facial/16-bit fixes, and ray-tracing structure tooling.

## Linux, Drivers & SDK Stack

- **[itzwayago/VIctory-Tux](https://github.com/itzwayago/VIctory-Tux)** (`wayago`):
  - Unified Linux Proton/`vkd3d-proton` launcher (`linux/play.sh`) with GPU/VRAM/BAR1 auto-detection, `WINE_CPU_TOPOLOGY` SMT pairing, `gamemoderun` + `gamescope` integration, `victory-settings.txt` + `bindings.ini` plumbing, and rolling save backups.
  - Linux 8 GB & 256 MiB small-BAR1 NVIDIA overrides (`VK_NV_raw_access_chains` / `VK_EXT_descriptor_heap` disable, `no_descriptor_heap`, BAR1-gated `no_upload_hvv`, `VICTORY_CARD_BUFFERS_MIN_KB=256`, `VICTORY_WINDOW_KB=1024`).
  - Cross-compilation workflow (`linux/build.sh` with `cargo-xwin` / MinGW) and verified upscaler downloader (`linux/fetch-upscalers.sh`).
- **[vkd3d-proton](https://github.com/HansKristian-Work/vkd3d-proton)** & **dxil-spirv** (Hans-Kristian Arntzen & contributors).
- **[CachyOS Proton / wine-cachyos](https://github.com/CachyOS/proton-cachyos)** (`ntsync` + `wineserver` mapped-view rbtree).
- **NVIDIA Streamline SDK** (`v2.14.16`) & **AMD FidelityFX SDK** (`v2.4.0`) — official signed redistributables fetched locally by the user via `linux/fetch-upscalers.sh`.
