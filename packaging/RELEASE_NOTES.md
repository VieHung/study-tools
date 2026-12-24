Sửa phần **Hỏi AI** của cả ba app.

- **ChatGPT không còn tự gửi**: nút *Trình duyệt ↗* giờ chỉ điền sẵn câu hỏi để bạn xem lại; bản 0.2.0 mở link khiến ChatGPT gửi luôn.
- **Để trống ô câu hỏi vẫn hỏi được** khi đã có sẵn thứ để hỏi: đoạn PDF đang chọn, các câu vừa làm sai, bài vừa chấm.
- **Trang đăng nhập có lời nhắc** khi passkey không dùng được trong app và cách làm thay.
- Nút *Trình duyệt ↗* nói rõ là chỉ một chiều: đăng nhập và câu trả lời bên đó không chuyển về app.
- Ô chọn Claude / ChatGPT / Gemini không còn bị cắt chữ khi phóng to.

| | Windows 10/11 x64 | Linux x86-64 (glibc ≥ 2.35) |
|---|---|---|
| **Paper Reader** | `Paper-Reader-…-setup.exe` | `Paper-Reader-….AppImage` |
| **Quiz Judge** | `Quiz-Judge-…-setup.exe` | `Quiz-Judge-….AppImage` |
| **CP Judge** | `CP-Judge-…-setup.exe` | `CP-Judge-….AppImage` |

Linux: `chmod +x` rồi chạy. Windows: file chưa ký số nên SmartScreen có thể hỏi — *More info → Run anyway*. Đối chiếu bằng `SHA256SUMS.txt`.
