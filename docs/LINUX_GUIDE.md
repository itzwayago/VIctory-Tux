# Linux & GPU Tuning Guide

This document details every Linux-specific workaround, driver quirk, Proton build choice, and memory optimization verified for **VIctory-Tux** on **Linux 7.x**, **NVIDIA 620.x**, and **AMD Mesa RADV**.

---

## 1. Proton & Wineserver Selection

### Why `Proton-CachyOS (x86_64_v3)` is Recommended
1. **`ntsync` kernel synchronization:** Replaces user-space/socket round-trips to `wineserver` with fast in-kernel WaitForMultipleObjects/mutex synchronization, dramatically lowering frame preparation jitter under 6+ worker threads.
2. **`wineserver` mapped-view `rbtree` (`CachyOS/wine-cachyos#50`):** Stock Wine stores mapped memory views in a linear linked list (`Wine bug 60868`). With tens of thousands of virtual memory operations inside the title, stock `wineserver` pegs a CPU core and stalls frames for seconds. `Proton-CachyOS` includes the red-black tree lookup upstream.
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
- Measured on 6c/12t (i5-11400F): `VICTORY_LAND_THREADS=3` + `VICTORY_PIPELINE_WORKERS=2` outperformed `LAND_THREADS=4..6` (`15.61 FPS` stable vs frame spikes).
- `linux/play.sh` scales these automatically based on detected physical cores (`<= 6`, `<= 10`, `> 10`).

---

## 3. NVIDIA Proprietary Driver (`620.x`) Nuances

### Required Environment Flags
`linux/play.sh` automatically sets the following for `--gpu=nvidia-*`:
```bash
export DXVK_CONFIG="dxgi.hideNvidiaGpu = False"
export VKD3D_DISABLE_EXTENSIONS="VK_NV_raw_access_chains,VK_EXT_descriptor_heap"
export VKD3D_CONFIG="no_staggered_submit,force_static_cbv,memory_allocator_skip_clear,nodxr"
export VKD3D_SWAPCHAIN_PRESENT_MODE="IMMEDIATE"
```
- **Why `VKD3D_DISABLE_EXTENSIONS`?** `VK_NV_raw_access_chains` and `VK_EXT_descriptor_heap` on `620.x` trigger pipeline compilation stalls or invalid descriptor indexing under translated DXIL compute shaders.
- **Why `VKD3D_CONFIG` excludes `single_queue`?** Forcing `single_queue` collapses async copy/compute concurrency (`+5 ms` GPU waits, drops FPS by ~9%).
- **Why `nodxr` by default?** Hardware DXR emulation through vkd3d on 8 GB NVIDIA GPUs hits VRAM exhaustion and driver stability limits; the title's own software RT mode can still be explored with `--rt` (which removes `nodxr` and switches `VICTORY_RT_MISS=0`), though expect high VRAM pressure on 8 GB cards.

### Root Cause of NVIDIA `Xid 109` & Fix in `c3ebb79`
Upstream shader forks tested on AMD RDNA 3 added broad forced Wave64 shader lists (`cool_fox 3c1f8bd`). On NVIDIA GPUs running through `vkd3d-proton`, expanding those compute/graphics shaders triggered warp scheduling hangs (`NVRM: Xid (PCI:...): 109, Ch ..., Stopped processing`). Commit `c3ebb79` removes the problematic forced-wide table while retaining `wide_last` Wave32 optimizations, yielding `0` `Xid` errors over 10.7+ minute continuous runs.

---

## 4. 8 GB VRAM & 256 MiB BAR1 Tuning

With only `8,192 MiB` VRAM and `256 MiB` Resizable-BAR/BAR1 aperture on PCIe 3.0 x16 cards (e.g., RTX 2060 SUPER without full ReBAR):
1. **Card-buffer budget (`VICTORY_CARD_BUFFERS_MIN_KB=64`, `VICTORY_CARD_BUFFERS_MB=1024`):** Large `1 MiB` thresholds miss hot smaller buffers, forcing CPU readbacks, while `4096 MiB` limits blow 8 GB VRAM budgets. `64 KiB / 1024 MiB` fits comfortably and eliminates texture eviction loops.
2. **Pool cap (`VICTORY_TEXTURE_ROOM_PERCENT=92`, `VICTORY_TEXTURE_STAGE_MB=192`):** Leaves ~600–700 MiB margin for swapchain, desktop compositor, and vkd3d scratch allocations (VRAM plateaus cleanly around `7,791 MiB` instead of spilling to PCIe shared memory).
3. **`VICTORY_INPLACE=1` (`VK_EXT_external_memory_host`):** Avoids staging buffer copies for eligible mapped buffers (~`+2–3 ms` saved per frame). Note that NVIDIA `620.70.06` may emit a single harmless `NVRM: intermapRegisterDmaMapping` warning in `dmesg`; if a kernel or GPU setup shows instability, pass `VICTORY_INPLACE=0` or use `./linux/play.sh safe`.
4. **`VICTORY_WAIT_RESIDENT=0`:** Prevents Wine memory residency barriers from stalling the main thread for `50+ seconds`.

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

## 6. Cross-Compiling Portable Binaries

`linux/build.sh release` defaults to `-C target-cpu=x86-64-v3` with ThinLTO rather than `native`, ensuring binaries run cleanly on AVX2 CPUs (Haswell+, Zen 2+, Rocket Lake+) without illegal AVX-512 instructions on non-AVX-512 machines or AVX-512 downclocking on Rocket Lake. Pass `--native` only if building strictly for your local machine and you have verified no AVX-512 frequency penalty applies.
