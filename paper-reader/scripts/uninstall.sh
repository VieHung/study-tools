#!/usr/bin/env bash
# Gỡ app, icon và shortcut. Giữ nguyên dữ liệu (thư viện PDF, ghi chú) ở ~/.local/share/paper-reader.
set -uo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
uv tool uninstall paper-reader 2>/dev/null || true
rm -f "$DATA/applications/paper-reader.desktop"
find "$DATA/icons/hicolor" -name 'paper-reader.*' -delete 2>/dev/null
update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$DATA/icons/hicolor" >/dev/null 2>&1 || true
echo "Đã gỡ Paper Reader. Dữ liệu vẫn còn ở $DATA/paper-reader (xóa tay nếu muốn)."
