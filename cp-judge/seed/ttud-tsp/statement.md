# TSP — Người du lịch

Có $n$ thành phố đánh số $1, 2, \dots, n$. Chi phí đi từ thành phố $i$ đến thành phố $j$ là $c_{i,j}$
(có thể khác $c_{j,i}$).

Một người du lịch xuất phát từ thành phố $1$, muốn đi qua mỗi thành phố khác **đúng một lần** rồi quay về
thành phố $1$. Hãy tìm hành trình có tổng chi phí nhỏ nhất.

#### Input

- Dòng đầu: số nguyên $n$ $(2 \le n \le 15)$.
- $n$ dòng tiếp theo, mỗi dòng $n$ số nguyên $c_{i,j}$ $(0 \le c_{i,j} \le 100,\ c_{i,i} = 0)$.

#### Output

Một số nguyên duy nhất là tổng chi phí nhỏ nhất.

#### Sample Input

```
4
0 1 1 9
1 0 9 1
1 9 0 1
9 1 1 0
```

#### Sample Output

```
4
```

*Nguồn: slide TTUD tuần 4–5 (nhánh cận) và tuần 8–9 (QHĐ bitmask).*
