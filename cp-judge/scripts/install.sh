#!/usr/bin/env bash
# Cài CP Judge như app độc lập (uv tool: lệnh `cpj` + app `cp-judge`), icon, shortcut,
# skill cho Claude Code (~/.claude/skills/cpj-*), và các bài mẫu nếu thư viện chưa có.
# Chạy lại để cập nhật sau khi sửa code. Thư viện bài và dữ liệu không bị đụng tới.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APPS="$DATA/applications"
ICONS="$DATA/icons/hicolor"
SKILLS="$HOME/.claude/skills"

echo "→ Cài gói (uv tool install)…"
uv tool install --quiet --reinstall --python 3.12 "$HERE"
BIN_DIR="$(uv tool dir --bin)"
BIN="$BIN_DIR/cp-judge"
TOOL_PY="$(uv tool dir)/cp-judge/bin/python"
[ -x "$BIN" ] && [ -x "$BIN_DIR/cpj" ] || { echo "Không thấy $BIN hoặc cpj"; exit 1; }

echo "→ Cài icon…"
SVG="$HERE/src/cp_judge/assets/icon.svg"
mkdir -p "$ICONS/scalable/apps"
cp "$SVG" "$ICONS/scalable/apps/cp-judge.svg"
QT_QPA_PLATFORM=offscreen "$TOOL_PY" - "$SVG" "$ICONS" <<'PY'
import sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
app = QGuiApplication([])
svg, root = sys.argv[1], Path(sys.argv[2])
r = QSvgRenderer(svg)
for s in (16, 24, 32, 48, 64, 128, 256, 512):
    img = QImage(s, s, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); r.render(p); p.end()
    d = root / f"{s}x{s}" / "apps"
    d.mkdir(parents=True, exist_ok=True)
    img.save(str(d / "cp-judge.png"))
PY

echo "→ Tạo shortcut…"
mkdir -p "$APPS"
rm -f "$APPS/cp-judge.desktop"
cat > "$APPS/cp-judge.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=CP Judge
GenericName=Chấm bài lập trình thi đấu
Comment=Chấm bài trên máy kiểu VNOJ, tự chấm khi lưu file; Claude soạn bài, sinh test, viết lý thuyết
Keywords=judge;chấm bài;cham bai;cp;vnoi;vnoj;codeforces;atcoder;thuật toán;thuat toan;ttud;test;
Exec=$BIN %U
TryExec=$BIN
Icon=cp-judge
Terminal=false
StartupNotify=true
StartupWMClass=cp-judge
Categories=Development;Education;
EOF
chmod +x "$APPS/cp-judge.desktop"
update-desktop-database "$APPS" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$ICONS" >/dev/null 2>&1 || true
touch "$ICONS"

echo "→ Cài skill cho Claude Code…"
mkdir -p "$SKILLS"
for d in "$HERE"/skills/*/; do
  name="$(basename "$d")"
  target="$SKILLS/$name"
  if [ -L "$target" ]; then
    ln -sfn "${d%/}" "$target"
  elif [ -e "$target" ]; then
    echo "  ⚠ $target đã tồn tại và không phải symlink của CP Judge — bỏ qua"
  else
    ln -s "${d%/}" "$target"
  fi
done

echo "→ Bài mẫu…"
CPJ="$BIN_DIR/cpj" "$HERE/scripts/seed.sh"

echo "✓ Xong. Mở bằng cách gõ “CP Judge” (hoặc “chấm bài”, “vnoi”) trong Activities, hoặc chạy: cp-judge"
echo "  Lệnh dòng lệnh: cpj --help"
