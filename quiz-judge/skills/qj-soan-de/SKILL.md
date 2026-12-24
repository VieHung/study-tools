---
name: qj-soan-de
description: Chuyển một đề thi / quiz / ngân hàng câu hỏi (PDF, ảnh chụp, file text) thành đề luyện tập có chấm tự động trong Quiz Judge — trắc nghiệm một/nhiều đáp án, điền số, điền ngắn, ghép cặp. Dùng khi người dùng muốn "soạn đề từ file", "nhập đề", "chuyển đề này vào Quiz Judge", "làm quiz từ PDF".
---

# Soạn đề Quiz Judge từ tài liệu gốc

Đề nằm trong thư viện (`qj path`), mỗi đề một thư mục có `quiz.toml`. **Đọc `qj format` trước khi soạn** —
đó là đặc tả đầy đủ 5 dạng câu, kèm ví dụ. Tài liệu gốc là file người dùng chọn
trong app (hoặc nêu đường dẫn).

> Quyền trong app: mỗi lệnh Bash chỉ một lệnh đơn `qj …` / `mkdir …` / `ls …` (không `;`, `&&`, `|`, `for`, `cd`, biến
> shell — lệnh ghép bị từ chối). Thư mục làm việc là thư viện đề; dùng đường dẫn tuyệt đối khi cần.

## Quy trình

1. **Xem tài liệu.** `qj pdf info "<file>"` để biết số trang. PDF có lớp chữ: `qj pdf text "<file>" -f A -l B`.
   (Không gọi thẳng pdftotext/pdftoppm — chỉ dùng `qj pdf`.)
   PDF scan / ảnh chụp màn hình (text ra rỗng) hoặc cần nhìn ô đã tích: đọc trực tiếp bằng Read
   (tham số `pages`, ≤ 20 trang/lần). Kiểm tra `qj list --json` xem đề này đã có chưa.
   Tài liệu dài (> ~60 câu hoặc gồm nhiều quiz/chương): chia thành nhiều đề theo quiz/chương; nếu quá
   nhiều (> ~150 câu) thì hỏi người dùng muốn lấy phần nào trước.
2. **Nhận dạng dạng câu** (theo nền tảng gốc):
   - edX/daotao.ai "Multiple Choice", Moodle chọn 1, MS Forms radio → `single` (Đúng/Sai cũng là `single`).
   - "Checkboxes", "Chọn tất cả đáp án đúng", "(chọn nhiều)" → `multiple`.
   - "Numerical Input", "Chỉ viết đáp án là số", kết quả tính toán có đơn vị → `numeric` (+ `unit`).
   - "Text Input", "Answer: ____", "viết dưới dạng (p,q)" → `short` (đặt `ignore_spaces`/regex hợp lý).
   - "Dropdown" nhiều ô, "Ghép cặp", "Drag and Drop" → `matching`.
   - Tự luận, vẽ hình, viết code dài → **bỏ qua** (ghi số câu bỏ qua trong báo cáo), trừ khi tách được
     thành câu hỏi con có đáp án xác định.
   Giữ nguyên nội dung đề (sửa lỗi chính tả rõ ràng, công thức viết lại bằng LaTeX `$...$`). Câu trắc nghiệm
   gốc là bài tính toán (vd dung lượng Shannon) vẫn để `single` như đề gốc.
3. **Đáp án — trung thực về nguồn:**
   - `key_by = "doc"` CHỈ khi tài liệu thể hiện rõ: "The correct answer is…", ô được tích/đánh x, dòng
     "Đáp án"/"Gợi ý", hoặc ảnh chụp có lựa chọn đã chọn kèm "đạt 1/1 điểm"/dấu ✓ xanh.
     Lựa chọn của sinh viên kèm "results hidden"/"Sẽ được xem xét"/"0/1 điểm" **không** phải đáp án.
   - Còn lại: tự giải, `key_by = "claude"`, **bắt buộc** có `explanation` ngắn (vì sao đúng).
   - Mọi con số: tính bằng `qj calc "<biểu thức>"`, không tính nhẩm. Đặt `tol`/`tol_rel` theo độ chính xác
     đề yêu cầu.
   - Không chắc chắn (thiếu dữ kiện, phụ thuộc slide của giảng viên): vẫn chọn đáp án hợp lý nhất, ghi
     rõ mức độ chắc chắn trong `explanation`, và sau khi tạo đề chạy `qj flag <slug> <id> --note "…"`.
4. **Ảnh minh hoạ** (câu phụ thuộc hình/bảng/sơ đồ): render trang để tìm vùng cần cắt
   `qj pdf render "<file>" --page N --dpi 60 --out <nháp>/_tmp/pN.png` rồi Read ảnh đó; cắt ở độ phân giải 150:
   `qj pdf render "<file>" --page N --dpi 150 --crop X,Y,W,H --out <nháp>/images/<id>.png`
   (toạ độ theo pixel ở 150 dpi = toạ độ ở 60 dpi × 2.5; `--out` phải là .png nằm trong thư viện, dùng đường dẫn
   tuyệt đối). Read lại ảnh đã cắt để chắc chắn đúng vùng.
   Ảnh tạm để trong `_tmp/` — `qj new` chỉ chép thư mục `images/` vào thư viện.
   Trong đề: `![Hình câu 3](images/<id>.png)`. Bảng số liệu thì gõ lại thành bảng Markdown thay vì ảnh.
5. **Viết bản nháp** `<thư viện>/.drafts/<slug>/quiz.toml` (thư viện = thư mục làm việc khi chạy từ app).
   - slug: ASCII, chữ thường, gạch ngang, dạng `<môn>-<loại>-<kì>` (vd `mmt-quiz01-20252`, `attt-thithu-20252`).
   - `title` tiếng Việt đầy đủ, `subject` = tên môn như tên file gốc, `source` = tên file gốc (+ trang),
     `tags` (loại đề, kì, chương), `time_limit_min` hợp lý (~1–1.5 phút/câu trắc nghiệm).
   - id câu `c1`, `c2`… theo thứ tự đề gốc (câu con: `c3a`, `c3b`).
6. **Kiểm tra:** `qj validate <thư viện>/.drafts/<slug>` → sửa đến khi hợp lệ. Chấm thử vài câu khó:
   `qj check <thư mục nháp> <id> "<đáp án>"` (đặc biệt câu `numeric` — thử cả cách viết khác như `0,5`, có đơn
   vị — và câu `short` — thử các cách viết tương đương mà người làm có thể gõ).
7. **Tạo đề:** `qj new <slug> --from <thư viện>/.drafts/<slug> --json` (đề đã có thì hỏi người dùng trước khi
   dùng `--force`). Rồi gắn cờ các câu không chắc (`qj flag`).
8. **Báo lại** ngắn gọn: slug, số câu theo từng dạng, số đáp án từ tài liệu / Claude giải, câu bị bỏ qua (và lý
   do), câu đã gắn cờ. Nhắc người dùng xác nhận đáp án trong app (nút ✓ ở trang xem lại) — bạn không được tự
   xác nhận.
