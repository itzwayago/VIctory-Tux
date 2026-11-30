# Linux & GPU Tuning Guide (`v0.8.0`)

This guide documents installation, the graphical launcher, driver workarounds, Proton/Wine setup steps, and verified 8 GB NVIDIA optimizations in **VIctory-Tux `v0.8.0`** (synced onto **`VIctory-NVIDIA v2026.11.29.05`**).

---

## 0. One-Command Install & GUI Launcher

Run from a terminal to install the latest prebuilt `victory.exe`, fetch verified FSR 3.1 / DLSS DLLs, verify `d3dcompiler_47`, and add a desktop menu entry:

```bash
curl -fsSL https://raw.githubusercontent.com/itzwayago/VIctory-Tux/main/linux/install.sh | bash
```

Then open **`VIctory-Tux Launcher`** from your application menu or run `./linux/launcher.sh` to pick profiles (`framegen` recommended for 8 GB), toggle `--skip-probes` / `--sharp-1440p` / `--mnk`, inspect readiness pills, update `victory.exe`, edit `bindings.ini`, and view live launch logs.

---

## 1. Proton, Wineserver & Prefix Setup

### Recommended Proton: `Proton-CachyOS (x86_64_v3)` (`Proton - Experimental` supported automatically)
1. **`ntsync` synchronization (`PROTON_USE_NTSYNC=1`):** Replaces socket round-trips for multi-threaded synchronization inside Wine with kernel-level `ntsync` primitives.
2. **`wineserver` mapped-view `rbtree` (`CachyOS/wine-cachyos#50`):** Avoids linear virtual-memory view traversal bottlenecks present in unpatched Wine when thousands of mappings are active.
3. **Use `x86_64_v3` on Rocket Lake (Intel 11th Gen):** Avoid AVX-512 builds (`v4-llvm`) on consumer Intel 11th Gen CPUs, which trigger frequency throttling in mixed workloads (`-8%` FPS measured vs `x86_64_v3`).

### Mandatory Native DLL: `d3dcompiler_47.dll`
Wine's builtin `d3dcompiler_47` causes video/shader planes to fail or render black. Ensure Microsoft's native `d3dcompiler_47.dll` is in `<runtime>/bin/` or installed once in the prefix:
```bash
WINEPREFIX=./runtime/pfx winetricks -q d3dcompiler_47
```

---

## 2. CPU Topology (`WINE_CPU_TOPOLOGY`) & Thread Scaling

Linux enumerates physical cores first (`0..N-1`) and SMT siblings second (`N..2N-1`), whereas Windows alternates physical/SMT siblings (`0,1`, `2,3`, ...). `linux/play.sh` reads `/sys/devices/system/cpu/cpu*/topology/thread_siblings_list` and constructs `WINE_CPU_TOPOLOGY` automatically so pinned threads spread across physical cores instead of sharing one core's two hardware threads.

With `VICTORY_THIN=1` active, worker counts scale automatically by physical core count:
- `<= 6` physical cores: `VICTORY_PIPELINE_WORKERS=2`, `VICTORY_LAND_THREADS=3`
- `7–10` physical cores: `VICTORY_PIPELINE_WORKERS=3`, `VICTORY_LAND_THREADS=4`
- `> 10` physical cores: `VICTORY_PIPELINE_WORKERS=4`, `VICTORY_LAND_THREADS=6`

---

## 3. NVIDIA Proprietary Driver (`620.x`) & Vulkan Flags

For `--gpu=nvidia-*`, `linux/play.sh` sets:
```bash
export DXVK_CONFIG="dxgi.hideNvidiaGpu = False"
export VKD3D_DISABLE_EXTENSIONS="VK_NV_raw_access_chains,VK_EXT_descriptor_heap"
export VKD3D_CONFIG="no_staggered_submit,force_static_cbv,memory_allocator_skip_clear,no_descriptor_heap,nodxr" # +no_upload_hvv if BAR1 > 512 MiB
export VKD3D_SWAPCHAIN_PRESENT_MODE="IMMEDIATE"
```

- **Why `VKD3D_DISABLE_EXTENSIONS` + `no_descriptor_heap`?** `VK_NV_raw_access_chains` causes warp hangs (`Xid 109`) on Turing under translated DXIL compute shaders, while `VK_EXT_descriptor_heap` can trigger MMU faults (`Xid 13`) and pipeline stalls on `620.x`. Disabling both yields `0 Xid` stability with zero negative FPS penalty (often slightly faster on 620.x).
- **Why gate `no_upload_hvv` on `BAR1 > 512 MiB`?** Cards with Resizable BAR save 0.5–1.0 GB VRAM with `no_upload_hvv`. Small-BAR1 GPUs (`256 MiB`, e.g. RTX 2060 SUPER) keep uploads out of pinned kernel host memory without triggering `NV_ERR_NO_MEMORY`.
- **Never set `single_queue` in `VKD3D_CONFIG`:** Serializes async copy/compute and graphics queues (`~ -9%` FPS).

---

## 4. 8 GB VRAM, Dead-RT Bypass & Texture Admission (`v0.7.0`)

`v0.7.0` builds on `VIctory-NVIDIA v2026.11.29.05` (with 10 CPU/write-watch/copy speedup PRs and the `#3156` preload fix) and adds targeted 8 GB GPU and VRAM improvements:

1. **Dynamic VRAM Budget & Free-Piece Texture Admission:**
   - Enables **`VICTORY_DUE_INDEX=1`** (`O(due)` bucketed queue indexing), **`VICTORY_FILL_TITLE=1`**, **`VICTORY_FILL_FREE_PIECES=1`** (`pool::fits_free()`), `VICTORY_ALLOCATOR_TRIM=1`, `VICTORY_BUDGET_PACK=1`, `VICTORY_SLOT_EVICT=1`, `VICTORY_SAMPLED_MARKS=1`, `VICTORY_SAMPLED_EVICT=0` (prevents foliage flicker; `--sampled-evict` opts in), and `VICTORY_POOL_SMALL=0` (`--pool-small` opts in).
   - For `nvidia-8gb` (and `amd <= 9000 MiB`), `linux/play.sh` trims phantom buffer over-reserves and widens admission headroom cleanly:
     - `VICTORY_CARD_BUFFERS_MIN_KB=256` (small-BAR1 OOM fix vs Windows `64`)
     - `VICTORY_CARD_BUFFERS_MB=800`
     - `VICTORY_CARD_ROOM_FOR_TARGETS_MB=768`
     - `VICTORY_WINDOW_KB=1024`, `VICTORY_WINDOW_TAILS=1`, `VICTORY_PLACED_ORDER=1`, `VICTORY_DYNAMIC_SLOTS=393216`
     - `VICTORY_TEXTURE_ROOM_PERCENT=93` (`80` automatically when Frame Generation is active)
2. **Dead Ray-Tracing GPU Bypass & Clean Sync Stack:**
   - When `--rt` is off, `linux/play.sh` enables **`VICTORY_RT_SKIP_DEAD=1`** and **`VICTORY_RT_SKIP_GATHER_COPY=1`** (`--no-skip-rt-dead` restores them; `--skip-probes` optionally skips 3 indirect light-probe compute passes when `--lit` is active).
   - `VICTORY_SOFT_VIEWS=copies`, `VICTORY_WC_NO_BACK=1`, `VICTORY_WC_NO_BACK_MIN_KB=1024`, `VICTORY_TEXSPK_PASS_MS=8`, `VICTORY_PASSES_HOT=1`, `VICTORY_HELPER_PRIORITY=1`.
   - `VICTORY_AMBIENT=0.8`, `VICTORY_AMBIENT_AIR=1` (keeps `VICTORY_AMBIENT_SPECULAR` off by default to avoid green/purple reflection tint; toggle via `F1` -> `REFLECTION ESTIMATE`).
   - `VICTORY_BVH_MISS=1`, `VICTORY_NAN_SCRUB=1`, `VICTORY_EARLY_DEPTH=1`.
   - `VICTORY_LEAVE_OUT=02384a60fda6f2d0,731a39171b568298` (pass `--face-fix` to keep `02384a60fda6f2d0` enabled when VRAM/GPU headroom allows).

---

## 5. Upscaling & Frame Generation (`--dlss`, `--fg`, `fetch-upscalers.sh`)

Fetch the required third-party SDK binaries once into `<runtime>/bin/`:
```bash
./linux/fetch-upscalers.sh --all --dest=./runtime/bin
```

- **DLSS Super Resolution (default on NVIDIA):** Series S renders at **`1920x1080` output** (`1280x720 -> 1080p` in `quality` / default `balanced`, `626p -> 1080p` in `perf`, `540p -> 1080p` in `perf720`). Note: `dlaa` on `series-s` crashes at startup, so `linux/play.sh` clamps it to `quality`. When FG is off, `VICTORY_STREAMLINE_PRESENT=1` is set cleanly.
- **DLSS Preset Tip (RTX 20 / 30):** Keep default or pass `--dlss-preset=k`. Presets `m`/`l` use heavy DLSS 4.5 FP8 transformer models without native FP8 hardware on Turing/Ampere and cut base FPS noticeably.
- **AMD FSR 3.1.6 Frame Generation 2× (`framegen` or `--fg`):** Supported on **RTX 20 / 30 & AMD GPUs**. Automatically sets `VICTORY_FSR_FRAMEGEN=1`, `VICTORY_FRAMEGEN_X=2`, `VICTORY_FRAMEGEN_ROOM_RESERVE=1`, and `VICTORY_TEXTURE_ROOM_PERCENT=80`. Uses `amd_fidelityfx_loader_dx12.dll` + `amd_fidelityfx_framegeneration_dx12.dll` alongside DLSS SR on NVIDIA.
- **DLSS Frame Generation (RTX 40 / 50):** Automatically selected by `framegen` / `--fg` when an RTX 40/50 GPU and `sl.dlss_g.dll` are detected (`VICTORY_FRAMEGEN=1`, `VICTORY_FRAMEGEN_X=2`).

---

## 6. F1 Menu, Mouse/Keyboard & Shader Cache (`--preload`)

- **`F1` Settings Menu:** Reads/writes `<runtime>/victory-settings.txt` (`VICTORY_HOME` + `VICTORY_MENU_FILE`). `linux/play.sh` loads saved `VICTORY_*` values before applying explicit CLI flags.
- **`F3` HUD:** Live FPS, GPU/CPU frame times, and VRAM statistics.
- **Mouse & Keyboard (`--mnk`):** Sets `VICTORY_MNK=1`, copies `bindings.ini` into `<runtime>/bindings.ini` if absent, and exports `VICTORY_MNK_BINDINGS`.
- **Shader Cache Preload (`--preload`):** Runs `victory.exe preload <title_dir>` synchronously under Wine to pre-translate shaders after any engine update (`--clear-shaders` resets shader/pipeline caches while keeping saves and `victory-settings.txt`).

---

## 7. `gamescope` & `gamemode`

On distros where `gamescope` has `cap_sys_nice=ep`, `ld.so` strips `LD_PRELOAD` before `gamescope`. `linux/play.sh` always places `gamemoderun` **after `--`** (`gamescope ... -- gamemoderun wine ...`). Use `--gamescope` only when explicit compositor scaling is desired (`--no-gamescope` is default in `v0.6.0` because DLSS/FSR already output native `1920x1080` or `2560x1440`).
