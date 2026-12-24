# Paper Reader

App desktop (Linux, Windows) để đọc paper IT/AI. Giao diện tiếng Việt, có chế độ sáng/tối. Mọi tính năng chính chạy **không cần LLM**. AI chỉ dùng ở tab *Hỏi AI*.

## Cài đặt

Bản chạy sẵn cho Windows và Linux: xem [README gốc](../README.md#tải-về). Cài từ mã nguồn trên Linux:

```bash
cd paper-reader
./scripts/install.sh     # cài app độc lập (uv tool) + icon + shortcut trong menu ứng dụng
./scripts/uninstall.sh   # gỡ app (giữ nguyên dữ liệu)
```

Sau khi cài: mở Activities, gõ **Paper Reader** (hoặc "paper", "đọc báo", "arxiv"…), hoặc chạy lệnh `paper-reader`. Bản cài là bản sao độc lập với thư mục code, nên **sau khi sửa code cần chạy lại `./scripts/install.sh`**. Khi đang phát triển thì chạy thẳng từ code bằng `uv run paper-reader`.

Dữ liệu (thư viện PDF, `library.sqlite3`, `settings.json`) nằm ở `~/.local/share/paper-reader/` (Windows: `%LOCALAPPDATA%\paper-reader`). Có thể đổi chỗ bằng biến môi trường `PAPER_READER_HOME`.

## Tính năng

| Mục | Cách dùng |
|---|---|
| Đọc PDF | Cuộn liên tục; `Ctrl+cuộn`, `Ctrl+=`/`Ctrl+-` để phóng to/thu nhỏ; `Ctrl+0` vừa chiều rộng; `Ctrl+F` tìm trong bài; bấm link trích dẫn để nhảy tới, `Alt+←` để quay lại. Rê chuột lên `[n]` để xem mục tham khảo. |
| Tô màu / ghi chú | Bôi đen chữ rồi bấm chấm màu (`H`) hoặc *Ghi chú* (`N`). Bấm vào highlight để sửa, đổi màu hoặc xóa. Chuột phải → *Ghi chú cho trang này*. Tab **Ghi chú**: phía trên là ô ghi chú tự do cho từng bài (tự lưu, hỗ trợ Markdown, có nút *Chèn khung* và *Xem* trước), phía dưới là danh sách highlight. Nút *Xuất ra file .md* lưu cả hai ra một file. Ô tìm kiếm của thư viện tìm được cả trong ghi chú. Nút **Xuất PDF** ghi highlight vào file PDF. |
| Tải bài | **Tải bài báo** (`Ctrl+N`): dán link arXiv, DOI, URL trang bài (OpenReview, ACL Anthology, trang nhà xuất bản…) hoặc gõ tên bài. Nguồn: arXiv, OpenAlex (có dữ liệu Unpaywall), Semantic Scholar, Crossref, thẻ `citation_pdf_url`. Nếu không có bản công khai: mở Google Scholar, hoặc *Gắn file PDF đã có*. Có thể kéo-thả file PDF vào cửa sổ. |
| Dịch | Bôi đen rồi bấm *Dịch* (`T`). Dùng máy dịch Google, dự phòng bằng MyMemory, có cache. Các thuật ngữ đã có trong sổ được liệt kê kèm. |
| Tra thuật ngữ | Bôi đen rồi bấm *Thuật ngữ* (`E`). App tìm trích dẫn gần chỗ chọn (qua link PDF, `[n]` hoặc `(Tác giả, năm)`); nếu chỗ đó không có thì tìm ở lần xuất hiện khác của thuật ngữ. Sau đó tự **tải bài được cite** về thư viện (đánh dấu `↳`) và chấm điểm câu để tìm **đoạn định nghĩa**. Bấm *Mở trang ↗* để mở bài gốc, thuật ngữ được nhấp nháy tại chỗ. Kèm theo: dạng đầy đủ của từ viết tắt, nghĩa tiếng Việt, tóm tắt Wikipedia (ưu tiên bản tiếng Việt). Mọi kết quả tự lưu vào **Sổ thuật ngữ**. |
| Cụm bài toán | Tab *Cụm bài toán* bên trái: tạo cụm, gán bài (chuột phải vào bài → *Cụm bài toán*). Mỗi cụm có **Bảng kết quả** (bài · dataset · metric · giá trị · ghi chú · trang), bảng **So sánh** (hàng là bài, cột là dataset/metric, sắp xếp được) và ô ghi chú chung. Trong PDF: bôi đen một con số → *+ Kết quả* để thêm nhanh kèm số trang. |
| Gắn sao | Nút **☆ Gắn sao** (`Ctrl+D`), hoặc chuột phải vào bài → *Gắn sao*. Lọc *★ Đã gắn sao* ở thư viện để xem lại các bài hay. |
| Sidebar | Nút **◧ Thư viện** (`Ctrl+B`) và **Công cụ ◨** (`Ctrl+J`) trên toolbar để đóng/mở hai bên. Kéo đường phân cách để chỉnh độ rộng. |
| Hỏi AI | Chọn ở ô dưới khung chat. **Chat web** (Claude / ChatGPT / Gemini): trang chat mở ngay trong tab; *Chèn vào chat* dán câu hỏi kèm đoạn đang chọn / trang hiện tại, bạn tự nhấn Enter; *Trình duyệt ↗* mở bằng trình duyệt của máy. **Claude Code (CLI)**: gọi `claude -p` (Claude Code CLI, dùng subscription đang đăng nhập), bật WebSearch/WebFetch. Câu trả lời chạy dần; trong lúc chờ hiện trạng thái *đang suy nghĩ / đang tìm web / đang đọc trang*. Hiển thị Markdown, bảng và công thức LaTeX (KaTeX, chạy offline). Nút *Dừng* để ngắt giữa chừng; có thể gửi kèm đoạn đang chọn hoặc trang hiện tại; hỏi tiếp trong cùng phiên. CLI không trả về nội dung suy nghĩ của model, chỉ báo là đang suy nghĩ. |

## Cấu trúc

```
src/paper_reader/
  fetcher.py    tìm metadata + link PDF (arXiv, OpenAlex, S2, Crossref, meta tags), tải PDF
  pdftext.py    tách References, xác định trích dẫn, chấm điểm câu định nghĩa, Schwartz–Hearst
  library.py    nhập/tải bài vào thư viện, quy trình tra thuật ngữ
  translate.py  máy dịch (Google/MyMemory) + Wikipedia
  llm.py        hỏi đáp qua `claude -p` (stream-json)
  proc.py       gọi chương trình ngoài trên Linux/Windows và trong bản đóng gói
  assets/       chat.html + KaTeX/marked/DOMPurify (đóng gói sẵn, chạy offline)
  db.py         SQLite
  ui/           PySide6: pdfview, panels, chat, webchat, responsive, clusters, dialogs, mainwindow, theme
tests/          kiểm thử phần phân tích (uv run pytest)
```
