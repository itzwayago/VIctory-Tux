#!/usr/bin/env bash
# Verify the tracked tables without contacting a retired upstream.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=crates/victory-formats/src/bcpack-tables.bin
SHA=1f1d4760419202bb5672f0c428ce51e456b5d08fbaec8f371d043fd94e01c36b
if [[ ! -f "$OUT" ]]; then
  echo "Missing $OUT. Check that the source tree is complete." >&2
  exit 1
fi
if [[ "$(sha256sum < "$OUT" | cut -d' ' -f1)" != "$SHA" ]]; then
  echo "Checksum mismatch for $OUT. The original file is unchanged." >&2
  exit 1
fi
echo "BCPack tables passed the SHA-256 check."
