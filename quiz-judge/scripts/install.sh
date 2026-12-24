#!/usr/bin/env bash
# Cài Quiz Judge như app độc lập (uv tool: lệnh `qj` + app `quiz-judge`), icon, shortcut,
# skill cho Claude Code (~/.claude/skills/qj-*), và các đề mẫu nếu thư viện chưa có.
# Chạy lại để cập nhật sau khi sửa code. Thư viện đề và lịch sử làm bài không bị đụng tới.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APPS="$DATA/applications"
ICONS="$DATA/icons/hicolor"
SKILLS="$HOME/.claude/skills"

echo "→ Cài gói (uv tool install)…"
uv tool install --quiet --reinstall --python 3.12 "$HERE"
BIN_DIR="$(uv tool dir --bin)"
BIN="$BIN_DIR/quiz-judge"
TOOL_PY="$(uv tool dir)/quiz-judge/bin/python"
[ -x "$BIN" ] && [ -x "$BIN_DIR/qj" ] || { echo "Không thấy $BIN hoặc qj"; exit 1; }

echo "→ Cài icon…"
SVG="$HERE/src/quiz_judge/assets/icon.svg"
mkdir -p "$ICONS/scalable/apps"
cp "$SVG" "$ICONS/scalable/apps/quiz-judge.svg"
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
    img.save(str(d / "quiz-judge.png"))
PY

echo "→ Tạo shortcut…"
mkdir -p "$APPS"
rm -f "$APPS/quiz-judge.desktop"
cat > "$APPS/quiz-judge.desktop" <<DESK
[Desktop Entry]
Type=Application
Version=1.0
Name=Quiz Judge
GenericName=Luyện đề trắc nghiệm, chấm điểm tự động
Comment=Luyện đề trắc nghiệm / điền số / điền ngắn / ghép cặp, chấm ngay; Claude soạn đề từ PDF, giải thích, kiểm tra đáp án
Keywords=quiz;trắc nghiệm;trac nghiem;chấm điểm;cham diem;đề thi;de thi;ôn thi;on thi;moodle;gift;
Exec=$BIN %U
TryExec=$BIN
Icon=quiz-judge
Terminal=false
StartupNotify=true
StartupWMClass=quiz-judge
Categories=Education;
DESK
chmod +x "$APPS/quiz-judge.desktop"
update-desktop-database "$APPS" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$ICONS" >/dev/null 2>&1 || true
touch "$ICONS"

echo "→ Cài skill cho Claude Code (chép vào $SKILLS)…"
mkdir -p "$SKILLS"
for d in "$HERE"/skills/*/; do
  name="$(basename "$d")"
  target="$SKILLS/$name"
  if [ -e "$target" ] && [ ! -f "$target/.quiz-judge" ]; then
    echo "  ⚠ $target đã tồn tại và không phải skill của Quiz Judge — bỏ qua"
    continue
  fi
  rm -rf "$target"
  cp -r "${d%/}" "$target"
  touch "$target/.quiz-judge"
done

echo "→ Đề mẫu…"
QJ="$BIN_DIR/qj" "$HERE/scripts/seed.sh"

echo "✓ Xong. Mở bằng cách gõ “Quiz Judge” (hoặc “trắc nghiệm”, “ôn thi”) trong Activities, hoặc chạy: quiz-judge"
echo "  Lệnh dòng lệnh: qj --help   ·   thư viện đề: $("$BIN_DIR/qj" path)"
