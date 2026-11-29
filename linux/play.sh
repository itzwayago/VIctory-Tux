#!/usr/bin/env bash
# Unified Linux launcher for VIctory-Tux (Proton/Wine + vkd3d-proton + gamemode + optional gamescope).
# Supports automatic GPU detection (NVIDIA 8GB/12GB/16GB+ and AMD RADV),
# native PC temporal upscaling (AMD FSR 3.1.6 / 4.1.2 and NVIDIA DLSS SR),
# automatic SMT topology detection, and visual-first A/B profiles.
#
# Usage:
#   ./linux/play.sh [balanced|perf720|fast|perf936|sharp|1080p|1440p-fsr|turbo|safe] [options]
#
# Profiles:
#   balanced (default)      -- Series S, 1664x936, scale 0.67 (~1115x627), native sharpness
#   perf720 / fast          -- Series S, 1280x720, scale 0.70 (~896x504), higher FPS
#   perf936                 -- Series S, 1664x936, scale 0.60 (~998x562)
#   sharp                   -- Series S, 1664x936, scale 0.67 (~1115x627)
#   1080p                   -- Series S, 1920x1080, scale 0.67 (~1286x724)
#   1440p-fsr               -- Series S, 1920x1080, scale 0.67 + gamescope linear -> output
#   turbo                   -- Series S, 1280x720, scale 0.55 (minimum pixel load)
#   safe                    -- Conservative fallback (RELAY=1, CARD_STEPS=0, INPLACE=0, SHADER_OPT=63)
#
# Options:
#   --fsr[=PRESET]          Enable native PC AMD FSR 3.1.6 (Series S) / 4.1.2 (Series X): quality (default), balanced, performance
#   --dlss[=PRESET]         Enable native NVIDIA DLSS SR (with FSR fallback): quality (default), balanced, performance
#   --native                Render at full 1.00 output resolution (disables temporal upscaler presets)
#   --gpu=MODE              auto (default), nvidia-8gb, nvidia-12gb, nvidia-16gb, amd
#   --game-dir=PATH         Path to directory containing game_scarlett_master.exe
#   --runtime=PATH          Runtime directory for pfx/cache/data/logs (default: ./runtime or $VICTORY_RUNTIME_DIR)
#   --proton=PATH           Proton/Wine directory (must contain files/bin/wine or bin/wine)
#   --vkd3d=PATH            vkd3d-proton x64 directory (overrides Proton bundled vkd3d)
#   --console=MODE          series-s (default) or series-x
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
#   --lit / --no-lit        Enable/disable ambient fill (default: on, VICTORY_AMBIENT=0.72)
#   --rt                    Enable title ray tracing (sets VICTORY_RT_MISS=0, VICTORY_SKIP_RT=0; experimental on NVIDIA)
#   --fps60                 Raise frame interval cap to 60 FPS (VICTORY_FRAME_INTERVAL_MS=16.667)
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
GPU_PROFILE="${VICTORY_GPU_PROFILE_MODE:-auto}"
CONSOLE_MODE="${VICTORY_CONSOLE:-series-s}"
GAME_DIR="${VICTORY_GAME_DIR:-}"
UPSCALER_MODE=""
UPSCALER_PRESET="quality"
LIT=1
RT_ON=0
FPS60=0
DRY_RUN=0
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
    fast|perf720|perf936|balanced|sharp|1080p|1440p-fsr|turbo|safe) PRESET="$arg" ;;
    --fsr) UPSCALER_MODE="fsr"; UPSCALER_PRESET="quality" ;;
    --fsr=*) UPSCALER_MODE="fsr"; UPSCALER_PRESET="${arg#*=}" ;;
    --dlss) UPSCALER_MODE="dlss"; UPSCALER_PRESET="quality" ;;
    --dlss=*) UPSCALER_MODE="dlss"; UPSCALER_PRESET="${arg#*=}" ;;
    --native) UPSCALER_MODE="native" ;;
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
    --lit) LIT=1 ;;
    --no-lit) LIT=0 ;;
    --rt) RT_ON=1 ;;
    --fps60) FPS60=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      sed -n '2,47p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) EXTRA_ARGS+=("$arg") ;;
  esac
done

case "$UPSCALER_PRESET" in
  quality|balanced|performance) ;;
  *)
    echo "Error: invalid upscaler preset '$UPSCALER_PRESET' (expected quality, balanced, or performance)" >&2
    exit 1
    ;;
esac

# Resolve victory.exe (check runtime/bin, cargo target release/diag/gnu)
EXE="${VICTORY_EXE:-}"
if [ -z "$EXE" ]; then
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
[ -n "$EXE" ] || EXE="$RT/bin/victory.exe"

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
    for cand in \
      "$BASE/proton-cachyos-nightly" \
      "$WORKSPACE_ROOT/proton-cachyos-nightly" \
      "$HOME"/.local/share/Steam/compatibilitytools.d/proton-cachyos* \
      "$HOME"/.local/share/Steam/compatibilitytools.d/GE-Proton*; do
      if [ -x "$cand/files/bin/wine" ] || [ -x "$cand/bin/wine" ]; then
        echo "$cand"
        return 0
      fi
    done
    return 1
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
if [ -n "$PROTON_ROOT" ] && [ -x "$PROTON_ROOT/files/bin/wine" ]; then
  PROTON="$PROTON_ROOT/files"
else
  PROTON="$PROTON_ROOT"
fi

if [ -z "$USE_GAMESCOPE" ]; then
  case "$PRESET" in
    1440p-fsr) USE_GAMESCOPE=1 ;;
    *) USE_GAMESCOPE=0 ;;
  esac
fi

[ -n "$PROTON" ] && [ -x "$PROTON/bin/wine" ] || {
  echo "Error: Proton/Wine binary not found. Pass --proton=/path/to/proton or set VICTORY_PROTON_DIR." >&2
  exit 1
}
[ -x "$PROTON/bin/wineserver" ] || { echo "Error: wineserver not found in $PROTON/bin" >&2; exit 1; }
[ -f "$EXE" ] || { echo "Error: victory.exe not found at $EXE (run ./linux/build.sh release first)" >&2; exit 1; }
[ -f "$GAME_EXE" ] || {
  echo "Error: title executable not found at $GAME_EXE. Pass --game-dir=/path/to/dump or set VICTORY_GAME_DIR." >&2
  exit 1
}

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
  echo "Error: native d3dcompiler_47.dll not found in $RT/bin or prefix system32 (install via winetricks d3dcompiler_47 or copy native DLL)." >&2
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

# Detect GPU vendor, VRAM & NVIDIA BAR1 automatically
GPU_DESC="unknown"
DETECTED_VRAM_MB=8192
DETECTED_BAR1_MB=0
if command -v nvidia-smi >/dev/null 2>&1; then
  DETECTED_BAR1_MB="$(timeout 3 nvidia-smi -q -d MEMORY 2>/dev/null | awk '/BAR1 Memory Usage/{f=1} f && /Total/{print $3; exit}' || true)"
  DETECTED_BAR1_MB="$(printf '%s' "${DETECTED_BAR1_MB:-0}" | tr -dc '0-9')"
  [ -n "$DETECTED_BAR1_MB" ] || DETECTED_BAR1_MB=0
fi
if [ "$GPU_PROFILE" = "auto" ]; then
  if command -v nvidia-smi >/dev/null 2>&1 && nv_info="$(timeout 3 nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>/dev/null | head -n1)" && [ -n "$nv_info" ]; then
    GPU_DESC="${nv_info%%,*}"
    DETECTED_VRAM_MB="$(printf '%s' "${nv_info##*,}" | tr -dc '0-9')"
    [ -n "$DETECTED_VRAM_MB" ] || DETECTED_VRAM_MB=8192
    if [ "$DETECTED_VRAM_MB" -le 9000 ]; then
      GPU_PROFILE="nvidia-8gb"
    elif [ "$DETECTED_VRAM_MB" -le 13000 ]; then
      GPU_PROFILE="nvidia-12gb"
    else
      GPU_PROFILE="nvidia-16gb"
    fi
  else
    amd_vram_bytes=0
    for vfile in /sys/class/drm/card*/device/vendor; do
      [ -f "$vfile" ] || continue
      if grep -qi "0x1002" "$vfile"; then
        vram_f="$(dirname "$vfile")/mem_info_vram_total"
        [ -f "$vram_f" ] && amd_vram_bytes="$(cat "$vram_f" 2>/dev/null || echo 0)"
        DETECTED_VRAM_MB="$((amd_vram_bytes / 1024 / 1024))"
        GPU_DESC="AMD RADV (${DETECTED_VRAM_MB} MiB)"
        GPU_PROFILE="amd"
        break
      fi
    done
    [ "$GPU_PROFILE" = "auto" ] && GPU_PROFILE="nvidia-8gb"
  fi
fi

# Detect physical CPU core count & SMT sibling topology
PHYS_CORES="$(lscpu -p=CORE,SOCKET 2>/dev/null | grep -v '^#' | sort -u | wc -l || true)"
if [ -z "$PHYS_CORES" ] || [ "$PHYS_CORES" -lt 1 ]; then
  PHYS_CORES="$(nproc)"
fi

if [ -z "${WINE_CPU_TOPOLOGY+x}" ]; then
  topo=$(for c in /sys/devices/system/cpu/cpu[0-9]*/topology/thread_siblings_list; do
    [ -f "$c" ] && cat "$c"
  done | sort -t, -k1n -u | tr '\n' ',' | sed 's/,$//')
  case "$topo" in
    *-*|"") ;;
    *) export WINE_CPU_TOPOLOGY="$(nproc):$topo" ;;
  esac
fi

mkdir -p "$RT"/{pfx,cache/vkd3d,cache/nvidia,cache/texstore,data,logs,saves-backup}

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

FFX_DIR="$(find_upscaler_dir amd_fidelityfx_upscaler_dx12.dll \
  "$RT/bin/ffx" "$RT/bin" "$BASE/ffx" "$WORKSPACE_ROOT/mutant-runtime/bin/ffx" || true)"
DLSS_DIR="$(find_upscaler_dir nvngx_dlss.dll \
  "$RT/bin/dlss" "$RT/bin" "$BASE/dlss" "$WORKSPACE_ROOT/mutant-runtime/bin/dlss" || true)"
STREAMLINE_DIR="$(find_upscaler_dir sl.interposer.dll \
  "${DLSS_DIR:-}" "$RT/bin/dlss" "$RT/bin" "$BASE/dlss" "$WORKSPACE_ROOT/mutant-runtime/bin/dlss" || true)"

# Native PC temporal upscaler paths (--fsr / --dlss / --native)
if [ -n "$FFX_DIR" ] && [ -z "${VICTORY_FIDELITYFX_DIR+x}" ]; then
  export VICTORY_FIDELITYFX_DIR="$(wpath "$FFX_DIR")"
fi
if [ -n "$DLSS_DIR" ] && [ -z "${VICTORY_DLSS_DIR+x}" ]; then
  export VICTORY_DLSS_DIR="$(wpath "$DLSS_DIR")"
fi
if [ -n "$STREAMLINE_DIR" ] && [ -z "${VICTORY_STREAMLINE_DIR+x}" ]; then
  export VICTORY_STREAMLINE_DIR="$(wpath "$STREAMLINE_DIR")"
fi

# Auto-enable NVIDIA DLSS (Streamline) on NVIDIA GPUs when DLLs are present, or FSR fallback
if [ -z "$UPSCALER_MODE" ] && [ "$PRESET" != "safe" ] && [ -z "${VICTORY_UPSCALER+x}" ]; then
  if [[ "$GPU_PROFILE" == nvidia-* ]] && { [ -n "${VICTORY_DLSS_DIR:-}" ] || [ -n "${VICTORY_STREAMLINE_DIR:-}" ]; }; then
    case "$PRESET" in
      balanced|perf936)
        UPSCALER_MODE="dlss"
        UPSCALER_PRESET="balanced"
        ;;
      perf720|fast|sharp|1080p|1440p-fsr)
        UPSCALER_MODE="dlss"
        UPSCALER_PRESET="quality"
        ;;
    esac
  elif [ -n "${VICTORY_FIDELITYFX_DIR:-}" ]; then
    case "$PRESET" in
      balanced|sharp|1080p|1440p-fsr)
        UPSCALER_MODE="fsr"
        UPSCALER_PRESET="quality"
        ;;
    esac
  fi
fi

# GPU driver / vkd3d-proton environment
case "$GPU_PROFILE" in
  nvidia-*)
    export DXVK_CONFIG="${DXVK_CONFIG:-dxgi.hideNvidiaGpu = False}"
    export VKD3D_DISABLE_EXTENSIONS="${VKD3D_DISABLE_EXTENSIONS:-VK_NV_raw_access_chains,VK_EXT_descriptor_heap}"
    if [ "$PRESET" != "safe" ]; then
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
    if [ "$UPSCALER_MODE" = "dlss" ]; then
      export DXVK_ENABLE_NVAPI="${DXVK_ENABLE_NVAPI:-1}"
      export WINEDLLOVERRIDES="$WINEDLLOVERRIDES;nvapi64,nvofapi64=n"
    fi
    ;;
  amd)
    if [ "$PRESET" != "safe" ]; then
      export VKD3D_CONFIG="${VKD3D_CONFIG-no_staggered_submit,memory_allocator_skip_clear}"
      export VKD3D_SWAPCHAIN_PRESENT_MODE="${VKD3D_SWAPCHAIN_PRESENT_MODE-IMMEDIATE}"
    fi
    ;;
esac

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
  if [ "$UPSCALER_MODE" = "dlss" ] && [[ "$GPU_PROFILE" == nvidia-* ]]; then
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

export VICTORY_CACHE_DIR="$(wpath "$RT/cache")"
export VICTORY_DATA_DIR="$(wpath "$RT/data")"
export VKD3D_SHADER_CACHE_PATH="$(wpath "$RT/cache/vkd3d")"

d() { export "$1=${!1-$2}"; }

# Core Linux + Wine correctness defaults
d VICTORY_THIN 0
d VICTORY_LAND_ECHO 0
d VICTORY_SHOW_AFTER 1
d VICTORY_PIPELINE_BOOK 1
d VICTORY_AMBIENT_SETTLE 250,3
d VICTORY_AMBIENT_SPECULAR 1
d VICTORY_AMBIENT_FLOOR 0.10
d VICTORY_AMBIENT_AIR 1.0
d VICTORY_AMBIENT_MOST 2.0
d VICTORY_TEARING 1
d VICTORY_XMA_REFILL 1
d VICTORY_WAIT_RESIDENT 0
d VICTORY_TEXBACK_ASYNC 1
d VICTORY_NO_WATCHDOG 1
d VICTORY_FILL_FREE_PIECES 0
d VICTORY_RESIDENCY 1
d VICTORY_DSP_CONVOLVE 1
d VICTORY_LEAVE_OUT 02384a60fda6f2d0,731a39171b568298

if [ "$RT_ON" = 1 ]; then
  d VICTORY_RT_MISS 0
  d VICTORY_SKIP_RT 0
else
  d VICTORY_RT_MISS 1
  if [ "$PRESET" = "safe" ]; then
    d VICTORY_SKIP_RT 0
  else
    d VICTORY_SKIP_RT 1
    d VICTORY_ACTIVATE_RAYS 0
  fi
fi

# Per-GPU memory and dynamic heap defaults
case "$GPU_PROFILE" in
  nvidia-8gb)
    if [ "$PRESET" = "safe" ]; then
      d VICTORY_CARD_BUFFERS_MIN_MB 1
    else
      [ -z "${VICTORY_CARD_BUFFERS_MIN_MB+x}" ] && d VICTORY_CARD_BUFFERS_MIN_KB 256
    fi
    d VICTORY_CARD_BUFFERS_MB 1024
    d VICTORY_CARD_ROOM_FOR_TARGETS_MB 1024
    d VICTORY_MEMORY_CARD_MB 1024
    d VICTORY_TEXTURE_BLOCK_MB 64
    d VICTORY_TEXTURE_ROOM_PERCENT 92
    d VICTORY_TEXTURE_STAGE_MB 256
    d VICTORY_TEXTURE_MIP_DROP 1
    d VICTORY_TEXTURE_MIP_DROP_MIN_SIZE 2048
    d VICTORY_LEVELS_ON_DEMAND 0
    d VICTORY_DYNAMIC_SLOTS 393216
    d VICTORY_MAX_PRELUDES 32
    d VICTORY_SPLIT_LDS_OPT 0
    ;;
  nvidia-12gb)
    [ -z "${VICTORY_CARD_BUFFERS_MIN_MB+x}" ] && d VICTORY_CARD_BUFFERS_MIN_KB 256
    d VICTORY_CARD_BUFFERS_MB 1536
    d VICTORY_CARD_ROOM_FOR_TARGETS_MB 1024
    d VICTORY_MEMORY_CARD_MB 1536
    d VICTORY_TEXTURE_ROOM_PERCENT 94
    d VICTORY_TEXTURE_STAGE_MB 256
    d VICTORY_TEXTURE_MIP_DROP 0
    d VICTORY_LEVELS_ON_DEMAND 0
    d VICTORY_DYNAMIC_SLOTS 393216
    d VICTORY_MAX_PRELUDES 32
    d VICTORY_SPLIT_LDS_OPT 0
    ;;
  nvidia-16gb)
    [ -z "${VICTORY_CARD_BUFFERS_MIN_MB+x}" ] && d VICTORY_CARD_BUFFERS_MIN_KB 256
    d VICTORY_CARD_BUFFERS_MB 2048
    d VICTORY_CARD_ROOM_FOR_TARGETS_MB 1024
    d VICTORY_MEMORY_CARD_MB 2048
    d VICTORY_TEXTURE_ROOM_PERCENT 94
    d VICTORY_TEXTURE_STAGE_MB 384
    d VICTORY_TEXTURE_MIP_DROP 0
    d VICTORY_LEVELS_ON_DEMAND 0
    d VICTORY_DYNAMIC_SLOTS 393216
    d VICTORY_MAX_PRELUDES 32
    d VICTORY_SPLIT_LDS_OPT 0
    ;;
  amd)
    [ -z "${VICTORY_CARD_BUFFERS_MIN_MB+x}" ] && d VICTORY_CARD_BUFFERS_MIN_KB 256
    d VICTORY_CARD_ROOM_FOR_TARGETS_MB 1024
    if [ "$DETECTED_VRAM_MB" -le 9000 ]; then
      d VICTORY_CARD_BUFFERS_MB 1024
      d VICTORY_MEMORY_CARD_MB 1024
      d VICTORY_TEXTURE_ROOM_PERCENT 92
      d VICTORY_TEXTURE_STAGE_MB 192
      d VICTORY_LEVELS_ON_DEMAND 0
    else
      d VICTORY_CARD_BUFFERS_MB 2048
      d VICTORY_MEMORY_CARD_MB 2048
      d VICTORY_TEXTURE_ROOM_PERCENT 94
      d VICTORY_TEXTURE_STAGE_MB 384
      d VICTORY_LEVELS_ON_DEMAND 0
    fi
    d VICTORY_TEXTURE_MIP_DROP 0
    d VICTORY_DYNAMIC_SLOTS 393216
    d VICTORY_MAX_PRELUDES 32
    d VICTORY_SPLIT_LDS_OPT 0
    ;;
esac

# Texture streaming & queue drainage
d VICTORY_TEXTURE_STORE "$(wpath "$RT/cache/texstore")"
d VICTORY_EARLY_TEXTURES_MS 30
d VICTORY_BAKE_TEXTURES_MS 1500
d VICTORY_TEXTURE_STAGE_MS 350
d VICTORY_TEXTURE_LOOK_MS 500
d VICTORY_LOADING_DRAIN 0

# Multithreading & verified GPU optimizations
d VICTORY_TEXTURE_NO_WAIT 1
d VICTORY_WIDE_BACK 1
d VICTORY_CARD_REHASH_RUNS 1
d VICTORY_JOIN_COPIES 1
d VICTORY_JOIN_PARTS 8
d VICTORY_INDIRECT_WINDOW 1
d VICTORY_RELAY_COPY 1
d VICTORY_INDIRECT_BATCH 2
d VICTORY_MAP_THREADS 1
d VICTORY_TITLE_PRIORITIES 0
d VICTORY_CARD_AWAKE 0
d VICTORY_UPLOAD_AHEAD 1
d VICTORY_D3D12_DRED faults

# Resolution and scale per profile
case "$PRESET" in
  balanced|sharp)
    d VICTORY_OUTPUT 1664x936
    d VICTORY_RENDER_SCALE 0.67
    ;;
  perf720|fast)
    d VICTORY_OUTPUT 1280x720
    d VICTORY_RENDER_SCALE 0.70
    ;;
  perf936)
    d VICTORY_OUTPUT 1664x936
    d VICTORY_RENDER_SCALE 0.60
    ;;
  1080p|1440p-fsr)
    d VICTORY_OUTPUT 1920x1080
    d VICTORY_RENDER_SCALE 0.67
    ;;
  turbo)
    d VICTORY_OUTPUT 1280x720
    d VICTORY_RENDER_SCALE 0.55
    ;;
  safe)
    d VICTORY_OUTPUT 1664x936
    d VICTORY_RENDER_SCALE 0.67
    ;;
esac

# Native PC temporal upscaler flags (--fsr / --dlss / --native)
case "$UPSCALER_MODE" in
  fsr)
    [ -n "${VICTORY_FIDELITYFX_DIR:-}" ] || {
      echo "Error: --fsr requires amd_fidelityfx_upscaler_dx12.dll (checked $RT/bin/ffx and $WORKSPACE_ROOT/mutant-runtime/bin/ffx)." >&2
      exit 1
    }
    unset VICTORY_UPSCALER VICTORY_FFX_SCALE VICTORY_RENDER_SCALE
    if [ "$CONSOLE_MODE" = "series-x" ]; then
      unset VICTORY_OUTPUT VICTORY_FSR VICTORY_DLSS VICTORY_DLSS_4K
      export VICTORY_FSR_4K="$UPSCALER_PRESET"
    else
      unset VICTORY_FSR_4K VICTORY_DLSS VICTORY_DLSS_4K
      export VICTORY_FSR="$UPSCALER_PRESET"
    fi
    ;;
  dlss)
    if [ -z "${VICTORY_DLSS_DIR:-}" ] && [ -z "${VICTORY_STREAMLINE_DIR:-}" ] && [ -z "${VICTORY_FIDELITYFX_DIR:-}" ]; then
      echo "Error: --dlss requires sl.interposer.dll/nvngx_dlss.dll in $RT/bin/dlss (or VICTORY_FIDELITYFX_DIR fallback)." >&2
      exit 1
    fi
    d VICTORY_DLSS_NO_UPDATE 1
    d VICTORY_DLSS_MODE "$UPSCALER_PRESET"
    unset VICTORY_UPSCALER VICTORY_FFX_SCALE VICTORY_RENDER_SCALE
    if [ "$CONSOLE_MODE" = "series-x" ]; then
      unset VICTORY_OUTPUT VICTORY_FSR VICTORY_DLSS VICTORY_FSR_4K
      export VICTORY_DLSS_4K="$UPSCALER_PRESET"
    else
      unset VICTORY_FSR VICTORY_FSR_4K VICTORY_DLSS_4K
      export VICTORY_DLSS="$UPSCALER_PRESET"
    fi
    ;;
  native)
    unset VICTORY_FSR VICTORY_DLSS VICTORY_FSR_4K VICTORY_DLSS_4K VICTORY_FFX_SCALE
    d VICTORY_UPSCALER 6
    export VICTORY_RENDER_SCALE=1.0
    ;;
  *)
    d VICTORY_UPSCALER 6
    ;;
esac

# Renderer optimization stack (visual-first clean defaults; no broken v0.2.0 flags)
if [ "$PRESET" = "safe" ]; then
  d VICTORY_FETCH_CHECK 1
  d VICTORY_RELAY 1
  d VICTORY_CARD_STEPS 0
  d VICTORY_PORT_GUARD 0
  d VICTORY_PORT_JOURNAL 0
  d VICTORY_PORT_CONSTANTS 0
  d VICTORY_PORT_CONSTANTS_ORDER 1
  d VICTORY_PORT_CBV 0
  d VICTORY_PORT_DESCRIPTORS 0
  d VICTORY_TABLE_CONSTANTS 0
  d VICTORY_TABLE_NAMED_ONLY 0
  d VICTORY_SLOT_BIAS 0
  d VICTORY_WC_NO_BACK 0
  d VICTORY_COPIES_IN_PLACE 1
  d VICTORY_INPLACE 0
  d VICTORY_ASYNC_SUBMIT 0
  d VICTORY_SUBMIT_FRAMES 1
  d VICTORY_MESH_LAUNCH 0
  d VICTORY_MESH_DYN_COUNTS 0
  d VICTORY_SHADER_OPT 63
else
  d VICTORY_FETCH_CHECK 1
  d VICTORY_RELAY 2
  d VICTORY_CARD_STEPS 2
  d VICTORY_CARD_STEPS_LEARN 0
  d VICTORY_GPU_DETILE 0
  d VICTORY_PORT_GUARD 1
  d VICTORY_PORT_JOURNAL 1
  d VICTORY_PORT_CONSTANTS 0
  d VICTORY_PORT_CONSTANTS_ORDER 1
  d VICTORY_PORT_CBV 1
  d VICTORY_PORT_DESCRIPTORS 1
  d VICTORY_TABLE_CONSTANTS 0
  d VICTORY_TABLE_NAMED_ONLY 1
  d VICTORY_SLOT_BIAS 0
  d VICTORY_WC_NO_BACK 1
  d VICTORY_WC_NO_BACK_MIN_KB 1024
  d VICTORY_COPIES_IN_PLACE 1
  d VICTORY_INPLACE 1
  d VICTORY_ASYNC_SUBMIT 1
  d VICTORY_SUBMIT_FRAMES 2
  d VICTORY_MESH_LAUNCH 0
  d VICTORY_MESH_DYN_COUNTS 1
  d VICTORY_SHADER_OPT 63
  d VICTORY_PIPELINE_WAIT_MS 0
  d VICTORY_MAX_ANISO 8
  d VICTORY_MIP_BIAS 0
fi

# Thread budget scaled by physical cores to prevent Wine/Linux oversubscription
if [ "${VICTORY_ASYNC_SUBMIT:-0}" = "1" ] || [ "${VICTORY_THIN:-0}" = "1" ]; then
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

[ "$LIT" = 1 ] && export VICTORY_AMBIENT="${VICTORY_AMBIENT:-0.72}"
[ "$FPS60" = 1 ] && export VICTORY_FRAME_INTERVAL_MS="${VICTORY_FRAME_INTERVAL_MS:-16.667}"

# Auto-detect display resolution & refresh rate if gamescope output is "auto"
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

if [ "$GS_OUT" = "auto" ] || [ "$GS_RATE" = "auto" ]; then
  read -r DET_RES DET_HZ < <(detect_display_mode)
  [ "$GS_OUT" = "auto" ] && GS_OUT="$DET_RES"
  [ "$GS_RATE" = "auto" ] && GS_RATE="$DET_HZ"
fi

# Note: gamescope carries cap_sys_nice=ep on many distros, so kernel strips LD_PRELOAD before '--'.
# Always place gamemoderun AFTER '--'!
WINE_CMD=("$PROTON/bin/wine" "$EXE" run "$(wpath "$GAME_EXE")" --console "$CONSOLE_MODE" --execute "${EXTRA_ARGS[@]}")
INNER_CMD=()
[ "$USE_GAMEMODE" = 1 ] && INNER_CMD+=(gamemoderun)
if [ "$USE_MANGOHUD" = 1 ] && [ "$USE_GAMESCOPE" = 0 ]; then
  INNER_CMD+=(mangohud)
fi
INNER_CMD+=("${WINE_CMD[@]}")

FINAL_CMD=()
RESOLVED_GS_BACKEND="$GS_BACKEND"
if [ "$USE_GAMESCOPE" = 1 ]; then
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
  GS_OUT_EFF="${VICTORY_OUTPUT:-1920x1080}"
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
    fsr|nis|sgsr)
      GS_ARGS+=(-F "$GS_FILTER" --sharpness "$GS_SHARPNESS")
      ;;
    integer)
      GS_ARGS+=(-S integer)
      ;;
    linear|nearest|pixel)
      GS_ARGS+=(-F "$GS_FILTER")
      ;;
    *)
      GS_ARGS+=(-F linear)
      ;;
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

if [ "$DRY_RUN" = 1 ]; then
  echo "=== DRY RUN ==="
  echo "Profile:           $PRESET (console=$CONSOLE_MODE, upscaler=${UPSCALER_MODE:-stock}, preset=$UPSCALER_PRESET, lit=$LIT, rt=$RT_ON, fps60=$FPS60, gamescope=$USE_GAMESCOPE, gamemode=$USE_GAMEMODE, mangohud=$USE_MANGOHUD)"
  echo "GPU:               $GPU_DESC -> profile=$GPU_PROFILE (VRAM=${DETECTED_VRAM_MB} MiB, BAR1=${DETECTED_BAR1_MB:-0} MiB)"
  echo "CPU:               ${PHYS_CORES} physical cores | topology=${WINE_CPU_TOPOLOGY:-auto} | LAND_THREADS=$VICTORY_LAND_THREADS | PIPE_WORKERS=$VICTORY_PIPELINE_WORKERS | ASYNC_SUB=${VICTORY_ASYNC_SUBMIT:-0} | SUB_FRAMES=${VICTORY_SUBMIT_FRAMES:-1}"
  echo "Proton/Wine:       $PROTON (wineserver=$WINESERVER)"
  echo "Binary:            $EXE ($(stat -c %s "$EXE") bytes)"
  echo "Title dir:         $GAME_DIR"
  echo "Upscaler dirs:     FFX=${VICTORY_FIDELITYFX_DIR:-<none>} | DLSS=${VICTORY_DLSS_DIR:-<none>} | STREAMLINE=${VICTORY_STREAMLINE_DIR:-<none>}"
  echo "VKD3D/DXVK:        DISABLE=${VKD3D_DISABLE_EXTENSIONS:-<none>} | VKD3D_CONFIG=${VKD3D_CONFIG:-<default>} | PRESENT=${VKD3D_SWAPCHAIN_PRESENT_MODE:-<default>}"
  echo "Output / Scale:    ${VICTORY_OUTPUT:-auto} / scale=${VICTORY_RENDER_SCALE:-auto} (upscaler=${VICTORY_UPSCALER:-pc}, FSR=${VICTORY_FSR:-${VICTORY_FSR_4K:-off}}, DLSS=${VICTORY_DLSS:-${VICTORY_DLSS_4K:-off}})"
  if [ "$USE_GAMESCOPE" = 1 ]; then
    echo "Gamescope:         ${GS_OUT_EFF} -> ${GS_OUT}@${GS_RATE}Hz | backend=${RESOLVED_GS_BACKEND} (ask=${GS_BACKEND}) | filter=${GS_FILTER} sharpness=${GS_SHARPNESS}"
  fi
  echo "VRAM / Buffers:    MIN_KB=${VICTORY_CARD_BUFFERS_MIN_KB:-unset} | MIN_MB=${VICTORY_CARD_BUFFERS_MIN_MB:-unset} | MAX=${VICTORY_CARD_BUFFERS_MB}MB | TARGETS_ROOM=${VICTORY_CARD_ROOM_FOR_TARGETS_MB:-unset}MB | MEM_CARD=${VICTORY_MEMORY_CARD_MB:-unset}MB | TEX_BLOCK=${VICTORY_TEXTURE_BLOCK_MB:-64}MB | TEX_ROOM=${VICTORY_TEXTURE_ROOM_PERCENT}% | MIP_DROP=${VICTORY_TEXTURE_MIP_DROP:-0} (MIN=${VICTORY_TEXTURE_MIP_DROP_MIN_SIZE:-unset}) | LEVELS_ON_DEMAND=${VICTORY_LEVELS_ON_DEMAND:-0} | DYN_SLOTS=${VICTORY_DYNAMIC_SLOTS:-unset} | RESIDENCY=${VICTORY_RESIDENCY:-0}"
  echo "Renderer / Opts:   RELAY=$VICTORY_RELAY | CARD_STEPS=$VICTORY_CARD_STEPS (LEARN=${VICTORY_CARD_STEPS_LEARN:-0}) | GPU_DETILE=${VICTORY_GPU_DETILE:-0} | GUARD=$VICTORY_PORT_GUARD | JOURNAL=$VICTORY_PORT_JOURNAL | CONST=$VICTORY_PORT_CONSTANTS (ORDER=${VICTORY_PORT_CONSTANTS_ORDER:-1}) | DESC=${VICTORY_PORT_DESCRIPTORS:-0} | SLOT_BIAS=${VICTORY_SLOT_BIAS:-0} | TABLE_NAMED=${VICTORY_TABLE_NAMED_ONLY:-0} | WC_NO_BACK=${VICTORY_WC_NO_BACK:-0} (MIN_KB=${VICTORY_WC_NO_BACK_MIN_KB:-unset}) | COPIES_IN_PLACE=${VICTORY_COPIES_IN_PLACE:-1} | SKIP_RT=${VICTORY_SKIP_RT:-0} | ACTIVATE_RAYS=${VICTORY_ACTIVATE_RAYS:-1} | FETCH_CHECK=${VICTORY_FETCH_CHECK:-1} | INPLACE=${VICTORY_INPLACE:-0} | SHADER_OPT=${VICTORY_SHADER_OPT:-63} | SPLIT_LDS=${VICTORY_SPLIT_LDS_OPT:-0} | FREE_PIECES=${VICTORY_FILL_FREE_PIECES:-1} | WATCHDOG_OFF=${VICTORY_NO_WATCHDOG:-0} | DSP=${VICTORY_DSP_CONVOLVE:-1}"
  echo "Visual / Filter:   AMBIENT=${VICTORY_AMBIENT:-off} (SPEC=${VICTORY_AMBIENT_SPECULAR:-1}, FLOOR=${VICTORY_AMBIENT_FLOOR:-0}, AIR=${VICTORY_AMBIENT_AIR:-0}, MOST=${VICTORY_AMBIENT_MOST:-4.0}) | ANISO=${VICTORY_MAX_ANISO:-16} | MIP_BIAS=${VICTORY_MIP_BIAS:-0} | TEARING=${VICTORY_TEARING:-0} | LEAVE_OUT=${VICTORY_LEAVE_OUT:-none}"
  echo "Caches / Data:     $RT/cache (texstore=$VICTORY_TEXTURE_STORE) | data=$RT/data"
  echo "Command:           ${FINAL_CMD[*]}"
  exit 0
fi

if [ -d "$RT/data" ] && [ -n "$(ls -A "$RT/data" 2>/dev/null)" ]; then
  ts="$(date +%Y%m%d-%H%M%S)"
  cp -a "$RT/data" "$RT/saves-backup/save-$ts"
  ls -1dt "$RT/saves-backup"/save-* 2>/dev/null | tail -n +6 | xargs -r rm -rf
fi

LOG="$RT/logs/run-$(date +%Y%m%d-%H%M%S)-$PRESET.log"
echo "Launching [profile=$PRESET | gpu=$GPU_PROFILE | upscaler=${UPSCALER_MODE:-stock} | output=${VICTORY_OUTPUT:-auto} | scale=${VICTORY_RENDER_SCALE:-auto} | gamescope=$USE_GAMESCOPE]"
echo "Log: $LOG"

cd "$(dirname "$EXE")"
exec > >(tee "$LOG") 2>&1
exec "${FINAL_CMD[@]}"
