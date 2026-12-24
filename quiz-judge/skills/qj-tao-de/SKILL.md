---
name: qj-tao-de
description: Soạn một đề luyện tập MỚI trong Quiz Judge theo chủ đề/môn, hoặc "đề tương tự" một đề có sẵn — trộn các dạng một đáp án, nhiều đáp án, điền số, điền ngắn, ghép cặp, có đáp án + giải thích. Dùng khi người dùng muốn "tạo đề", "ra đề luyện", "đề tương tự", "thêm câu hỏi về <chủ đề>", "luyện câu hay sai".
---

# Soạn đề luyện tập mới cho Quiz Judge

Đọc `qj format` trước (đặc tả + ví dụ 5 dạng câu).

> Quyền trong app: mỗi lệnh Bash chỉ một lệnh đơn `qj …` / `mkdir …` / `ls …` (không `;`, `&&`, `|`, `for`, `cd`, biến
> shell — lệnh ghép bị từ chối). Thư mục làm việc là thư viện đề; dùng đường dẫn tuyệt đối khi cần.

## Quy trình

1. **Làm rõ yêu cầu** nếu người dùng chưa nói: môn/chủ đề (chương), số câu (mặc định 10), tỉ lệ dạng câu,
   độ khó. Mặc định cho 10 câu: 4 `single`, 2 `multiple`, 2 `numeric`, 1 `short`, 1 `matching` (môn không có
   tính toán thì thay `numeric` bằng `single`/`short`).
   - "Đề tương tự <slug>": `qj show <slug> --keys --json` và đọc `quiz.toml` của đề đó; giữ chủ đề và tỉ lệ
     dạng câu nhưng **đổi tình huống/số liệu/cách hỏi** (không chỉ đổi tên hay số).
   - "Luyện câu hay sai": `qj stats <slug> --json` → `per_question`; tạo biến thể các câu có tỉ lệ đúng thấp.
2. **Bám tài liệu môn học:** tìm trong thư mục đề thi gốc (vd `qj pdf text` các file cùng môn) để câu hỏi
   đúng phạm vi và thuật ngữ giảng viên dùng; ghi vào `source` (vd `"Claude soạn — dựa trên OS - quiz thầy Hải.pdf"`).
3. **Soạn bản nháp** `<thư viện>/.drafts/<slug>/quiz.toml` (thư viện = thư mục làm việc khi chạy từ app):
   - slug `<môn>-luyen-<chủ-đề>` (ASCII, chữ thường, gạch ngang), `tags` có `"claude"`.
   - Mọi câu `key_by = "claude"` và có `explanation`.
   - Phương án nhiễu hợp lý (lỗi hiểu nhầm phổ biến), không có "tất cả đều đúng" lười biếng; độ dài các
     phương án tương đương nhau; vị trí đáp án đúng đa dạng.
   - `numeric`: số liệu cụ thể, đáp án tính bằng `qj calc`, `tol`/`tol_rel` hợp lý; có thể thêm đáp án
     `fraction = 0.5` cho lỗi đơn vị hay gặp kèm `feedback`.
   - `short`: đáp án ngắn, duy nhất; liệt kê các cách viết tương đương trong `answers`.
   - `matching`: 3–6 cặp + 0–2 `distractors`.
4. **Kiểm tra:** `qj validate <thư mục nháp>`; với mỗi câu `numeric`/`short`, `qj check` cả đáp án chuẩn lẫn một
   cách viết khác hợp lệ (phải ra Đúng) và một đáp án sai (phải ra Sai).
5. **Tạo đề:** `qj new <slug> --from <thư mục nháp> --json`.
6. **Báo lại:** slug, số câu theo dạng, chủ đề bao phủ. Không tiết lộ đáp án trong chat (người dùng sẽ làm bài).
