---
name: cpj-ly-thuyet
description: Viết phần lý thuyết (theory.md) cho một bài trong CP Judge — ý tưởng, độ phức tạp, lỗi hay gặp, liên hệ slide môn học, lời giải ẩn. Dùng khi người dùng muốn "lý thuyết", "giải thích bài", "hướng dẫn", "editorial" cho bài đang làm.
---

# Viết lý thuyết cho bài

1. `cpj show <slug> --json` → `dir`. Đọc `<dir>/statement.md`, và `<dir>/gen/sol.cpp` nếu có.
2. Nếu cạnh thư viện bài (`cpj show` → `dir`, lùi 2 cấp) có `slides/TOM_TAT_SLIDE.md` thì đọc để biết bài thuộc
   tuần/chương nào của môn và những lỗi slide đã ghi nhận (mục "Lỗi trong slide"). Không có thì bỏ qua.
3. Ghi `<dir>/theory.md` bằng tiếng Việt, giữ thuật ngữ tiếng Anh (chú thích tiếng Việt lần đầu),
   công thức `$...$`, các mục:
   - `## Ý tưởng` — từ quan sát chính tới thuật toán; gợi mở, không nhảy thẳng vào code.
   - `## Độ phức tạp` — thời gian, bộ nhớ, so với ràng buộc của đề.
   - `## Lỗi hay gặp` — tràn số, quên hoàn tác (undo) khi quay lui, cận sai, chỉ số 0/1…
   - `## Liên hệ slide` — tuần/chương, khác biệt (nếu có) so với cách slide trình bày. Không có slide thì bỏ mục này.
   - `## Lời giải đầy đủ` — đặt trong `<details><summary>Xem lời giải</summary> … </details>` để người
     dùng tự thử trước.
4. Không sửa file nào khác. Báo lại một dòng: đã ghi `theory.md`.
