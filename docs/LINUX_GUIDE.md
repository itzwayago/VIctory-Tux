# Linux & GPU Tuning Guide

This document details every Linux-specific workaround, driver quirk, Proton build choice, and memory/CPU/GPU optimization verified for **VIctory-Tux** on **Linux 7.x**, **NVIDIA 620.x**, and **AMD Mesa RADV**.

---

## 1. Proton & Wineserver Selection

### Why `Proton-CachyOS (x86_64_v3)` is Recommended
1. **`ntsync` kernel synchronization:** Replaces user-space/socket round-trips to `wineserver` with fast in-kernel WaitForMultipleObjects/mutex synchronization, dramatically lowering frame preparation jitter under 6+ worker threads.
2. **`wineserver` mapped-view `rbtree` (`linux/wineserver/index-views-by-address.patch.txt`):** Stock Wine stores mapped memory views in a linear linked list (`Wine bug 60868`, `CachyOS/wine-cachyos#50` open upstream). With tens of thousands of virtual memory operations inside the title, stock `wineserver` stalls frames. If using matching Wine/Proton sources, `linux/wineserver/build-wineserver.sh` builds a patched `wineserver` into `<runtime>/bin/wineserver`, which `linux/play.sh` automatically restarts and selects (`wineserver -k` + `wineserver -p`). Note: a `wineserver` binary must come from the exact matching Wine/Proton source tree.
3. **Avoid `x86_64_v4-llvm` on Rocket Lake (Intel 11th Gen):** While i5-11400F / 11th Gen supports AVX-512, enabling `v4-llvm` triggers aggressive **AVX-512 thermal/power frequency downclocking** and extra register spill overhead inside Wine, measured at **-8% average FPS** vs `x86_64_v3` (`14.13` vs `15.32 FPS`). Use **`x86_64_v3`** on Rocket Lake and older AVX2 CPUs.

### Mandatory Prefix Dependency: `d3dcompiler_47.dll`
Wine's builtin `d3dcompiler_47` causes in-game video / movie planes to render black. Install native Microsoft `d3dcompiler_47.dll` into the prefix once:
```bash
WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47
```

---

## 2. CPU Topology & Thread Budget (`WINE_CPU_TOPOLOGY`)

### SMT Ordering Fix
The guest title pins critical threads assuming SMT siblings sit consecutively (`0,1`, `2,3`, `4,5`, ... as Windows orders logical processors). Linux numbers physical cores first (`0..N-1`) and SMT threads second (`N..2N-1`). Without `WINE_CPU_TOPOLOGY`, the title pins multiple heavy worker threads onto the same physical core's two siblings.

`linux/play.sh` automatically reads `/sys/devices/system/cpu/cpu*/topology/thread_siblings_list` and constructs `WINE_CPU_TOPOLOGY=12:0,6,1,7,2,8,...`.

### Thread Oversubscription on 6c/12t CPUs
When asynchronous submission (`VICTORY_ASYNC_SUBMIT=1`) is enabled, spawning too many landing and pipeline worker threads starves the main submission/preparing lanes:
- Measured on 6c/12t (i5-11400F): `VICTORY_LAND_THREADS=3` + `VICTORY_PIPELINE_WORKERS=2` outperformed `LAND_THREADS=4..6`.
- `linux/play.sh` scales these automatically based on detected physical cores (`<= 6`, `<= 10`, `> 10`).

---

## 3. NVIDIA Proprietary Driver (`620.x`) Nuances

### Required Environment Flags
`linux/play.sh` automatically sets the following for `--gpu=nvidia-*`:
```bash
export DXVK_CONFIG="dxgi.hideNvidiaGpu = False"
export VKD3D_DISABLE_EXTENSIONS="VK_NV_raw_access_chains,VK_EXT_descriptor_heap"
export VKD3D_CONFIG="no_staggered_submit,force_static_cbv,memory_allocator_skip_clear,no_descriptor_heap,nodxr" # +no_upload_hvv only when BAR1 > 512 MiB
export VKD3D_SWAPCHAIN_PRESENT_MODE="IMMEDIATE"
```
- **Why `VKD3D_DISABLE_EXTENSIONS` + `no_descriptor_heap`?** `VK_NV_raw_access_chains` triggers warp hangs (`Xid 109`, `NVIDIA/open-gpu-kernel-modules#1409`) on Turing 8 GB GPUs under translated DXIL shaders, while `VK_EXT_descriptor_heap` and descriptor-heap paths on Linux NVIDIA `620.x` can stall pipeline compilation or cause early-cutscene MMU faults (`Xid 13`/`Xid 31`), avoided by combining `VKD3D_DISABLE_EXTENSIONS=...,VK_EXT_descriptor_heap` with `VKD3D_CONFIG=...,no_descriptor_heap`.
- **Why `no_upload_hvv` only on ReBAR (`BAR1 > 512 MiB`)?** On cards with full Resizable BAR, `no_upload_hvv` frees 0.5–1.0 GB of BAR/VRAM. On 256 MiB small-BAR Turing cards (e.g. RTX 2060 SUPER), upload heaps do not consume bulk device VRAM, whereas forcing `no_upload_hvv` pushes upload allocations into NVIDIA pinned kernel system memory (`NV_ERR_NO_MEMORY` risk in `system_mem.c` / `vkAllocateMemory`).
- **Note on `nvidia-open 620.x` `intermapRegisterDmaMapping` / `gpu_vaspace.c`:** Under tight VRAM exhaustion on `620.70.06` / `620.73.04`, `NVIDIA/open-gpu-kernel-modules#1540` can corrupt the kernel VA mapping tree (fixed upstream in PR `#1542` or absent on `580.196.x`). Keeping constant tables out of `SPIR-V Private` (`SLOT_CODE_TABLE`) and keeping `VICTORY_RESIDENCY=1` active avoids exhausting VRAM and host RAM in the first place.
- **Why `VKD3D_CONFIG` excludes `single_queue`?** Forcing `single_queue` collapses async copy/compute concurrency (`+5 ms` GPU waits, drops FPS by ~9%).
- **Why `nodxr` + `VICTORY_SKIP_RT=1` by default?** Hardware DXR emulation through vkd3d on 8 GB NVIDIA GPUs hits VRAM exhaustion and driver stability limits. Narrowed `VICTORY_SKIP_RT=1` skips only `CS_RaytracingResolve` (plus opt-in `VICTORY_ACTIVATE_RAYS=0` for `CS_ScreenProbes_ActivateRays` and `VICTORY_WATER_LIGHT=0` for tiled water volume lighting on 32-lane hosts) while keeping local lights, shadow masks, and water meshes intact; pass `--rt` to test title RT (`VICTORY_RT_MISS=0`, `VICTORY_SKIP_RT=0`, removes `nodxr`).

### Root Cause of NVIDIA `Xid 109` & Fixes
- Upstream shader forks tested on AMD RDNA 3 added broad forced Wave64 shader lists (`cool_fox 3c1f8bd`). On NVIDIA GPUs running through `vkd3d-proton`, expanding those compute/graphics shaders triggered warp scheduling hangs (`NVRM: Xid 109`). Commit `c3ebb79` removed the forced-wide table while retaining `wide_last` Wave32 optimizations.
- In `v0.2.0`, `VICTORY_SLOT_BIAS=1` was also fixed to cover `tbuffer_load_format_*` raw views and `Fetched`/`Phi`/`Select`/`Lanes`/`LanePhi` descriptor chains, cutting off-element view copies by **99.94%** (`1,984 -> 1.3/frame`) and GPU hash/compare passes by **87%** with zero HDR NaNs or `Xid 109`.

---

## 4. 8 GB VRAM, CPU Pipeline & Resolution Sweet Spot (`v0.2.0`)

With `8,192 MiB` VRAM and `256 MiB` PCIe BAR1 aperture (e.g., RTX 2060 SUPER without full ReBAR):
1. **Descriptor-heap tracking kept safe (`VICTORY_PORT_DESCRIPTORS=0`):** Even with hooked `memcpy`/`memmove` and patched stores, `VICTORY_PORT_DESCRIPTORS=1` missed descriptor writes (`11,045` fallback misses in testing) and introduced block cutouts / texture flickering on NVIDIA. Keeping `VICTORY_PORT_DESCRIPTORS=0` avoids view flicker.
2. **Write-combined copyback & async readback (`VICTORY_WC_NO_BACK=0`, `VICTORY_TEXBACK_ASYNC=1`):** Leaving write-combined buffers unsynced (`VICTORY_WC_NO_BACK=1`) left `18.1 GB` of uncopied shader writes on the GPU and fed corrupted/stale indirect mesh dispatch buffers alongside missing geometry/LOD artifacts. Asynchronous texture readback (`VICTORY_TEXBACK_ASYNC=1`) stays enabled for fast landing.
3. **Full table sync & stable shader cache (`VICTORY_TABLE_NAMED_ONLY=0`, `VICTORY_SLOT_BIAS=0`, `VICTORY_DYNAMIC_SLOTS=393216`, `VICTORY_MAX_PRELUDES=32`):** Disabling partial `named-only` tables avoids missed dynamic slots, while `VICTORY_SLOT_BIAS=0` preserves `0x4c00_0006` translated shader caches.
4. **8 GB VRAM crisp textures & faster LOD promotion:** Combining **`VICTORY_CARD_BUFFERS_MIN_KB=256`** (`1024 MiB` max), **`VICTORY_CARD_ROOM_FOR_TARGETS_MB=1024`**, **`VICTORY_MEMORY_CARD_MB=2048`**, **`VICTORY_TEXTURE_MIP_DROP=0`** (keeps all mip levels intact with `1+ GiB` pool headroom), `VICTORY_TEXTURE_ROOM_PERCENT=92`, `VICTORY_TEXTURE_STAGE_MB=256`, **`VICTORY_TEXTURE_LOOK_MS=150`**, and `VICTORY_MAX_ANISO=16` prevents blurry low-res textures and speeds up LOD streaming.
5. **Resolution + native DLSS / FSR upscaling:** `linux/play.sh` defaults `balanced` to `1664x936` with automatic NVIDIA Streamline DLSS (`quality` — exact `1109x624` internal matching DLSS optimal settings, `perf936` uses `balanced`) and **`VICTORY_DLSS_PRESET=e`** on `nvidia-8gb` (CNN model well suited for Turing/Ampere Tensor Cores without FP8 overhead; override with `VICTORY_DLSS_PRESET=k` if desired), with AMD FSR 3.1.6 fallback. Use `perf720` (`1280x720` + DLSS `quality`) for higher FPS headroom on 8 GB cards or `sharp` / `1080p` on 12 GB+ GPUs.
6. **Balanced lighting, 8 GB VRAM recovery, and Linux stability (`v0.5.3`):**
   - `SLOT_CODE_TABLE` raw root SRV (`VICTORY_CODE_TABLE_PRIVATE=1` to revert) keeps shader constant tables out of `SPIR-V Private` per-thread scratch on NVIDIA (reclaiming multiple GB of VRAM on hair-strand and raymarch shaders) and skips binding when `code_table == 0` to prevent NULL-VA MMU faults.
   - `VICTORY_TEXTURE_BLOCK_MB=64` + `VICTORY_FILL_FREE_PIECES=0` + `VICTORY_CARD_ROOM_FOR_TARGETS_MB=1024` + `fits_free` ripe-block gating isolate pool allocations from in-flight command lists and preserve `ahead()` headroom (`spares` scales byte-consistently across block sizes).
   - `VICTORY_CARD_BUFFERS_MIN_KB=256` + `VICTORY_CARD_BUFFERS_MB=1024` + `VICTORY_MEMORY_CARD_MB=2048` on `nvidia-8gb` keep genuine large buffers on GPU without flooding system memory with 64 KiB-rounded copies or breaking face textures. Default `small_card` fallback uses `128 KiB` / `1024 MiB`.
   - `VICTORY_RESIDENCY=1` treats `<= 24 GiB` hosts (`VICTORY_RESIDENCY_LIMITED=1` to force) as limited-RAM (`512 MiB` in-memory cap) while letting 32 GiB systems use a `1.5 GiB` in-memory `VICTORY_TEXTURE_STORE` cache to avoid excessive disk reads and staging throttling; `VICTORY_FETCH_STEPDOWN` steps failed fetch allocations down (`16 -> 1 MiB -> 64 KiB`) instead of aborting; `serialise` allocates pipeline library save buffers fallibly; and `VICTORY_EARLY_LIST` defaults off.
   - `VICTORY_AMBIENT=0.75`, `VICTORY_AMBIENT_FLOOR=0.12`, `VICTORY_AMBIENT_AIR=0.9`, `VICTORY_AMBIENT_MOST=0`, `VICTORY_AMBIENT_SPECULAR=1`, and `VICTORY_AMBIENT_FILTER=2` brighten dark interiors while suppressing 16x16 uninitialized RT-probe leftovers and haze; `VICTORY_LEAVE_OUT=731a39171b568298` drops only the heat-haze pass that smears upscaled silhouettes without breaking heap defragmentation.
   - `VICTORY_NO_WATCHDOG=1` disarms the 30-second frame watchdog (`+0x2215acc`/`+0x23cf683`) during cold shader compilation, `VICTORY_DSP_CONVOLVE=1` restores mono 1024-frame world DSP audio, `known.rs` fingerprints `/proc/driver/nvidia/version`, and `VICTORY_TEARING=1` enables tearing present (override with `VICTORY_TEARING=0` if needed).
   - `emit_inner` retries every `needs_every_lane` compute shader via per-lane Wave32 lowering (cutting untranslated tiled-shadow / water-patch compute shaders from 15 to 0).
7. **`VICTORY_INPLACE=1` (`VK_EXT_external_memory_host`) & `VICTORY_WAIT_RESIDENT=0`:** Avoids staging buffer copies (`+2–3 ms` saved) and eliminates `50+ s` Wine residency stalls. If a kernel or GPU setup shows DMA issues under `INPLACE=1`, override with `VICTORY_INPLACE=0` or `./linux/play.sh safe`.

---

## 5. `gamescope` & `gamemode` Integration Pitfalls

### `cap_sys_nice` & `LD_PRELOAD` Stripping
On Fedora, Arch, and Ubuntu, the `gamescope` binary often carries elevated capabilities (`cap_sys_nice=ep`). For security, Linux `ld.so` **strips `LD_PRELOAD`** across capability-elevated boundaries — which silently breaks `gamemoderun` and `mangohud` if placed **before** `gamescope`.

**Always place `gamemoderun` AFTER `--`:**
```bash
# WRONG (gamemoderun LD_PRELOAD is stripped by cap_sys_nice):
gamemoderun gamescope -f -F fsr -- wine victory.exe ...

# RIGHT (linux/play.sh does this automatically):
gamescope -f -F fsr -- gamemoderun wine victory.exe ...
```

### Auto-Detection & Headless Mode
`linux/play.sh` detects active Wayland/X11 outputs via `kscreen-doctor` / `xrandr`. If you run unattended over SSH or with the monitor powered off (`DPMS` / disconnected output), `--gs-backend=auto` falls back to `gamescope --backend headless` so frames continue rendering smoothly at your configured resolution and rate.

---

## 6. Native PC Temporal Upscaling (`--fsr`, `--dlss`, `--native`)

VIctory-Tux can replace the title's console FidelityFX passes with native PC temporal upscalers via `linux/play.sh`:

- **AMD FidelityFX Super Resolution 3.1.6 / 4.1.2 (`--fsr[=quality|balanced|performance]`):**
  - Place official FidelityFX SDK v2.4.0 signed DX12 DLLs (`amd_fidelityfx_upscaler_dx12.dll` and `amd_fidelityfx_loader_dx12.dll`) in `<runtime>/bin/ffx/` (never commit DLLs to git), or set `VICTORY_FIDELITYFX_DIR`.
  - On `series-s`, `--fsr` sets `VICTORY_FSR` (`quality` = 2/3, `balanced` = 1/1.7, `performance` = 0.5) and selects PC FSR 3.1.6 (supported on both NVIDIA under `vkd3d-proton` and AMD RADV).
  - On `series-x`, `--fsr` sets `VICTORY_FSR_4K` (`3840x2160` SDR) and prefers FSR 4.1.2 with automatic 3.1.6 fallback.
  - Stand-in host formats (`R16G16B16A16_FLOAT` used in place of `R9G9B9E5_SHAREDEXP` on NVIDIA) are automatically synchronized in `ffxDispatch` descriptions.
- **NVIDIA DLSS Super Resolution (`--dlss[=quality|balanced|performance]`):**
  - Place Streamline 2.14.16 DLLs (`sl.interposer.dll`, `sl.common.dll`, `sl.dlss.dll`) alongside `nvngx_dlss.dll` in `<runtime>/bin/dlss/` (never commit DLLs to git), or set `VICTORY_STREAMLINE_DIR` / `VICTORY_DLSS_DIR`.
  - When `sl.interposer.dll` is present, DLSS SR runs through NVIDIA Streamline (manual hooking, offline mode) with automatic fallback to direct NGX and AMD FSR 3.1.6 if Streamline or NGX initialization fails. Both backends support `VICTORY_DLSS_PRESET=e|f|j|k|l|m|default` (`e` is auto-selected on `nvidia-8gb` for Turing/Ampere performance and sharpness).
  - `linux/play.sh` automatically sets `DXVK_ENABLE_NVAPI=1`, `nvapi64,nvofapi64=n`, syncs DXVK `d3d11.dll` and `d3d10core.dll`, `_nvngx.dll` / `nvngx.dll` (from `/usr/lib64/nvidia/wine`), and Proton `nvapi64.dll` into the Wine prefix's `system32` so `nvapi64.dll` and Streamline initialize cleanly, ensures `HKLM\SOFTWARE\NVIDIA Corporation\Global\NGXCore\FullPath` is set, and enables `VICTORY_DLSS_NO_UPDATE=1`.
  - Verify Streamline + GPU support offline with `victory.exe upscaler-check --device`.
- **Frame Generation:** Not wired in this branch because AMD FSR 3 / DLSS-G frame interpolation requires wrapping the host DXGI swap chain and `Present()` path in `host.rs`.
- **Native 1.0x (`--native`):** Sets `VICTORY_RENDER_SCALE=1.0` without temporal upscaling.

---

## 7. Cross-Compiling Portable Binaries

`linux/build.sh release` defaults to `-C target-cpu=x86-64-v3` with ThinLTO rather than `native`, ensuring binaries run cleanly on AVX2 CPUs (Haswell+, Zen 2+, Rocket Lake+) without illegal AVX-512 instructions on non-AVX-512 machines or AVX-512 downclocking on Rocket Lake. Pass `--native` only if building strictly for your local machine and you have verified no AVX-512 frequency penalty applies.
