# Tested & Rejected Configurations

Every optimization in **VIctory-Tux** is kept only if it passes A/B benchmarking (`tools/bench_parse.py`), visual inspection across outdoor and dense indoor scenes, and zero-error kernel/runtime stability checks (`dmesg` `NVRM/Xid`, `vkd3d_wave64=0`, no torn geometry or broken surfaces). Below are **31 tested changes that were rejected** and disabled or removed in `linux/play.sh` and the runtime.

| # | Setting / Change | Tested Result | Why Rejected |
|---|---|---|---|
| 1 | `VICTORY_TABLE_CONSTANTS=1` | GPU hang / black screen | Triggers `Xid 109` GPU hang on NVIDIA via vkd3d-proton; must stay `0`. |
| 2 | `VICTORY_SHADER_OPT=959` (enables bit `512` `BARRIERS`) | Shader hang / regression | Aggressive barrier removal causes hazards and `Xid 109` hangs on NVIDIA; keep bit `512` off (`447`). |
| 3 | `VICTORY_SHADER_OPT=1983` (enables bit `1024` `FAST`) | Visual artifacts / hangs | Unsafe DXIL fast-math / lowering breaks compute outputs under vkd3d-proton. |
| 4 | `VICTORY_SHADER_OPT=3007` (enables bit `2048` `NARROW`) | Correctness bugs / artifacts | Miscompiles typed buffer loads on character geometry. |
| 5 | `VICTORY_WAVE_WIDE=0` | `-12%` to `-18%` FPS | Disables safe `wide_last` wave scheduling, sharply hurting GPU occupancy on dense draws. |
| 6 | Forced Wave64 list (`cool_fox 3c1f8bd`) + `CS_TransmissionVolumetrics_Tiled*` | Immediate `Xid 109` / `DeviceLost` | Exceeds VGPR/scheduler safety on NVIDIA when forced to Wave64 (`vkd3d_wave64`); removed in commit `c3ebb79`. |
| 7 | `VICTORY_COPY_BESIDE=1` / `VICTORY_STORE_BESIDE=1` | Race / torn buffers | Parallel copy/store side-paths conflict with `RELAY=2` fetch checks on Wine, introducing frame corruption. |
| 8 | `VICTORY_JOIN_BARRIERS=1` | Stutter / race artifacts | Merging barriers across joined copy ranges breaks synchronization on NVIDIA Vulkan queues. |
| 9 | `VKD3D_CONFIG=...,single_queue` | `~ -9%` FPS, `+5 ms` GPU wait | Serializes copy/compute and graphics queues unnecessarily on `vkd3d-proton master`. |
| 10 | `VICTORY_SPLIT_LDS_OPT=2` | Hang / corruption | Mode `2` (aggressive inter-block UAV fence mode) causes shader faults under NVIDIA Vulkan; mode `1` is safe (`0` on AMD). |
| 11 | `VICTORY_MESH_LAUNCH=1` | Lower FPS / stalls | Full amplification mesh launch adds GPU overhead vs dynamic indirect counts (`VICTORY_MESH_DYN_COUNTS=1` + `MESH_LAUNCH=0`). |
| 12 | `VICTORY_WATCH_RESERVATION=1` | Higher CPU prep latency | Write-watch batching overhead exceeds its savings under Wine's `virtual_mutex`. |
| 13 | `VICTORY_LOADING_DRAIN=1` | Longer loading stalls | Pre-draining full staging queues stalls initial stream transitions without improving steady-state FPS. |
| 14 | `VICTORY_CARD_AWAKE=1` | Extra CPU overhead, lower p10 | Keeping card-check worker spinning competes with prepare/submit threads on 6c/12t CPUs. |
| 15 | `VICTORY_LAND_THREADS=4` on 6c/12t + `ASYNC_SUBMIT=1` | Lower `p10` / `1% low` | Oversubscribes 6 physical cores alongside `ASYNC_SUBMIT=1` and `PIPELINE_WORKERS`; `LAND_THREADS=3` wins cleanly. |
| 16 | `Proton-CachyOS x86_64_v4-llvm` (AVX-512) on Rocket Lake | **`-8%` FPS** (`14.13` vs `15.32`) | AVX-512 instructions trigger Rocket Lake clock/power throttling; `x86_64_v3` is consistently faster. |
| 17 | `fast` (`720p x0.67`) + `gamescope` `NIS` | Heavily pixelated image, minor FPS delta | Excessive aliasing/shimmering on `1440p` displays compared to `gamescope` `FSR` (`--sharpness 4`). |
| 18 | Removed experiment: water tiled-light skip (`WATER_LIGHT=0`) | Dark brown/black water + `Xid 109` | Skipping `CS_TransmissionVolumetrics_Tiled*` corrupts close-up water shading and destabilizes NVIDIA scheduling; removed from runtime. |
| 19 | Removed experiment: temporal volumetric scatter thinning (`THIN_SCATTER=2`) | Cloud projection over characters + `Xid 109` | Running `CS_Gather_Classified*` every second frame causes foreground volumetric ghosting during camera rotation and reproduces `Xid 109` on dense outdoor transitions; removed from runtime. |
| 20 | `VICTORY_CAST_E5=1` | Dark muddy close-up water, 0 median FPS gain | Zero-copy `R32_UINT -> R9G9B9E5_SHAREDEXP` SRV aliasing darkens water shading under vkd3d-proton; disabled by default. |
| 21 | `VICTORY_UP_QUEUE=1` | 31+ `intermapRegisterDmaMapping` -> `Xid 109` | Separate upload command queue triggers NVIDIA `620.x` DMA mapping storm and GPU context timeout under `INPLACE=1`. |
| 22 | `VKD3D_SWAPCHAIN_LATENCY_FRAMES=1` | `behind` thread `28 -> 94 ms/frame` | Tight swapchain latency cap starves the async submission pipeline under Wine/gamescope. |
| 23 | `VICTORY_LATE_WAIT=3` + `VICTORY_HEAP_ROUND=64` | `-17%` FPS, `behind` thread `95–99 ms` | Extra submission deferral and coarse heap rounding stall CPU-to-GPU pipelining. |
| 24 | `VICTORY_NAN_SCRUB=1` + 4 billboard `VICTORY_LEAVE_OUT` hashes + `02384a60fda6f2d0` | Ghost/translucent face artifacts + ocean/banding regressions | Dropping extra billboard passes or `CS_DefragHeap_ComputeRelocations` (`02384a60fda6f2d0`) breaks animations and ocean/sky shading; `VICTORY_LEAVE_OUT` defaults to `731a39171b568298` only. |
| 25 | `VICTORY_CARD_BUFFERS_MIN_KB=64` (on 8 GB GPUs) | 6x more GPU hash/cmp (`12/51 -> 125/307`), `+220 MB` copies, `128` refused | Too low a threshold floods the card-buffer budget on 8 GB cards; **`256 KiB`** yields `0` refused buffers and minimal GPU compare cost. |
| 26 | Always-on strict VRAM eviction (`VICTORY_VRAM_STRICT_EVICT=1`) without mip-drop | `41,000–53,500` `no-room` texture re-uploads | Thrashing texture uploads on 8 GB VRAM; made opt-in and replaced by selective `VICTORY_TEXTURE_MIP_DROP=1` (`MIN_SIZE=2048`) + `VICTORY_CARD_ROOM_FOR_TARGETS_MB=1024`. |
| 27 | `VICTORY_AMBIENT_SPECULAR=1` + `VICTORY_PORT_CONSTANTS_ORDER=1` (and `_ALONE=1`) | `-22%` median FPS in dense indoor scenes, 2x copyback wait (`12.3 -> 24.1 ms`) | Inserts ~`1,800` indirect draw clamps/frame on GPU and adds a top-edge tint/band in dense `4k–6k` draw interiors; both set to `0` by default. |
| 28 | Default `VICTORY_FETCH_CHECK=1` & `storage/settings/settings.xml` | Extra readback overhead / ignored file | `FETCH_CHECK=1` adds unnecessary verification cost on steady frames when `WC_NO_BACK=1` is active (now opt-in for debugging); Series S builds do not read `settings.xml`. |
| 29 | `VICTORY_PORT_DESCRIPTORS=1` + `VICTORY_TABLE_NAMED_ONLY=1` on NVIDIA Linux | 11,045 missed view records, texture flickering & cutouts | Fallback missed active texture/object view writes on Linux/Wine, causing flashing textures and blocky silhouette cutouts; both kept `0`. |
| 30 | `VICTORY_WC_NO_BACK=1` on NVIDIA Linux | `18.1 GB` unsynced WC shader writes, 1B+ corrupt indirect mesh groups | Skipping write-back sync broke CPU-read/indirect mesh buffers and LOD geometry; kept `0`. |
| 31 | `VICTORY_TEXTURE_MIP_DROP=1` on `nvidia-8gb` (v0.5.2) | Blurry low-res textures ("San Andreas" look) & mip mismatch | Unneeded with 64 MiB pool blocks and 1+ GiB free pool room; kept `0` on `nvidia-8gb`. |

---

## Verified Working Safe Baseline (`SHADER_OPT=447` Bitmask)

The active default `VICTORY_SHADER_OPT=447` enables:
- Bit `1` (`1`) — scalarization / basic algebraic cleanups
- Bit `2` (`2`) — dead code / unused channel elimination
- Bit `4` (`4`) — copy propagation
- Bit `8` (`8`) — control-flow simplification
- Bit `16` (`16`) — safe LICM / invariant hoisting
- Bit `32` (`32`) — safe extended fold (`FOLD_EXT` baseline)
- Bit `64` (`64`) + `128` (`128`) + `256` (`256`) — verified fast DXIL passes (`sum = 447`), keeping bits `512` (`BARRIERS`), `1024` (`FAST`), and `2048` (`NARROW`) strictly **off**.
