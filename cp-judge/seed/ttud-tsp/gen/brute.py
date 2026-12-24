import itertools
import sys

d = sys.stdin.read().split()
n = int(d[0])
c = [[int(d[1 + i * n + j]) for j in range(n)] for i in range(n)]
if n == 1:
    print(0)
else:
    print(min(sum(c[a][b] for a, b in zip((0,) + p, p + (0,)))
              for p in itertools.permutations(range(1, n))))
