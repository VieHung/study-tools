# Quiz Judge

Luyện đề và chấm điểm tự động ngay trên máy — anh em với [CP Judge](../cp-judge), nhưng cho các đề
trắc nghiệm / điền đáp án (kiểu Moodle exam.soict, edX daotao.ai, Microsoft Forms).

- **5 dạng câu**: một đáp án (cả Đúng/Sai), nhiều đáp án (checkbox), điền số (sai số + đơn vị), điền ngắn
  (chuẩn hoá hoa/thường, khoảng trắng, dấu, regex), ghép cặp (dropdown, có phương án nhiễu).
- **Luyện tập** (chấm ngay từng câu), **Thi thử** (tính giờ, nộp một lần), **Làm lại câu sai**; trang xem lại kiểu
  Moodle; lịch sử + thống kê câu hay sai.
- **Ghi chú + ôn tập** (kiểu Paper Reader): tab **Ghi chú** gồm ghi chú chung của đề (`notes.md`, tự lưu, khung ôn thi,
  xem trước, xuất .md) và ghi chú theo từng câu (📝). **Ôn tập ngắt quãng**: mỗi câu đã làm vào một hộp Leitner
  (ôn lại sau 1 · 2 · 4 · 8 · 16 ngày; sai → về hộp 1); **Ôn tập** (`F8`) chỉ đưa ra các câu đến hạn; 📌 ghim câu để
  ôn ngay — câu đã ghim được lưu bền vào trang con **Câu đã ghim** của đề (`F9`, `.qj/pins.json`), luyện riêng
  được. Claude soạn **tờ ôn tập** từ các câu bạn hay sai, viết thêm vào cuối ghi chú.
- Đi kèm engine (lệnh `qj`) và bốn skill để Claude Code **soạn đề từ PDF/ảnh** trong thư mục đề thi, viết giải
  thích, **kiểm tra đáp án**, tạo đề luyện mới.
- Phần chấm không dùng LLM. AI chỉ chạy khi bạn bấm nút hoặc hỏi; soạn đề / kiểm tra đáp án cần Claude Code CLI, còn hỏi đáp
  thì dùng được cả chat web.

## Cài đặt

Bản chạy sẵn cho Windows và Linux: xem [README gốc](../README.md#tải-về). Cài từ mã nguồn trên Linux:

```bash
cd quiz-judge
./scripts/install.sh     # cài lệnh qj + app quiz-judge, icon, shortcut, skill Claude, đề mẫu
./scripts/uninstall.sh   # gỡ cài đặt (thư viện đề và lịch sử vẫn giữ nguyên)
```

Mở app: gõ **Quiz Judge** (hoặc “trắc nghiệm”, “ôn thi”) trong Activities, hoặc chạy `quiz-judge`. Sửa code
xong thì chạy lại `install.sh`. Khi phát triển: `uv run quiz-judge` / `uv run qj …`.

- **Thư viện đề:** mặc định `~/Documents/quiz-judge/`. Đổi trong app: **Thêm ▾ → Đổi thư mục thư viện…** (hoặc `QJ_HOME`).
- **Thư mục đề thi gốc** (PDF/ảnh cho Claude đọc): app nhớ thư mục bạn chọn gần nhất (hoặc đặt `QJ_SOURCES`).
- **Settings:** `~/.local/share/quiz-judge/settings.json` (Windows: `%LOCALAPPDATA%\quiz-judge`).
- **Lệnh `qj` khi dùng AppImage:** `./Quiz-Judge-….AppImage qj list`.

## Dùng hằng ngày

1. **Claude ▾ → Soạn đề từ file PDF/ảnh…** (hoặc nút dưới thư viện): chọn đề thi trong thư mục đề thi, ghi chú tuỳ ý
   (“chỉ lấy phần trắc nghiệm”, “trang 1–10”). Claude đọc PDF/ảnh, nhận dạng dạng câu, lấy đáp án, cắt ảnh minh hoạ,
   kiểm tra bằng `qj validate` rồi thêm đề vào thư viện.
2. Chọn đề → **Luyện tập** (`F5`) / **Thi thử** (`F6`) / **Làm lại câu sai** (`F7`).
3. Ở trang xem lại: bấm **✓ Đáp án đúng** để xác nhận các đáp án bạn đã kiểm chứng, **⚑ Nghi sai** để gắn cờ, **Hỏi
   AI** để được giải thích câu đó (Claude Code, hoặc chat web Claude / ChatGPT / Gemini), **📝 Ghi chú** để ghi mẹo nhớ / lý do sai, **📌 Ghim** để lưu câu vào trang **Câu đã ghim** của đề
   (nút ở trang tổng quan hoặc `F9`) và ôn ngay hôm nay.
4. Mỗi ngày: thư viện hiện ⏰ số câu đến hạn ở từng đề → mở đề, bấm **Ôn tập** (`F8`). Tab **Ghi chú** bên phải để viết
   ghi chú chung (nút **Chèn khung**), xem danh sách ghi chú theo câu (bấm để nhảy tới câu), **Claude: tờ ôn tập**.
5. **Sửa đề** (`Ctrl+E`) mở `quiz.toml` trong VS Code; lưu là app tự tải lại. Sửa đáp án xong thì **Thêm ▾ → Chấm lại
   lịch sử**.
6. Có sẵn file Moodle **GIFT** / JSON? **Nhập GIFT/JSON…** (không cần Claude).

## Nguồn đáp án (cổng kiểm chứng)

Giống tinh thần “không tự viết .out” của CP Judge, mỗi đáp án có nguồn rõ ràng:

| Nguồn | Nghĩa |
|---|---|
| `doc` | tài liệu gốc thể hiện rõ đáp án: “The correct answer is…”, ô được tích + “đạt 1/1 điểm”, dấu x, dòng “Gợi ý” |
| `claude` | Claude tự giải (bắt buộc kèm giải thích); số liệu tính bằng `qj calc`, không tính nhẩm |
| `user` | **bạn** đã xác nhận — lưu ở `.qj/state.json`, gắn với hash của đề + đáp án câu đó, sửa câu là mất xác nhận |

Claude không thể xác nhận thay bạn: `qj confirm` và mọi ghi vào `.qj/` bị chặn trong quyền của Claude. Nó chỉ được
`qj flag` (gắn cờ nghi sai). Thanh công cụ luôn hiện số đáp án chưa xác nhận.

## Lệnh `qj`

Mọi lệnh nhận `--json`. Mã thoát: `0` thành công/đúng · `1` đề lỗi/trả lời sai · `2` dùng sai lệnh.

| Lệnh | Việc làm |
|---|---|
| `qj format` | In đặc tả `quiz.toml` kèm ví dụ cả 5 dạng câu |
| `qj list [--subject S]` · `qj show <slug> [--keys]` | Xem đề; `--keys` in đáp án + nguồn từng câu |
| `qj validate <slug \| thư mục \| file>` | Kiểm tra đề, lỗi chỉ rõ theo từng câu |
| `qj new <slug> --from <thư mục nháp \| .toml \| .json \| .gift>` | Đưa đề vào thư viện (`--force` để ghi đè, giữ lịch sử) |
| `qj import <file.gift \| .json \| .toml> [--slug S]` | Nhập đề (slug tự sinh từ tiêu đề) |
| `qj check <đề> <id> "<trả lời>"` | Chấm thử: `B` · `A,C` · `0,5 Mbps` · `trái=phải; 2=phải` |
| `qj calc "<biểu thức>"` | Máy tính an toàn: `log2 ln sqrt inv(a,m) powmod gcd comb db undb…`, `^` là mũ |
| `qj stats <slug>` · `qj regrade <slug>` | Thống kê lượt làm · chấm lại theo đáp án hiện tại |
| `qj notes <slug>` | Ghi chú của đề + ghi chú theo câu (kèm đề, đáp án) + câu đến hạn ôn |
| `qj pin <slug> <id…> [--undo]` · `qj pins <slug>` | Ghim / bỏ ghim câu · liệt kê câu đã ghim |
| `qj confirm <slug> <id…> [--all] [--undo]` · `qj flag <slug> <id> [--note] [--clear]` | Xác nhận đáp án (chỉ bạn — tự từ chối trong phiên Claude) · gắn cờ |
| `qj pdf info\|text\|render <file.pdf> …` | Đọc PDF cho skill: số trang, chữ (`-f -l`), ảnh trang / vùng cắt (`--out x.png --crop X,Y,W,H`) |

## Định dạng một đề

```
<slug>/
  quiz.toml            title, subject, source, tags, time_limit_min, shuffle_*, [[questions]]
  images/              ảnh dùng trong đề: ![](images/c3.png)
  notes.md             ghi chú chung của đề (bạn viết; Claude chỉ viết thêm tờ ôn tập)
  .qj/state.json       đáp án đã xác nhận + cờ (chỉ app/CLI ghi)
  .qj/notes.json       ghi chú theo câu
  .qj/srs.json         lịch ôn tập (hộp Leitner, ngày đến hạn) theo câu
  .qj/attempts/*.json  các lượt làm
```

Chi tiết từng dạng câu: `qj format` (file `src/quiz_judge/assets/format.md`). Nội dung là Markdown, công thức `$...$`.

Quy tắc chấm đáng chú ý:

- **Nhiều đáp án** — `all_or_nothing` (mặc định), `partial` (đúng/tổng đúng − sai/tổng sai), `right_minus_wrong`.
- **Điền số** — đọc được `0,5` (phẩy thập phân), `1.5e-3`, `1.5x10^-3`, `10^6`, `3/4`, có/không kèm đơn vị (`80 s`,
  `199.3 [Mbps]`); sai số tuyệt đối `tol` và/hoặc tương đối `tol_rel`; đáp án `fraction = 0` kèm `feedback` để bắt lỗi
  hay gặp (vd quên đổi dB).
- **Điền ngắn** — bỏ khoảng trắng thừa, NFC, không phân biệt hoa/thường; tuỳ chọn bỏ mọi khoảng trắng / bỏ dấu
  tiếng Việt / regex.
- **Ghép cặp** — điểm theo số cặp đúng (hoặc all-or-nothing); nhiều vế trái có thể cùng vế phải.
- Trộn phương án giữ nguyên chỗ các phương án kiểu “Tất cả các đáp án trên…”; không trộn câu Đúng/Sai hay câu có
  phương án “A và B đều đúng”.

## Skill cho Claude Code

`install.sh` chép các skill vào `~/.claude/skills/` (dùng được cả trong terminal lẫn qua menu **Claude ▾**):

| Skill | Dùng khi |
|---|---|
| `qj-soan-de` | Chuyển đề thi PDF/ảnh/text thành đề luyện có chấm tự động |
| `qj-giai-thich` | Viết giải thích cho đề, giải thích vì sao bạn sai một câu, soạn tờ ôn tập vào `notes.md` |
| `qj-kiem-tra` | Giải lại độc lập các câu chưa xác nhận, gắn cờ / sửa đáp án sai |
| `qj-tao-de` | Đề luyện mới theo chủ đề, đề tương tự, đề từ các câu hay sai |

Khung **Claude** gọi `claude -p` bằng subscription đang đăng nhập; mỗi đề một phiên chat, tự gửi kèm kết quả lượt
làm gần nhất. Claude được đọc thư mục đề thi gốc (chỉ đọc) và chạy `qj` (kể cả `qj pdf` để lấy chữ / cắt ảnh, chỉ ghi được .png
trong thư viện); không có shell/python tuỳ ý, không gọi thẳng poppler.

## Phát triển

```bash
uv run pytest -q          # ~80 test, vài giây (gồm 2 kịch bản UI offscreen qua QWebChannel)
QJ_SHOT=/tmp/shots uv run pytest -q tests/test_app_smoke.py   # kèm ảnh chụp từng bước
uv run pyflakes src tests
```
