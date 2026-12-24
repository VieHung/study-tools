#!/usr/bin/env bash
# Gỡ app, icon, shortcut và symlink skill. Giữ nguyên thư viện bài và dữ liệu.
set -uo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
uv tool uninstall cp-judge 2>/dev/null || true
rm -f "$DATA/applications/cp-judge.desktop"
find "$DATA/icons/hicolor" -name 'cp-judge.*' -delete 2>/dev/null
update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$DATA/icons/hicolor" >/dev/null 2>&1 || true
for d in "$HERE"/skills/*/; do
  t="$HOME/.claude/skills/$(basename "$d")"
  [ -L "$t" ] && rm -f "$t"
done
echo "Đã gỡ CP Judge. Thư viện bài và $DATA/cp-judge vẫn còn."
