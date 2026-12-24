# Định dạng đề Quiz Judge (`quiz.toml`)

Mỗi đề là một thư mục `<thư viện>/<slug>/` gồm `quiz.toml` và (tuỳ chọn) `images/`.
Nội dung câu hỏi, phương án, giải thích là **Markdown**; công thức LaTeX trong `$...$` / `$$...$$`;
ảnh: `![mô tả](images/c3.png)` (đường dẫn tương đối thư mục đề); code: khối ```` ``` ````.
Chuỗi nhiều dòng dùng `"""..."""` (nhớ: trong chuỗi TOML thường, `\` phải viết `\\`; dùng
`'''...'''` (literal) cho nội dung có nhiều `\`, ví dụ LaTeX).

## Phần đầu

```toml
title = "Mạng máy tính — Quiz 01: Khái niệm cơ bản"   # bắt buộc
subject = "Mạng máy tính"          # tên môn (nhóm đề trong thư viện)
source = "Mạng máy tính - quiz thầy Hoàng kì 20252.pdf"   # file gốc / link / "Claude soạn"
tags = ["quiz", "20252", "chuong-1"]
description = "Mô tả ngắn (Markdown)"
time_limit_min = 15                # thời gian chế độ Thi thử; 0 = không giới hạn
shuffle_options = true             # trộn phương án (single/multiple) và vế phải (matching)
shuffle_questions = false
# topics = { "c2-dft" = "DFT / IDFT", "c1-lay-mau" = "Lấy mẫu" }   # tên hiển thị cho tags của câu (tuỳ chọn)
```

## Trường chung của mọi câu (`[[questions]]`)

| Trường | Ý nghĩa |
|---|---|
| `id` | duy nhất trong đề, chỉ `A-Z a-z 0-9 _ . -` (vd `c1`, `c2a`). Đừng đổi id câu đã có: lịch sử làm bài và xác nhận đáp án gắn theo id |
| `type` | `single` · `multiple` · `numeric` · `short` · `matching` |
| `text` | đề bài (Markdown) |
| `points` | điểm (mặc định 1) |
| `key_by` | nguồn đáp án: `doc` = tài liệu gốc có ghi/đánh dấu đáp án; `claude` = Claude tự giải (mặc định) |
| `explanation` | lời giải thích, hiện sau khi chấm (Markdown) |
| `tags` | chủ đề của câu (tuỳ chọn), vd `["c2-dft", "c2-fft"]` — app thống kê tỉ lệ đúng và cho luyện theo chủ đề |
| `origin` | câu gốc khi gom từ đề khác (tuỳ chọn), vd `"xlth-cuoiki-20241-phan1#c5"` |

## 1. `single` — một đáp án (cả Đúng/Sai)

```toml
[[questions]]
id = "c1"
type = "single"
key_by = "claude"
text = "Thông số RTT (Round Trip Time) cho biết điều gì?"
options = [
  { text = "Trễ 2 chiều giữa nút nguồn và nút đích", correct = true },
  { text = "Trễ lan truyền tín hiệu trên đường truyền" },
  { text = "Trễ hàng đợi trên các thiết bị chuyển tiếp", feedback = "Đây chỉ là một thành phần của RTT." },
]
explanation = "RTT = thời gian gói tin đi từ nguồn tới đích và phản hồi quay về."
```
Đúng **một** phương án `correct = true`. Câu Đúng/Sai: hai phương án `"Đúng"`, `"Sai"`.

## 2. `multiple` — nhiều đáp án (checkbox)

```toml
[[questions]]
id = "c2"
type = "multiple"
scoring = "all_or_nothing"   # all_or_nothing (mặc định) | partial | right_minus_wrong
text = "Khi mạng tắc nghẽn, điều gì xảy ra? (Chọn tất cả đáp án đúng)"
options = [
  { text = "Băng thông của mạng giảm xuống" },
  { text = "Thông lượng của mạng giảm xuống", correct = true },
  { text = "Độ trễ truyền tin tăng lên", correct = true },
  { text = "Tỉ lệ gói tin bị mất tăng lên", correct = true },
]
```
- `all_or_nothing`: chọn đúng y hệt tập đáp án mới có điểm.
- `partial`: điểm = (số đúng đã chọn / tổng số đúng) − (số sai đã chọn / tổng số sai), không âm.
- `right_minus_wrong`: điểm = (đúng đã chọn − sai đã chọn) / tổng số đúng, không âm.

## 3. `numeric` — điền số

```toml
[[questions]]
id = "c3"
type = "numeric"
text = "Đường đi A→B qua 3 liên kết 4 Mbps, 1 Mbps, 2 Mbps. Thời gian truyền file 10 MB là bao nhiêu giây?"
unit = "s"              # tuỳ chọn, hiện cạnh ô nhập; người làm gõ kèm đơn vị cũng được
require_unit = false    # true: bắt buộc gõ đơn vị
answers = [
  { value = 80, tol = 0.5 },                          # sai số tuyệt đối ±0.5
  { value = 83.886, tol_rel = 0.01, fraction = 0.5, feedback = "Bạn dùng 1 MB = 2^20 byte?" },
]
```
- `tol` = sai số tuyệt đối, `tol_rel` = sai số tương đối (0.01 = 1%); không ghi = phải khớp chính xác.
- `fraction` = tỉ lệ điểm (0..1) khi khớp đáp án đó; phải có ít nhất một đáp án `fraction = 1`.
- Người làm gõ được: `0,5` (phẩy thập phân), `1.5e-3`, `1.5x10^-3`, `10^6`, `3/4`.
- **Tính đáp án bằng `qj calc "<biểu thức>"`**, không tính nhẩm. Chọn sai số theo số chữ số đề yêu cầu
  (vd làm tròn 3 chữ số thập phân → `tol = 0.0005`; đề có các phương án gần nhau → sai số nhỏ hơn khoảng cách).

## 4. `short` — điền đáp án ngắn

```toml
[[questions]]
id = "c4"
type = "short"
text = "Khoá chia sẻ $abP$ là ____. Viết dưới dạng (p,q), không có dấu cách."
ignore_spaces = true     # bỏ mọi khoảng trắng khi so sánh
case_sensitive = false   # mặc định không phân biệt hoa/thường
ignore_accents = false   # true: "luong tu hoa" khớp "Lượng tử hóa"
answers = [
  { text = "(40,20)" },
  { regex = '\(\s*40\s*;\s*20\s*\)', fraction = 0.5, feedback = "Dùng dấu phẩy, không phải chấm phẩy." },
]
```
Luôn so khớp sau khi bỏ khoảng trắng đầu/cuối và gộp khoảng trắng liên tiếp. Liệt kê đủ các cách viết
tương đương (từ viết tắt, tiếng Anh/tiếng Việt…) bằng nhiều `answers`. `regex` khớp toàn bộ chuỗi.

## 5. `matching` — ghép cặp (dropdown)

```toml
[[questions]]
id = "c5"
type = "matching"
scoring = "partial"   # partial (mặc định, điểm theo số cặp đúng) | all_or_nothing
text = "Ghép ký hiệu phạm vi truy cập trong biểu đồ lớp UML với ý nghĩa."
pairs = [
  { left = "`+`", right = "public" },
  { left = "`-`", right = "private" },
  { left = "`#`", right = "protected" },
  { left = "`~`", right = "package" },
]
distractors = ["static"]   # phương án nhiễu (tuỳ chọn)
```
Nhiều vế trái có thể cùng một vế phải. Vế trái có thể là ảnh (`![](images/hist-a.png)`).

## Quy tắc đáp án

- `key_by = "doc"` chỉ khi tài liệu gốc **thể hiện rõ** đáp án: ô được tích/đánh dấu x, "The correct answer is…",
  "Đáp án:", phần lời giải/gợi ý, hoặc màn hình báo "đạt 1/1 điểm" cùng lựa chọn đã chọn.
- Còn lại `key_by = "claude"` và **phải** viết `explanation` cho biết vì sao.
- Người dùng xác nhận đáp án trong app (hoặc `qj confirm`); xác nhận tự mất khi đề/đáp án của câu đó thay đổi.
- Câu tự luận / vẽ hình không chấm tự động được → bỏ qua, hoặc chuyển thành câu hỏi con có đáp án xác định.

## Lệnh hữu ích

```
qj validate <thư mục nháp | slug>     # kiểm tra đề, in lỗi theo từng câu
qj new <slug> --from <thư mục nháp>   # đưa đề vào thư viện (--force để ghi đè quiz.toml, giữ lịch sử)
qj check <slug> <id> "<trả lời>"      # chấm thử: single "B" · multiple "A,C" · số/chuỗi nguyên văn · matching "trái=phải; 2=phải"
qj calc "20e6*log2(1+undb(30))"       # máy tính: log2 ln sqrt inv(a,m) powmod gcd comb db undb…; ^ là mũ
qj show <slug> --keys                 # đáp án + nguồn đáp án từng câu
qj flag <slug> <id> --note "…"        # gắn cờ nghi đáp án sai (người dùng sẽ xem lại)
qj pdf text "<file.pdf>" -f 1 -l 5    # lấy chữ PDF; `qj pdf info` số trang; `qj pdf render … --out x.png [--crop]` ảnh
```
