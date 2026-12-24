"""Khai báo 3 app cho việc đóng gói."""
APPS = {
    "paper-reader": dict(
        name="Paper Reader", module="paper_reader", entry="paper_reader:main", cli=None, extra=[],
        comment="Đọc paper: tô màu, ghi chú, dịch, tra thuật ngữ, hỏi AI",
        generic="Trình đọc bài báo khoa học", categories="Education;Science;Office;",
        keywords="paper;pdf;arxiv;đọc báo;doc bao;nghiên cứu;nghien cuu;", mime="application/pdf;"),
    "quiz-judge": dict(
        name="Quiz Judge", module="quiz_judge", entry="quiz_judge.app:main", cli=("qj", "quiz_judge.cli:main"),
        extra=["seed/demo-5-dang", "skills"],
        comment="Luyện đề trắc nghiệm / điền đáp án, chấm ngay, ôn tập ngắt quãng",
        generic="Luyện đề trắc nghiệm, chấm điểm tự động", categories="Education;",
        keywords="quiz;trắc nghiệm;trac nghiem;chấm điểm;đề thi;de thi;ôn thi;on thi;", mime=""),
    "cp-judge": dict(
        name="CP Judge", module="cp_judge", entry="cp_judge.app:main", cli=("cpj", "cp_judge.cli:main"),
        extra=["seed", "skills"],
        comment="Chấm bài lập trình thi đấu trên máy, tự chấm khi lưu file",
        generic="Chấm bài lập trình thi đấu", categories="Development;Education;",
        keywords="judge;chấm bài;cham bai;cp;vnoi;vnoj;codeforces;atcoder;thuật toán;", mime=""),
}
