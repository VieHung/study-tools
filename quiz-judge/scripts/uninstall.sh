#!/usr/bin/env bash
# Gỡ Quiz Judge (gói, icon, shortcut, skill). Thư viện đề và lịch sử làm bài được giữ nguyên.
set -euo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
uv tool uninstall quiz-judge 2>/dev/null || true
rm -f "$DATA/applications/quiz-judge.desktop"
find "$DATA/icons/hicolor" -name 'quiz-judge.*' -delete 2>/dev/null || true
for d in "$HOME"/.claude/skills/qj-*/; do
  if [ -f "$d/.quiz-judge" ]; then rm -rf "$d"; fi
done
update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
echo "✓ Đã gỡ. Thư viện đề vẫn ở chỗ cũ."
