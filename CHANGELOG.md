# Changelog

All notable changes to **VIctory-Tux** are documented in this file.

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
