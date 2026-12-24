#!/usr/bin/env bash
# Xuất cây mã nguồn cho repo public: đúng nội dung HEAD, bỏ các mục export-ignore trong .gitattributes,
# rồi dừng lại nếu còn sót đường dẫn / email cá nhân. Dùng: packaging/export_public.sh <thư mục đích>
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
dst="$1"
mkdir -p "$dst"
find "$dst" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
git archive HEAD | tar -x -C "$dst"
name="$(git config user.name || true)"
if grep -rnIE "/home/$USER|$HOME|${name:-/home/$USER}|Storage_[0-9]|[A-Za-z0-9._%+-]+@(gmail|outlook|hust|sis)\." "$dst" --exclude-dir=.git; then
  echo "✗ Còn thông tin cá nhân ở trên — sửa rồi xuất lại." >&2
  exit 1
fi
echo "✓ Đã xuất $(find "$dst" -type f -not -path '*/.git/*' | wc -l) file vào $dst"
