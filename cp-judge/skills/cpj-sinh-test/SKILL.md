---
name: cpj-sinh-test
description: Sinh thêm test có kiểm chứng cho một bài đã có trong CP Judge (thường là bài clone từ VNOJ/Codeforces/AtCoder chỉ có test mẫu). Viết sol + brute + generator, kiểm chứng bằng `cpj verify`, rồi sinh bằng `cpj gentest`. Dùng khi người dùng bảo "sinh test", "thêm test", "test cho bài này".
---

# Sinh test có kiểm chứng

**KHÔNG được tự viết file .out** — kể cả khi "chắc chắn" đáp án. Đáp án chỉ đến từ `cpj gentest`,
lệnh này từ chối chạy nếu sol chưa khớp brute trên ≥ 200 test (hoặc chưa được đánh dấu AC trên judge gốc).

## Quy trình

1. `cpj show <slug> --json` → lấy `dir`, `tests`, `verified`, `files`. Đọc `<dir>/statement.md` kỹ:
   format input/output, ràng buộc, có nhiều đáp án đúng không.
2. Nếu người dùng nói đã AC bài này trên judge gốc: nhờ **họ** bấm nút *Đánh dấu AC trên judge gốc*
   trong app (hoặc tự chạy `cpj mark-ac <slug> <file>` trong terminal) — bạn không được tự chạy lệnh
   này. Khi đó lời giải của họ là sol (mức `user-ac`), vẫn cần `gen/gen.py`, không bắt buộc brute.
3. Viết vào `<dir>/gen/`:
   - `sol.cpp` — lời giải chuẩn (C++17), đúng và đủ nhanh.
   - `brute.py` hoặc `brute.cpp` — **bắt buộc**: vét cạn đơn giản, độc lập với sol, cho n nhỏ.
   - `gen.py` — `python3 gen.py <seed> [args]`, `random.seed(seed)`, input đúng ràng buộc của đề.
   - `tests.toml` — `[verify]` `args` cho test nhỏ mà brute chạy nhanh.
   - `checker.py` + đặt `checker = "custom"` trong `problem.toml` nếu đề chấp nhận nhiều đáp án.
   Bạn không chạy được `python3`/`g++` trực tiếp: để thử generator/sol, dùng `cpj verify` (báo lỗi
   biên dịch, lỗi gen và test lệch kèm input).
4. `cpj verify <slug> --json`. Trước hết sol phải đúng mọi test mẫu (`samples_ok`). Nếu lệch: đọc
   `mismatch`, sửa, chạy lại; tối đa **3 vòng**, sau đó báo người dùng (kèm input lệch nhỏ nhất).
5. Viết `<dir>/gen/gentest.toml` (`[[group]]` với `name`, `count`, `seed`, `args`): nhỏ, biên, lớn tới
   ràng buộc tối đa. Chạy `cpj gentest <slug> --spec <dir>/gen/gentest.toml --json`.
6. Báo lại: số test đã sinh, mức kiểm chứng, cảnh báo thời gian (nếu có). Không đưa lời giải cho
   người dùng trừ khi được hỏi — họ đang luyện bài này.
