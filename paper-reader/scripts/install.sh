#!/usr/bin/env bash
# Cài Paper Reader như một app độc lập (uv tool) + icon + shortcut trong menu ứng dụng.
# Chạy lại để cập nhật sau khi sửa code. Dữ liệu (~/.local/share/paper-reader) không bị đụng tới.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APPS="$DATA/applications"
ICONS="$DATA/icons/hicolor"

echo "→ Cài gói (uv tool install)…"
uv tool install --quiet --reinstall --python 3.12 "$HERE"
BIN="$(uv tool dir --bin)/paper-reader"
TOOL_PY="$(uv tool dir)/paper-reader/bin/python"
[ -x "$BIN" ] || { echo "Không thấy $BIN"; exit 1; }

echo "→ Cài icon…"
SVG="$HERE/src/paper_reader/assets/icon.svg"
mkdir -p "$ICONS/scalable/apps"
cp "$SVG" "$ICONS/scalable/apps/paper-reader.svg"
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
    img.save(str(d / "paper-reader.png"))
PY

echo "→ Tạo shortcut…"
mkdir -p "$APPS"
rm -f "$APPS/paper-reader.desktop"
cat > "$APPS/paper-reader.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Paper Reader
GenericName=Trình đọc bài báo khoa học
Comment=Đọc paper IT/AI: highlight, ghi chú, tải bài arXiv/DOI, dịch, tra thuật ngữ, hỏi Claude
Keywords=paper;pdf;reader;research;arxiv;doi;scholar;bai bao;bài báo;đọc báo;doc bao;nghiên cứu;dịch;thuật ngữ;ghi chú;highlight;
Exec=$BIN %F
TryExec=$BIN
Icon=paper-reader
Terminal=false
StartupNotify=true
StartupWMClass=paper-reader
Categories=Office;Viewer;
MimeType=application/pdf;
EOF
chmod +x "$APPS/paper-reader.desktop"

update-desktop-database "$APPS" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$ICONS" >/dev/null 2>&1 || true
touch "$ICONS"

echo "✓ Xong. Mở bằng cách gõ “Paper Reader” (hoặc “paper”, “đọc báo”) trong Activities,"
echo "  hoặc chạy lệnh: paper-reader"
