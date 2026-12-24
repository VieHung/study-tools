"""Sinh test CBUS: python3 gen.py <seed> --n N [--exact] [--k K] [--v V]."""
import argparse
import random

ap = argparse.ArgumentParser()
ap.add_argument("seed", type=int)
ap.add_argument("--n", type=int, default=4)
ap.add_argument("--exact", action="store_true", help="n đúng bằng N (mặc định: ngẫu nhiên 1..N)")
ap.add_argument("--k", type=int, default=0, help="sức chứa; 0 = ngẫu nhiên 1..n")
ap.add_argument("--v", type=int, default=100)
a = ap.parse_args()
random.seed(a.seed)
n = a.n if a.exact else random.randint(1, a.n)
k = min(a.k, n) if a.k else random.randint(1, n)
m = 2 * n + 1
print(n, k)
for i in range(m):
    print(*[0 if i == j else random.randint(1, a.v) for j in range(m)])
