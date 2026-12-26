#!/usr/bin/env bash
# Settings of the Tux engine (engine/, victory-tux.exe). play.sh sources this file after
# it has chosen the profile, GPU, upscaler and frame generator for both engines.
# LARP_ variables already set by the caller win over the profile.

TUX_COMPILER_SHA=3e56c1a0867aa04cbca948b3664fcac5d51275865cd044a45a3fd6ce636ee914

# Prints the shader compiler's state: ok, other or missing.
tux_compiler_state() {
  [[ -f "$1" ]] || { echo missing; return; }
  if [[ "$(sha256sum < "$1" | cut -d' ' -f1)" == "$TUX_COMPILER_SHA" ]]; then echo ok; else echo other; fi
}

tux_engine_env() {
  local e
  e() { export "$1=${!1-$2}"; }
  e LARP_DATA_DIR "$(wpath "$TUX_DATA")"
  e LARP_CACHE_DIR "$(wpath "$TUX_CACHE")"
  e LARP_GAME_DIR "$(wpath "$GAME_DIR")"
  e LARP_LOG_FILE "$(wpath "$RT/logs/engine-last.log")"
  e LARP_MNK_BINDINGS "$(wpath "$RT/bindings-tux.ini")"
  e LARP_MNK "$MNK_ENABLE"
  if [[ -n "$FFX_DIR" ]]; then e LARP_FSR_PATH "$(wpath "$FFX_DIR")"; fi
  if [[ -n "$DLSS_DIR" ]]; then e LARP_DLSS_PATH "$(wpath "$DLSS_DIR")"; fi
  if [[ -n "$STREAMLINE_DIR" ]]; then e LARP_STREAMLINE_DIR "$(wpath "$STREAMLINE_DIR")"; fi

  if [[ "$CONSOLE_MODE" == series-x ]]; then e LARP_RESOLUTION 2560x1440; else e LARP_RESOLUTION 1920x1080; fi

  local upscaler="$UPSCALER_MODE" scale="$UPSCALER_PRESET"
  if [[ "$PRESET" == safe || -z "$upscaler" ]]; then upscaler=off; fi
  if [[ "$upscaler" == dlss && -z "$DLSS_DIR" ]]; then upscaler=fsr; fi
  if [[ "$upscaler" == fsr && ( -z "$FFX_DIR" || ! -f "$FFX_DIR/amd_fidelityfx_upscaler_dx12.dll" ) ]]; then
    echo "FidelityFX libraries are missing, using the upscaler of the game. Run linux/fetch-upscalers.sh --fsr." >&2
    upscaler=off
  fi
  case "$scale" in
    dlaa) scale=native ;;
    ultraperformance) scale="ultra performance" ;;
  esac
  e LARP_UPSCALER "$upscaler"
  if [[ "$upscaler" != off ]]; then e LARP_UPSCALER_SCALE "$scale"; fi
  if [[ "$upscaler" == dlss && -n "$DLSS_PRESET" && "$DLSS_PRESET" != auto ]]; then e LARP_DLSS_PRESET "$DLSS_PRESET"; fi

  if [[ "$FG_MODE" == on && "$PRESET" != safe && "$LARP_UPSCALER" != off ]]; then
    e LARP_FRAME_GENERATOR "$RESOLVED_FG_TYPE"
    if [[ "$LARP_FRAME_GENERATOR" == fsr ]]; then e LARP_FRAME_GENERATION 2x; else e LARP_FRAME_GENERATION "${FG_X}x"; fi
  else
    e LARP_FRAME_GENERATION off
  fi

  # The rate paces the game clock and the frames together. Its own menu ends at 120.
  case "$FPS_CAP" in
    "") e LARP_FRAME_RATE 60 ;;
    off) e LARP_FRAME_RATE 120 ;;
    *) e LARP_FRAME_RATE "$FPS_CAP" ;;
  esac
  if [[ "$NO_RT" == 1 ]]; then export LARP_RT=off; fi
  if [[ "$SIMPLE_LOOPS" == 1 ]]; then export LARP_LOOP_SHAPE=1; fi
  if [[ "$PRESET" == safe ]]; then e LARP_D3D12_DRED 1; fi

  # Compiled pipelines stay in the cache of the engine, so vkd3d-proton keeps none of its own.
  export VKD3D_CONFIG="${VKD3D_CONFIG-pipeline_library_app_cache}"
  unset -f e
}

# The first start copies the saves of the classic engine. Later starts keep both apart.
tux_import_saves() {
  if [[ ! -e "$TUX_DATA" && -d "$RT/data" && -n "$(ls -A "$RT/data")" ]]; then
    local pending
    pending="$(mktemp -d "$RT/.data-tux.XXXXXX")"
    cp -a "$RT/data/." "$pending/"
    mv -T "$pending" "$TUX_DATA"
    echo "Copied the saves of the classic engine to $TUX_DATA. The originals are unchanged."
  fi
  mkdir -p "$TUX_DATA" "$TUX_CACHE"
}
