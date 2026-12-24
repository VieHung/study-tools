---
name: cpj-tao-bai
description: Soạn một bài tập thuật toán MỚI (đề + lời giải chuẩn + brute + generator) vào thư viện CP Judge rồi kiểm chứng và sinh test bằng `cpj`. Dùng khi người dùng muốn "tạo bài", "ra đề", "bài tương tự", "bài luyện về <chủ đề>" (quay lui, nhánh cận, QHĐ, đồ thị… môn TTUD).
---

# Soạn bài mới cho CP Judge

Thư viện bài nằm ở thư mục `cpj show <slug> --json` báo.
Mọi đáp án đều do máy chạy ra: **KHÔNG được tự viết file .out** (kể cả "tính tay"). Chỉ `cpj gentest`
được tạo `.out`, và nó chỉ chạy khi `sol` đã khớp brute trên ≥ 200 test.

## Quy trình

1. **Làm rõ yêu cầu.** Nếu người dùng chưa nói: chủ đề (chương TTUD), độ khó, có muốn giống bài nào
   không. Nếu "tương tự bài X": chạy `cpj show X --json` và đọc `statement.md` của X, rồi đổi ý tưởng
   (không chỉ đổi tên/số).
2. **Soạn bản nháp** trong `<thư viện>/.drafts/<slug>/` (thư viện = thư mục làm việc hiện tại khi chạy
   từ app; hoặc thư mục cha của `dir` trong `cpj show … --json`):
   - `statement.md` — tiếng Việt, công thức `$...$`, có mục `#### Input`, `#### Output`, ràng buộc rõ,
     và mục `#### Sample Input` / `#### Sample Output` (khối ``` ```).
   - `meta.toml` — `title`, `tags` (vd `["chap3-branch-and-bound"]`), `time_limit_ms`, `memory_mb`,
     tùy chọn `checker` (`tokens` mặc định; `float:1e-6`; `custom` nếu nhiều đáp án đúng).
   - `gen/sol.cpp` — lời giải chuẩn, C++17, đủ nhanh cho ràng buộc tối đa.
   - `gen/brute.py` (hoặc `brute.cpp`) — vét cạn hiển nhiên đúng cho n nhỏ; viết **độc lập** với sol,
     càng đơn giản càng tốt.
   - `gen/gen.py` — `python3 gen.py <seed> [--n N] [--exact] …`, dùng `random.seed(seed)`, in input
     hợp lệ (đúng ràng buộc) ra stdout. Mặc định n ngẫu nhiên 1..N, `--exact` thì n = N.
   - `gen/tests.toml` — `[verify]` `args = ["--n", "<nhỏ>"]` sao cho brute chạy < 1 giây/test.
   - `gen/checker.py` nếu `checker = "custom"`: `python3 checker.py <in> <expected> <got>`, exit 0 = đúng.
   - `tests/sample-01.in` — input mẫu (chỉ file `.in`; **không** tự viết `sample-01.out`).
3. **Tạo bài:** `cpj new authored-<ten-ngan> --from <thư viện>/.drafts/<slug> --json`
   (slug ASCII, chữ thường, gạch ngang). Sau đó `cpj samples <slug> --json` để máy chạy brute tạo
   `sample-01.out`; đọc file đó và chép đúng output vào mục Sample Output của `<dir>/statement.md`.
   (Bạn không có quyền chạy `python3`/`g++` trực tiếp — mọi việc chạy code đi qua `cpj`.)
4. **Kiểm chứng:** `cpj verify <slug> --json`.
   - `ok: true` → sang bước 5.
   - Có `mismatch` → đọc input/expected/got, xác định sai ở sol, brute hay gen; sửa file trong thư mục
     bài (`<dir>/gen/…`), chạy lại `cpj verify`. Tối đa **3 vòng**; vẫn lệch thì dừng và báo người dùng
     kèm test lệch.
5. **Sinh test:** viết `<dir>/gen/gentest.toml` gồm các nhóm `[[group]]` (`name`, `count`, `seed`, `args`):
   test nhỏ, test biên (n nhỏ nhất, giá trị cực trị, trường hợp đặc biệt của đề), test lớn tới ràng buộc
   tối đa (vài test). Chạy `cpj gentest <slug> --spec <dir>/gen/gentest.toml --json`.
   Nếu có cảnh báo sol chạy > 50% time limit: tối ưu sol hoặc tăng `time_limit_ms` hợp lý rồi
   `cpj verify` lại.
6. **Báo lại** ngắn gọn: slug, tóm tắt đề (1–2 câu), mức kiểm chứng (`cpj show <slug> --json` →
   `verified`), số test. Không tiết lộ lời giải trừ khi người dùng hỏi.
