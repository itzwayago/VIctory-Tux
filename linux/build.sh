#!/usr/bin/env bash
# Cross-compile the Windows executable on Linux.
#
# Usage:
#   linux/build.sh release [--engine=tux|classic|all] [--xwin|--gnu] [--native] [--dest=/path/to/bin]
#   linux/build.sh diag    [--xwin|--gnu] [--native] [--dest=/path/to/bin]
#
# Defaults:
#   - release build with ThinLTO + target-cpu=x86-64-v3 (portable across AVX2 CPUs)
#   - builds the Tux engine (engine/, victory-tux.exe) and the classic runtime (victory.exe)
#   - the Tux engine needs cargo-xwin and clang-cl. MinGW builds only the classic runtime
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
ENGINE=""

for arg in "$@"; do
  case "$arg" in
    release|diag) PROFILE="$arg" ;;
    --engine=tux|--engine=classic|--engine=all) ENGINE="${arg#*=}" ;;
    --xwin) TOOLCHAIN="xwin" ;;
    --gnu) TOOLCHAIN="gnu" ;;
    --native) NATIVE_CPU=1 ;;
    --dest=*) DEST_DIR="${arg#*=}" ;;
    -h|--help)
      sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *) echo "Unknown argument: $arg" >&2; exit 1 ;;
  esac
done

if [ "$TOOLCHAIN" = "auto" ]; then
  if cargo xwin --version >/dev/null 2>&1; then
    TOOLCHAIN="xwin"
  else
    TOOLCHAIN="gnu"
  fi
fi

# Without a choice, build everything this toolchain can. diag exists only for the classic runtime.
if [ -z "$ENGINE" ]; then
  if [ "$TOOLCHAIN" = xwin ] && [ "$PROFILE" = release ]; then ENGINE=all; else ENGINE=classic; fi
fi
if [ "$ENGINE" != classic ] && { [ "$TOOLCHAIN" != xwin ] || [ "$PROFILE" != release ]; }; then
  echo "Error: the Tux engine builds only with cargo-xwin and the release profile." >&2
  exit 1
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

install_exe() {
  echo "built: $1"
  if [ -n "$DEST_DIR" ]; then
    mkdir -p "$DEST_DIR"
    cp -f "$1" "$DEST_DIR/"
    echo "installed: $DEST_DIR/${1##*/}"
  fi
}

if [ "$ENGINE" != classic ]; then
  TARGET="x86_64-pc-windows-msvc"
  # A folder of its own, or both workspaces would rebuild each other's dependencies.
  TUX_TARGET="${CARGO_TARGET_DIR:+$CARGO_TARGET_DIR/engine}"
  TUX_TARGET="${TUX_TARGET:-$PWD/engine/target}"
  (
    cd engine
    rustup target add "$TARGET" >/dev/null 2>&1 || true
    CARGO_TARGET_DIR="$TUX_TARGET" cargo xwin build --locked --release -p larp --target "$TARGET"
  )
  install_exe "$TUX_TARGET/$TARGET/release/victory-tux.exe"
  [ "$ENGINE" = all ] || exit 0
fi

bash linux/fetch-tables.sh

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

install_exe "${CARGO_TARGET_DIR:-target}/$TARGET/$OUT_SUBDIR/victory.exe"
