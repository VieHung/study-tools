---
name: qj-giai-thich
description: Viết lời giải thích (explanation) cho các câu trong một đề Quiz Judge, giải thích vì sao người dùng làm sai một câu, hoặc soạn tờ ôn tập vào ghi chú của đề (notes.md). Dùng khi người dùng muốn "giải thích đáp án", "vì sao tôi sai câu này", "viết lời giải cho đề", "tờ ôn tập", "tóm tắt để ôn".
---

# Giải thích đáp án cho đề Quiz Judge

Đọc `qj format` nếu chưa nắm định dạng. `qj show <slug> --keys --json` cho đường dẫn `quiz.toml`, đáp án và
nguồn đáp án từng câu (`user` = người dùng đã xác nhận, `doc` = từ tài liệu, `claude` = Claude giải).

> Quyền trong app: mỗi lệnh Bash chỉ một lệnh đơn `qj …` / `mkdir …` / `ls …` (không `;`, `&&`, `|`, `for`, `cd`, biến
> shell — lệnh ghép bị từ chối). Thư mục làm việc là thư viện đề; dùng đường dẫn tuyệt đối khi cần.

## Viết `explanation` cho cả đề (hoặc các câu được chỉ định)

1. Đọc `quiz.toml`. Mặc định chỉ làm các câu **chưa có** `explanation` (hoặc quá sơ sài); người dùng chỉ định
   id thì làm đúng các câu đó.
2. Với mỗi câu, viết `explanation` (Markdown, tiếng Việt, giữ thuật ngữ tiếng Anh):
   - 1–3 câu nêu **vì sao đáp án đúng** (định nghĩa/kiến thức cốt lõi);
   - trắc nghiệm: một dòng cho mỗi phương án nhiễu hay gây nhầm (vì sao sai);
   - bài tính: các bước + công thức `$...$`, mọi con số lấy từ `qj calc`;
   - ghép cặp: lý do của từng cặp dễ nhầm.
   Ngắn gọn, đủ để ôn thi — không viết lại cả giáo trình.
3. **Không sửa phần đề / đáp án** trong lượt này (chỉ trường `explanation`, và `feedback` của phương án nếu hữu ích).
   Nếu khi giải thích thấy đáp án có vẻ sai: KHÔNG đổi, chạy
   `qj flag <slug> <id> --note "Đáp án có thể là … vì …"` và nêu trong báo cáo (người dùng sẽ quyết định;
   hoặc chạy skill qj-kiem-tra).
4. `qj validate <slug>` sau khi sửa. Sửa `explanation` không làm mất xác nhận đáp án của người dùng.
5. Báo lại: số câu đã viết giải thích, câu bị gắn cờ.

## Giải thích một câu người dùng làm sai (hỏi trong khung chat)

Ngữ cảnh gửi kèm có id câu, câu trả lời của người dùng và đáp án. Trả lời trực tiếp trong chat:
vì sao câu trả lời đó sai (lỗi hiểu nhầm cụ thể), vì sao đáp án đúng, mẹo nhớ. Nếu thấy chính đáp án mới
sai → nói rõ và `qj flag`. Nếu người dùng muốn lưu lời giải vào đề → cập nhật `explanation` của câu đó.
Nếu câu trả lời của người dùng thực chất **tương đương** đáp án (câu `short`/`numeric` bị chấm sai do cách
viết) → đề xuất thêm cách viết đó vào `answers` (hoặc nới `tol`), làm khi người dùng đồng ý, rồi
`qj validate` và `qj regrade <slug>`.

## Tờ ôn tập (ghi chú của đề)

Khi được yêu cầu “tờ ôn tập” cho một đề:

1. Đọc `quiz.toml`, `qj notes <slug> --json` (ghi chú của người dùng + ghi chú theo câu + câu đến hạn ôn) và
   `qj stats <slug> --json` (câu hay sai).
2. Viết tờ ôn tập **ngắn, dễ in**: kiến thức trọng tâm (gạch đầu dòng), công thức / số liệu cần nhớ (`$...$`, ví dụ
   tính bằng `qj calc`), bẫy hay gặp (lấy từ các câu người dùng hay sai và các phương án nhiễu), danh sách câu cần
   ôn lại kèm một dòng lý do. Ưu tiên những gì người dùng **hay sai**; không chép lại toàn bộ đề.
3. **Chỉ viết thêm** vào cuối file `notes.md` của đề (đường dẫn trong `notes_file`) dưới tiêu đề
   `## Tờ ôn tập — Claude (<ngày dd/mm/yyyy>)`. Tuyệt đối không xoá/sửa phần người dùng đã viết. File chưa có thì
   tạo mới. Dùng Edit để chèn vào cuối (hoặc Write nếu file chưa tồn tại).
4. Báo lại ngắn gọn: đã thêm mục gì, dựa trên những câu nào. App tự nạp lại tab Ghi chú.

