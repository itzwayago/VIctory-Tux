#!/usr/bin/env bash
# Cross-compile the Windows executable on Linux.
#
# Usage:
#   linux/build.sh release [--xwin|--gnu] [--native] [--dest=/path/to/bin]
#   linux/build.sh diag    [--xwin|--gnu] [--native] [--dest=/path/to/bin]
#
# Defaults:
#   - release build with ThinLTO + target-cpu=x86-64-v3 (portable across AVX2 CPUs)
#   - uses cargo-xwin (x86_64-pc-windows-msvc) if available, otherwise MinGW (x86_64-pc-windows-gnu)

set -euo pipefail
cd "$(dirname "$0")/.."
if [ -d "$HOME/.cargo/bin" ]; then
  export PATH="$HOME/.cargo/bin:$PATH"
fi

PROFILE="release"
TOOLCHAIN="auto"
NATIVE_CPU=0
DEST_DIR=""

for arg in "$@"; do
  case "$arg" in
    release|diag) PROFILE="$arg" ;;
    --xwin) TOOLCHAIN="xwin" ;;
    --gnu) TOOLCHAIN="gnu" ;;
    --native) NATIVE_CPU=1 ;;
    --dest=*) DEST_DIR="${arg#*=}" ;;
    -h|--help)
      sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) echo "Unknown argument: $arg" >&2; exit 1 ;;
  esac
done

bash linux/fetch-tables.sh

if [ "$TOOLCHAIN" = "auto" ]; then
  if cargo xwin --version >/dev/null 2>&1; then
    TOOLCHAIN="xwin"
  else
    TOOLCHAIN="gnu"
  fi
fi

if [ "$PROFILE" = "diag" ]; then
  CARGO_ARGS=(--profile diag --features diagnostics)
  OUT_SUBDIR="diag"
else
  CARGO_ARGS=(--release)
  OUT_SUBDIR="release"
fi

if [ "$NATIVE_CPU" = 1 ]; then
  export RUSTFLAGS="${RUSTFLAGS:-} -C target-cpu=native"
else
  export RUSTFLAGS="${RUSTFLAGS:-} -C target-cpu=x86-64-v3"
fi

if [ "$TOOLCHAIN" = "xwin" ]; then
  TARGET="x86_64-pc-windows-msvc"
  rustup target add "$TARGET" >/dev/null 2>&1 || true
  cargo xwin build --locked "${CARGO_ARGS[@]}" -p victory --target "$TARGET"
else
  TARGET="x86_64-pc-windows-gnu"
  rustup target add "$TARGET" >/dev/null 2>&1 || true
  command -v x86_64-w64-mingw32-gcc >/dev/null || {
    echo "Error: neither cargo-xwin nor x86_64-w64-mingw32-gcc found." >&2
    exit 1
  }
  cargo build --locked "${CARGO_ARGS[@]}" -p victory --target "$TARGET" \
    --config "target.$TARGET.linker=\"x86_64-w64-mingw32-gcc\""
fi

BUILT="${CARGO_TARGET_DIR:-target}/$TARGET/$OUT_SUBDIR/victory.exe"
echo "built: $BUILT"

if [ -n "$DEST_DIR" ]; then
  mkdir -p "$DEST_DIR"
  cp -f "$BUILT" "$DEST_DIR/victory.exe"
  echo "installed: $DEST_DIR/victory.exe"
fi
