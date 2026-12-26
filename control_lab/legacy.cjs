// 对照组：原学习工作台 asw-engine.js 的 simStep。仅调整缩进并补充 CommonJS 导出。
function simStep(num, den, dur, dt) {
  dt = dt || 0.004; dur = dur || 10;
  var n = den.length - 1;
  if (n < 1) return { t: [0], y: [0] };
  var a = den.map(function (v) { return v / den[0]; });
  var nn = num.slice();
  while (nn.length < n + 1) nn.unshift(0);
  nn = nn.map(function (v) { return v / a[0]; });

  var A = [], i, j;
  for (i = 0; i < n; i++) { A.push(new Array(n).fill(0)); if (i < n - 1) A[i][i + 1] = 1; }
  A[n - 1] = []; for (j = 0; j < n; j++) A[n - 1][j] = -a[n - j];
  var Cc = nn.slice().reverse();

  function f(x) {
    var dx = new Array(n).fill(0), s, i2, j2;
    for (i2 = 0; i2 < n; i2++) {
      s = 0; for (j2 = 0; j2 < n; j2++) s += A[i2][j2] * x[j2];
      dx[i2] = s + (i2 === n - 1 ? 1 : 0);   // 单位阶跃输入
    }
    return dx;
  }
  function out(x) { var y = 0, i2; for (i2 = 0; i2 < n; i2++) y += Cc[i2] * x[i2]; return y; }

  var x = new Array(n).fill(0), t = 0, T = [], Y = [];
  var steps = Math.max(2, Math.round(dur / dt)), k2, k3, k4, k1;
  for (i = 0; i <= steps; i++) {
    T.push(t); Y.push(out(x));
    k1 = f(x);
    k2 = f(x.map(function (v, idx) { return v + dt / 2 * k1[idx]; }));
    k3 = f(x.map(function (v, idx) { return v + dt / 2 * k2[idx]; }));
    k4 = f(x.map(function (v, idx) { return v + dt * k3[idx]; }));
    x = x.map(function (v, idx) { return v + dt / 6 * (k1[idx] + 2 * k2[idx] + 2 * k3[idx] + k4[idx]); });
    t += dt;
  }
  return { t: T, y: Y };
}

module.exports = { simStep };
