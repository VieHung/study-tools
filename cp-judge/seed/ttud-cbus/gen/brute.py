import sys, itertools
d=sys.stdin.read().split(); n,K=int(d[0]),int(d[1]); m=2*n+1
c=[[int(d[2+i*m+j]) for j in range(m)] for i in range(m)]
best=10**18
for p in itertools.permutations(range(1,2*n+1)):
    load=0; ok=True; seen=set()
    for v in p:
        if v<=n: load+=1
        else:
            if v-n not in seen: ok=False;break
            load-=1
        if load>K: ok=False;break
        seen.add(v)
    if ok: best=min(best,c[0][p[0]]+sum(c[p[i]][p[i+1]] for i in range(len(p)-1))+c[p[-1]][0])
print(best)
