import json
from pathlib import Path
import subprocess

import pytest
import numpy as np

from control_lab.regression import benchmark, cases, compare_case, run_js, TOLERANCE


@pytest.fixture(scope='module')
def sample():
    return {r['id']:r for r in benchmark()['cases']}


@pytest.mark.parametrize('case_id', [r['id'] for r in cases()])
def test_each_response(sample, case_id):
    row = sample[case_id]
    assert row['error'] <= TOLERANCE, (row['name'], row['error'])


def test_equivalent_scaling_was_not_covered_by_settling_time(sample):
    base = sample['C02']
    assert abs(base['old_final'] - 0.5) < 0.001
    assert base['new_final'] == pytest.approx(1 - np.exp(-8), abs=TOLERANCE)
    for equivalent in ('C03', 'C04'):
        assert sample[equivalent]['curve']['after'] == base['curve']['after']


def test_feedthrough_and_static_output(sample):
    assert sample['C29']['initial'] == 1
    assert sample['C29']['curve']['after'][0] == 1
    assert sample['C39']['legacy_error'] is None
    assert sample['C39']['curve']['after'] == [1.5] * 151
    static = cases()[38]
    result = run_js([static])[0]
    # A one-element constant must not pass by NumPy broadcasting.
    with pytest.raises(ValueError, match='length mismatch'):
        compare_case(static, {**result, 'after': [1.5]})
    with pytest.raises(ValueError, match='length mismatch'):
        compare_case(static, {**result, 'time': [0]})


def test_invalid_inputs_and_last_partial_step():
    script = """
    const {simStep} = require('./step.cjs');
    const assert = require('node:assert/strict');
    for(const args of [[[1], [0,1]], [[4,3,2], [1,1]], [[], [1]], [[1], [1], 1, 0],
                       [[1],[1,1],1,-1], [[Infinity], [1]], [[1], [1, 1], 100, 1e-9]]) {
      assert.throws(() => simStep(...args));
    }
    const values = simStep([1], [1,1], 1, 0.03);
    assert.equal(values.t.at(-1), 1);
    assert.equal(values.t.length, 35);
    console.log(JSON.stringify(values.y.at(-1)));
    """
    result = subprocess.run(['node', '-e', script], cwd=Path(__file__).parent,
                            text=True, capture_output=True, check=True, timeout=15)
    assert json.loads(result.stdout) == pytest.approx(1 - np.exp(-1), abs=TOLERANCE)
