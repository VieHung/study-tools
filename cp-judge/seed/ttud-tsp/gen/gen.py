"""Sinh test TSP: python3 gen.py <seed> --n N [--exact] [--v V]."""
import argparse
import random

ap = argparse.ArgumentParser()
ap.add_argument("seed", type=int)
ap.add_argument("--n", type=int, default=6)
ap.add_argument("--exact", action="store_true")
ap.add_argument("--v", type=int, default=100)
a = ap.parse_args()
random.seed(a.seed)
n = a.n if a.exact else random.randint(2, a.n)
print(n)
for i in range(n):
    print(*[0 if i == j else random.randint(1, a.v) for j in range(n)])
