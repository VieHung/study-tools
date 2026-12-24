# CP Judge

Chấm bài lập trình thi đấu ngay trên máy, giao diện kiểu VNOJ.

- Bạn viết code bằng VS Code như bình thường. Mỗi lần **lưu file**, app tự biên dịch, chạy toàn bộ test và báo AC/WA/TLE/MLE/RE/CE.
- Đi kèm một engine (lệnh `cpj`) và bốn skill để Claude Code clone bài, soạn bài mới, **sinh test có kiểm chứng** và viết lý thuyết.
- Phần chấm bài không dùng LLM. AI chỉ chạy khi bạn bấm nút hoặc hỏi: tab **Hỏi AI** dùng được chat web Claude / ChatGPT / Gemini (tự kèm đề, code, kết quả chấm); sinh test / viết lý thuyết / tạo bài cần Claude Code CLI.
- Chạy trên Linux và Windows. Cần `g++` trong PATH (Windows: `winget install BrechtSanders.WinLibs.POSIX.UCRT`).

## Cài đặt

Bản chạy sẵn cho Windows và Linux: xem [README gốc](../README.md#tải-về). Cài từ mã nguồn trên Linux:

```bash
cd cp-judge
./scripts/install.sh     # cài lệnh cpj + app cp-judge, icon, shortcut, skill Claude, bài mẫu CBUS/TSP
./scripts/uninstall.sh   # gỡ cài đặt (thư viện bài vẫn giữ nguyên)
```

Sau khi cài, mở app bằng cách gõ **CP Judge** trong Activities hoặc chạy lệnh `cp-judge`. Mỗi khi sửa code của app, chạy lại `install.sh` để cập nhật. Trong lúc phát triển có thể chạy thẳng `uv run cp-judge` / `uv run cpj …`.

- **Thư viện bài:** mặc định ở `~/Documents/cp-judge/`. Đổi trong app bằng nút **Thư viện…** (hoặc biến môi trường `CPJ_HOME`).
- **Dữ liệu app:** gồm `settings.json` và cache biên dịch, nằm ở `~/.local/share/cp-judge/` (Windows: `%LOCALAPPDATA%\cp-judge`).

## Dùng hằng ngày

1. **Clone bài…** (dán link VNOJ / Codeforces / AtCoder), hoặc chọn bài có sẵn trong thư viện.
2. Bấm **Mở trong VS Code** (`Ctrl+E`) để mở thư mục bài và `main.cpp`.
3. Viết code rồi `Ctrl+S`. Bảng **Kết quả** tự cập nhật. Bấm vào test bị sai để xem Input / Mong đợi / Của bạn.
4. Bài mới chỉ có test mẫu? Bấm **Sinh test**. Muốn hiểu bài? Bấm **Viết lý thuyết**.

Một số tình huống khác:

- **Codeforces chặn tải tự động (Cloudflare).** Lưu trang bằng trình duyệt (`Ctrl+S`), rồi trong hộp báo lỗi chọn *Chọn file HTML đã lưu…*. Với CLI: `cpj clone <url> --html trang.html`.
- **Code đã viết từ trước:** dùng `cpj import "Đổi tiền.cpp" --url <link>`, hoặc nút *Đổi file lời giải…*.
- **Đã AC bài trên judge gốc:** bấm *Đánh dấu AC trên judge gốc*. Lời giải của bạn trở thành lời giải chuẩn để sinh test.

## Lệnh `cpj`

Mọi lệnh đều nhận `--json`.

| Lệnh | Việc làm |
|---|---|
| `cpj clone <url> [--html file]` | Clone đề + test mẫu |
| `cpj new <slug> --from <dir>` / `--pasted --title T` | Tạo bài từ bản nháp (đề, `meta.toml`, `gen/`) hoặc bài dán tay |
| `cpj show <slug>` · `cpj list [--tag] [--status]` | Xem bài |
| `cpj judge <slug> [--solution f.cpp]` | Chấm |
| `cpj verify <slug> [--rounds N] [--args …]` | So `gen/sol.cpp` với brute trên test ngẫu nhiên |
| `cpj gentest <slug> --spec gentest.toml` | Sinh test, đáp án lấy từ sol **đã kiểm chứng** |
| `cpj stress <slug> [--rounds N] [--args …]` | Tìm test làm code của bạn sai (so với brute) |
| `cpj import <file.cpp> (--url U \| --slug S)` · `cpj mark-ac <slug> <file>` | Gắn file lời giải có sẵn · đánh dấu đã AC |

Mã thoát của lệnh:

- `0`: thành công hoặc AC.
- `1`: sai (WA/TLE/…), verify lệch, stress tìm ra test sai.
- `2`: dùng sai lệnh hoặc bị cổng kiểm chứng từ chối.

## Định dạng một bài

```
<slug>/
  problem.toml   title, source, url, time_limit_ms, memory_mb, tags, checker, solution, status, [verified]
  statement.md   đề (Markdown, công thức $...$)
  theory.md      lý thuyết (không bắt buộc)
  main.cpp       lời giải của bạn (hoặc `solution` trỏ ra file khác)
  tests/         sample-NN.in/.out (từ đề) và NN.in/.out (do gentest sinh)
  gen/           gen.py, sol.cpp, brute.py|cpp, checker.py (không bắt buộc), tests.toml, gentest.toml
```

Trường `checker` nhận một trong các giá trị:

- `tokens` (mặc định): bỏ qua khác biệt khoảng trắng.
- `exact`: so từng dòng.
- `float:1e-6`: so số thực với sai số cho phép.
- `custom`: dùng `gen/checker.py <in> <expected> <got>`, exit 0 nghĩa là đúng.

## Cổng kiểm chứng (mức "chặt")

File `.out` chỉ được tạo bằng cách chạy `gen/sol.cpp`. `cpj gentest` từ chối chạy trừ khi thỏa một trong hai điều kiện:

- `sol` khớp brute trên **≥ 200 test ngẫu nhiên**, và `sol.cpp` không bị sửa sau lần verify đó (`sol=brute`);
- lời giải đã AC trên judge gốc (`user-ac`).

Claude không được tự viết `.out`. `cpj new` cũng từ chối bản nháp có `.out` không phải test mẫu. Mức kiểm chứng hiện trên thanh công cụ và trong phần thông tin của đề.

## Skill cho Claude Code

`install.sh` tạo symlink các skill vào `~/.claude/skills/`, nên dùng được cả trong terminal lẫn qua các nút trong app:

| Skill | Dùng khi |
|---|---|
| `cpj-tao-bai` | Soạn bài mới theo chủ đề hoặc "bài tương tự" |
| `cpj-sinh-test` | Sinh test cho bài đã clone (bắt buộc có brute) |
| `cpj-ly-thuyet` | Viết `theory.md`: ý tưởng, độ phức tạp, lỗi hay gặp, liên hệ slide môn học (nếu có), lời giải ẩn |
| `cpj-tim-bai` | Tìm bài trên VNOJ / Codeforces / AtCoder theo chủ đề, cho bạn chọn rồi clone |

Khung **Claude** trong app gọi `claude -p` bằng subscription đang đăng nhập. Mỗi bài có một phiên chat riêng và nhận kèm kết quả chấm gần nhất.

## Phát triển

```bash
uv run pytest -q          # khoảng 100 test, chạy hết vài phút (verify chạy 200 vòng thật)
uv run pyflakes src tests
```
