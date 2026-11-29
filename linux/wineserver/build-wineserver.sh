#!/usr/bin/env bash
# build-wineserver.sh: builds a wineserver with red-black tree mapped-view indexing
# (linux/wineserver/index-views-by-address.patch.txt) from matching Wine sources
# and installs it to DEST/wineserver (default: runtime/bin/wineserver).
#
# Without this patch, tens of thousands of virtual view mappings force linear
# scans inside stock wineserver. Because wineserver protocol must match the Wine
# or Proton build in use, either build against Fedora's matching SRPM (default
# when WINE_SRC is unset) or pass WINE_SRC=/path/to/prepared/proton-or-wine/source.
set -euo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$HERE/../.." && pwd -P)"
PATCH="$HERE/index-views-by-address.patch.txt"

if [ -n "${DEST:-}" ]; then
  :
elif [ -d "$REPO_ROOT/../mutant-runtime/bin" ]; then
  DEST="$REPO_ROOT/../mutant-runtime/bin"
elif [ -d "$REPO_ROOT/runtime/bin" ]; then
  DEST="$REPO_ROOT/runtime/bin"
else
  DEST="$HOME/.local/share/victory-tux/wineserver"
fi
WORK="${WORK:-$HOME/.cache/victory-tux/wine-src}"
JOBS="${JOBS:-$(nproc)}"

if [ -z "${WINE_SRC:-}" ]; then
  command -v rpm >/dev/null 2>&1 && command -v rpmbuild >/dev/null 2>&1 || {
    echo "Set WINE_SRC=/path/to/prepared/wine-source matching your Proton/Wine build." >&2
    exit 1
  }
  SRPM="$(rpm -q --qf '%{SOURCERPM}\n' wine-core 2>/dev/null | head -n1 || true)"
  [[ "$SRPM" == *.src.rpm ]] || {
    echo "wine-core is not installed, or pass WINE_SRC explicitly for Proton/GE." >&2
    exit 1
  }
  mkdir -p "$WORK"
  if [ ! -f "$WORK/$SRPM" ]; then
    echo "Downloading $SRPM..."
    (cd "$WORK" && dnf download --source "${SRPM%.src.rpm}")
  fi
  TOP="$WORK/rpmbuild"
  rpm -i --define "_topdir $TOP" "$WORK/$SRPM"
  echo "Preparing source (rpmbuild -bp)..."
  rpmbuild -bp --nodeps --define "_topdir $TOP" "$TOP/SPECS/wine.spec" >"$WORK/prep.log" 2>&1 || {
    echo "rpmbuild -bp failed, see $WORK/prep.log" >&2
    exit 1
  }
  WINE_SRC="$(find "$TOP/BUILD" -maxdepth 3 -name configure -path '*wine-*' -printf '%h\n' | head -n1)"
fi

[ -f "$WINE_SRC/server/mapping.c" ] || {
  echo "Wine source tree not found at: $WINE_SRC" >&2
  exit 1
}
cd "$WINE_SRC"

if patch -p1 -R --dry-run -s <"$PATCH" >/dev/null 2>&1; then
  echo "Patch already applied in $WINE_SRC"
else
  patch -p1 <"$PATCH"
fi

if [ ! -f Makefile ]; then
  echo "Configuring server-only build..."
  ./configure --enable-win64 --without-x --without-freetype --disable-tests --without-mingw >configure.log 2>&1 || {
    echo "configure failed, see $WINE_SRC/configure.log" >&2
    exit 1
  }
fi

make -j"$JOBS" server/wineserver nls >make.log 2>&1 || make -j"$JOBS" server/wineserver >>make.log 2>&1 || {
  echo "Build failed, see $WINE_SRC/make.log" >&2
  exit 1
}

mkdir -p "$DEST"
install -m 755 server/wineserver "$DEST/wineserver.new"
mv -f "$DEST/wineserver.new" "$DEST/wineserver"
echo "Installed patched wineserver to: $DEST/wineserver"
echo "Verify active server while running with: readlink /proc/\$(pgrep -x wineserver)/exe"
