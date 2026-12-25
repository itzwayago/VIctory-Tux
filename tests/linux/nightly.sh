#!/usr/bin/env bash
# Exercise profiles and the installer using offline fixtures.
set -euo pipefail
cd "$(dirname "$0")/../.."
source linux/hardware.sh
tmp="$(mktemp -d)"
trap 'rm -r -- "$tmp"' EXIT
mkdir -p "$tmp"/{bin,drm/card0/device,drm/card2/device}
for card in card0 card2; do echo 0x1002 > "$tmp/drm/$card/device/vendor"; done
echo 536870912 > "$tmp/drm/card0/device/mem_info_vram_total"
echo 17179869184 > "$tmp/drm/card2/device/mem_info_vram_total"
export PATH="$tmp/bin:$PATH"
cat > "$tmp/bin/nvidia-smi" <<'STUB'
#!/usr/bin/env bash
if [[ "$*" == *--query-gpu=* ]]; then echo "RTX 2060 SUPER, 8192"
else printf 'BAR1 Memory Usage\n    Total : 256 MiB\n'; fi
STUB
chmod +x "$tmp/bin/nvidia-smi"
GPU_PROFILE=auto
detect_victory_gpu "$tmp/drm"
[[ "$GPU_PROFILE:$DETECTED_VRAM_MB:$DETECTED_BAR1_MB" == nvidia-8gb:8192:256 ]]
GPU_PROFILE=amd
detect_victory_gpu "$tmp/drm"
[[ "$GPU_PROFILE:$DETECTED_VRAM_MB:$DETECTED_BAR1_MB" == amd:16384:0 ]]
printf '#!/bin/sh\nexit 1\n' > "$tmp/bin/nvidia-smi"
GPU_PROFILE=auto
detect_victory_gpu "$tmp/drm"
[[ "$GPU_PROFILE:$DETECTED_VRAM_MB" == amd:16384 ]]
GPU_PROFILE=auto
detect_victory_gpu "$tmp/missing"
[[ "$GPU_PROFILE" == generic ]]
if VICTORY_VRAM_MB=wrong detect_victory_gpu "$tmp/missing" 2>/dev/null; then exit 1; fi
mkdir -p "$tmp"/cpu/cpu{0,1,2,3}/topology
for i in 0 1 2 3; do echo "$((i%2)),$((i%2+2))" > "$tmp/cpu/cpu$i/topology/thread_siblings_list"; done
unset WINE_CPU_TOPOLOGY
victory_cpu_topology "$tmp/cpu" 2
[[ -z "${WINE_CPU_TOPOLOGY:-}" ]]
victory_cpu_topology "$tmp/cpu" 4
[[ "$WINE_CPU_TOPOLOGY" == 4:0,2,1,3 ]]
rt="$tmp/runtime test"
mkdir -p "$rt/bin" "$tmp/title" "$tmp/proton/bin"
touch "$rt/bin/victory.exe" "$rt/bin/d3dcompiler_47.dll" "$tmp/title/game_scarlett_master.exe"
for f in wine wineserver; do
  printf '#!/bin/sh\nexit 99\n' > "$tmp/proton/bin/$f"
  chmod +x "$tmp/proton/bin/$f"
done
args=(--dry-run "--runtime=$rt" "--game-dir=$tmp/title" "--proton=$tmp/proton" --no-gamemode --no-gamescope)
export VICTORY_VRAM_MB=16384
out="$(bash linux/play.sh balanced --gpu=amd --bench --gpu-detile --mnk "${args[@]}")"
[[ "$out" == *"BENCH=1 | STAGING_GUARD=1 | GPU_DETILE=1"* && "$out" == *"TARGETS_ROOM=1536"* ]]
[[ ! -e "$rt/data" && ! -e "$rt/bindings.ini" ]]
out="$(bash linux/play.sh safe --gpu=generic --gpu-detile "${args[@]}")"
[[ "$out" == *"STAGING_GUARD=0 | GPU_DETILE=0"* ]]
if bash linux/play.sh --gpu=amd --dlss "${args[@]}" >/dev/null 2>&1; then exit 1; fi
for pair in 30:33.333 40:25.000 45:22.222 50:20.000 60:16.667 72:13.889 90:11.111 120:8.333; do
  rate="${pair%:*}"
  out="$(bash linux/play.sh balanced --gpu=amd --no-fg "--fps=$rate" --split-pacing --wine-reserved-pages "${args[@]}")"
  [[ "$out" == *"TITLE_FPS=$rate | INTERVAL_MS=${pair#*:} | SPLIT=1 | WINE_RESERVE=1"* ]]
done
out="$(bash linux/play.sh balanced --gpu=amd --fps60 "${args[@]}")"
[[ "$out" == *"TITLE_FPS=60 | INTERVAL_MS=16.667 | SPLIT=0 | WINE_RESERVE=0"* ]]
out="$(bash linux/play.sh balanced --gpu=amd --fps=off --split-pacing "${args[@]}")"
[[ "$out" == *"TITLE_FPS=0 | INTERVAL_MS=0 | SPLIT=0"* ]]
out="$(bash linux/play.sh safe --gpu=amd --fps=60 --split-pacing --wine-reserved-pages "${args[@]}")"
[[ "$out" == *"SPLIT=0 | WINE_RESERVE=0"* ]]
[[ "$out" == *"OPT=447 | ONE_WAVE=0 | RADEON=0 | KEEP_TARGETS=0"* ]]
out="$(bash linux/play.sh balanced --gpu=amd "${args[@]}")"
[[ "$out" == *"OPT=default | ONE_WAVE=1 | RADEON=1 | KEEP_TARGETS=0"* ]]
out="$(bash linux/play.sh balanced --gpu=nvidia-8gb --previous-shaders --keep-targets "${args[@]}")"
[[ "$out" == *"OPT=447 | ONE_WAVE=0 | RADEON=0 | KEEP_TARGETS=1"* ]]
mkdir -p "$rt/bin/ffx"
touch "$rt/bin/ffx/amd_fidelityfx_loader_dx12.dll" "$rt/bin/ffx/amd_fidelityfx_framegeneration_dx12.dll"
out="$(bash linux/play.sh framegen --gpu=amd --fg-type=fsr --fps=40 --split-pacing "${args[@]}")"
[[ "$out" == *"TITLE_FPS=40 | INTERVAL_MS=25.000 | SPLIT=0"* ]]
if bash linux/play.sh --fps=59 "${args[@]}" >/dev/null 2>&1; then exit 1; fi
cat > "$tmp/bin/curl" <<'STUB'
#!/usr/bin/env bash
set -eu
dest="${!#}"
if [[ "$*" == *.sha256* ]]; then
  printf '%s  victory.exe\n' "$(printf '%s' "${EXPECTED:-MZfixture}" | sha256sum | cut -d' ' -f1)" > "$dest"
else
  printf 'MZfixture' > "$dest"
fi
STUB
chmod +x "$tmp/bin/curl"
install=(bash linux/install.sh "--runtime=$rt" --no-desktop --no-winetricks --skip-upscalers)
echo old > "$rt/bin/victory.exe"
if EXPECTED=invalid "${install[@]}" > /dev/null 2>&1; then exit 1; fi
[[ "$(cat "$rt/bin/victory.exe")" == old ]]
"${install[@]}" >/dev/null
[[ "$(cat "$rt/bin/victory.exe")" == MZfixture ]]
echo 'Profiles, dry run, CPU topology and installer checksum checks passed.'
