# Tested & Rejected Configurations

Every flag enabled in **VIctory-Tux** must survive live profiling, visual inspection, and kernel/runtime stability checks (`dmesg` `NVRM/Xid`, no torn geometry, no foliage flicker, and clean VRAM paging). Below is the log of tested configurations that were rejected, superseded, or disabled by default.

| # | Setting / Change | Tested Result | Why Rejected / Superseded |
|---|---|---|---|
| 1 | `VICTORY_TABLE_CONSTANTS=1` | GPU hang / black screen | Triggers `Xid 109` GPU hang on NVIDIA via vkd3d-proton. |
| 2 | `VICTORY_SHADER_OPT=959` (`BARRIERS` bit) | Shader hang / regression | Aggressive barrier elimination introduces data hazards on NVIDIA Vulkan. This was the November numbering, where bit 512 removed adjacent barriers. Since Nightly 04 bit 512 is a different pass that only lightens a barrier. It has not been tested in a game on NVIDIA, so it stays opt-in there. |
| 3 | `VICTORY_SHADER_OPT=1983` / `3007` | Visual artifacts / miscompiles | Unsafe DXIL fast-math and typed-load narrowing break character geometry. |
| 4 | Forced Wave64 lists (`3c1f8bd`) | Immediate `Xid 109` / `DeviceLost` | Exceeds VGPR/scheduler safety on NVIDIA when forced blindly; replaced by upstream's hybrid `VICTORY_WAVE_FOLDED` selector (`v2026.11.29.03`). |
| 5 | `VKD3D_CONFIG=...,single_queue` | `~ -9%` FPS, `+5 ms` GPU wait | Unnecessarily serializes async copy/compute and graphics queues on `vkd3d-proton`. |
| 6 | `VKD3D_SWAPCHAIN_LATENCY_FRAMES=1` | `behind` thread `28 -> 94 ms/frame` | Starves async submission pipelining under Wine. |
| 7 | `VICTORY_CARD_AWAKE=1` | Lower steady FPS | Idle compute worker competes with frame preparation and holds menus back. |
| 8 | `Proton-CachyOS x86_64_v4-llvm` (AVX-512) on Rocket Lake | **`-8%` FPS** (`14.13` vs `15.32`) | AVX-512 instructions trigger Rocket Lake clock/power throttling; `x86_64_v3` is faster. |
| 9 | `VICTORY_LAND_THREADS=4` on 6c/12t + `THIN=1` | Lower `p10` / `1% low` | Oversubscribes 6 physical cores; `LAND_THREADS=3` + `PIPELINE_WORKERS=2` wins cleanly. |
| 10 | `VICTORY_CARD_BUFFERS_MIN_KB=64` (on 8 GB Linux / small BAR1) | 6x GPU compares, `128` refused, OOM (`0x8007000E`) | Floods small-BAR1 card-buffer budget on 8 GB GPUs; **`256 KiB`** avoids refused allocations. |
| 11 | `VICTORY_MEMORY_CARD_MB=2048` + `VICTORY_TEXTURE_MIP_DROP=0` (without budget eviction) | `1,338` nulled slots, `952`-frame queue stall, blurry textures | Fixed card cap starves dynamic mip promotion on 8 GB cards; replaced in `v0.6.0` by `VICTORY_ALLOCATOR_TRIM=1` + `VICTORY_BUDGET_PACK=1` + `VICTORY_SLOT_EVICT=1` + `VICTORY_CARD_ROOM_FOR_TARGETS_MB=1024`. |
| 12 | `VICTORY_LEVELS_ON_DEMAND=auto` / `VICTORY_SAMPLED_EVICT=1` / `VICTORY_POOL_SMALL=1` | Foliage / tree flicker in play | Confirmed upstream (`2026-11-28`) to cause tree/foliage pop-in flickering; `LEVELS_ON_DEMAND=0`, `SAMPLED_EVICT=0`, and `POOL_SMALL=0` by default (`--pool-small` opt-in). |
| 13 | `VICTORY_AMBIENT_SPECULAR=1` by default | Green/purple vehicle tint | Stand-in reflection estimate takes uninitialized probe colors; off by default in `v0.6.0` (toggleable in `F1` menu). |
| 14 | Enabling `02384a60fda6f2d0` by default on 8 GB GPUs | `+18–29 ms` GPU frame time | Expensive spin-wait relocation compute shader on 32-lane GPUs; excluded by default in `VICTORY_LEAVE_OUT` (`--face-fix` opts back in). |
| 15 | `VICTORY_DLSS_MODE=dlaa` on `series-s` | Startup crash / freeze | `series-s` overflows boot RT budgets at full 1080p scene size; `linux/play.sh` clamps `dlaa -> quality` on `series-s`. |
| 16 | `VICTORY_DLSS=1` without `VICTORY_STREAMLINE_PRESENT=1` (when FG off) | `presentCommon()` errors | Streamline requires its swapchain proxy even when Frame Gen is off unless `VICTORY_STREAMLINE_PRESENT=1` is set. |
| 17 | `perf720` scaling down to `853x480` | Heavily blurred/pixelated image | Rendering below 540p destroys temporal stability; `v0.6.0` keeps crisp `1920x1080` output via DLSS `quality`/`balanced`/`performance`. |
