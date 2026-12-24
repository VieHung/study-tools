# CBUS — Xe buýt đón trả khách

Có $n$ hành khách đánh số $1, 2, \dots, n$. Hành khách $i$ muốn đi từ điểm $i$ đến điểm $i + n$.
Xe buýt xuất phát từ điểm $0$, có $K$ chỗ ngồi. Khoảng cách từ điểm $i$ đến điểm $j$ là $c_{i,j}$.

Hãy tìm lộ trình ngắn nhất cho xe buýt: xuất phát từ điểm $0$, đi qua mỗi điểm $1, \dots, 2n$ **đúng một lần**,
rồi quay về điểm $0$, sao cho:

- điểm trả $i + n$ được thăm **sau** điểm đón $i$;
- tại mọi thời điểm, số khách trên xe không vượt quá $K$.

#### Input

- Dòng đầu: hai số nguyên $n$ và $K$ $(1 \le n \le 11,\ 1 \le K \le n)$.
- $2n + 1$ dòng tiếp theo, dòng thứ $i$ (tính từ $0$) gồm $2n + 1$ số nguyên $c_{i,0}, \dots, c_{i,2n}$
  $(0 \le c_{i,j} \le 100,\ c_{i,i} = 0)$.

#### Output

Một số nguyên duy nhất là độ dài lộ trình ngắn nhất.

#### Sample Input

```
2 1
0 8 5 1 10 5
9 0 5 6 6 2
8 2 0 8 3 7
7 5 6 0 8 4
9 8 3 3 0 2
3 1 7 6 3 0
```

#### Sample Output

```
18
```

*Nguồn: slide TTUD tuần 4 (Chương 3 — Quay lui, nhánh cận). Test được sinh bằng `cpj gentest`, n ≤ 10.*
