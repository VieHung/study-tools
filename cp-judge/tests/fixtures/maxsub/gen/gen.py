import argparse
import random

ap = argparse.ArgumentParser()
ap.add_argument("seed", type=int)
ap.add_argument("--n", type=int, default=5)
ap.add_argument("--v", type=int, default=10)
a = ap.parse_args()
random.seed(a.seed)
n = random.randint(1, a.n)
print(n)
print(*[random.randint(-a.v, a.v) for _ in range(n)])
