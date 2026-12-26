#!/usr/bin/env bash
# Unified Linux launcher for VIctory-Tux (Proton/Wine + vkd3d-proton + gamemode + optional gamescope).
# Synced with VIctory-NVIDIA v2026.11.29.05 settings + Linux/Proton 8 GB NVIDIA OOM protections.
# Supports automatic GPU/VRAM/BAR1 detection, NVIDIA DLSS SR/FG, AMD FSR 3 Frame Generation 2x,
# the in-game settings menu, Mouse & Keyboard (bindings.ini), and shader preload.
#
# Usage:
#   ./linux/play.sh [balanced|framegen|perf|fast|perf720|turbo|1440p|series-x|sharp|safe] [options]
#
# Profiles:
#   balanced (default)      -- Series S, 1920x1080 out, DLSS Quality (1280x720 -> 1080p), FG off
#   framegen                -- balanced + Frame Gen 2x (FSR 3 FG on RTX 20/30 & AMD, DLSS FG on RTX 40/50)
#   perf / fast             -- Series S, DLSS Balanced (1113x626 -> 1080p)
#   perf720 / turbo         -- Series S, DLSS Performance (960x540 -> 1080p)
#   1440p / series-x /sharp -- Series X, 2560x1440 out, DLSS Quality (for 12-24 GB GPUs)
#   safe                    -- Conservative fallback (VICTORY_THIN=0, CARD_STEPS=0, WC_NO_BACK=0, upscalers off)
#
# Engines:
#   --engine=tux (default)  Ray tracing on NVIDIA and AMD, DLSS, FSR, frame generation (victory-tux.exe)
#   --engine=classic        The runtime of Nightly 04 and earlier (victory.exe)
#   Options marked * exist only in the classic engine. The Tux engine ignores them.
#
# Options:
#   --no-rt                 Tux engine only: turn ray tracing off (some interiors may look wrong)
#   --simple-loops          Tux engine only: simpler shader loops, for drivers that hang or crash
#   --dlss[=MODE]           NVIDIA DLSS SR: quality (default), balanced, performance, ultraperformance, dlaa, off
#   --dlss-preset=PRESET    DLSS preset: auto, k, j, m, l (default left unset)
#   --fsr[=MODE]            Title FidelityFX path on Series S (VICTORY_FSR_PATH=1) or PC FSR on Series X
# * --pc-fsr                Force PC FidelityFX (VICTORY_PC_FSR=1) instead of Streamline/DLSS
#   --fg / --no-fg          Enable/disable 2x Frame Generation (auto-selects FSR 3 on RTX 20/30, DLSS-G on RTX 40/50)
#   --fg-type=TYPE          auto (default), fsr, dlss
#   --fg-x=N                Frame generation multiplier: 2 (default), 3, 4
# * --face-fix              Keep compute 02384a60fda6f2d0 enabled (only leave out 731a39171b568298)
# * --pool-small            Opt in to VICTORY_POOL_SMALL=1 (off by default to avoid tree flicker)
# * --sampled-evict         Opt in to VICTORY_SAMPLED_EVICT=1 (off by default to avoid foliage flicker)
# * --no-skip-rt-dead       Keep dead RT skinning/hair/BVH-trace/GatherCopy passes enabled when RT is off
# * --skip-probes           Also skip 3 indirect light-probe shaders when --lit is active and --rt is off
#   --sharp-1440p           Enable gamescope FSR scaling (-F fsr --sharpness 3) for 1440p displays
#   --mnk                   Enable Mouse & Keyboard (VICTORY_MNK=1 + <runtime>/bindings.ini)
#   --preload               Pre-translate shaders & warm pipeline cache for the title directory, then exit
#   --clear-shaders         Clear translated shader/pipeline cache via victory.exe clear-shaders, then exit
#   --gpu=MODE              auto, nvidia-8gb, nvidia-12gb, nvidia-16gb, amd, generic
# * --gpu-detile            Enable experimental GPU texture detiling
#   --bench                 Write source frame intervals to runtime/logs
#   --game-dir=PATH         Path to directory containing game_scarlett_master.exe
#   --runtime=PATH          Runtime directory for pfx/cache/data/logs (default: ./runtime or $VICTORY_RUNTIME_DIR)
#   --proton=PATH           Proton/Wine directory (must contain files/bin/wine or bin/wine)
#   --vkd3d=PATH            vkd3d-proton x64 directory (overrides Proton bundled vkd3d)
#   --console=MODE          series-s (default, or series-x on 1440p/series-x profile)
#   --gamescope             Enable gamescope wrapper (uses linear scaling by default)
#   --no-gamescope          Disable gamescope (default)
#   --gs-filter=NAME        linear (default), fsr, nis, sgsr, integer, nearest
#   --gs-sharpness=N        0 (sharpest) .. 20 (softest), default 4
#   --gs-out=WxH            Output resolution for gamescope (default: auto-detected or 1920x1080)
#   --gs-rate=HZ            Refresh rate for gamescope (default: auto-detected or 60)
#   --gs-backend=MODE       auto (default), wayland, headless, sdl
#   --gs-windowed           Run gamescope borderless (-b) instead of fullscreen (-f)
#   --gamemode              Wrap launch inside gamemoderun after gamescope -- (default: on)
#   --no-gamemode           Disable gamemoderun
#   --mangohud              Enable MangoHud overlay (--mangoapp with gamescope)
# * --lit / --no-lit        Enable/disable ambient fill (default: on, VICTORY_AMBIENT=0.8, AIR=1)
# * --rt                    Enable title ray tracing (VICTORY_BVH_MISS=0; drops nodxr from VKD3D_CONFIG)
#   --fps=N                 Target 30, 40, 45, 50, 60, 72, 90, 120 or off (--fps60 still works)
# * --split-pacing          Share a fixed deadline with direct Present (experimental, FG off)
# * --wine-reserved-pages   Commit anonymous Wine physical pages on demand (experimental)
# * --previous-shaders      Translate shaders as Nightly 03 did (separate cache, for comparisons)
# * --keep-targets          Ask the driver to move textures out of VRAM before render targets (experimental)
#   --dry-run               Print resolved paths and environment without launching
#   -h, --help              Show this help and exit

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
WORKSPACE_ROOT="$(cd -- "$REPO_ROOT/.." && pwd -P)"

BASE="${VICTORY_BASE_DIR:-$REPO_ROOT}"
RT="${VICTORY_RUNTIME_DIR:-}"
if [ -z "$RT" ]; then
  if [ -d "$BASE/runtime" ]; then
    RT="$BASE/runtime"
  elif [ -d "$BASE/mutant-runtime" ]; then
    RT="$BASE/mutant-runtime"
  elif [ -d "$WORKSPACE_ROOT/mutant-runtime" ]; then
    RT="$WORKSPACE_ROOT/mutant-runtime"
  else
    RT="$BASE/runtime"
  fi
fi

VKD3D_MASTER="${VICTORY_VKD3D_DIR:-}"
if [ -z "$VKD3D_MASTER" ]; then
  for d_cand in "$BASE/vkd3d-proton-master" "$WORKSPACE_ROOT/vkd3d-proton-master"; do
    if [ -d "$d_cand" ]; then
      VKD3D_MASTER="$d_cand"
      break
    fi
  done
fi

PROTON_INPUT="${VICTORY_PROTON_DIR:-auto}"
PRESET="balanced"
ENGINE="${VICTORY_ENGINE:-tux}"
NO_RT=0
SIMPLE_LOOPS=0
GPU_PROFILE="${VICTORY_GPU_PROFILE_MODE:-auto}"
CONSOLE_MODE="${VICTORY_CONSOLE:-}"
GAME_DIR="${VICTORY_GAME_DIR:-}"
ACTION="run"

UPSCALER_MODE=""
UPSCALER_PRESET="quality"
CLI_UPSCALER_SET=0
DLSS_PRESET="${VICTORY_DLSS_PRESET:-}"
CLI_DLSS_PRESET_SET=0
PC_FSR=0

FG_MODE="off"
CLI_FG_SET=0
FG_TYPE="auto"
FG_X="${VICTORY_FRAMEGEN_X:-2}"
CLI_FG_X_SET=0

FACE_FIX=0
POOL_SMALL=0
SAMPLED_EVICT_OPT=0
SKIP_RT_DEAD=1
SKIP_PROBES=0
MNK_ENABLE=0
LIT=1
CLI_LIT_SET=0
RT_ON=0
FPS_CAP=""
PACE=""
RESERVE_PAGES=""
OLD_SHADERS=""
DRY_RUN=0
BENCH=0

USE_GAMESCOPE=""
GS_FILTER="${VICTORY_GS_FILTER:-linear}"
GS_SHARPNESS="${VICTORY_GS_SHARPNESS:-4}"
GS_OUT="${VICTORY_GS_OUT:-auto}"
GS_RATE="${VICTORY_GS_RATE:-auto}"
GS_BACKEND="${VICTORY_GS_BACKEND:-auto}"
GS_WINDOWED=0
USE_GAMEMODE=1
USE_MANGOHUD=0
EXTRA_ARGS=()

for arg in "$@"; do
  case "$arg" in
    balanced|framegen|perf|fast|perf720|turbo|1440p|series-x|sharp|safe)
      PRESET="$arg"
      ;;
    --engine=*) ENGINE="${arg#*=}" ;;
    --no-rt) NO_RT=1 ;;
    --simple-loops) SIMPLE_LOOPS=1 ;;
    --dlss)
      UPSCALER_MODE="dlss"; UPSCALER_PRESET="quality"; CLI_UPSCALER_SET=1
      ;;
    --dlss=off|--no-dlss)
      UPSCALER_MODE="off"; CLI_UPSCALER_SET=1
      ;;
    --dlss=*)
      UPSCALER_MODE="dlss"; UPSCALER_PRESET="${arg#*=}"; CLI_UPSCALER_SET=1
      ;;
    --dlss-preset=*)
      DLSS_PRESET="${arg#*=}"; CLI_DLSS_PRESET_SET=1
      ;;
    --fsr)
      UPSCALER_MODE="fsr"; UPSCALER_PRESET="quality"; CLI_UPSCALER_SET=1
      ;;
    --fsr=*)
      UPSCALER_MODE="fsr"; UPSCALER_PRESET="${arg#*=}"; CLI_UPSCALER_SET=1
      ;;
    --pc-fsr)
      PC_FSR=1
      if [ "$CLI_UPSCALER_SET" = 0 ]; then
        UPSCALER_MODE="fsr"; UPSCALER_PRESET="quality"; CLI_UPSCALER_SET=1
      fi
      ;;
    --fg)
      FG_MODE="on"; CLI_FG_SET=1
      ;;
    --no-fg)
      FG_MODE="off"; CLI_FG_SET=1
      ;;
    --fg-type=*)
      FG_TYPE="${arg#*=}"
      ;;
    --fg-x=*)
      FG_X="${arg#*=}"; CLI_FG_X_SET=1
      ;;
    --face-fix) FACE_FIX=1 ;;
    --pool-small) POOL_SMALL=1 ;;
    --sampled-evict) SAMPLED_EVICT_OPT=1 ;;
    --no-skip-rt-dead) SKIP_RT_DEAD=0 ;;
    --skip-probes) SKIP_PROBES=1 ;;
    --sharp-1440p) USE_GAMESCOPE=1; GS_FILTER="fsr"; GS_SHARPNESS="3" ;;
    --mnk) MNK_ENABLE=1 ;;
    --preload) ACTION="preload" ;;
    --clear-shaders) ACTION="clear-shaders" ;;
    --gpu=*) GPU_PROFILE="${arg#*=}" ;;
    --game-dir=*) GAME_DIR="${arg#*=}" ;;
    --runtime=*) RT="${arg#*=}" ;;
    --proton=*) PROTON_INPUT="${arg#*=}" ;;
    --vkd3d=*) VKD3D_MASTER="${arg#*=}" ;;
    --console=*) CONSOLE_MODE="${arg#*=}" ;;
    --gamescope) USE_GAMESCOPE=1 ;;
    --no-gamescope) USE_GAMESCOPE=0 ;;
    --gs-filter=*) GS_FILTER="${arg#*=}" ;;
    --gs-sharpness=*) GS_SHARPNESS="${arg#*=}" ;;
    --gs-out=*) GS_OUT="${arg#*=}" ;;
    --gs-rate=*) GS_RATE="${arg#*=}" ;;
    --gs-backend=*) GS_BACKEND="${arg#*=}" ;;
    --gs-windowed) GS_WINDOWED=1 ;;
    --gamemode) USE_GAMEMODE=1 ;;
    --no-gamemode) USE_GAMEMODE=0 ;;
    --mangohud) USE_MANGOHUD=1 ;;
    --lit) LIT=1; CLI_LIT_SET=1 ;;
    --no-lit) LIT=0; CLI_LIT_SET=1 ;;
    --rt) RT_ON=1 ;;
    --fps60) FPS_CAP=60 ;;
    --fps=*) FPS_CAP="${arg#*=}"
      case "$FPS_CAP" in
        30|40|45|50|60|72|90|120|off) ;;
        *) echo "Invalid FPS target. Choose 30, 40, 45, 50, 60, 72, 90, 120 or off." >&2; exit 2 ;;
      esac ;;
    --split-pacing) PACE=1 ;;
    --no-split-pacing) PACE=0 ;;
    --wine-reserved-pages) RESERVE_PAGES=1 ;;
    --no-wine-reserved-pages) RESERVE_PAGES=0 ;;
    --previous-shaders) OLD_SHADERS=1 ;;
    --no-previous-shaders) OLD_SHADERS=0 ;;
    --keep-targets) export VICTORY_RESIDENCY_HIGH=1 ;;
    --no-keep-targets) export VICTORY_RESIDENCY_HIGH=0 ;;
    --dry-run) DRY_RUN=1 ;;
    --bench) BENCH=1 ;;
    --gpu-detile) export VICTORY_GPU_DETILE=1 ;;
    --no-gpu-detile) export VICTORY_GPU_DETILE=0 ;;
    -h|--help)
      sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) EXTRA_ARGS+=("$arg") ;;
  esac
done

case "$ENGINE" in
  tux) EXE_NAME=victory-tux.exe ;;
  classic) EXE_NAME=victory.exe ;;
  *) echo "Invalid engine '$ENGINE'. Choose tux or classic." >&2; exit 2 ;;
esac

case "$UPSCALER_PRESET" in
  quality|balanced|performance|ultraperformance|dlaa) ;;
  *)
    echo "Error: invalid upscaler preset '$UPSCALER_PRESET' (expected quality, balanced, performance, ultraperformance, or dlaa)" >&2
    exit 1
    ;;
esac

case "$FG_TYPE" in
  auto|fsr|dlss) ;;
  *)
    echo "Error: invalid --fg-type '$FG_TYPE' (expected auto, fsr, or dlss)" >&2
    exit 1
    ;;
esac

case "$FG_X" in
  2|3|4) ;;
  *)
    echo "Error: invalid --fg-x '$FG_X' (expected 2, 3, or 4)" >&2
    exit 1
    ;;
esac

if [ -z "$CONSOLE_MODE" ]; then
  case "$PRESET" in
    1440p|series-x|sharp) CONSOLE_MODE="series-x" ;;
    *) CONSOLE_MODE="series-s" ;;
  esac
fi

if [ "$CLI_FG_SET" = 0 ] && [ "$PRESET" = "framegen" ]; then
  FG_MODE="on"
fi

# Resolve paths before changing to the executable directory.
RT="$(realpath -m -- "$RT")"
if [[ -n "$GAME_DIR" ]]; then GAME_DIR="$(realpath -m -- "$GAME_DIR")"; fi
if [[ "$BENCH" == 1 && "$ACTION" != run ]]; then
  echo "Frame capture requires a game session." >&2
  exit 2
fi

# Resolve the executable of the chosen engine
EXE="${VICTORY_EXE:-}"
if [[ "$ENGINE" == tux ]]; then
  EXE="${VICTORY_TUX_EXE:-}"
  if [ -z "$EXE" ]; then
    for exe_cand in \
      "$RT/bin/victory-tux.exe" \
      "$REPO_ROOT/engine/target/x86_64-pc-windows-msvc/release/victory-tux.exe" \
      "$REPO_ROOT/engine/target/release/victory-tux.exe"; do
      if [ -f "$exe_cand" ]; then EXE="$exe_cand"; break; fi
    done
  fi
fi
if [ -z "$EXE" ] && [[ "$ENGINE" == classic ]]; then
  for exe_cand in \
    "$RT/bin/victory.exe" \
    "$REPO_ROOT/target/x86_64-pc-windows-msvc/release/victory.exe" \
    "$REPO_ROOT/target/x86_64-pc-windows-gnu/release/victory.exe" \
    "$REPO_ROOT/target/x86_64-pc-windows-gnu/diag/victory.exe" \
    "$REPO_ROOT/target/release/victory.exe"; do
    if [ -f "$exe_cand" ]; then
      EXE="$exe_cand"
      break
    fi
  done
fi
[ -n "$EXE" ] || EXE="$RT/bin/$EXE_NAME"
EXE="$(realpath -m -- "$EXE")"

# Resolve game directory containing game_scarlett_master.exe
if [ -z "$GAME_DIR" ]; then
  for g_cand in \
    "$BASE/game" \
    "$REPO_ROOT/game" \
    "$WORKSPACE_ROOT/game" \
    "$WORKSPACE_ROOT/game_link"; do
    if [ -f "$g_cand/game_scarlett_master.exe" ]; then
      GAME_DIR="$(readlink -f "$g_cand")"
      break
    fi
  done
fi
[ -n "$GAME_DIR" ] || GAME_DIR="$BASE/game"
GAME_EXE="$GAME_DIR/game_scarlett_master.exe"

# Resolve Proton / Wine root
resolve_proton_root() {
  local spec="$1"
  if [ "$spec" = "auto" ] || [ "$spec" = "v3" ] || [ "$spec" = "nightly" ]; then
    python3 -B "$SCRIPT_DIR/proton_runner.py" "$BASE" "$spec"
  elif [ "$spec" = "v4-llvm" ] || [ "$spec" = "v4" ]; then
    for cand in "$BASE/proton-cachyos-v4-llvm" "$WORKSPACE_ROOT/proton-cachyos-v4-llvm"; do
      if [ -x "$cand/files/bin/wine" ] || [ -x "$cand/bin/wine" ]; then
        echo "$cand"
        return 0
      fi
    done
    return 1
  else
    echo "$spec"
  fi
}

PROTON_ROOT="$(resolve_proton_root "$PROTON_INPUT" || true)"
if [[ -n "$PROTON_ROOT" ]]; then PROTON_ROOT="$(realpath -m -- "$PROTON_ROOT")"; fi
if [ -n "$PROTON_ROOT" ] && [ -x "$PROTON_ROOT/files/bin/wine" ]; then
  PROTON="$PROTON_ROOT/files"
else
  PROTON="$PROTON_ROOT"
fi

[ -n "$USE_GAMESCOPE" ] || USE_GAMESCOPE=0

[ -n "$PROTON" ] && [ -x "$PROTON/bin/wine" ] || {
  echo "Error: Proton/Wine binary not found. Pass --proton=/path/to/proton or set VICTORY_PROTON_DIR." >&2
  exit 1
}
[ -x "$PROTON/bin/wineserver" ] || { echo "Error: wineserver not found in $PROTON/bin" >&2; exit 1; }
[ -f "$EXE" ] || { echo "Error: $EXE_NAME not found at $EXE. Run ./linux/install.sh, or build it with ./linux/build.sh release." >&2; exit 1; }
if [ "$ACTION" != "clear-shaders" ]; then
  [ -f "$GAME_EXE" ] || {
    echo "Error: title executable not found at $GAME_EXE. Pass --game-dir=/path/to/dump or set VICTORY_GAME_DIR." >&2
    exit 1
  }
fi

D3DC_SRC=""
for dc_cand in \
  "$RT/bin/d3dcompiler_47.dll" \
  "$BASE/bin/d3dcompiler_47.dll" \
  "${WINEPREFIX:-$RT/pfx}/drive_c/windows/system32/d3dcompiler_47.dll" \
  "$WORKSPACE_ROOT/mutant-runtime/bin/d3dcompiler_47.dll"; do
  if [ -f "$dc_cand" ]; then
    D3DC_SRC="$dc_cand"
    break
  fi
done
[ -n "$D3DC_SRC" ] || {
  echo "Error: native d3dcompiler_47.dll not found in $RT/bin or prefix system32." >&2
  exit 1
}

if [ "$USE_GAMESCOPE" = 1 ] && ! command -v gamescope >/dev/null 2>&1; then
  echo "Warning: gamescope not found; running without gamescope." >&2
  USE_GAMESCOPE=0
fi
if [ "$USE_GAMEMODE" = 1 ] && ! command -v gamemoderun >/dev/null 2>&1; then
  USE_GAMEMODE=0
fi
if [ "$USE_MANGOHUD" = 1 ] && ! command -v mangohud >/dev/null 2>&1; then
  echo "Warning: mangohud not found; overlay disabled." >&2
  USE_MANGOHUD=0
fi

source "$SCRIPT_DIR/hardware.sh"
detect_victory_gpu /sys/class/drm
if [[ "$GPU_PROFILE" == generic ]]; then
  echo "Using a generic GPU profile without NVIDIA or AMD driver overrides." >&2
fi
if [[ "$GPU_PROFILE" != nvidia-* && "$PRESET" != safe && ( "$UPSCALER_MODE" == dlss || ( "$FG_MODE" == on && "$FG_TYPE" == dlss ) ) ]]; then
  echo "DLSS requires an NVIDIA profile. Choose auto or FSR." >&2
  exit 2
fi

# Detect physical CPU core count & SMT sibling topology
PHYS_CORES="$(lscpu -p=CORE,SOCKET 2>/dev/null | grep -v '^#' | sort -u | wc -l || true)"
if [ -z "$PHYS_CORES" ] || [ "$PHYS_CORES" -lt 1 ]; then
  PHYS_CORES="$(nproc)"
fi

if [ -z "${WINE_CPU_TOPOLOGY+x}" ]; then
  victory_cpu_topology /sys/devices/system/cpu "$(nproc)"
fi

if (( ! DRY_RUN )); then
  mkdir -p "$RT"/{pfx,cache/vkd3d,cache/nvidia,data,logs,saves-backup}
fi

export PATH="$PROTON/bin:$PATH"
PATCHED_WS="${PATCHED_WINESERVER:-}"
if [ -z "$PATCHED_WS" ] && [ -x "$RT/bin/wineserver" ]; then
  PATCHED_WS="$RT/bin/wineserver"
fi
if [ -n "$PATCHED_WS" ] && [ -x "$PATCHED_WS" ]; then
  export WINESERVER="$PATCHED_WS"
else
  export WINESERVER="$PROTON/bin/wineserver"
fi
export WINELOADER="$PROTON/bin/wine"
export WINEDLLPATH="$PROTON/lib/wine"
export WINEPREFIX="$RT/pfx"
export WINEDEBUG="${WINEDEBUG:-err+all,fixme-all}"
export WINEDLLOVERRIDES="d3d12,d3d12core,dxgi,d3d11,d3d10core,d3dcompiler_47=n"
export PROTON_USE_NTSYNC="${PROTON_USE_NTSYNC:-1}"
export WINEFSYNC="${WINEFSYNC:-1}"

wpath() {
  local p="$1"
  printf 'Z:%s\n' "${p//\//\\}"
}

find_dir_with_any() {
  local d
  for d in "$@"; do
    [ -n "$d" ] && [ -d "$d" ] || continue
    shift_check=0
    if [ -f "$d/amd_fidelityfx_framegeneration_dx12.dll" ] \
      || [ -f "$d/amd_fidelityfx_loader_dx12.dll" ] \
      || [ -f "$d/amd_fidelityfx_upscaler_dx12.dll" ]; then
      readlink -f "$d"
      return 0
    fi
  done
  return 1
}

find_upscaler_dir() {
  local dll="$1"
  shift
  for cand in "$@"; do
    if [ -n "$cand" ] && [ -f "$cand/$dll" ]; then
      readlink -f "$cand"
      return 0
    fi
  done
  return 1
}

FFX_DIR="$(find_dir_with_any \
  "$RT/bin/ffx" "$RT/bin" "$BASE/ffx" "$REPO_ROOT/amd-sdk/FidelityFX/bin" "$WORKSPACE_ROOT/mutant-runtime/bin/ffx" || true)"
DLSS_DIR="$(find_upscaler_dir nvngx_dlss.dll \
  "$RT/bin/dlss" "$RT/bin" "$BASE/dlss" "$WORKSPACE_ROOT/mutant-runtime/bin/dlss" || true)"
STREAMLINE_DIR="$(find_upscaler_dir sl.interposer.dll \
  "${DLSS_DIR:-}" "$RT/bin/dlss" "$RT/bin" "$BASE/dlss" "$WORKSPACE_ROOT/mutant-runtime/bin/dlss" || true)"

if [ -n "$FFX_DIR" ] && [ -z "${VICTORY_FIDELITYFX_DIR+x}" ]; then
  export VICTORY_FIDELITYFX_DIR="$(wpath "$FFX_DIR")"
fi
if [ -n "$STREAMLINE_DIR" ] && [ -z "${VICTORY_STREAMLINE_DIR+x}" ]; then
  export VICTORY_STREAMLINE_DIR="$(wpath "$STREAMLINE_DIR")"
fi

export VICTORY_HOME="$(wpath "$RT")"
export VICTORY_MENU_FILE="$(wpath "$RT/victory-settings.txt")"
export VICTORY_CACHE_DIR="$(wpath "$RT/cache")"
export VICTORY_DATA_DIR="$(wpath "$RT/data")"
export VKD3D_SHADER_CACHE_PATH="$(wpath "$RT/cache/vkd3d")"

if [[ "$ENGINE" == tux ]]; then
  # shellcheck source=linux/engine.sh
  source "$SCRIPT_DIR/engine.sh"
  TUX_DATA="$RT/data-tux"
  TUX_CACHE="$RT/cache/tux"
  if [[ "$(tux_compiler_state "$D3DC_SRC")" == other ]]; then
    echo "The shader compiler is not the tested build. If shaders fail to compile, run linux/fetch-compiler.sh." >&2
  fi
fi

# Read saved overrides from <runtime>/victory-settings.txt BEFORE applying profile/CLI overrides
MENU_SETTINGS_FILE="$RT/victory-settings.txt"
if [ -f "$MENU_SETTINGS_FILE" ]; then
  while IFS= read -r raw_line || [ -n "$raw_line" ]; do
    line="${raw_line%$'\r'}"
    line="${line#"${line%%[![:space:]]*}"}"
    [ -z "$line" ] && continue
    [[ "$line" == \#* ]] && continue
    [[ "$line" == *=* ]] || continue
    k="${line%%=*}"
    v="${line#*=}"
    k="${k%"${k##*[![:space:]]}"}"
    v="${v#"${v%%[![:space:]]*}"}"
    v="${v%"${v##*[![:space:]]}"}"
    [[ "$k" =~ ^VICTORY_[A-Z0-9_]+$ ]] || continue
    case "$k" in
      VICTORY_MENU_MNK)
        [ "$v" = "1" ] && MNK_ENABLE=1
        ;;
      VICTORY_MENU_*)
        continue
        ;;
      VICTORY_MNK)
        [ "$v" = "1" ] && MNK_ENABLE=1
        [ -z "${!k+x}" ] && export "$k=$v"
        ;;
      VICTORY_*)
        # Saved F1 settings provide defaults when caller environment did not pin them
        [ -z "${!k+x}" ] && export "$k=$v"
        ;;
    esac
  done < "$MENU_SETTINGS_FILE"
fi

# Helper: set default only if variable is currently unset
d() { export "$1=${!1-$2}"; }

# Profile selection for upscaler/resolution
if [ "$CLI_UPSCALER_SET" = 0 ] && [ "$PRESET" != "safe" ]; then
  case "$PRESET" in
    perf|fast)
      UPSCALER_MODE="dlss"
      UPSCALER_PRESET="balanced"
      ;;
    perf720|turbo)
      UPSCALER_MODE="dlss"
      UPSCALER_PRESET="performance"
      ;;
    balanced|framegen|1440p|series-x|sharp)
      UPSCALER_MODE="dlss"
      UPSCALER_PRESET="quality"
      ;;
  esac
  if [[ "$GPU_PROFILE" != nvidia-* ]] || [ -z "$STREAMLINE_DIR" ]; then
    UPSCALER_MODE="fsr"
  fi
fi

# Series S DLAA boots into 1920x1080 scene and crashes at start; clamp to quality
if [ "$ENGINE" = classic ] && [ "$CONSOLE_MODE" = "series-s" ] && [ "$UPSCALER_PRESET" = "dlaa" ]; then
  echo "Warning: dlaa is not supported on series-s at startup; using quality instead." >&2
  UPSCALER_PRESET="quality"
fi

# Resolve Frame Generation backend
RESOLVED_FG_TYPE=""
if [ "$FG_MODE" = "on" ] && [ "$PRESET" != "safe" ]; then
  if [ "$FG_TYPE" = "auto" ]; then
    if [[ "$GPU_PROFILE" == nvidia-* ]] \
      && printf '%s' "$GPU_DESC" | grep -qiE 'RTX[[:space:]]*(40|50)[0-9]{2}' \
      && [ -n "$STREAMLINE_DIR" ] && [ -f "$STREAMLINE_DIR/sl.dlss_g.dll" ]; then
      RESOLVED_FG_TYPE="dlss"
    else
      RESOLVED_FG_TYPE="fsr"
    fi
  else
    RESOLVED_FG_TYPE="$FG_TYPE"
  fi

  if [ "$RESOLVED_FG_TYPE" = "fsr" ]; then
    if [ -z "$FFX_DIR" ] \
      || [ ! -f "$FFX_DIR/amd_fidelityfx_loader_dx12.dll" ] \
      || [ ! -f "$FFX_DIR/amd_fidelityfx_framegeneration_dx12.dll" ]; then
      echo "Error: FSR 3 Frame Generation requires amd_fidelityfx_loader_dx12.dll and amd_fidelityfx_framegeneration_dx12.dll." >&2
      echo "Run ./linux/fetch-upscalers.sh --fsr to download official signed DLLs." >&2
      exit 1
    fi
    # Upstream FSR 3 FG in Series S/X requires DLSS SR active on NVIDIA (or PC_FSR=1 on Series X)
    if [ "$ENGINE" = classic ] && [[ "$GPU_PROFILE" == nvidia-* ]] && [ -n "$STREAMLINE_DIR" ] && [ "$UPSCALER_MODE" != "dlss" ]; then
      UPSCALER_MODE="dlss"
      [ -n "$UPSCALER_PRESET" ] || UPSCALER_PRESET="quality"
    fi
  elif [ "$RESOLVED_FG_TYPE" = "dlss" ]; then
    if [ -z "$STREAMLINE_DIR" ] || [ ! -f "$STREAMLINE_DIR/sl.dlss_g.dll" ]; then
      echo "Error: DLSS Frame Generation requires sl.dlss_g.dll in $RT/bin/dlss (use --fg-type=fsr on RTX 20/30)." >&2
      exit 1
    fi
    UPSCALER_MODE="dlss"
  fi
fi

# Series X 1440p profile flag
if [ "$CONSOLE_MODE" = "series-x" ]; then
  case "$PRESET" in
    1440p|series-x|sharp) d VICTORY_NATIVE_1440P 1 ;;
  esac
fi

# Apply upscaler env vars
if [ "$PRESET" != "safe" ]; then
  case "$UPSCALER_MODE" in
    dlss)
      if [ -z "$STREAMLINE_DIR" ]; then
        echo "Warning: Streamline DLLs missing in $RT/bin/dlss; falling back to title FidelityFX path." >&2
        export VICTORY_DLSS=0
        export VICTORY_FSR_PATH=1
        export VICTORY_DLSS_MODE="$UPSCALER_PRESET"
        unset VICTORY_STREAMLINE_PRESENT
      else
        export VICTORY_DLSS=1
        export VICTORY_DLSS_MODE="$UPSCALER_PRESET"
        unset VICTORY_FSR_PATH VICTORY_PC_FSR
        if [ "$CLI_DLSS_PRESET_SET" = 1 ] && [ -n "$DLSS_PRESET" ]; then
          export VICTORY_DLSS_PRESET="$DLSS_PRESET"
        fi
        if [ "$FG_MODE" = "off" ]; then
          export VICTORY_STREAMLINE_PRESENT=1
        else
          unset VICTORY_STREAMLINE_PRESENT
        fi
      fi
      ;;
    fsr)
      unset VICTORY_DLSS VICTORY_DLSS_PRESET VICTORY_STREAMLINE_PRESENT
      if [ "$PC_FSR" = 1 ] || [ "$CONSOLE_MODE" = "series-x" ]; then
        export VICTORY_PC_FSR=1
        export VICTORY_DLSS_MODE="$UPSCALER_PRESET"
        unset VICTORY_FSR_PATH
      else
        export VICTORY_FSR_PATH=1
        export VICTORY_DLSS_MODE="$UPSCALER_PRESET"
      fi
      ;;
    off|"")
      unset VICTORY_DLSS VICTORY_DLSS_MODE VICTORY_DLSS_PRESET VICTORY_FSR_PATH VICTORY_PC_FSR VICTORY_STREAMLINE_PRESENT
      ;;
  esac
else
  unset VICTORY_DLSS VICTORY_DLSS_MODE VICTORY_DLSS_PRESET VICTORY_FSR_PATH VICTORY_PC_FSR VICTORY_STREAMLINE_PRESENT VICTORY_FSR_FRAMEGEN VICTORY_FRAMEGEN
fi

# Apply Frame Generation env vars
if [ "$FG_MODE" = "on" ] && [ "$PRESET" != "safe" ]; then
  if [ "$RESOLVED_FG_TYPE" = "fsr" ]; then
    if [ "${VICTORY_PC_FSR:-0}" = "1" ]; then
      export VICTORY_FSR_FRAMEGEN=4
    else
      export VICTORY_FSR_FRAMEGEN=1
    fi
    unset VICTORY_FRAMEGEN VICTORY_STREAMLINE_PRESENT
  else
    export VICTORY_FRAMEGEN=1
    unset VICTORY_FSR_FRAMEGEN VICTORY_STREAMLINE_PRESENT
  fi
  export VICTORY_FRAMEGEN_X="$FG_X"
  export VICTORY_FRAMEGEN_ROOM_RESERVE=1
  export VICTORY_TEXTURE_ROOM_PERCENT=80
else
  unset VICTORY_FSR_FRAMEGEN VICTORY_FRAMEGEN VICTORY_FRAMEGEN_X VICTORY_FRAMEGEN_ROOM_RESERVE
fi

# The safe profile and --previous-shaders leave out the translator changes of Nightly 04.
if [[ "$OLD_SHADERS" == 1 || ( -z "$OLD_SHADERS" && "$PRESET" == safe ) ]]; then
  export VICTORY_SHADER_OPT=447 VICTORY_ONE_WAVE_FORMS=0 VICTORY_RADEON_PASSES=0
fi

# Authoritative VIctory-NVIDIA v2026.11.29.05 settings + Linux 8 GB fixes
if [ "$PRESET" = "safe" ]; then
  export VICTORY_RESIDENCY_HIGH=0
  export VICTORY_GPU_DETILE=0 VICTORY_STAGING_GUARD=0 VICTORY_PRESENT_GATE=0 VICTORY_WINE_RESERVED_PAGES=0
  d VICTORY_THIN 0
  d VICTORY_RELAY 1
  d VICTORY_CARD_STEPS 0
  d VICTORY_WC_NO_BACK 0
  d VICTORY_INPLACE 0
  d VICTORY_ASYNC_SUBMIT 0
  d VICTORY_SUBMIT_FRAMES 1
  d VICTORY_SHOW_AFTER 1
  d VICTORY_PIPELINE_BOOK 1
  d VICTORY_TEARING 1
  export VICTORY_RT_SKIP_DEAD=0
  export VICTORY_RT_SKIP_GATHER_COPY=0
  d VICTORY_D3D12_DRED faults
else
  # Submission and copy machinery
  d VICTORY_THIN 1
  d VICTORY_JOIN_PARTS 8
  d VICTORY_RELAY 2
  d VICTORY_RELAY_COPY 1
  d VICTORY_WIDE_BACK 1
  d VICTORY_CARD_REHASH_RUNS 1
  d VICTORY_JOIN_COPIES 1
  d VICTORY_CARD_STEPS 2
  d VICTORY_INDIRECT_WINDOW 1
  d VICTORY_INDIRECT_BATCH 2
  d VICTORY_UPLOAD_AHEAD 1
  d VICTORY_SHOW_AFTER 1
  d VICTORY_MAP_THREADS 1
  d VICTORY_TEXSPK_PASS_MS 8
  d VICTORY_PASSES_HOT 1
  d VICTORY_HELPER_PRIORITY 1
  d VICTORY_WC_NO_BACK 1
  d VICTORY_WC_NO_BACK_MIN_KB 1024
  d VICTORY_SOFT_VIEWS copies

  # Textures
  d VICTORY_TEXTURE_POOL 1
  d VICTORY_RIPE_BLOCKS 0
  d VICTORY_TEXTURE_NO_WAIT 1
  d VICTORY_TEXTURE_CATCHUP 1
  d VICTORY_STAGING_GUARD 1
  d VICTORY_TEXTURE_STAGE_MS 24
  d VICTORY_LEVELS_ON_DEMAND 0
  d VICTORY_PRELUDE_UPLOADS 1
  d VICTORY_SHOW_NEW_LATER 1
  if [ "$POOL_SMALL" = 1 ]; then
    export VICTORY_POOL_SMALL=1
  else
    d VICTORY_POOL_SMALL 0
  fi
  d VICTORY_TABLED_REREAD 1
  d VICTORY_QUEUE_HOST_TEXTURES 0
  d VICTORY_DUE_INDEX 1
  d VICTORY_FILL_TITLE 1
  d VICTORY_FILL_FREE_PIECES 1

  # Descriptor heaps & sync
  d VICTORY_HEAP_SYNC_FIRST 1
  d VICTORY_SYNC_IN_PLACE 1
  d VICTORY_SPANS_QUICK 1
  d VICTORY_SYNC_FINE 1
  d VICTORY_HEAP_SYNC_AT_SUBMIT 1

  # Lighting without title ray tracing
  if [ "$CLI_LIT_SET" = 1 ]; then
    if [ "$LIT" = 1 ]; then
      export VICTORY_AMBIENT=0.8
      export VICTORY_AMBIENT_AIR=1
    else
      unset VICTORY_AMBIENT VICTORY_AMBIENT_AIR VICTORY_AMBIENT_SPECULAR
    fi
  else
    d VICTORY_AMBIENT 0.8
    d VICTORY_AMBIENT_AIR 1
  fi

  if [ "$RT_ON" = 1 ]; then
    export VICTORY_BVH_MISS=0
    export VICTORY_RT_SKIP_DEAD=0
    export VICTORY_RT_SKIP_GATHER_COPY=0
  else
    d VICTORY_BVH_MISS 1
    if [ "$SKIP_RT_DEAD" = 1 ]; then
      d VICTORY_RT_SKIP_DEAD 1
      d VICTORY_RT_SKIP_GATHER_COPY 1
    else
      export VICTORY_RT_SKIP_DEAD=0
      export VICTORY_RT_SKIP_GATHER_COPY=0
    fi
  fi

  d VICTORY_NAN_SCRUB 1
  d VICTORY_EARLY_DEPTH 1

  if [ "$FACE_FIX" = 1 ]; then
    BASE_LEAVE_OUT="731a39171b568298"
  else
    BASE_LEAVE_OUT="02384a60fda6f2d0,731a39171b568298"
  fi
  if [ "$SKIP_PROBES" = 1 ] && [ "$RT_ON" = 0 ] && [ -n "${VICTORY_AMBIENT:-}" ]; then
    export VICTORY_LEAVE_OUT="$BASE_LEAVE_OUT,3592426e3e9142d8,4a1a6cda9de2974b,14264103296aa43a"
  elif [ "$FACE_FIX" = 1 ]; then
    export VICTORY_LEAVE_OUT="$BASE_LEAVE_OUT"
  else
    d VICTORY_LEAVE_OUT "$BASE_LEAVE_OUT"
  fi

  # Pipeline & skornuta memory/eviction stack
  d VICTORY_PIPELINE_BOOK 1
  d VICTORY_PIPELINE_LOWEST 0
  d VICTORY_PIPELINE_SLOW 0
  d VICTORY_SLOT_EVICT 1
  d VICTORY_SAMPLED_MARKS 1
  if [ "$SAMPLED_EVICT_OPT" = 1 ]; then
    export VICTORY_SAMPLED_EVICT=1
  else
    d VICTORY_SAMPLED_EVICT 0
  fi
  d VICTORY_ALLOCATOR_TRIM 1
  d VICTORY_BUDGET_PACK 1

  # Keep the existing profile unless a cap is explicitly selected. A user
  # override must change both clocks together, even with saved menu defaults.
  if [[ "$FPS_CAP" == off ]]; then
    export VICTORY_FRAME_INTERVAL_MS=0 VICTORY_TITLE_FPS=0
  elif [[ -n "$FPS_CAP" ]]; then
    cap_us=$(( (1000000 + FPS_CAP / 2) / FPS_CAP ))
    printf -v VICTORY_FRAME_INTERVAL_MS '%d.%03d' "$((cap_us / 1000))" "$((cap_us % 1000))"
    export VICTORY_FRAME_INTERVAL_MS VICTORY_TITLE_FPS="$FPS_CAP"
  else
    d VICTORY_FRAME_INTERVAL_MS 0
    d VICTORY_TITLE_FPS 59
  fi
  if [[ -n "$RESERVE_PAGES" ]]; then export VICTORY_WINE_RESERVED_PAGES="$RESERVE_PAGES"; fi
  if [[ -n "$PACE" ]]; then export VICTORY_PRESENT_GATE="$PACE"; fi
  if [[ "$FG_MODE" == on || "$VICTORY_FRAME_INTERVAL_MS" == 0 ]]; then
    export VICTORY_PRESENT_GATE=0
  fi
  d VICTORY_TEARING 1
  d VICTORY_D3D12_DRED faults
fi

# Per-GPU memory and Linux small-BAR1 OOM overrides
case "$GPU_PROFILE" in
  nvidia-8gb)
    d VICTORY_CARD_BUFFERS_MIN_KB 256
    d VICTORY_CARD_BUFFERS_MB 800
    d VICTORY_CARD_ROOM_FOR_TARGETS_MB 768
    d VICTORY_WINDOW_KB 1024
    d VICTORY_WINDOW_TAILS 1
    d VICTORY_PLACED_ORDER 1
    d VICTORY_DYNAMIC_SLOTS 393216
    d VICTORY_TEXTURE_ROOM_PERCENT 93
    ;;
  nvidia-12gb|nvidia-16gb)
    if [ "${DETECTED_BAR1_MB:-0}" -le 512 ]; then
      d VICTORY_CARD_BUFFERS_MIN_KB 256
    else
      d VICTORY_CARD_BUFFERS_MIN_KB 64
    fi
    d VICTORY_CARD_ROOM_FOR_TARGETS_MB 1536
    d VICTORY_PLACED_ORDER 1
    d VICTORY_DYNAMIC_SLOTS 393216
    d VICTORY_TEXTURE_ROOM_PERCENT 86
    ;;
  amd|generic)
    d VICTORY_CARD_BUFFERS_MIN_KB 64
    d VICTORY_PLACED_ORDER 1
    d VICTORY_DYNAMIC_SLOTS 393216
    if [ "$DETECTED_VRAM_MB" -le 9000 ]; then
      d VICTORY_CARD_BUFFERS_MB 800
      d VICTORY_CARD_ROOM_FOR_TARGETS_MB 768
      d VICTORY_WINDOW_KB 1024
      d VICTORY_WINDOW_TAILS 1
      d VICTORY_TEXTURE_ROOM_PERCENT 93
    else
      d VICTORY_CARD_ROOM_FOR_TARGETS_MB 1536
      d VICTORY_TEXTURE_ROOM_PERCENT 86
    fi
    ;;
esac

# Mouse & Keyboard (F1 menu + bindings.ini)
if [ "$MNK_ENABLE" = 1 ] || [ "${VICTORY_MNK:-0}" = "1" ]; then
  export VICTORY_MNK=1
  if [ -z "${VICTORY_MNK_BINDINGS+x}" ]; then
    if [ "$DRY_RUN" = 0 ] && [ ! -f "$RT/bindings.ini" ] && [ -f "$REPO_ROOT/bindings.ini" ]; then
      cp -f "$REPO_ROOT/bindings.ini" "$RT/bindings.ini"
    fi
    if [ -f "$RT/bindings.ini" ]; then
      export VICTORY_MNK_BINDINGS="$(wpath "$RT/bindings.ini")"
    fi
  fi
fi

# Thread budget scaled by physical cores
if [ "${VICTORY_THIN:-0}" = "1" ]; then
  if [ "$PHYS_CORES" -le 6 ]; then
    d VICTORY_PIPELINE_WORKERS 2
    d VICTORY_LAND_THREADS 3
  elif [ "$PHYS_CORES" -le 10 ]; then
    d VICTORY_PIPELINE_WORKERS 3
    d VICTORY_LAND_THREADS 4
  else
    d VICTORY_PIPELINE_WORKERS 4
    d VICTORY_LAND_THREADS 6
  fi
else
  if [ "$PHYS_CORES" -le 6 ]; then
    d VICTORY_PIPELINE_WORKERS 4
    d VICTORY_LAND_THREADS 6
  else
    d VICTORY_PIPELINE_WORKERS 6
    d VICTORY_LAND_THREADS 8
  fi
fi

if [[ "$ENGINE" == tux ]]; then
  if [[ "${VICTORY_MNK:-0}" == 1 ]]; then MNK_ENABLE=1; fi
  tux_engine_env
fi

# GPU driver / vkd3d-proton environment
case "$GPU_PROFILE" in
  nvidia-*)
    export DXVK_CONFIG="${DXVK_CONFIG:-dxgi.hideNvidiaGpu = False}"
    if [ "$ENGINE" = classic ]; then
      export VKD3D_DISABLE_EXTENSIONS="${VKD3D_DISABLE_EXTENSIONS:-VK_NV_raw_access_chains,VK_EXT_descriptor_heap}"
    fi
    if [ "$ENGINE" = classic ] && [ "$PRESET" != "safe" ]; then
      NV_VKD3D_BASE="no_staggered_submit,force_static_cbv,memory_allocator_skip_clear,no_descriptor_heap"
      if [ "${DETECTED_BAR1_MB:-0}" -gt 512 ]; then
        NV_VKD3D_BASE="$NV_VKD3D_BASE,no_upload_hvv"
      fi
      if [ "$RT_ON" = 1 ]; then
        export VKD3D_CONFIG="${VKD3D_CONFIG-$NV_VKD3D_BASE}"
      else
        export VKD3D_CONFIG="${VKD3D_CONFIG-$NV_VKD3D_BASE,nodxr}"
      fi
      export VKD3D_SWAPCHAIN_PRESENT_MODE="${VKD3D_SWAPCHAIN_PRESENT_MODE-IMMEDIATE}"
    fi
    export __GL_SHADER_DISK_CACHE=1
    export __GL_SHADER_DISK_CACHE_SIZE=4294967296
    export __GL_SHADER_DISK_CACHE_PATH="$RT/cache/nvidia"
    if [ "$ENGINE" = tux ] || [ "${VICTORY_DLSS:-0}" = "1" ] || [ "${VICTORY_FRAMEGEN:-0}" = "1" ] || [ "$FG_MODE" = "on" ]; then
      export DXVK_ENABLE_NVAPI="${DXVK_ENABLE_NVAPI:-1}"
      export WINEDLLOVERRIDES="$WINEDLLOVERRIDES;nvapi64,nvofapi64=n"
    fi
    ;;
  amd)
    if [ "$ENGINE" = classic ] && [ "$PRESET" != "safe" ]; then
      export VKD3D_CONFIG="${VKD3D_CONFIG-no_staggered_submit,memory_allocator_skip_clear}"
      export VKD3D_SWAPCHAIN_PRESENT_MODE="${VKD3D_SWAPCHAIN_PRESENT_MODE-IMMEDIATE}"
    fi
    ;;
esac

# Prefix setup & native DLL synchronization
if [ "$DRY_RUN" = 0 ]; then
  if [ -n "$PATCHED_WS" ] && [ -x "$PATCHED_WS" ]; then
    "$PROTON/bin/wineserver" -k 2>/dev/null || true
    "$PATCHED_WS" -p || true
  fi
  if [ ! -f "$WINEPREFIX/system.reg" ]; then
    echo "Initializing Wine prefix at $WINEPREFIX..."
    "$PROTON/bin/wine" wineboot -u >/dev/null 2>&1
    "$PROTON/bin/wineserver" -w
  fi
  S32="$WINEPREFIX/drive_c/windows/system32"
  VKD3D_SRC_DIR="$PROTON/lib/wine/vkd3d-proton/x86_64-windows"
  if [ -n "$VKD3D_MASTER" ]; then
    if [ -f "$VKD3D_MASTER/x64/d3d12core.dll" ] && [ -f "$VKD3D_MASTER/x64/d3d12.dll" ]; then
      VKD3D_SRC_DIR="$VKD3D_MASTER/x64"
    elif [ -f "$VKD3D_MASTER/d3d12core.dll" ] && [ -f "$VKD3D_MASTER/d3d12.dll" ]; then
      VKD3D_SRC_DIR="$VKD3D_MASTER"
    fi
  fi
  for pair in \
    "$VKD3D_SRC_DIR/d3d12.dll:d3d12.dll" \
    "$VKD3D_SRC_DIR/d3d12core.dll:d3d12core.dll" \
    "$PROTON/lib/wine/dxvk/x86_64-windows/dxgi.dll:dxgi.dll" \
    "$PROTON/lib/wine/dxvk/x86_64-windows/d3d11.dll:d3d11.dll" \
    "$PROTON/lib/wine/dxvk/x86_64-windows/d3d10core.dll:d3d10core.dll" \
    "$D3DC_SRC:d3dcompiler_47.dll"; do
    src="${pair%%:*}"
    dst="$S32/${pair##*:}"
    [ -f "$src" ] && { cmp -s "$src" "$dst" 2>/dev/null || cp -f "$src" "$dst"; }
  done
  if [[ "$GPU_PROFILE" == nvidia-* ]] && { [ "$ENGINE" = tux ] || [ "${VICTORY_DLSS:-0}" = "1" ] || [ "${VICTORY_FRAMEGEN:-0}" = "1" ] || [ "$FG_MODE" = "on" ]; }; then
    NVAPI_SRC="$PROTON/lib/wine/nvapi/x86_64-windows"
    for dll in nvapi64.dll nvofapi64.dll; do
      [ -f "$NVAPI_SRC/$dll" ] && { cmp -s "$NVAPI_SRC/$dll" "$S32/$dll" 2>/dev/null || cp -f "$NVAPI_SRC/$dll" "$S32/$dll"; }
    done
    for nv_dir in /usr/lib64/nvidia/wine /usr/lib/nvidia/wine; do
      if [ -f "$nv_dir/_nvngx.dll" ]; then
        for dll in _nvngx.dll nvngx.dll nvngx_update.exe; do
          [ -f "$nv_dir/$dll" ] && { cmp -s "$nv_dir/$dll" "$S32/$dll" 2>/dev/null || cp -f "$nv_dir/$dll" "$S32/$dll"; }
        done
        break
      fi
    done
    if ! grep -qi 'NVIDIA Corporation\\\\Global\\\\NGXCore' "$WINEPREFIX/system.reg" 2>/dev/null; then
      "$PROTON/bin/wine" reg add 'HKLM\SOFTWARE\NVIDIA Corporation\Global\NGXCore' /v FullPath /t REG_SZ /d 'C:\windows\system32' /f >/dev/null 2>&1 || true
    fi
  fi
fi

# Display mode detection for optional gamescope
detect_display_mode() {
  local mode=""
  if command -v kscreen-doctor >/dev/null 2>&1; then
    mode="$(timeout 3 kscreen-doctor -o 2>/dev/null | grep -oE '[0-9]{3,4}x[0-9]{3,4}@[0-9]+(\.[0-9]+)?\*' | head -n1 | tr -d '*' || true)"
  fi
  if [ -z "$mode" ] && command -v xrandr >/dev/null 2>&1; then
    mode="$(xrandr --current 2>/dev/null | awk '/\*/{print $1 "@" $2; exit}' | sed 's/[*+]//g' || true)"
  fi
  if [ -n "$mode" ]; then
    local res="${mode%@*}"
    local hz="${mode#*@}"
    hz="${hz%%.*}"
    echo "${res:-1920x1080} ${hz:-60}"
  else
    echo "1920x1080 60"
  fi
}

if [ "$USE_GAMESCOPE" = 1 ] && { [ "$GS_OUT" = "auto" ] || [ "$GS_RATE" = "auto" ]; }; then
  read -r DET_RES DET_HZ < <(detect_display_mode)
  [ "$GS_OUT" = "auto" ] && GS_OUT="$DET_RES"
  [ "$GS_RATE" = "auto" ] && GS_RATE="$DET_HZ"
fi

case "$ENGINE:$ACTION" in
  tux:preload)
    WINE_CMD=("$PROTON/bin/wine" "$EXE" prepare-shaders "$(wpath "$GAME_DIR")" --prepare-mode "${TUX_PREPARE_MODE:-full}" "${EXTRA_ARGS[@]}")
    ;;
  classic:preload)
    WINE_CMD=("$PROTON/bin/wine" "$EXE" preload "$(wpath "$GAME_DIR")" "${EXTRA_ARGS[@]}")
    ;;
  classic:clear-shaders)
    WINE_CMD=("$PROTON/bin/wine" "$EXE" clear-shaders "${EXTRA_ARGS[@]}")
    ;;
  *)
    WINE_CMD=("$PROTON/bin/wine" "$EXE" run "$(wpath "$GAME_EXE")" --console "$CONSOLE_MODE" --execute "${EXTRA_ARGS[@]}")
    ;;
esac

INNER_CMD=()
[ "$USE_GAMEMODE" = 1 ] && INNER_CMD+=(gamemoderun)
if [ "$USE_MANGOHUD" = 1 ] && [ "$USE_GAMESCOPE" = 0 ] && [ "$ACTION" = "run" ]; then
  INNER_CMD+=(mangohud)
fi
INNER_CMD+=("${WINE_CMD[@]}")

FINAL_CMD=()
RESOLVED_GS_BACKEND="$GS_BACKEND"
if [ "$USE_GAMESCOPE" = 1 ] && [ "$ACTION" = "run" ]; then
  if [ "$GS_BACKEND" = "auto" ]; then
    ks_out="$(timeout 3 kscreen-doctor -o 2>/dev/null || true)"
    if [ -n "$ks_out" ] \
      && printf '%s\n' "$ks_out" | grep -q "connected" \
      && printf '%s\n' "$ks_out" | grep -q "enabled"; then
      RESOLVED_GS_BACKEND="wayland"
    elif [ -n "${DISPLAY:-}" ] && command -v xrandr >/dev/null 2>&1 \
      && xrandr --current 2>/dev/null | grep -q " connected "; then
      RESOLVED_GS_BACKEND="wayland"
    else
      RESOLVED_GS_BACKEND="headless"
    fi
  fi
  if [ "$CONSOLE_MODE" = "series-x" ] && [ "${VICTORY_NATIVE_1440P:-0}" = "1" ]; then
    GS_OUT_EFF="2560x1440"
  elif [ "$CONSOLE_MODE" = "series-x" ]; then
    GS_OUT_EFF="3840x2160"
  else
    GS_OUT_EFF="1920x1080"
  fi
  IN_W="${GS_OUT_EFF%x*}"
  IN_H="${GS_OUT_EFF#*x}"
  OUT_W="${GS_OUT%x*}"
  OUT_H="${GS_OUT#*x}"
  GS_ARGS=(
    gamescope
    --backend "$RESOLVED_GS_BACKEND"
    --rt
    -W "$OUT_W" -H "$OUT_H"
    -w "$IN_W" -h "$IN_H"
    -r "$GS_RATE"
    --force-windows-fullscreen
  )
  case "$GS_FILTER" in
    fsr|nis|sgsr) GS_ARGS+=(-F "$GS_FILTER" --sharpness "$GS_SHARPNESS") ;;
    integer) GS_ARGS+=(-S integer) ;;
    linear|nearest|pixel) GS_ARGS+=(-F "$GS_FILTER") ;;
    *) GS_ARGS+=(-F linear) ;;
  esac
  if [ "$RESOLVED_GS_BACKEND" != "headless" ]; then
    if [ "$GS_WINDOWED" = 1 ]; then
      GS_ARGS+=(-b)
    else
      GS_ARGS+=(-f)
    fi
  fi
  [ "$USE_MANGOHUD" = 1 ] && GS_ARGS+=(--mangoapp)
  FINAL_CMD=("${GS_ARGS[@]}" -- "${INNER_CMD[@]}")
else
  FINAL_CMD=("${INNER_CMD[@]}")
fi

if [[ "$DRY_RUN" == 1 && "$ENGINE" == tux ]]; then
  echo "=== DRY RUN ==="
  echo "Nightly: $(cat "$SCRIPT_DIR/version.txt") | ENGINE=tux | BENCH=$BENCH"
  echo "Action / Profile:  $ACTION | $PRESET (console=$CONSOLE_MODE, gamescope=$USE_GAMESCOPE, gamemode=$USE_GAMEMODE, mangohud=$USE_MANGOHUD)"
  echo "GPU / BAR1:        $GPU_DESC -> $GPU_PROFILE (VRAM=${DETECTED_VRAM_MB} MiB, BAR1=${DETECTED_BAR1_MB:-0} MiB)"
  echo "CPU:               ${PHYS_CORES} physical cores | topology=${WINE_CPU_TOPOLOGY:-auto}"
  echo "Proton / Binary:   $PROTON | $EXE ($(stat -c %s "$EXE") bytes)"
  echo "Compiler:          $D3DC_SRC ($(tux_compiler_state "$D3DC_SRC"))"
  echo "Picture:           RESOLUTION=$LARP_RESOLUTION | UPSCALER=$LARP_UPSCALER | SCALE=${LARP_UPSCALER_SCALE:-default} | FPS=$LARP_FRAME_RATE | RT=${LARP_RT:-on}"
  echo "Frame Gen:         FG=$LARP_FRAME_GENERATION | TYPE=${LARP_FRAME_GENERATOR:-none}"
  echo "Environment:"
  env | grep -E '^(LARP|VKD3D|DXVK|PROTON|WINE)[A-Z0-9_]*=' | sort | sed 's/^/  /'
  echo "Command:           ${FINAL_CMD[*]}"
  exit 0
fi

if [ "$DRY_RUN" = 1 ]; then
  echo "=== DRY RUN ==="
  echo "Nightly: $(cat "$SCRIPT_DIR/version.txt") | BENCH=$BENCH | STAGING_GUARD=${VICTORY_STAGING_GUARD:-0} | GPU_DETILE=${VICTORY_GPU_DETILE:-0}"
  echo "Shaders:           OPT=${VICTORY_SHADER_OPT:-default} | ONE_WAVE=${VICTORY_ONE_WAVE_FORMS:-1} | RADEON=${VICTORY_RADEON_PASSES:-1} | KEEP_TARGETS=${VICTORY_RESIDENCY_HIGH:-0}"
  echo "Pacing:            TITLE_FPS=${VICTORY_TITLE_FPS:-default} | INTERVAL_MS=${VICTORY_FRAME_INTERVAL_MS:-default} | SPLIT=${VICTORY_PRESENT_GATE:-0} | WINE_RESERVE=${VICTORY_WINE_RESERVED_PAGES:-0}"
  echo "Action / Profile:  $ACTION | $PRESET (console=$CONSOLE_MODE, gamescope=$USE_GAMESCOPE, gamemode=$USE_GAMEMODE, mangohud=$USE_MANGOHUD)"
  echo "GPU / BAR1:        $GPU_DESC -> $GPU_PROFILE (VRAM=${DETECTED_VRAM_MB} MiB, BAR1=${DETECTED_BAR1_MB:-0} MiB)"
  echo "CPU:               ${PHYS_CORES} physical cores | topology=${WINE_CPU_TOPOLOGY:-auto} | PIPE_WORKERS=$VICTORY_PIPELINE_WORKERS | LAND_THREADS=$VICTORY_LAND_THREADS"
  echo "Proton / Binary:   $PROTON | $EXE ($(stat -c %s "$EXE") bytes)"
  echo "Title dir:         $GAME_DIR"
  echo "F1 Home & Menu:    VICTORY_HOME=$VICTORY_HOME | VICTORY_MENU_FILE=$VICTORY_MENU_FILE | MNK=${VICTORY_MNK:-0} (${VICTORY_MNK_BINDINGS:-unset})"
  echo "Upscaler:          VICTORY_DLSS=${VICTORY_DLSS:-0} | MODE=${VICTORY_DLSS_MODE:-off} | PRESET=${VICTORY_DLSS_PRESET:-default} | FSR_PATH=${VICTORY_FSR_PATH:-0} | PC_FSR=${VICTORY_PC_FSR:-0} | NATIVE_1440P=${VICTORY_NATIVE_1440P:-0} | STREAMLINE_PRESENT=${VICTORY_STREAMLINE_PRESENT:-0}"
  echo "Frame Gen:         type=${RESOLVED_FG_TYPE:-off} | FSR_FG=${VICTORY_FSR_FRAMEGEN:-0} | DLSS_FG=${VICTORY_FRAMEGEN:-0} | X=${VICTORY_FRAMEGEN_X:-off} | ROOM_RESERVE=${VICTORY_FRAMEGEN_ROOM_RESERVE:-0} | TEX_ROOM=${VICTORY_TEXTURE_ROOM_PERCENT}%"
  echo "SDK Dirs:          STREAMLINE=${VICTORY_STREAMLINE_DIR:-<none>} | FIDELITYFX=${VICTORY_FIDELITYFX_DIR:-<none>}"
  echo "VKD3D / DXVK:      DISABLE=${VKD3D_DISABLE_EXTENSIONS:-<none>} | VKD3D_CONFIG=${VKD3D_CONFIG:-<default>} | PRESENT=${VKD3D_SWAPCHAIN_PRESENT_MODE:-<default>}"
  echo "Memory / Card:     MIN_KB=${VICTORY_CARD_BUFFERS_MIN_KB:-unset} | MAX_MB=${VICTORY_CARD_BUFFERS_MB:-auto} | TARGETS_ROOM=${VICTORY_CARD_ROOM_FOR_TARGETS_MB:-auto} | WINDOW_KB=${VICTORY_WINDOW_KB:-auto} | TAILS=${VICTORY_WINDOW_TAILS:-0} | PLACED_ORDER=${VICTORY_PLACED_ORDER:-0} | DYN_SLOTS=${VICTORY_DYNAMIC_SLOTS:-auto} | POOL_SMALL=${VICTORY_POOL_SMALL:-0}"
  echo "Core Engine:       THIN=${VICTORY_THIN:-0} | RELAY=${VICTORY_RELAY:-1} | CARD_STEPS=${VICTORY_CARD_STEPS:-0} | WC_NO_BACK=${VICTORY_WC_NO_BACK:-0} | SOFT_VIEWS=${VICTORY_SOFT_VIEWS:-unset} | BVH_MISS=${VICTORY_BVH_MISS:-0} | NAN_SCRUB=${VICTORY_NAN_SCRUB:-0} | EARLY_DEPTH=${VICTORY_EARLY_DEPTH:-0} | LEAVE_OUT=${VICTORY_LEAVE_OUT:-none}"
  echo "Perf / Room Opts:  RT_SKIP_DEAD=${VICTORY_RT_SKIP_DEAD:-0} | RT_SKIP_GC=${VICTORY_RT_SKIP_GATHER_COPY:-0} | DUE_INDEX=${VICTORY_DUE_INDEX:-0} | FILL_TITLE=${VICTORY_FILL_TITLE:-0} | FREE_PIECES=${VICTORY_FILL_FREE_PIECES:-0} | SAMPLED_EVICT=${VICTORY_SAMPLED_EVICT:-0}"
  echo "Caches / Data:     cache=$VICTORY_CACHE_DIR | data=$VICTORY_DATA_DIR"
  echo "Command:           ${FINAL_CMD[*]}"
  exit 0
fi

if [[ "$ENGINE:$ACTION" == tux:clear-shaders ]]; then
  # Only the folder this launcher made for the engine. Saves are in $TUX_DATA.
  if [[ -d "$TUX_CACHE" && ! -L "$TUX_CACHE" ]]; then rm -r -- "$TUX_CACHE"; fi
  echo "Cleared the shader cache of the Tux engine. The next start builds it again."
  exit 0
fi

SAVES="$RT/data"
if [[ "$ENGINE" == tux ]]; then
  tux_import_saves
  SAVES="$TUX_DATA"
fi
# Rotate only complete backups created by this launcher.
if [[ "$ACTION" == run && -n "$(ls -A "$SAVES")" ]]; then
  command -v python3 >/dev/null || { echo "Save backups require Python 3." >&2; exit 1; }
  python3 "$SCRIPT_DIR/saves.py" "$RT" "${SAVES##*/}"
fi

RUN_ID="${ACTION}-$(date +%Y%m%d-%H%M%S)-$$-$PRESET"
LOG="$RT/logs/$RUN_ID.log"
if (( BENCH )); then
  CSV="$RT/logs/$RUN_ID.csv"
  if [[ "$ENGINE" == tux ]]; then
    CSV="${CSV%.csv}.us"
    export LARP_FRAMETIMES="$(wpath "$CSV")"
  else
    export VICTORY_BENCH_CSV="$(wpath "$CSV")"
  fi
  printf 'After quitting, generate the report with\n  python3 %q %q --last 120\n' "$REPO_ROOT/tools/report.py" "$CSV"
fi
echo "Launching [engine=$ENGINE | action=$ACTION | profile=$PRESET | console=$CONSOLE_MODE | gpu=$GPU_PROFILE | dlss=${VICTORY_DLSS:-0}:${VICTORY_DLSS_MODE:-off} | fg=${RESOLVED_FG_TYPE:-off}]"
echo "Log: $LOG"

cd "$(dirname "$EXE")"
exec > >(tee "$LOG") 2>&1
exec "${FINAL_CMD[@]}"
