"""Run the saved JavaScript kernel and the corrected version against python-control."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import control as ct
import numpy as np

HERE = Path(__file__).resolve().parent
TOLERANCE = 1e-6


def cases() -> list[dict]:
    items = []

    def add(group, name, num, den, duration=6, dt=0.004):
        items.append(dict(id=f'C{len(items)+1:02}', group=group, name=name, num=num,
                          den=den, duration=duration, dt=dt))

    # The exact m, b, k of the upstream secord-matlab.py state-space example.
    add('官方算例', '质量、阻尼、弹簧', [1], [250, 60, 40], 60, 0.02)
    add('等价缩放', '工作台原算例', [1], [0.5, 1], 4, 0.002)
    add('等价缩放', '分子分母同时乘 2', [2], [1, 2], 4, 0.002)
    add('等价缩放', '系数整体反号', [-2], [-1, -2], 4, 0.002)
    for tau in (0.25, 0.8, 1, 2):
        for gain in (-1, 0.5, 2):
            add('一阶系统', f'时间常数 {tau}，增益 {gain}', [gain], [tau, 1])
    for damping in (0.2, 0.5, 1, 1.5):
        for frequency in (1, 2, 4):
            w2 = frequency ** 2
            add('二阶系统', f'ζ = {damping}，ωn = {frequency}', [w2],
                [1, 2 * damping * frequency, w2], 12, 0.002)
    add('直接通路', '一阶同阶分子', [1, 2], [1, 1])
    add('直接通路', '二阶同阶分子', [2, -1, 6], [2, 4, 8])
    add('直接通路', '全通环节', [-1, 1], [1, 1])
    add('直接通路', '等价常数', [1, 3], [1, 3])
    add('零点与高阶', '右半平面零点', [-1, 1], [1, 3, 2])
    add('零点与高阶', '一对重复极点', [0.3, 2], [1, 4, 4])
    add('零点与高阶', '三阶串联', [6], [1, 6, 11, 6])
    add('零点与高阶', '三阶分母缩放', [2, 24], [4, 24, 44, 24])
    add('边界输入', '纯积分', [1], [1, 0])
    add('边界输入', '零分子', [0], [1, 3, 2])
    add('边界输入', '静态增益', [3], [2])
    add('边界输入', '负静态增益', [-1], [2])
    return items


def run_js(items):
    node = shutil.which('node')
    if not node:
        raise RuntimeError('需要 Node.js 18 或更高版本，安装后重新打开终端。')
    completed = subprocess.run([node, str(HERE / 'compare.cjs')],
                               input=json.dumps(items), capture_output=True, text=True,
                               encoding='utf-8', check=True, timeout=80)
    return json.loads(completed.stdout)


def reference(case, grid):
    if case['group'] == '官方算例':
        mass, damping, spring = 250.0, 60.0, 40.0
        sys = ct.ss([[0, 1], [-spring/mass, -damping/mass]], [[0], [1/mass]], [[1, 0]], 0)
    else:
        sys = ct.tf(case['num'], case['den'])
    return np.asarray(ct.step_response(sys, timepts=grid).outputs).reshape(-1)


def compare_case(case, result):
    point_count = round(case['duration'] / case['dt']) + 1
    grid = np.linspace(0, case['duration'], point_count)
    expected = reference(case, grid)
    if expected.shape != grid.shape or not np.all(np.isfinite(expected)):
        raise ArithmeticError(f"Invalid reference in {case['id']}")

    def errors(times, outputs):
        values = np.asarray(outputs, dtype=float)
        if np.shape(times) != grid.shape or values.shape != grid.shape:
            return values, None
        # The legacy kernel advances time by addition. Allow its accumulated roundoff.
        np.testing.assert_allclose(times, grid, atol=1e-11, rtol=0)
        if not np.all(np.isfinite(values)):
            raise ArithmeticError(f"Invalid output in {case['id']}")
        return values, float(abs(values - expected).max())

    before, before_err = errors(result['beforeTime'], result['before'])
    after, after_err = errors(result['time'], result['after'])
    if after_err is None:
        raise ValueError(f"Time or output length mismatch in {case['id']}")
    indices = np.unique(np.linspace(0, point_count-1, 151, dtype=int))
    return {**case, 'samples': point_count, 'legacy_error': before_err,
                 'error': after_err, 'legacy_ok': before_err is not None and before_err <= TOLERANCE,
                 'ok': after_err <= TOLERANCE, 'initial': float(expected[0]),
                 'final': float(expected[-1]), 'old_final': float(before[-1]) if before.size else None,
                 'new_final': float(after[-1]),
                 'curve': {'t': grid[indices].round(5).tolist(),
                           'reference': expected[indices].round(9).tolist(),
                           'before': before[indices].round(9).tolist() if before_err is not None else [],
                           'after': after[indices].round(9).tolist()}}


def benchmark():
    items = cases()
    rows = [compare_case(item, result) for item, result in zip(items, run_js(items), strict=True)]
    baseline = sum(row['legacy_ok'] for row in rows)
    corrected = sum(row['ok'] for row in rows)
    return {'count':len(rows), 'points':sum(r['samples'] for r in rows), 'tolerance':TOLERANCE,
            'before':baseline, 'after':corrected, 'worst':max(row['error'] for row in rows),
            'cases':rows}


if __name__ == '__main__':
    result = benchmark()
    print(json.dumps({key: val for key, val in result.items() if key != 'cases'}, indent=2))
    for row in result['cases']:
        if row['id'] in ('C01', 'C02', 'C03', 'C29') or not row['ok']:
            print(row['id'], row['name'], row['old_final'], row['new_final'], row['error'])
    if result['after'] != result['count']:
        raise SystemExit(1)
