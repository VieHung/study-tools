Sửa lỗi hiển thị ở cả ba app.

- **Chế độ tối phủ kín khung**: khung *Hỏi AI*, đề bài và trang làm đề không còn bị trắng phần dưới khi nội dung ngắn.
- **Không còn thông báo sót lại**: chuyển từ ChatGPT / Gemini / Claude web sang Claude Code thì dòng "Chưa chèn được…" biến mất.
- **Windows**: lưu đề và bài chắc chắn hơn khi phần mềm diệt virus đang giữ file.

| | Windows 10/11 x64 | Linux x86-64 (glibc ≥ 2.35) |
|---|---|---|
| **Paper Reader** | `Paper-Reader-…-setup.exe` | `Paper-Reader-….AppImage` |
| **Quiz Judge** | `Quiz-Judge-…-setup.exe` | `Quiz-Judge-….AppImage` |
| **CP Judge** | `CP-Judge-…-setup.exe` | `CP-Judge-….AppImage` |

Linux: `chmod +x` rồi chạy. Windows: file chưa ký số nên SmartScreen có thể hỏi — *More info → Run anyway*. Đối chiếu bằng `SHA256SUMS.txt`.
