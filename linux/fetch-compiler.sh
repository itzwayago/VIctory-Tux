#!/usr/bin/env bash
# Fetch Microsoft's d3dcompiler_47.dll (x64) for the Tux engine from the Windows SDK on
# download.microsoft.com. The cabinet and the DLL are checked against pinned SHA-256 values.
#
# Usage: ./linux/fetch-compiler.sh [--dest=<runtime>/bin]
# Needs curl and cabextract. An existing file with other contents is kept as d3dcompiler_47.dll.old.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=linux/engine.sh
source "$SCRIPT_DIR/engine.sh"
DEST="${VICTORY_RUNTIME_DIR:-$SCRIPT_DIR/../runtime}/bin"
for arg in "$@"; do
  case "$arg" in
    --dest=*) DEST="${arg#*=}" ;;
    -h|--help) sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

target="$DEST/d3dcompiler_47.dll"
state="$(tux_compiler_state "$target")"
if [[ "$state" == ok ]]; then
  echo "The tested shader compiler is already in $DEST"
  exit 0
fi
for tool in curl cabextract sha256sum; do
  command -v "$tool" >/dev/null || { echo "Install $tool to fetch the shader compiler." >&2; exit 1; }
done

url=https://download.microsoft.com/download/38ab8f6d-3676-4860-ae84-3361308b9d7f/KIT_BUNDLE_WINDOWSSDK_MEDIACREATION/Installers/61d57a7a82309cd161a854a6f4619e52.cab
member=fil3585cb2ea5db13cc0838f8d06b5c9679
mkdir -p "$DEST"
work="$(mktemp -d "$DEST/.compiler.XXXXXX")"
trap 'rm -r -- "$work"' EXIT
echo "Fetching the Microsoft shader compiler -> $DEST"
curl --fail --location --proto '=https' --proto-redir '=https' --retry 2 --progress-bar -o "$work/sdk.cab" "$url"
if [[ "$(sha256sum < "$work/sdk.cab" | cut -d' ' -f1)" != d951f1eefc051643ed28a0ba8bee804097bb9d6e7ee309d5c1be04f8272c0486 ]]; then
  echo "The Windows SDK cabinet failed the SHA-256 check. Nothing was installed." >&2
  exit 1
fi
cabextract -q -L -F "$member" -d "$work" "$work/sdk.cab"
if [[ "$(tux_compiler_state "$work/$member")" != ok ]]; then
  echo "The shader compiler failed the SHA-256 check. Nothing was installed." >&2
  exit 1
fi
if [[ "$state" == other ]]; then mv -f "$target" "$target.old"; fi
mv -f "$work/$member" "$target"
echo "  ok d3dcompiler_47.dll"
