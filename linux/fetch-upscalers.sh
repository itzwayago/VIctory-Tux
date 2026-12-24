#!/usr/bin/env bash
# Fetch official AMD FidelityFX SDK v2.4.0 and NVIDIA Streamline SDK v2.14.16 DLLs
# into the VIctory-Tux runtime folder (<runtime>/bin/ffx and <runtime>/bin/dlss).
# Nothing fetched here is ever committed to the repository.
#
# Usage:
#   ./linux/fetch-upscalers.sh [--all|--fsr|--dlss] [--dest=PATH] [--streamline-tag=v2.14.16]

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
WORKSPACE_ROOT="$(cd -- "$REPO_ROOT/.." && pwd -P)"

MODE="all"
DEST_BIN="${VICTORY_UPSCALER_BIN:-}"
STREAMLINE_TAG="${STREAMLINE_TAG:-v2.14.16}"

for arg in "$@"; do
  case "$arg" in
    --all) MODE="all" ;;
    --fsr) MODE="fsr" ;;
    --dlss) MODE="dlss" ;;
    --dest=*) DEST_BIN="${arg#*=}" ;;
    --streamline-tag=*) STREAMLINE_TAG="${arg#*=}" ;;
    -h|--help)
      sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

if [ -z "$DEST_BIN" ]; then
  if [ -n "${VICTORY_RUNTIME_DIR:-}" ]; then
    DEST_BIN="$VICTORY_RUNTIME_DIR/bin"
  elif [ -d "$REPO_ROOT/runtime" ]; then
    DEST_BIN="$REPO_ROOT/runtime/bin"
  elif [ -d "$REPO_ROOT/mutant-runtime" ]; then
    DEST_BIN="$REPO_ROOT/mutant-runtime/bin"
  elif [ -d "$WORKSPACE_ROOT/mutant-runtime" ]; then
    DEST_BIN="$WORKSPACE_ROOT/mutant-runtime/bin"
  else
    DEST_BIN="$REPO_ROOT/runtime/bin"
  fi
fi

command -v curl >/dev/null 2>&1 || { echo "Error: curl is required." >&2; exit 1; }
command -v sha256sum >/dev/null 2>&1 || { echo "Error: sha256sum is required." >&2; exit 1; }

fetch_fsr() {
  local ffx_dir="$DEST_BIN/ffx"
  local tag="v2.4.0"
  local base_url="https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/$tag/Kits/FidelityFX/signedbin"
  mkdir -p "$ffx_dir"

  local -A expected_sha=(
    ["amd_fidelityfx_loader_dx12.dll"]="e2191d3c0828be45eb8affd4e3ec0378f2293adc345b772a7170edcf3b021ecb"
    ["amd_fidelityfx_framegeneration_dx12.dll"]="e6843252f58b0341a0d80f6a20bc0d840643ee95bc48c22cac08745344577bb6"
    ["amd_fidelityfx_upscaler_dx12.dll"]="aad4fccccb29084a655f9a4f9f613bd22c8c03fb4a0f8840148cc6543b4ccace"
  )

  echo "Fetching AMD FidelityFX SDK $tag signed DLLs -> $ffx_dir"
  for dll in amd_fidelityfx_loader_dx12.dll amd_fidelityfx_framegeneration_dx12.dll amd_fidelityfx_upscaler_dx12.dll; do
    local dst="$ffx_dir/$dll"
    local want="${expected_sha[$dll]}"
    local cur=""
    if [ -f "$dst" ]; then
      cur="$(sha256sum "$dst" | awk '{print $1}')"
    fi
    if [ "$cur" = "$want" ]; then
      echo "  ok (cached) $dll"
      continue
    fi
    local tmp
    tmp="$(mktemp "$ffx_dir/.${dll}.XXXXXX")"
    if ! curl --fail --location --proto '=https' --tlsv1.2 --progress-bar "$base_url/$dll" -o "$tmp"; then
      rm -f "$tmp"
      echo "Error: failed to download $dll from GPUOpen FidelityFX-SDK $tag." >&2
      return 1
    fi
    local got
    got="$(sha256sum "$tmp" | awk '{print $1}')"
    if [ "$got" != "$want" ]; then
      rm -f "$tmp"
      echo "Error: SHA-256 mismatch for $dll (expected $want, got $got)." >&2
      return 1
    fi
    mv -f "$tmp" "$dst"
    echo "  ok (verified) $dll"
  done
}

fetch_dlss() (
  local dlss_dir="$DEST_BIN/dlss"
  [[ "$STREAMLINE_TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || {
    echo "Error: invalid Streamline tag '$STREAMLINE_TAG' (expected vX.Y.Z)." >&2
    return 2
  }
  mkdir -p "$dlss_dir"

  local digest="${STREAMLINE_SHA256:-}"
  if [[ "$STREAMLINE_TAG" == v2.14.16 ]]; then
    digest=32041e51db0cab709a271b72a352281b690c2abbd669a827809401a5dd23956b
  fi
  if [[ ! "$digest" =~ ^[0-9a-f]{64}$ ]]; then
    echo "Set STREAMLINE_SHA256 to the NVIDIA release digest for a custom Streamline version." >&2
    return 2
  fi
  local want_dlls=(
    sl.interposer.dll
    sl.common.dll
    sl.dlss.dll
    sl.dlss_g.dll
    sl.reflex.dll
    sl.pcl.dll
    nvngx_dlss.dll
    nvngx_dlssg.dll
  )

  local stamp="$dlss_dir/streamline-tag.txt"
  local missing=0
  for dll in "${want_dlls[@]}"; do
    [ -f "$dlss_dir/$dll" ] || missing=1
  done
  if [ "$missing" = 0 ] && [ "$(cat "$stamp" 2>/dev/null || true)" = "$STREAMLINE_TAG" ]; then
    echo "NVIDIA Streamline $STREAMLINE_TAG already present -> $dlss_dir"
    return 0
  fi

  local url="https://github.com/NVIDIA-RTX/Streamline/releases/download/$STREAMLINE_TAG/streamline-sdk-$STREAMLINE_TAG.zip"
  local work
  work="$(mktemp -d)"
  trap 'rm -r -- "$work"' EXIT

  echo "Fetching NVIDIA Streamline SDK $STREAMLINE_TAG -> $dlss_dir"
  if ! curl --fail --location --proto '=https' --tlsv1.2 --progress-bar "$url" -o "$work/streamline.zip"; then
    echo "Error: failed to download $url." >&2
    echo "Manual fallback: download streamline-sdk-$STREAMLINE_TAG.zip from github.com/NVIDIA-RTX/Streamline/releases" >&2
    echo "and extract bin/x64/{${want_dlls[*]}} into $dlss_dir" >&2
    return 1
  fi

  if [[ "$(sha256sum < "$work/streamline.zip" | cut -d' ' -f1)" != "$digest" ]]; then
    echo "Streamline archive failed the SHA-256 check. Installation cancelled." >&2
    return 1
  fi

  if command -v python3 >/dev/null 2>&1; then
    python3 -I - "$work/streamline.zip" "$dlss_dir" "${want_dlls[@]}" <<'PY'
import os, re, sys, zipfile
archive, out_dir, *want = sys.argv[1:]
want_set = set(want)
got = set()
with zipfile.ZipFile(archive) as z:
    for info in z.infolist():
        name = info.filename
        if info.is_dir() or "/development/" in name:
            continue
        base = os.path.basename(name)
        if re.search(r"(^|/)bin/x64/[^/]+$", name) and (base in want_set or re.search(r"license.*\.txt$", base, re.I)):
            out = os.path.join(out_dir, base)
        elif re.fullmatch(r"([^/]+/)?license\.txt", name, re.I):
            out = os.path.join(out_dir, "streamline-license.txt")
        else:
            continue
        with z.open(info) as src, open(out, "wb") as dst:
            dst.write(src.read())
        got.add(base)
missing = sorted(want_set - got)
if missing:
    sys.exit("Missing files in Streamline archive: " + ", ".join(missing))
PY
  elif command -v unzip >/dev/null 2>&1; then
    unzip -q -o -j "$work/streamline.zip" "bin/x64/*.dll" -d "$dlss_dir" || {
      echo "Error: unzip failed for bin/x64/*.dll" >&2
      return 1
    }
  else
    echo "Error: python3 or unzip is required to extract $work/streamline.zip." >&2
    return 1
  fi

  printf '%s\n' "$STREAMLINE_TAG" > "$stamp"
  echo "  ok NVIDIA Streamline $STREAMLINE_TAG installed in $dlss_dir"
)

case "$MODE" in
  fsr) fetch_fsr ;;
  dlss) fetch_dlss ;;
  all)
    fetch_fsr
    fetch_dlss
    ;;
esac
