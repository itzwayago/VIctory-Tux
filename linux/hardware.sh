#!/usr/bin/env bash
# Настройки профиля не переключают физическую видеокарту в Vulkan.
detect_victory_gpu() {
  local drm_root="$1" file size candidate=0 nv_info="" bar=""
  GPU_DESC="unknown"
  DETECTED_VRAM_MB=0
  DETECTED_BAR1_MB=0
  case "$GPU_PROFILE" in
    auto|amd|nvidia-8gb|nvidia-12gb|nvidia-16gb|generic) ;;
    *) echo "Неизвестный профиль GPU: $GPU_PROFILE" >&2; return 2 ;;
  esac
  if [[ "$GPU_PROFILE" != amd && "$GPU_PROFILE" != generic ]] && command -v nvidia-smi >/dev/null; then
    nv_info="$(timeout 3 nvidia-smi -i 0 --query-gpu=name,memory.total --format=csv,noheader,nounits 2>/dev/null || true)"
    if [[ "$nv_info" =~ ^([^,]+),[[:space:]]*([0-9]+)$ ]]; then
      GPU_DESC="${BASH_REMATCH[1]}"
      DETECTED_VRAM_MB="${BASH_REMATCH[2]}"
      bar="$(timeout 3 nvidia-smi -i 0 -q -d MEMORY 2>/dev/null | awk '/BAR1 Memory Usage/{f=1} f && /Total/{print $3; exit}' || true)"
      if [[ "$bar" =~ ^[0-9]+$ ]]; then DETECTED_BAR1_MB="$bar"; fi
      if [[ "$GPU_PROFILE" == auto ]]; then
        if (( DETECTED_VRAM_MB <= 9000 )); then GPU_PROFILE=nvidia-8gb
        elif (( DETECTED_VRAM_MB <= 13000 )); then GPU_PROFILE=nvidia-12gb
        else GPU_PROFILE=nvidia-16gb; fi
      fi
    fi
  fi
  if [[ "$GPU_PROFILE" == auto || "$GPU_PROFILE" == amd ]]; then
    for file in "$drm_root"/card[0-9]*/device/vendor; do
      [[ -r "$file" ]] && grep -qi '^0x1002$' "$file" || continue
      size="$(cat "${file%/*}/mem_info_vram_total" 2>/dev/null || true)"
      [[ "$size" =~ ^[0-9]+$ ]] || continue
      candidate=$(( 10#$size / 1048576 ))
      if (( candidate > DETECTED_VRAM_MB )); then
        DETECTED_VRAM_MB="$candidate"
        GPU_DESC="AMD Radeon ($candidate MiB)"
        GPU_PROFILE=amd
      fi
    done
  fi
  if [[ "$GPU_PROFILE" == auto ]]; then GPU_PROFILE=generic; fi
  if [[ -n "${VICTORY_VRAM_MB:-}" ]]; then
    if [[ ! "$VICTORY_VRAM_MB" =~ ^[1-9][0-9]{2,5}$ ]] || (( VICTORY_VRAM_MB < 512 )); then
      echo 'VICTORY_VRAM_MB должен содержать объём памяти в МиБ, от 512 до 999999.' >&2
      return 2
    fi
    DETECTED_VRAM_MB="$VICTORY_VRAM_MB"
  fi
}

# Учитываем только разрешённые ядра. При неполной карте оставляем выбор Wine.
victory_cpu_topology() {
  local root="$1" count="$2" file list
  local -a cpus=()
  list="$(for file in "$root"/cpu[0-9]*/topology/thread_siblings_list; do
    if [[ -r "$file" ]]; then cat "$file"; fi
  done | sort -t, -k1n -u | paste -sd, -)"
  [[ "$list" =~ ^[0-9]+(,[0-9]+)*$ ]] || return 0
  IFS=, read -ra cpus <<< "$list"
  [[ "${#cpus[@]}" == "$count" ]] || return 0
  if [[ "$(printf '%s\n' "${cpus[@]}" | sort -nu | paste -sd, -)" == "$(seq -s, 0 $((count-1)))" ]]; then
    export WINE_CPU_TOPOLOGY="$count:$list"
  fi
}
