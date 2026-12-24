#!/usr/bin/env bash
# Thêm các đề mẫu (seed/*) vào thư viện nếu chưa có. Dùng: QJ=<lệnh qj> scripts/seed.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
QJ="${QJ:-qj}"
for d in "$HERE"/seed/*/; do
  slug="$(basename "$d")"
  if "$QJ" show "$slug" >/dev/null 2>&1; then
    echo "  = $slug (đã có)"
  else
    "$QJ" new "$slug" --from "$d" >/dev/null && echo "  + $slug"
  fi
done
