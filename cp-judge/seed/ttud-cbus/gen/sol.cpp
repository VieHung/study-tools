#include <bits/stdc++.h>
using namespace std;
int n, K, c[25][25], x[25], load_ = 0, f = 0, cmin = INT_MAX, best = INT_MAX;
bool visited[25];
bool check(int v) {
    if (visited[v]) return false;
    if (v <= n) return load_ < K;      // đón: xe còn chỗ
    return visited[v - n];             // trả: khách v-n đã được đón
}
void Try(int k) {
    for (int v = 1; v <= 2 * n; v++) if (check(v)) {
        x[k] = v; visited[v] = true; f += c[x[k - 1]][v];
        load_ += (v <= n) ? 1 : -1;
        if (k == 2 * n) best = min(best, f + c[v][0]);
        else if (f + cmin * (2 * n + 1 - k) < best) Try(k + 1);
        load_ -= (v <= n) ? 1 : -1;
        visited[v] = false; f -= c[x[k - 1]][v];
    }
}
int main() {
    cin >> n >> K;
    for (int i = 0; i <= 2 * n; i++) for (int j = 0; j <= 2 * n; j++) {
        cin >> c[i][j];
        if (i != j) cmin = min(cmin, c[i][j]);
    }
    x[0] = 0; Try(1);
    cout << best << "\n";
}
