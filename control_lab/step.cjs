'use strict';

// Unit step for a single-input/single-output, proper continuous transfer function.
// Coefficients are given in descending powers, as in the study workbench.
function simStep(numerator, denominator, duration = 10, step = 0.004) {
  if (![numerator, denominator].every(values =>
    Array.isArray(values) && values.length > 0 && values.every(Number.isFinite))) {
    throw new TypeError('Coefficients must be non-empty arrays of finite numbers');
  }
  if (![duration, step].every(x => Number.isFinite(x) && x > 0)) {
    throw new RangeError('Duration and step must be positive and finite');
  }
  const count = Math.ceil(duration / step);
  if (count > 200000 || count < 1) throw new RangeError('Use 1–200000 intervals');
  if (denominator[0] === 0) throw new RangeError('Zero leading denominator coefficient');

  const start = numerator.findIndex(x => x !== 0);
  const nonzero = start < 0 ? [0] : numerator.slice(start);
  const order = denominator.length - 1;
  if (nonzero.length > order + 1) throw new RangeError('Improper transfer function');
  const leading = denominator[0];
  const a = denominator.slice(1).reverse().map(v => v / leading);
  const b = nonzero.slice().reverse().map(v => v / leading);
  const direct = b[order] ?? 0;
  const c = a.map((coefficient, i) => (b[i] ?? 0) - direct * coefficient);
  if (![direct, ...a, ...c].every(Number.isFinite)) throw new RangeError('Normalization overflow');

  // Controllable canonical form: the last row of A is -a, B is the last basis vector.
  function derivative(x) {
    const result = x.slice(1);
    result.push(1 - a.reduce((value, coefficient, i) => value + coefficient * x[i], 0));
    return result;
  }
  function advance(x, h) {
    const shifted = (slope, scale) => x.map((v, i) => v + scale * slope[i]);
    const k1 = derivative(x);
    const k2 = derivative(shifted(k1, h / 2));
    const k3 = derivative(shifted(k2, h / 2));
    const k4 = derivative(shifted(k3, h));
    return x.map((v, i) => v + h / 6 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]));
  }

  let x = Array(order).fill(0);
  const t = [0];
  const y = [direct];
  for (let i = 1; i <= count; i++) {
    const end = i === count ? duration : i * step;
    const h = end - t[t.length - 1];
    if (h <= 0) continue;
    if (order > 0) x = advance(x, h);
    const sample = c.reduce((value, coefficient, j) => value + coefficient * x[j], direct);
    if (!Number.isFinite(sample)) throw new RangeError('Integration overflow. Check stability and step.');
    t.push(end);
    y.push(sample);
  }
  return { t, y };
}

module.exports = { simStep };
