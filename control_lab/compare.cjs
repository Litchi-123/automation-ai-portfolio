'use strict';

const fs = require('node:fs');
const legacy = require('./legacy.cjs');
const fixed = require('./step.cjs');
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const result = cases.map(({ num, den, duration, dt }) => {
  const before = legacy.simStep(num, den, duration, dt);
  const after = fixed.simStep(num, den, duration, dt);
  return { before: before.y, beforeTime: before.t, after: after.y, time: after.t };
});
process.stdout.write(JSON.stringify(result));
