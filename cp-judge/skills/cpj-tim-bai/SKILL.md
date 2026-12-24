---
name: cpj-tim-bai
description: Tìm bài tập có sẵn trên VNOJ / Codeforces / AtCoder theo chủ đề (vd "nhánh cận", "QHĐ bitmask", "segment tree") rồi clone bài người dùng chọn vào CP Judge bằng `cpj clone`. Dùng khi người dùng muốn "tìm bài", "bài luyện về…", "clone bài".
---

# Tìm và clone bài có sẵn

1. Hiểu chủ đề và mức độ. Xem `cpj list --json` (bài đã có) để không đề xuất trùng.
2. Dùng WebSearch, ưu tiên `oj.vnoi.info` (VNOJ, có bộ "Educational …"), rồi `codeforces.com`
   (problemset theo tag), `atcoder.jp` (ABC/EDPC). Mở trang (WebFetch) để chắc bài đúng chủ đề.
3. Đưa ra **3–6 bài**: tên, link, độ khó ước lượng, vì sao hợp chủ đề. **Dừng và đợi người dùng chọn.**
4. Với mỗi bài được chọn: `cpj clone <url> --json`.
   - Bị chặn (Codeforces/Cloudflare, mã thoát 2): dùng WebFetch đọc đề, tạo bài dán tay
     `cpj new <slug> --pasted --title "<tên>"`, ghi đề vào `<dir>/statement.md` (Markdown, `$...$`),
     input/output mẫu **chép nguyên văn từ đề** vào `tests/sample-01.in/.out`, cập nhật `url`,
     `time_limit_ms`, `memory_mb` trong `problem.toml`.
5. Báo lại slug các bài đã clone. Gợi ý: muốn thêm test thì dùng skill `cpj-sinh-test`.
