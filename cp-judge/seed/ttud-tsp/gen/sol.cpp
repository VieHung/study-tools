// TSP bằng DP bitmask O(n^2 2^n) — dùng để đối chiếu.
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n; cin >> n; vector<vector<int>> c(n, vector<int>(n));
    for (auto& r : c) for (auto& v : r) cin >> v;
    const long long INF = 1e18; vector<vector<long long>> dp(1 << n, vector<long long>(n, INF));
    dp[1][0] = 0;
    for (int m = 1; m < (1 << n); m++) if (m & 1) for (int u = 0; u < n; u++) if (dp[m][u] < INF && (m >> u & 1))
        for (int v = 0; v < n; v++) if (!(m >> v & 1)) dp[m | 1 << v][v] = min(dp[m | 1 << v][v], dp[m][u] + c[u][v]);
    long long ans = INF; for (int u = 1; u < n; u++) ans = min(ans, dp[(1 << n) - 1][u] + c[u][0]);
    cout << (n == 1 ? 0 : ans) << "\n";
}
