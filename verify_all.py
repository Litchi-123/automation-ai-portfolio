"""Rebuild the fixed sample and verify its results, reports and protocol tests."""
import csv
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run_step(label, *args):
    print(f'\n=== {label} ===', flush=True)
    subprocess.run([sys.executable, '-X', 'utf8', *args], cwd=ROOT, check=True)


def check_retrieval():
    """Check the bundled split and its decision points after the full CPU run."""
    stats = json.loads((ROOT / 'results/metrics.json').read_text(encoding='utf-8'))['retrieval']
    for name, sample, expected in [
        ('fusion', stats['baseline'], (44, 48, 40, 43, 9, 5)),
        ('rerank', stats, (45, 47, 43, 44, 14, 4)),
    ]:
        rank = sample['metrics'][name]
        observed = (rank['top1'], rank['top3'], sample['delivered_top1'],
                    sample['delivered_top3'], sample['correctly_rejected'], sample['wrongly_rejected'])
        if observed != expected:
            raise ValueError(f'{name} 样本结果变化，预期 {expected}，实际 {observed}。请核对逐题记录。')
    with (ROOT / 'results/queries.csv').open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    errors = {row['id'] for row in rows if bool(row['target']) == (row['rejected'] == 'True')}
    if len(rows) != 64 or errors != {'S03', 'S08', 'S28', 'S43', 'S55', 'S58'}:
        raise ValueError(f'短问数量或判定发生变化，请复核 {sorted(errors)}')
    print('64 道短问的排名、放行结果与误例编号已核对。', flush=True)


def main():
    if not all((ROOT / '.model' / name).is_file() for name in
               ('model_quantized.onnx', 'tokenizer.json', 'rerank.onnx', 'rerank.json')):
        raise SystemExit('请先执行 python -m retrieval.encoder --prepare 准备本地模型。')
    run_step('上游示例校验', 'check_upstream.py')
    run_step('复算控制、同步与检索数据', 'build.py')
    check_retrieval()
    run_step('生成算例分类与缺陷报告', '-m', 'control_lab.export_case_report')
    run_step('生成状态报表与排查指引', '-m', 'ops.generate_faq_report')
    run_step('pytest 回归与 MCP 协议验证', '-m', 'pytest', '-q', '-p', 'no:cacheprovider')
    print('实验复算与测试已完成。')


if __name__ == '__main__':
    main()
