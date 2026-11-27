# Tested & Rejected Configurations

Every optimization in **VIctory-Tux** is kept only if it passes A/B benchmarking (`tools/bench_parse.py`) and zero-error kernel/runtime stability checks (`dmesg` `NVRM/Xid`, `vkd3d_wave64=0`, no torn geometry or broken skin/faces). Below are **17 tested changes that were rejected** and disabled by default in `linux/play.sh`.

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
| 17 | `fast` (`720p x0.67`) + `gamescope` `NIS` | Heavily pixelated image, minor FPS delta | Excessive aliasing/shimmering on `1440p` displays compared to `balanced` (`936p x0.67`) + `gamescope` `FSR`. |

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
