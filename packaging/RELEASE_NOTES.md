Bản phát hành đầu tiên cho Linux và Windows.

| | Windows 10/11 x64 | Linux x86-64 (glibc ≥ 2.35) |
|---|---|---|
| **Paper Reader** | `Paper-Reader-…-setup.exe` | `Paper-Reader-….AppImage` |
| **Quiz Judge** | `Quiz-Judge-…-setup.exe` | `Quiz-Judge-….AppImage` |
| **CP Judge** | `CP-Judge-…-setup.exe` | `CP-Judge-….AppImage` |

- **Hỏi AI bằng chat web**: dùng thẳng Claude / ChatGPT / Gemini trong app, tự chèn câu hỏi kèm ngữ cảnh. Claude Code CLI vẫn dùng được như trước.
- **Giao diện co giãn**: cửa sổ thu hẹp tới ~420 px; cột phụ tự gập, nút dư dồn vào ⋯, PDF tự vừa khung, trang làm bài đọc được ở khung hẹp.
- **CP Judge trên Windows**: giới hạn thời gian / bộ nhớ bằng Job Object; cần `g++` (`winget install BrechtSanders.WinLibs.POSIX.UCRT`).

Linux: `chmod +x` rồi chạy. Windows: file chưa ký số nên SmartScreen có thể hỏi — *More info → Run anyway*. Đối chiếu bằng `SHA256SUMS.txt`.
