#!/usr/bin/env bash
# Tạo các bài mẫu (CBUS, TSP) trong thư viện: new → verify (200 vòng) → gentest.
# Bỏ qua bài đã có. Dùng CPJ_HOME để chọn thư viện khác. CPJ="lệnh cpj" để ghi đè.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CPJ="${CPJ:-cpj}"
for d in "$HERE"/seed/*/; do
  slug="$(basename "$d")"
  if $CPJ show "$slug" >/dev/null 2>&1; then
    echo "• $slug đã có, bỏ qua"
    continue
  fi
  echo "• Tạo $slug…"
  $CPJ new "$slug" --from "$d"
  $CPJ verify "$slug" --rounds 200
  $CPJ gentest "$slug" --spec "$d/gentest.toml"
done
