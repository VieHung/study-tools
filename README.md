# Study Tools

Ba app desktop phục vụ việc học, chạy trên máy của bạn, giao diện tiếng Việt, có sáng/tối. **Linux** (AppImage) và **Windows** (.exe).

| App | Để làm gì |
|---|---|
| [**Paper Reader**](paper-reader) | Đọc paper: tô màu, ghi chú, dịch, tra thuật ngữ qua bài được trích dẫn, tải bài từ arXiv/DOI, gom bài theo cụm bài toán |
| [**Quiz Judge**](quiz-judge) | Luyện đề trắc nghiệm / điền số / điền ngắn / ghép cặp: chấm ngay, thi thử tính giờ, ôn tập ngắt quãng |
| [**CP Judge**](cp-judge) | Chấm bài lập trình thi đấu: lưu file là chấm (AC/WA/TLE/MLE/RE), clone đề từ VNOJ / Codeforces / AtCoder, sinh test có kiểm chứng |

| Paper Reader | Quiz Judge | CP Judge |
|---|---|---|
| ![Paper Reader: đọc PDF, hỏi Claude ngay bên cạnh](docs/img/paper-reader.png) | ![Quiz Judge: luyện tập, chấm từng câu](docs/img/quiz-judge.png) | ![CP Judge: lưu file là chấm](docs/img/cp-judge.png) |

## Tải về

Vào trang **[Releases](../../releases/latest)**.

**Windows 10/11 (64-bit)** — tải `…-windows-x64-setup.exe` rồi chạy. Cài cho riêng bạn, không cần quyền admin.
File chưa ký số nên SmartScreen có thể cảnh báo: bấm *More info → Run anyway* (đối chiếu `SHA256SUMS.txt` nếu muốn chắc).

**Linux x86-64 (glibc ≥ 2.35: Ubuntu 22.04+, Fedora 36+, Debian 12+…)** — tải `…-x86_64.AppImage`:

```bash
chmod +x Quiz-Judge-*.AppImage
./Quiz-Judge-*.AppImage
```

Cần thêm, tuỳ app: CP Judge cần `g++` (Ubuntu: `sudo apt install g++`; Windows: `winget install BrechtSanders.WinLibs.POSIX.UCRT`).

## Hỏi AI

Tab **Hỏi AI** ở cả ba app có hai kiểu, chọn ở ô dưới khung chat:

- **Chat web — Claude / ChatGPT / Gemini**: dùng thẳng trang chat bằng tài khoản của bạn, ngay trong app. Gõ câu hỏi rồi
  *Chèn vào chat*: app dán câu hỏi kèm ngữ cảnh (đoạn đang chọn, câu hỏi + đáp án, code + kết quả chấm…) vào ô chat;
  **bạn xem lại và tự nhấn Enter**. App không tự gửi và không đọc câu trả lời.
- **Claude Code (CLI)**: nếu máy đã cài [Claude Code](https://claude.com/claude-code). Trả lời ngay trong app và làm được
  việc cần đọc/ghi file: soạn đề từ PDF, sinh test, viết lý thuyết… (chat web không làm được các việc này).

Đăng nhập nằm trong profile riêng của app trên máy bạn. Google có thể từ chối đăng nhập trong khung nhúng — khi đó hãy đăng
nhập bằng email, hoặc bấm **Trình duyệt ↗** để mở câu hỏi bằng trình duyệt thường.

Mọi tính năng khác chạy không cần AI.

## Tự dựng từ mã nguồn

```bash
cd quiz-judge            # hoặc paper-reader, cp-judge
uv run quiz-judge        # chạy thẳng
uv run pytest            # kiểm thử
./scripts/install.sh     # Linux: cài vào menu ứng dụng
```

Bản phát hành được dựng bằng GitHub Actions ([`build.yml`](.github/workflows/build.yml)): chạy test trên Ubuntu và Windows, đóng
gói, rồi cài và chạy thử chính các file phát hành. Dựng tại máy: `python packaging/build.py <app>`.

## Giấy phép

Paper Reader dùng PyMuPDF nên phát hành theo [AGPL-3.0](paper-reader/LICENSE). Thành phần bên thứ ba: [THIRD-PARTY.md](THIRD-PARTY.md).
