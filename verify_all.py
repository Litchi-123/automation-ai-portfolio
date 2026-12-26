"""One-command reproducible verification for the entire portfolio."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run_step(title: str, cmd: list[str]):
    print(f'\n=== {title} ===', flush=True)
    proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if proc.returncode != 0:
        raise SystemExit(f'FAILED ({proc.returncode}): {title}')


def main():
    py = sys.executable
    run_step('1/4 上游依赖与基准校验 (check_upstream.py)', [py, 'check_upstream.py'])
    run_step('2/4 生成控制算例分类表与缺陷报告 (control_lab/export_case_report.py)', [py, '-m', 'control_lab.export_case_report'])
    run_step('3/4 生成同步日志 DuckDB 状态报表与 FAQ/SOP (ops/generate_faq_report.py)', [py, '-m', 'ops.generate_faq_report'])
    run_step('4/4 全量 pytest 回归测试 (含 MCP stdio 协议与 JSONL 审计)', [py, '-m', 'pytest', '-v'])

    required = [
        'results/metrics.json',
        'results/control.csv',
        'results/control_case_categories.csv',
        'results/ops_feedback_summary.csv',
        'results/mcp_audit.jsonl',
        'control_lab/BUG_REPORT_AND_CASES.md',
        'ops/FAQ_AND_SOP.md',
    ]
    missing = [p for p in required if not (ROOT / p).exists() or (ROOT / p).stat().st_size == 0]
    if missing:
        raise SystemExit(f'Missing or empty artifacts: {missing}')

    print('\n=== ALL CHECKS PASSED ===')
    for p in required:
        print(f'  [OK] {p} ({(ROOT / p).stat().st_size} bytes)')


if __name__ == '__main__':
    main()
