---
name: qj-kiem-tra
description: Kiểm tra lại đáp án của một đề Quiz Judge bằng cách giải độc lập từng câu chưa được người dùng xác nhận, rồi gắn cờ các câu nghi sai. Dùng khi người dùng muốn "kiểm tra đáp án", "soát đề", "đáp án này có đúng không".
---

# Kiểm tra đáp án đề Quiz Judge

Mục tiêu: tìm đáp án sai **trước khi** người dùng học thuộc nhầm. Bạn không được xác nhận đáp án
(`qj confirm` bị chặn) — chỉ gắn cờ và báo cáo; người dùng xác nhận trong app.

> Quyền trong app: mỗi lệnh Bash chỉ một lệnh đơn `qj …` / `mkdir …` / `ls …` (không `;`, `&&`, `|`, `for`, `cd`, biến
> shell — lệnh ghép bị từ chối). Thư mục làm việc là thư viện đề; dùng đường dẫn tuyệt đối khi cần.

## Quy trình

1. `qj show <slug> --keys --json` → danh sách câu, `key_source`, cờ hiện có. Phạm vi: các câu `key_source`
   khác `user` (hoặc các id người dùng chỉ định). Đọc `quiz.toml` để có nội dung đề.
2. **Giải độc lập** từng câu trong phạm vi: đọc đề + các phương án, tự đưa ra đáp án của bạn TRƯỚC khi nhìn
   `correct`/`answers`/`pairs` trong file (giải trên giấy nháp trong đầu, ghi lại kết quả), rồi mới so sánh.
   - Bài tính: `qj calc`, và kiểm tra lại đơn vị (MB vs Mb, 10^6 vs 2^20, dB vs lần…), sai số `tol` có hợp lý.
   - `short`: các cách viết tương đương mà người làm có thể gõ đã có trong `answers` chưa
     (`qj check <slug> <id> "<cách viết>"`).
   - `multiple`: đủ và không thừa phương án đúng.
   - Câu phụ thuộc slide/giảng viên cụ thể: tìm trong tài liệu gốc (`source` của đề, thư mục đề thi) trước khi kết luận.
3. **Xử lý chênh lệch:**
   - `key_by = "doc"` (đáp án từ tài liệu): KHÔNG sửa; `qj flag <slug> <id> --note "Tài liệu ghi …, nhưng có thể là … vì …"`.
   - `key_by = "claude"` và bạn **chắc chắn** đáp án cũ sai: sửa đáp án trong `quiz.toml`, cập nhật `explanation`,
     rồi `qj flag <slug> <id> --note "Đã sửa đáp án: … → … (lý do)"` để người dùng xem lại.
   - Không chắc: chỉ gắn cờ, ghi rõ hai khả năng.
   - Câu đúng nhưng thiếu/thiếu sót giải thích: bổ sung `explanation`.
4. Nếu đã sửa file: `qj validate <slug>` rồi `qj regrade <slug>` (chấm lại lịch sử theo đáp án mới).
5. **Báo lại** dạng bảng: id · đáp án cũ · kết luận (đúng / nghi sai / đã sửa) · lý do ngắn. Cuối cùng nhắc
   người dùng mở trang xem lại để xác nhận (✓) các câu đã ổn.
