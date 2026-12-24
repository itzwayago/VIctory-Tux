#!/usr/bin/env bash
# Проверяем уже отслеживаемый файл из текущего коммита, без обращения к старому репозиторию.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=crates/victory-formats/src/bcpack-tables.bin
SHA=1f1d4760419202bb5672f0c428ce51e456b5d08fbaec8f371d043fd94e01c36b
if [[ ! -f "$OUT" ]]; then
  echo "В исходниках отсутствует $OUT. Проверьте полноту копии репозитория." >&2
  exit 1
fi
if [[ "$(sha256sum < "$OUT" | cut -d' ' -f1)" != "$SHA" ]]; then
  echo "Не совпала контрольная сумма $OUT. Файл оставлен без изменений." >&2
  exit 1
fi
echo "BCPack: SHA-256 совпадает."
